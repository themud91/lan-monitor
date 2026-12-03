# Defi: orchestrer un scan complet (ping, sondes TCP, ARP, noms d'hote, ports).
# https://docs.python.org/3/library/asyncio-eventloop.html#asyncio.loop.run_in_executor
import asyncio
import ipaddress
import socket
from concurrent.futures import ThreadPoolExecutor

from app.scanner.discovery import findArpHosts, pingHost, readArpTable
from app.scanner.network import NetworkInfo, listHosts
from app.scanner.ports import COMMON_PORTS, PROBE_PORTS, isHostUp, scanPorts
from app.scanner.results import HostResult

# Ajustes del escaneo. Se dejan como constantes para cambiarlos en un solo lugar.
PING_TIMEOUT_MS = 1000    # espera maxima por cada ping
PING_WORKERS = 64         # hilos que ejecutan pings a la vez
TCP_TIMEOUT = 0.6         # espera maxima por cada conexion TCP, en segundos
CONNECT_LIMIT = 200       # conexiones TCP abiertas a la vez, para no saturar la red ni el PC
HOSTNAME_TIMEOUT = 2.0    # espera maxima por cada resolucion de nombre, en segundos


async def lookupHostname(loop: asyncio.AbstractEventLoop, executor: ThreadPoolExecutor, ip: str) -> str | None:
    # Busca el nombre de un equipo por su IP (DNS inverso). Devuelve None si no hay nombre.
    try:
        # https://docs.python.org/3/library/socket.html#socket.gethostbyaddr
        # .gethostbyaddr: DNS inverso. Es bloqueante, por eso se ejecuta en un hilo
        # y se le pone un tiempo maximo con wait_for.
        answer = await asyncio.wait_for(
            loop.run_in_executor(executor, socket.gethostbyaddr, ip), HOSTNAME_TIMEOUT
        )
    except (asyncio.TimeoutError, OSError):
        return None
    # answer[0] es el nombre. Si es igual a la IP, no aporta nada y se descarta.
    name = answer[0].strip()
    return name if name and name != ip else None


async def scanNetwork(info: NetworkInfo) -> list[HostResult]:
    # Escaneo completo de la red. Devuelve un HostResult por cada equipo encontrado.
    loop = asyncio.get_running_loop()
    ips = listHosts(info.cidr)
    # Semaforo: limita cuantas conexiones TCP hay abiertas al mismo tiempo.
    limiter = asyncio.Semaphore(CONNECT_LIMIT)
    # El ping es un subproceso bloqueante, asi que se reparte entre un grupo de hilos propio.
    executor = ThreadPoolExecutor(max_workers=PING_WORKERS)
    try:
        # Etapa 1, ping en paralelo a todas las direcciones de la subred.
        pingResults = await asyncio.gather(
            *(loop.run_in_executor(executor, pingHost, ip, PING_TIMEOUT_MS) for ip in ips)
        )
        aliveIps = {ip for ip, isUp in zip(ips, pingResults) if isUp}

        # Etapa 2, los equipos que no respondieron al ping se prueban por TCP en unos pocos
        # puertos comunes. Un firewall puede bloquear el ping pero dejar un puerto abierto.
        silentIps = [ip for ip in ips if ip not in aliveIps]
        probeResults = await asyncio.gather(
            *(isHostUp(ip, PROBE_PORTS, TCP_TIMEOUT, limiter) for ip in silentIps)
        )
        aliveIps.update(ip for ip, isUp in zip(silentIps, probeResults) if isUp)

        # Este PC siempre aparece, aunque su propio firewall bloquee el ping.
        if info.hostIp in ips:
            aliveIps.add(info.hostIp)

        # Etapa 3, tabla ARP. El barrido anterior obligo al sistema a preguntar por cada
        # direccion, y ningun firewall puede bloquear ARP. Un equipo que bloquea el ping y
        # todos los puertos sondeados igual queda registrado aqui. Solo ve el mismo segmento de red.
        arpTable = await loop.run_in_executor(executor, readArpTable)
        aliveIps.update(findArpHosts(arpTable, ips))

        # Se ordena por IP numerica para que el resultado sea estable.
        liveIps = sorted(aliveIps, key=ipaddress.ip_address)

        # Etapa 4, para cada equipo vivo se busca su nombre y se escanean sus puertos comunes.
        hostnames = await asyncio.gather(*(lookupHostname(loop, executor, ip) for ip in liveIps))
        portLists = await asyncio.gather(
            *(scanPorts(ip, list(COMMON_PORTS), TCP_TIMEOUT, limiter) for ip in liveIps)
        )
    finally:
        # https://docs.python.org/3/library/concurrent.futures.html#concurrent.futures.Executor.shutdown
        # wait=False: no esperar a un DNS inverso lento, el escaneo ya termino.
        executor.shutdown(wait=False, cancel_futures=True)

    # Se arma el resultado. La MAC de este PC viene de la interfaz, la de los demas de la tabla ARP.
    results = []
    for ip, hostname, openPorts in zip(liveIps, hostnames, portLists):
        mac = info.hostMac if ip == info.hostIp else arpTable.get(ip)
        results.append(HostResult(ip=ip, mac=mac, hostname=hostname, openPorts=openPorts))
    return results

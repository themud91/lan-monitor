# Defi: scanner les ports TCP d'un hote par tentative de connexion asynchrone.
# https://docs.python.org/3/library/asyncio-stream.html
import asyncio

# Puertos comunes y su servicio. Es una lista fija, no un escaneo de los 65535 puertos,
# para que el escaneo sea rapido y deje poco rastro en la red.
COMMON_PORTS: dict[int, str] = {
    21: "ftp",
    22: "ssh",
    23: "telnet",
    25: "smtp",
    53: "dns",
    80: "http",
    110: "pop3",
    111: "rpcbind",
    135: "msrpc",
    139: "netbios",
    143: "imap",
    389: "ldap",
    443: "https",
    445: "smb",
    465: "smtps",
    515: "lpd",
    548: "afp",
    554: "rtsp",
    587: "submission",
    631: "ipp",
    873: "rsync",
    993: "imaps",
    995: "pop3s",
    1433: "mssql",
    1723: "pptp",
    1883: "mqtt",
    2049: "nfs",
    3306: "mysql",
    3389: "rdp",
    5000: "upnp",
    5432: "postgresql",
    5900: "vnc",
    5985: "winrm",
    6379: "redis",
    8000: "http-alt",
    8008: "http-alt",
    8080: "http-proxy",
    8443: "https-alt",
    8888: "http-alt",
    9100: "jetdirect",
    27017: "mongodb",
}

# Puertos que se prueban en los equipos que no responden al ping (firewall que bloquea ICMP).
# Son pocos a proposito, solo para saber si el equipo esta vivo.
PROBE_PORTS = [80, 443, 22, 445, 139, 3389, 53, 8080]


def describePort(port: int) -> str:
    # Nombre del servicio de un puerto, o "unknown" si no esta en la lista.
    return COMMON_PORTS.get(port, "unknown")


async def probePort(ip: str, port: int, timeout: float) -> str:
    # Prueba un puerto TCP y devuelve su estado.
    # "open" conexion aceptada, "closed" rechazo explicito (el equipo esta vivo pero el puerto
    # esta cerrado) o "filtered" sin respuesta (un firewall descarta el paquete).
    try:
        # https://docs.python.org/3/library/asyncio-stream.html#asyncio.open_connection
        # .open_connection: intenta una conexion TCP. wait_for la abandona al pasar el tiempo maximo.
        reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout)
    except ConnectionRefusedError:
        return "closed"
    except (asyncio.TimeoutError, OSError):
        return "filtered"
    # Conexion lograda, se cierra de inmediato. Solo interesaba saber que el puerto responde.
    writer.close()
    try:
        await writer.wait_closed()
    except OSError:
        pass
    return "open"


async def probeAll(ip: str, ports: list[int], timeout: float, limiter: asyncio.Semaphore) -> list[str]:
    # Prueba varios puertos de un equipo en paralelo. Devuelve un estado por puerto, en el mismo orden.
    async def probeLimited(port: int) -> str:
        # https://docs.python.org/3/library/asyncio-sync.html#asyncio.Semaphore
        # El semaforo limita cuantas conexiones hay abiertas al mismo tiempo.
        async with limiter:
            return await probePort(ip, port, timeout)

    # https://docs.python.org/3/library/asyncio-task.html#asyncio.gather
    # .gather: lanza todas las pruebas en paralelo y espera los resultados en orden.
    return await asyncio.gather(*(probeLimited(port) for port in ports))


async def scanPorts(ip: str, ports: list[int], timeout: float, limiter: asyncio.Semaphore) -> list[int]:
    # Devuelve solo los puertos abiertos de un equipo.
    results = await probeAll(ip, ports, timeout, limiter)
    return [port for port, result in zip(ports, results) if result == "open"]


async def isHostUp(ip: str, ports: list[int], timeout: float, limiter: asyncio.Semaphore) -> bool:
    # Dice si un equipo esta vivo, probando unos pocos puertos.
    results = await probeAll(ip, ports, timeout, limiter)
    # Un rechazo de conexion (closed) tambien prueba que el equipo esta vivo.
    return any(result in ("open", "closed") for result in results)

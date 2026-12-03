# Defi: trouver les hotes vivants (ping) et lire la table ARP pour les adresses MAC.
# https://docs.python.org/3/library/subprocess.html
import os
import platform
import re
import subprocess

from app.scanner.network import normalizeMac

# Sistema operativo, se lee una sola vez al importar el modulo ("Windows", "Linux").
SYSTEM_NAME = platform.system()
# En Linux la tabla ARP es un archivo de texto. En Windows se obtiene con el comando arp -a.
ARP_FILE_LINUX = "/proc/net/arp"

# Expresiones regulares. https://docs.python.org/3/library/re.html
# TTL= aparece en la respuesta de un ping real, en Windows ("TTL=") y en Linux ("ttl=").
PING_REPLY_PATTERN = re.compile(r"\bttl=", re.IGNORECASE)
# Cuatro numeros separados por puntos, por ejemplo 192.168.1.20.
IP_PATTERN = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
# Seis pares hexadecimales separados por dos puntos o guiones, por ejemplo ac-02-01-aa-aa-11.
MAC_PATTERN = re.compile(r"\b((?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2})\b", re.IGNORECASE)


def buildPingCommand(ip: str, timeoutMs: int, systemName: str) -> list[str]:
    # Arma el comando ping segun el sistema, porque las opciones cambian.
    if systemName == "Windows":
        # -n: numero de intentos, -w: espera en milisegundos
        return ["ping", "-n", "1", "-w", str(timeoutMs), ip]
    # Linux: -c numero de intentos, -W espera en segundos (minimo 1)
    return ["ping", "-c", "1", "-W", str(max(1, timeoutMs // 1000)), ip]


def parsePingOutput(output: str) -> bool:
    # Dice si el ping obtuvo una respuesta real.
    # Windows puede contestar "Destination host unreachable" con codigo de salida 0,
    # asi que el codigo de salida no sirve. Solo la presencia de TTL= prueba una respuesta.
    return PING_REPLY_PATTERN.search(output) is not None


def pingHost(ip: str, timeoutMs: int = 1000) -> bool:
    # Hace un ping a una IP y devuelve True si respondio.
    command = buildPingCommand(ip, timeoutMs, SYSTEM_NAME)
    try:
        # https://docs.python.org/3/library/subprocess.html#subprocess.run
        # .run: lanza el comando y espera a que termine. errors="replace" evita fallos de
        # codificacion con la salida de Windows. El timeout extra evita colgarse.
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeoutMs / 1000 + 2,
        )
    except (subprocess.TimeoutExpired, OSError):
        # Si el comando se cuelga o no existe, se cuenta como "no respondio".
        return False
    return parsePingOutput(result.stdout)


def isIgnoredMac(mac: str) -> bool:
    # Descarta MAC que no pertenecen a un equipo real: la vacia y las de grupo.
    # 00:00:00:00:00:00 aparece en entradas ARP incompletas de Linux.
    if mac == "00:00:00:00:00:00":
        return True
    # Si el bit menos significativo del primer byte es 1, la MAC es de multicast o broadcast
    # (ff:ff:ff:ff:ff:ff incluida), nunca de un equipo.
    return int(mac[:2], 16) & 1 == 1


def parseArpText(text: str) -> dict[str, str]:
    # Convierte el texto de la tabla ARP en un diccionario IP -> MAC.
    # Sirve para el "arp -a" de Windows y para /proc/net/arp de Linux.
    # Se busca una IP y una MAC con expresiones regulares y no por columnas,
    # porque los titulos de la tabla cambian segun el idioma del sistema.
    table: dict[str, str] = {}
    for line in text.splitlines():
        ipMatch = IP_PATTERN.search(line)
        macMatch = MAC_PATTERN.search(line)
        # Las lineas de titulo o de interfaz no tienen MAC y se saltan.
        if ipMatch is None or macMatch is None:
            continue
        mac = normalizeMac(macMatch.group(1))
        if isIgnoredMac(mac):
            continue
        table[ipMatch.group(1)] = mac
    return table


def findArpHosts(arpTable: dict[str, str], networkIps: list[str]) -> set[str]:
    # Devuelve las IP de la tabla ARP que pertenecen a la red escaneada.
    # La tabla incluye tambien las otras interfaces del PC (VirtualBox, WSL), que no importan.
    networkSet = set(networkIps)
    return {ip for ip in arpTable if ip in networkSet}


def readArpTable() -> dict[str, str]:
    # Lee la tabla ARP del sistema. Es una lectura pasiva, no envia ningun paquete.
    if os.path.exists(ARP_FILE_LINUX):
        with open(ARP_FILE_LINUX, encoding="utf-8", errors="replace") as arpFile:
            return parseArpText(arpFile.read())
    # En Windows no hay archivo, se ejecuta el comando arp -a.
    try:
        result = subprocess.run(
            ["arp", "-a"], capture_output=True, text=True, errors="replace", timeout=10
        )
    except (subprocess.TimeoutExpired, OSError):
        return {}
    return parseArpText(result.stdout)

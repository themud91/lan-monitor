# Defi: detecter le reseau local a scanner et lister ses adresses.
# https://docs.python.org/3/library/ipaddress.html
import ipaddress
import socket
from dataclasses import dataclass

import psutil

# En deteccion automatica nunca se escanea una red mayor que un /24 (254 equipos).
AUTO_PREFIX = 24
# Limite para una red forzada a mano con LANMON_NETWORK (1022 equipos como maximo).
MIN_PREFIX_OVERRIDE = 22


class NetworkError(Exception):
    # Error al detectar o validar la red. Los mensajes se muestran en el panel.
    pass


@dataclass
class NetworkInfo:
    # La red a escanear y los datos de este PC dentro de ella.
    cidr: str
    hostIp: str | None
    hostMac: str | None


def normalizeMac(mac: str) -> str:
    # Deja la MAC en minusculas y con dos puntos, sin importar el formato de origen.
    return mac.lower().replace("-", ":")


def limitNetwork(hostIp: str, netmask: str) -> ipaddress.IPv4Network:
    # Calcula la red a partir de la IP del PC y su mascara, y la recorta a un /24 si es mayor.
    # https://docs.python.org/3/library/ipaddress.html#ipaddress.ip_network
    # strict=False: acepta una direccion de equipo y calcula la direccion de la red.
    network = ipaddress.ip_network(f"{hostIp}/{netmask}", strict=False)
    if network.prefixlen < AUTO_PREFIX:
        network = ipaddress.ip_network(f"{hostIp}/{AUTO_PREFIX}", strict=False)
    return network


def parseOverride(text: str) -> ipaddress.IPv4Network:
    # Valida una red forzada por el usuario: formato correcto, solo IPv4 y tamano limitado.
    try:
        network = ipaddress.ip_network(text, strict=False)
    except ValueError as error:
        raise NetworkError(f"Invalid network: {text}") from error
    if network.version != 4:
        raise NetworkError("Only IPv4 networks are supported")
    if network.prefixlen < MIN_PREFIX_OVERRIDE:
        raise NetworkError(f"Network too large, the smallest prefix allowed is /{MIN_PREFIX_OVERRIDE}")
    return network


def checkPrivate(network: ipaddress.IPv4Network) -> None:
    # Medida de seguridad: nunca se escanean direcciones publicas.
    if not network.is_private:
        raise NetworkError("Refusing to scan a public network")


def findDefaultRouteIp() -> str:
    # Devuelve la IP de la tarjeta de red que sale a internet, la "real".
    # https://docs.python.org/3/library/socket.html#socket.socket.connect
    # connect() sobre un socket UDP no envia ningun paquete, solo hace que el sistema
    # elija la interfaz de salida. Asi se evitan las tarjetas virtuales (VirtualBox, WSL, Hyper-V).
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udpSocket:
            udpSocket.connect(("8.8.8.8", 80))
            return udpSocket.getsockname()[0]
    except OSError as error:
        raise NetworkError("No network route detected") from error


def findInterface(hostIp: str) -> tuple[str | None, str | None]:
    # Busca la interfaz que tiene esa IP y devuelve su mascara y su MAC.
    # https://psutil.readthedocs.io/en/latest/#psutil.net_if_addrs
    # .net_if_addrs: direcciones de cada interfaz (IP, mascara, MAC). La libreria estandar
    # no da la mascara en Windows.
    for addresses in psutil.net_if_addrs().values():
        # Se busca la direccion IPv4 igual a la del PC dentro de cada interfaz.
        ipv4 = next(
            (item for item in addresses if item.family == socket.AF_INET and item.address == hostIp),
            None,
        )
        if ipv4 is None:
            continue
        # En la misma interfaz, la direccion de tipo AF_LINK es la MAC.
        macItem = next((item for item in addresses if item.family == psutil.AF_LINK), None)
        mac = normalizeMac(macItem.address) if macItem else None
        return ipv4.netmask, mac
    return None, None


def detectNetwork(override: str | None = None) -> NetworkInfo:
    # Decide que red escanear. Sin override, la detecta sola. Con override, usa la indicada.
    hostIp: str | None = None
    try:
        hostIp = findDefaultRouteIp()
    except NetworkError:
        # Sin ruta a internet solo se puede continuar si el usuario forzo una red.
        if override is None:
            raise

    netmask, hostMac = findInterface(hostIp) if hostIp else (None, None)

    if override is not None:
        network = parseOverride(override)
    else:
        if netmask is None:
            raise NetworkError("Could not read the network mask")
        network = limitNetwork(hostIp, netmask)

    checkPrivate(network)

    # La IP de este PC solo es util si esta dentro de la red escaneada.
    if hostIp is not None and ipaddress.ip_address(hostIp) not in network:
        hostIp = None
        hostMac = None

    return NetworkInfo(cidr=str(network), hostIp=hostIp, hostMac=hostMac)


def listHosts(cidr: str) -> list[str]:
    # Lista las IP utilizables de una red, como texto.
    # https://docs.python.org/3/library/ipaddress.html#ipaddress.IPv4Network.hosts
    # .hosts: direcciones utilizables, sin la direccion de la red ni el broadcast.
    return [str(host) for host in ipaddress.ip_network(cidr).hosts()]

# Defi: simuler des resultats de scan pour le mode demo (aucun paquet envoye).
# https://docs.python.org/3/library/dataclasses.html
from app.scanner.results import HostResult

DEMO_CIDR = "192.168.1.0/24"
DEMO_HOST_IP = "192.168.1.10"

# Direcciones MAC "locales" (primer byte 02), no pertenecen a ningun fabricante real.
ROUTER = HostResult("192.168.1.1", "02:00:00:00:00:01", "router", [53, 80, 443])
OFFICE_PC = HostResult("192.168.1.10", "02:00:00:00:00:02", "office-pc", [445])
NAS = HostResult("192.168.1.20", "02:00:00:00:00:03", "nas", [22, 445, 5000, 8080])
PRINTER = HostResult("192.168.1.31", "02:00:00:00:00:04", "printer", [80, 631, 9100])
LIVING_ROOM_TV = HostResult("192.168.1.42", "02:00:00:00:00:05", "living-room-tv", [8008, 8443])
LAPTOP = HostResult("192.168.1.55", "02:00:00:00:00:06", "laptop", [])
UNKNOWN_DEVICE = HostResult("192.168.1.77", "02:00:00:00:00:07", None, [23, 80])


def simulateScan(scanNumber: int) -> list[HostResult]:
    # Escaneo 1, estado inicial. Escaneo 2, llega un equipo desconocido y el NAS abre un puerto.
    # Escaneo 3 en adelante, la television se apaga.
    nas = HostResult(NAS.ip, NAS.mac, NAS.hostname, list(NAS.openPorts))
    hosts = [ROUTER, OFFICE_PC, nas, PRINTER, LIVING_ROOM_TV, LAPTOP]

    if scanNumber >= 2:
        nas.openPorts.append(3306)
        hosts.append(UNKNOWN_DEVICE)
    if scanNumber >= 3:
        hosts.remove(LIVING_ROOM_TV)
    return hosts

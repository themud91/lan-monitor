# Defi: definir le resultat d'un hote trouve par un scan.
# https://docs.python.org/3/library/dataclasses.html
from dataclasses import dataclass, field


@dataclass
class HostResult:
    # Lo que el escaner supo de un equipo en un escaneo. Es lo que recibe storeScan.
    ip: str
    mac: str | None = None
    hostname: str | None = None
    openPorts: list[int] = field(default_factory=list)

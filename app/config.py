# Defi: lire la configuration de lan-monitor depuis les variables d'environnement.
# https://docs.python.org/3/library/os.html#os.environ
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    # Modo demo, datos simulados y ningun paquete enviado a la red.
    demo: bool = False
    # Archivo de la base SQLite.
    dbPath: str = "data/lan-monitor.db"
    # 0 significa solo escaneos manuales. Es el valor por defecto, para que nada salga a la red solo.
    scanIntervalMinutes: int = 0
    # Red forzada, por ejemplo 192.168.1.0/24. Si es None, se detecta automaticamente.
    networkOverride: str | None = None


def loadSettings() -> Settings:
    # Lee la configuracion desde las variables de entorno LANMON_*.
    # https://docs.python.org/3/library/os.html#os.environ.get
    # .get: lee una variable de entorno, con un valor por defecto si no existe.
    demo = os.environ.get("LANMON_DEMO", "0") == "1"
    defaultDbPath = "data/lan-monitor-demo.db" if demo else "data/lan-monitor.db"
    dbPath = os.environ.get("LANMON_DB", defaultDbPath)
    scanIntervalMinutes = int(os.environ.get("LANMON_INTERVAL", "0"))
    networkOverride = os.environ.get("LANMON_NETWORK") or None
    return Settings(
        demo=demo,
        dbPath=dbPath,
        scanIntervalMinutes=scanIntervalMinutes,
        networkOverride=networkOverride,
    )

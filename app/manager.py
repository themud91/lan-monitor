# Defi: lancer un scan en arriere-plan et garantir qu'un seul scan tourne a la fois.
# https://docs.python.org/3/library/asyncio-task.html#asyncio.create_task
import asyncio

from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.demo import DEMO_CIDR, DEMO_HOST_IP, simulateScan
from app.models import Scan, nowUtc
from app.scanner.network import NetworkInfo, detectNetwork
from app.scanner.results import HostResult
from app.scanner.runner import scanNetwork
from app.service import failScan, storeScan

DEMO_SCAN_SECONDS = 1.5


class ScanBusyError(Exception):
    # Se lanza cuando se pide un escaneo mientras otro sigue en curso.
    pass


class ScanManager:
    # Controla los escaneos. Lanza uno en segundo plano, vigila que solo haya uno a la vez
    # y guarda el resultado o el error en la base.
    def __init__(self, sessionFactory: sessionmaker, settings: Settings):
        self.sessionFactory = sessionFactory
        self.settings = settings
        self.running = False
        self.task: asyncio.Task | None = None
        self.demoScanCount = 0

    def resolveNetwork(self) -> NetworkInfo:
        # En modo demo devuelve una red inventada. Si no, detecta la real o usa la forzada.
        if self.settings.demo:
            return NetworkInfo(cidr=DEMO_CIDR, hostIp=DEMO_HOST_IP, hostMac=None)
        return detectNetwork(self.settings.networkOverride)

    def startScan(self) -> Scan:
        # Debe llamarse desde el bucle de asyncio, porque create_task lo necesita.
        # Si ya hay un escaneo en curso se rechaza, solo se permite uno a la vez.
        if self.running:
            raise ScanBusyError("A scan is already running")
        networkInfo = self.resolveNetwork()

        with self.sessionFactory() as db:
            scan = Scan(startedAt=nowUtc(), network=networkInfo.cidr, status="running")
            db.add(scan)
            db.commit()

        self.running = True
        self.task = asyncio.create_task(self.runScan(scan.id, networkInfo))
        return scan

    async def runScan(self, scanId: int, networkInfo: NetworkInfo) -> None:
        # Tarea de fondo. Hace el escaneo (real o simulado), guarda el resultado y, pase lo que
        # pase, libera la bandera running al terminar.
        try:
            if self.settings.demo:
                self.demoScanCount += 1
                if self.demoScanCount > 1:
                    # Simula la duracion de un escaneo real, para que el panel muestre "en curso".
                    await asyncio.sleep(DEMO_SCAN_SECONDS)
                hosts = simulateScan(self.demoScanCount)
            else:
                hosts = await scanNetwork(networkInfo)
            # https://docs.python.org/3/library/asyncio-task.html#asyncio.to_thread
            # .to_thread: la base de datos es sincrona, se escribe fuera del bucle de asyncio
            # para no bloquearlo.
            await asyncio.to_thread(self.persistResults, scanId, hosts)
        except Exception as error:
            await asyncio.to_thread(self.persistFailure, scanId, str(error) or type(error).__name__)
        finally:
            self.running = False

    def persistResults(self, scanId: int, hosts: list[HostResult]) -> None:
        # Guarda el resultado en una sesion propia, porque se ejecuta en otro hilo.
        with self.sessionFactory() as db:
            storeScan(db, scanId, hosts)

    def persistFailure(self, scanId: int, message: str) -> None:
        # Marca el escaneo como fallido, tambien en una sesion propia.
        with self.sessionFactory() as db:
            failScan(db, scanId, message)

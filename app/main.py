# Defi: creer l'application FastAPI (API, panneau statique, scans planifies).
# https://fastapi.tiangolo.com/advanced/events/#lifespan
import asyncio
import contextlib
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, loadSettings
from app.database import createDatabase
from app.manager import ScanBusyError, ScanManager
from app.routes import router
from app.scanner.network import NetworkError

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


async def scheduleScans(manager: ScanManager, intervalMinutes: int) -> None:
    # Lanza un escaneo cada intervalMinutes minutos. Solo se activa si LANMON_INTERVAL es mayor que 0.
    while True:
        await asyncio.sleep(intervalMinutes * 60)
        try:
            manager.startScan()
        except (ScanBusyError, NetworkError):
            # Hay un escaneo en curso o la red no esta disponible, se reintenta en la proxima vuelta.
            pass


async def cancelTask(task: asyncio.Task | None) -> None:
    # Cancela una tarea de fondo al apagar el servidor y espera a que termine de cancelarse.
    if task is None or task.done():
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


def createApp(settings: Settings | None = None) -> FastAPI:
    # Fabrica de la aplicacion. Recibe la configuracion como parametro para que los tests
    # puedan crear una aplicacion con otra base de datos.
    appSettings = settings or loadSettings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Lo que va antes del yield se ejecuta al arrancar el servidor, y lo que va despues al apagarlo.
        # El modo demo siempre parte de una base vacia.
        if appSettings.demo and os.path.exists(appSettings.dbPath):
            os.remove(appSettings.dbPath)

        engine, sessionFactory = createDatabase(appSettings.dbPath)
        manager = ScanManager(sessionFactory, appSettings)
        app.state.settings = appSettings
        app.state.sessionFactory = sessionFactory
        app.state.manager = manager

        scheduler = None
        if appSettings.demo:
            # Escaneo de referencia al arrancar, para que el panel no aparezca vacio.
            manager.startScan()
            await manager.task
        if appSettings.scanIntervalMinutes > 0:
            scheduler = asyncio.create_task(scheduleScans(manager, appSettings.scanIntervalMinutes))

        yield

        await cancelTask(scheduler)
        await cancelTask(manager.task)
        engine.dispose()

    app = FastAPI(title="lan-monitor", lifespan=lifespan)
    app.include_router(router, prefix="/api")
    # https://fastapi.tiangolo.com/tutorial/static-files/
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        # La pagina principal del panel.
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = createApp()

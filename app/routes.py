# Defi: exposer l'API REST du panneau (reseau, appareils, alertes, scans).
# https://fastapi.tiangolo.com/tutorial/bigger-applications/
import ipaddress
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.manager import ScanBusyError
from app.models import Alert, Device, Scan
from app.scanner.network import NetworkError
from app.schemas import (
    AlertOut,
    DeviceDetailOut,
    DeviceOut,
    DeviceUpdate,
    NetworkOut,
    PortOut,
    ScanOut,
    ScanStatusOut,
)

router = APIRouter()


def getDb(request: Request) -> Iterator[Session]:
    # Entrega una sesion de base de datos por peticion y la cierra al terminar.
    # https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/
    # Depends + yield: lo que va antes del yield se ejecuta al entrar, y el cierre del with al salir.
    with request.app.state.sessionFactory() as db:
        yield db


def requireJson(request: Request) -> None:
    # Proteccion CSRF. Una pagina web cualquiera puede enviar un POST sin cuerpo hacia 127.0.0.1
    # (peticion "simple", sin preflight). Exigir application/json obliga al navegador a hacer
    # un preflight CORS, que falla porque la API no autoriza ningun origen.
    # El panel siempre envia esta cabecera.
    # https://developer.mozilla.org/en-US/docs/Web/HTTP/CORS#simple_requests
    if not request.headers.get("content-type", "").startswith("application/json"):
        raise HTTPException(status_code=415, detail="Content-Type must be application/json")


def deviceFields(device: Device) -> dict:
    # Arma los campos de un equipo a partir del objeto de la base. No se usa model_dump(),
    # porque model_dump() ya aplica el serializador de fechas (sufijo Z) y la fecha se
    # serializaria dos veces ("+00:00Z"), lo que el navegador lee como "Invalid Date".
    return dict(
        id=device.id,
        ip=device.ip,
        mac=device.mac,
        hostname=device.hostname,
        label=device.label,
        online=device.online,
        firstSeen=device.firstSeen,
        lastSeen=device.lastSeen,
        openPortCount=sum(1 for row in device.ports if row.isOpen),
    )


def toDeviceOut(device: Device) -> DeviceOut:
    # Version resumida de un equipo, para la lista.
    return DeviceOut(**deviceFields(device))


def toDeviceDetailOut(device: Device) -> DeviceDetailOut:
    # Version completa de un equipo, con sus puertos ordenados por numero.
    ports = sorted(device.ports, key=lambda row: row.port)
    return DeviceDetailOut(**deviceFields(device), ports=[PortOut.model_validate(row) for row in ports])


def toAlertOut(alert: Alert) -> AlertOut:
    # Una alerta junto con los datos del equipo, para que el panel arme el mensaje.
    device = alert.device
    return AlertOut(
        id=alert.id,
        createdAt=alert.createdAt,
        kind=alert.kind,
        detail=alert.detail,
        acknowledged=alert.acknowledged,
        deviceId=device.id,
        deviceIp=device.ip,
        deviceName=device.label or device.hostname,
    )


def findDevice(db: Session, deviceId: int) -> Device:
    # Busca un equipo con sus puertos ya cargados. Responde 404 si no existe.
    device = db.scalar(
        select(Device).where(Device.id == deviceId).options(selectinload(Device.ports))
    )
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.get("/network", response_model=NetworkOut)
def getNetwork(request: Request) -> NetworkOut:
    # Informa la red que se escaneara y la configuracion. Si no se puede detectar, devuelve el error.
    settings = request.app.state.settings
    try:
        info = request.app.state.manager.resolveNetwork()
    except NetworkError as error:
        return NetworkOut(
            cidr=None, hostIp=None, demo=settings.demo,
            scanIntervalMinutes=settings.scanIntervalMinutes, error=str(error),
        )
    return NetworkOut(
        cidr=info.cidr, hostIp=info.hostIp, demo=settings.demo,
        scanIntervalMinutes=settings.scanIntervalMinutes, error=None,
    )


@router.get("/devices", response_model=list[DeviceOut])
def listDevices(db: Session = Depends(getDb)) -> list[DeviceOut]:
    devices = db.scalars(select(Device).options(selectinload(Device.ports))).all()
    # Orden por IP numerica, para que 10.0.0.9 quede antes que 10.0.0.10.
    devices = sorted(devices, key=lambda device: ipaddress.ip_address(device.ip))
    return [toDeviceOut(device) for device in devices]


@router.get("/devices/{deviceId}", response_model=DeviceDetailOut)
def getDevice(deviceId: int, db: Session = Depends(getDb)) -> DeviceDetailOut:
    return toDeviceDetailOut(findDevice(db, deviceId))


@router.patch("/devices/{deviceId}", response_model=DeviceDetailOut, dependencies=[Depends(requireJson)])
def updateDevice(deviceId: int, update: DeviceUpdate, db: Session = Depends(getDb)) -> DeviceDetailOut:
    # Cambia el nombre personalizado de un equipo. Un nombre vacio lo borra.
    device = findDevice(db, deviceId)
    label = update.label.strip() if update.label else ""
    device.label = label or None
    db.commit()
    return toDeviceDetailOut(device)


@router.get("/alerts", response_model=list[AlertOut])
def listAlerts(
    unacknowledged: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(getDb),
) -> list[AlertOut]:
    # Alertas de la mas nueva a la mas vieja. Con unacknowledged=true solo las no leidas.
    query = select(Alert).options(joinedload(Alert.device)).order_by(Alert.id.desc()).limit(limit)
    if unacknowledged:
        query = query.where(Alert.acknowledged.is_(False))
    return [toAlertOut(alert) for alert in db.scalars(query)]


@router.get("/alerts/count", response_model=dict[str, int])
def countAlerts(db: Session = Depends(getDb)) -> dict[str, int]:
    # La lista /alerts esta limitada, este contador da el total real de alertas sin leer.
    total = db.scalar(select(func.count(Alert.id)).where(Alert.acknowledged.is_(False)))
    return {"unacknowledged": total}


@router.post("/alerts/acknowledge-all", response_model=dict[str, int], dependencies=[Depends(requireJson)])
def acknowledgeAll(db: Session = Depends(getDb)) -> dict[str, int]:
    # Marca todas las alertas como leidas y devuelve cuantas eran.
    alerts = db.scalars(select(Alert).where(Alert.acknowledged.is_(False))).all()
    for alert in alerts:
        alert.acknowledged = True
    db.commit()
    return {"acknowledged": len(alerts)}


@router.post("/alerts/{alertId}/acknowledge", response_model=AlertOut, dependencies=[Depends(requireJson)])
def acknowledgeAlert(alertId: int, db: Session = Depends(getDb)) -> AlertOut:
    # Marca una alerta como leida. Responde 404 si no existe.
    alert = db.scalar(select(Alert).where(Alert.id == alertId).options(joinedload(Alert.device)))
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.acknowledged = True
    db.commit()
    return toAlertOut(alert)


@router.get("/scans", response_model=list[ScanOut])
def listScans(limit: int = Query(default=10, ge=1, le=100), db: Session = Depends(getDb)) -> list[Scan]:
    # Historial de escaneos, del mas nuevo al mas viejo.
    return list(db.scalars(select(Scan).order_by(Scan.id.desc()).limit(limit)))


@router.get("/scans/status", response_model=ScanStatusOut)
def getScanStatus(request: Request, db: Session = Depends(getDb)) -> ScanStatusOut:
    # Dice si hay un escaneo en curso y cual fue el ultimo. El panel lo consulta cada pocos segundos.
    lastScan = db.scalar(select(Scan).order_by(Scan.id.desc()).limit(1))
    return ScanStatusOut(
        running=request.app.state.manager.running,
        lastScan=ScanOut.model_validate(lastScan) if lastScan else None,
    )


# Esta funcion es async porque startScan usa asyncio.create_task, que necesita el bucle
# de eventos en ejecucion.
@router.post("/scans", response_model=ScanOut, status_code=202, dependencies=[Depends(requireJson)])
async def startScan(request: Request) -> ScanOut:
    # Lanza un escaneo en segundo plano y responde 202 de inmediato.
    # 409 si ya hay uno en curso, 503 si no se pudo detectar la red.
    try:
        scan = request.app.state.manager.startScan()
    except ScanBusyError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except NetworkError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return ScanOut.model_validate(scan)

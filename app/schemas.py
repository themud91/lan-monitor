# Defi: definir la forme des reponses et des requetes JSON de l'API.
# https://docs.pydantic.dev/latest/concepts/models/
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

# https://docs.pydantic.dev/latest/concepts/serialization/#custom-serializers
# Las fechas se guardan en UTC sin zona horaria. Se les agrega la Z al enviarlas, para que el
# navegador las lea como UTC y las convierta a la hora local.
UtcDatetime = Annotated[datetime, PlainSerializer(lambda value: value.isoformat() + "Z", return_type=str)]


class PortOut(BaseModel):
    # Un puerto de un equipo, tal como lo ve el panel.
    # https://docs.pydantic.dev/latest/concepts/models/#arbitrary-class-instances
    # from_attributes: permite leer directamente un objeto de SQLAlchemy.
    model_config = ConfigDict(from_attributes=True)

    port: int
    service: str
    isOpen: bool
    firstSeen: UtcDatetime
    lastSeen: UtcDatetime


class DeviceOut(BaseModel):
    # Equipo resumido, para la lista. openPortCount es la cantidad de puertos abiertos.
    id: int
    ip: str
    mac: str | None
    hostname: str | None
    label: str | None
    online: bool
    firstSeen: UtcDatetime
    lastSeen: UtcDatetime
    openPortCount: int


class DeviceDetailOut(DeviceOut):
    # Equipo completo, lo mismo que DeviceOut mas la lista de puertos.
    ports: list[PortOut]


class DeviceUpdate(BaseModel):
    # Cuerpo del PATCH de un equipo. El nombre personalizado admite hasta 60 caracteres.
    label: str | None = Field(default=None, max_length=60)


class AlertOut(BaseModel):
    # Alerta con los datos del equipo, para que el panel arme el mensaje en el idioma elegido.
    id: int
    createdAt: UtcDatetime
    kind: str
    detail: str
    acknowledged: bool
    deviceId: int
    deviceIp: str
    deviceName: str | None


class ScanOut(BaseModel):
    # Un escaneo del historial.
    model_config = ConfigDict(from_attributes=True)

    id: int
    startedAt: UtcDatetime
    finishedAt: UtcDatetime | None
    network: str
    hostsFound: int
    isBaseline: bool
    status: str
    errorMessage: str | None


class ScanStatusOut(BaseModel):
    # Estado para el panel, si hay un escaneo en curso y cual fue el ultimo.
    running: bool
    lastScan: ScanOut | None


class NetworkOut(BaseModel):
    # Red que se escaneara y configuracion. Si la red no se detecta, cidr es None y error trae el motivo.
    cidr: str | None
    hostIp: str | None
    demo: bool
    scanIntervalMinutes: int
    error: str | None

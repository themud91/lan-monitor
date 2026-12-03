# Defi: definir les tables SQLite (appareils, ports, scans, alertes).
# https://docs.sqlalchemy.org/en/20/orm/declarative_tables.html
from datetime import datetime, timezone

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def nowUtc() -> datetime:
    # https://docs.python.org/3/library/datetime.html#datetime.datetime.now
    # Hora UTC sin zona horaria, porque SQLite no guarda la zona. La Z se agrega al enviarla (schemas.py).
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Device(Base):
    # Un equipo de la red. Se identifica por su MAC y se actualiza en cada escaneo.
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Identidad estable del equipo, su MAC, o "ip:<direccion>" si la MAC se desconoce.
    key: Mapped[str] = mapped_column(unique=True, index=True)
    mac: Mapped[str | None]
    ip: Mapped[str]
    hostname: Mapped[str | None]
    # Nombre elegido por el usuario en el panel.
    label: Mapped[str | None]
    online: Mapped[bool] = mapped_column(default=True)
    firstSeen: Mapped[datetime]
    lastSeen: Mapped[datetime]

    # https://docs.sqlalchemy.org/en/20/orm/cascades.html
    # delete-orphan: un puerto quitado de la lista se borra de la base.
    ports: Mapped[list["OpenPort"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )


class OpenPort(Base):
    # Un puerto TCP visto en un equipo. Un puerto cerrado se conserva con isOpen en False.
    __tablename__ = "openPorts"
    __table_args__ = (UniqueConstraint("deviceId", "port"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    deviceId: Mapped[int] = mapped_column(ForeignKey("devices.id"))
    port: Mapped[int]
    service: Mapped[str]
    isOpen: Mapped[bool] = mapped_column(default=True)
    firstSeen: Mapped[datetime]
    lastSeen: Mapped[datetime]

    device: Mapped[Device] = relationship(back_populates="ports")


class Scan(Base):
    # Un escaneo realizado, con su estado y su resultado.
    __tablename__ = "scans"

    id: Mapped[int] = mapped_column(primary_key=True)
    startedAt: Mapped[datetime]
    finishedAt: Mapped[datetime | None]
    network: Mapped[str]
    hostsFound: Mapped[int] = mapped_column(default=0)
    # El primer escaneo sirve de referencia y no genera ninguna alerta.
    isBaseline: Mapped[bool] = mapped_column(default=False)
    # running (en curso), done (terminado) o error.
    status: Mapped[str] = mapped_column(default="running")
    errorMessage: Mapped[str | None]


class Alert(Base):
    # Un aviso de equipo nuevo o de puerto nuevo, hasta que el usuario lo marca como leido.
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    createdAt: Mapped[datetime]
    # newDevice (equipo nuevo) o newPort (puerto nuevo).
    kind: Mapped[str]
    deviceId: Mapped[int] = mapped_column(ForeignKey("devices.id"))
    # Numero de puerto para newPort, vacio en los demas casos.
    detail: Mapped[str] = mapped_column(default="")
    acknowledged: Mapped[bool] = mapped_column(default=False)

    device: Mapped[Device] = relationship()

# Defi: enregistrer les resultats d'un scan et generer les alertes.
# https://docs.sqlalchemy.org/en/20/orm/session_basics.html
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Alert, Device, OpenPort, Scan, nowUtc
from app.scanner.ports import describePort
from app.scanner.results import HostResult


def addAlert(db: Session, deviceId: int, kind: str, detail: str) -> None:
    # Crea una alerta sin leer. kind es "newDevice" o "newPort", y detail lleva el numero de puerto.
    # Solo la agrega a la sesion, el commit lo hace storeScan al final.
    db.add(Alert(createdAt=nowUtc(), kind=kind, deviceId=deviceId, detail=detail))


def syncPorts(db: Session, device: Device, openPorts: list[int], raiseAlerts: bool) -> None:
    # Compara los puertos abiertos de este escaneo con los ya guardados del equipo.
    now = nowUtc()
    # Diccionario puerto -> fila guardada, para buscar cada puerto sin recorrer la lista.
    knownPorts = {row.port: row for row in device.ports}

    # Puertos abiertos ahora. set() quita repetidos y sorted() deja un orden estable.
    for port in sorted(set(openPorts)):
        row = knownPorts.get(port)
        if row is None:
            # Puerto nunca visto en este equipo, se registra.
            device.ports.append(
                OpenPort(port=port, service=describePort(port), isOpen=True, firstSeen=now, lastSeen=now)
            )
            # Solo un puerto nuevo en un equipo ya conocido genera alerta.
            if raiseAlerts:
                addAlert(db, device.id, "newPort", str(port))
        else:
            # Puerto ya conocido, solo se marca abierto y se actualiza la fecha.
            # Si estaba cerrado y se reabre, no genera alerta para no hacer ruido.
            row.isOpen = True
            row.lastSeen = now

    # Puertos guardados que ya no aparecen abiertos. Se marcan cerrados, no se borran,
    # para conservar el historial.
    for port, row in knownPorts.items():
        if port not in openPorts:
            row.isOpen = False


def storeScan(db: Session, scanId: int, hosts: list[HostResult]) -> Scan:
    # Guarda el resultado de un escaneo: crea o actualiza equipos y puertos, genera
    # las alertas y cierra la fila Scan. Se confirma todo con un solo commit al final.
    scan = db.get(Scan, scanId)
    now = nowUtc()

    # El primer escaneo es la referencia: todo seria "nuevo", asi que no genera alertas.
    # Se sabe que es el primero porque la base aun no tiene ningun equipo.
    isBaseline = db.scalar(select(func.count(Device.id))) == 0
    # Ids de los equipos vistos en este escaneo, para marcar despues los ausentes.
    seenIds: set[int] = set()

    for host in hosts:
        # Identidad del equipo. La MAC no cambia aunque el DHCP le de otra IP.
        # Si no se conoce la MAC se usa "ip:<direccion>".
        key = host.mac if host.mac else f"ip:{host.ip}"
        device = db.scalar(select(Device).where(Device.key == key))
        isNewDevice = device is None

        if device is None:
            # Equipo nuevo, se inserta.
            device = Device(
                key=key, mac=host.mac, ip=host.ip, hostname=host.hostname,
                online=True, firstSeen=now, lastSeen=now,
            )
            db.add(device)
            # .flush: envia el INSERT para obtener device.id sin cerrar la transaccion.
            db.flush()
            if not isBaseline:
                addAlert(db, device.id, "newDevice", "")
        else:
            # Equipo conocido, se actualizan sus datos. La IP puede haber cambiado, y el
            # nombre solo se reemplaza si este escaneo logro resolverlo.
            device.ip = host.ip
            if host.hostname:
                device.hostname = host.hostname
            device.online = True
            device.lastSeen = now

        seenIds.add(device.id)
        # Las alertas de puerto solo aplican a equipos ya conocidos y fuera de la referencia.
        # Un equipo nuevo ya tiene su propia alerta.
        syncPorts(db, device, host.openPorts, raiseAlerts=not isNewDevice and not isBaseline)

    # Los equipos que no aparecieron en este escaneo pasan a fuera de linea.
    for device in db.scalars(select(Device)):
        if device.id not in seenIds:
            device.online = False

    # Se cierra la fila del escaneo y se confirma todo junto.
    scan.hostsFound = len(hosts)
    scan.isBaseline = isBaseline
    scan.finishedAt = nowUtc()
    scan.status = "done"
    db.commit()
    return scan


def failScan(db: Session, scanId: int, message: str) -> None:
    # Marca el escaneo como fallido y guarda el motivo, cortado a 300 caracteres.
    scan = db.get(Scan, scanId)
    scan.finishedAt = nowUtc()
    scan.status = "error"
    scan.errorMessage = message[:300]
    db.commit()

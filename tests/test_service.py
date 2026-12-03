# Defi: tester l'enregistrement des scans, la reference initiale et les alertes.
# https://docs.sqlalchemy.org/en/20/orm/session_basics.html
import pytest
from sqlalchemy import select

from app.database import createDatabase
from app.models import Alert, Device, Scan, nowUtc
from app.scanner.results import HostResult
from app.service import storeScan


@pytest.fixture
def db(tmp_path):
    engine, sessionFactory = createDatabase(str(tmp_path / "test.db"))
    with sessionFactory() as session:
        yield session
    engine.dispose()


def runScan(db, hosts):
    scan = Scan(startedAt=nowUtc(), network="192.168.1.0/24")
    db.add(scan)
    db.commit()
    return storeScan(db, scan.id, hosts)


ROUTER = HostResult("192.168.1.1", "aa:00:00:00:00:01", "router", [80])
LAPTOP = HostResult("192.168.1.20", "aa:00:00:00:00:02", "laptop", [])


def test_premier_scan_est_la_reference_sans_alerte(db):
    scan = runScan(db, [ROUTER, LAPTOP])
    assert scan.isBaseline is True
    assert scan.hostsFound == 2
    assert db.scalars(select(Alert)).all() == []


def test_nouvel_appareil_declenche_une_alerte(db):
    runScan(db, [ROUTER])
    runScan(db, [ROUTER, LAPTOP])
    alerts = db.scalars(select(Alert)).all()
    assert [alert.kind for alert in alerts] == ["newDevice"]
    assert alerts[0].device.mac == LAPTOP.mac


def test_nouveau_port_sur_appareil_connu_declenche_une_alerte(db):
    runScan(db, [ROUTER])
    runScan(db, [HostResult(ROUTER.ip, ROUTER.mac, "router", [80, 23])])
    alerts = db.scalars(select(Alert)).all()
    assert [(alert.kind, alert.detail) for alert in alerts] == [("newPort", "23")]


def test_port_deja_connu_ne_declenche_pas_d_alerte(db):
    runScan(db, [ROUTER])
    runScan(db, [ROUTER])
    assert db.scalars(select(Alert)).all() == []


def test_appareil_absent_passe_hors_ligne_puis_revient_sans_alerte(db):
    runScan(db, [ROUTER, LAPTOP])
    runScan(db, [ROUTER])
    laptop = db.scalar(select(Device).where(Device.mac == LAPTOP.mac))
    assert laptop.online is False

    runScan(db, [ROUTER, LAPTOP])
    assert laptop.online is True
    assert db.scalars(select(Alert)).all() == []


def test_port_ferme_est_marque_ferme(db):
    runScan(db, [ROUTER])
    runScan(db, [HostResult(ROUTER.ip, ROUTER.mac, "router", [])])
    router = db.scalar(select(Device).where(Device.mac == ROUTER.mac))
    assert [(row.port, row.isOpen) for row in router.ports] == [(80, False)]


def test_appareil_sans_mac_utilise_son_ip_comme_identite(db):
    runScan(db, [HostResult("192.168.1.50", None, None, [])])
    device = db.scalar(select(Device))
    assert device.key == "ip:192.168.1.50"
    assert device.mac is None

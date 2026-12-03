# Defi: tester l'API de bout en bout en mode demo (donnees simulees, aucun reseau).
# https://fastapi.tiangolo.com/tutorial/testing/
import re
import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import createApp


@pytest.fixture
def client(tmp_path):
    settings = Settings(demo=True, dbPath=str(tmp_path / "demo.db"))
    # le bloc with execute le lifespan (base de donnees et scan de reference)
    # l'en-tete JSON par defaut imite le panneau, qui l'envoie sur chaque appel
    with TestClient(createApp(settings), headers={"Content-Type": "application/json"}) as testClient:
        yield testClient


def waitForScanEnd(client):
    for _ in range(50):
        if not client.get("/api/scans/status").json()["running"]:
            return
        time.sleep(0.1)
    raise AssertionError("Le scan ne se termine pas")


def test_demarrage_demo_cree_le_scan_de_reference(client):
    devices = client.get("/api/devices").json()
    assert len(devices) == 6
    assert client.get("/api/alerts").json() == []
    status = client.get("/api/scans/status").json()
    assert status["running"] is False
    assert status["lastScan"]["isBaseline"] is True


def test_network_en_mode_demo(client):
    network = client.get("/api/network").json()
    assert network["demo"] is True
    assert network["cidr"] == "192.168.1.0/24"


def test_devices_tries_par_ip_numerique(client):
    ips = [device["ip"] for device in client.get("/api/devices").json()]
    assert ips == ["192.168.1.1", "192.168.1.10", "192.168.1.20", "192.168.1.31", "192.168.1.42", "192.168.1.55"]


def test_deuxieme_scan_genere_deux_alertes(client):
    response = client.post("/api/scans")
    assert response.status_code == 202
    waitForScanEnd(client)

    alerts = client.get("/api/alerts?unacknowledged=true").json()
    kinds = sorted(alert["kind"] for alert in alerts)
    assert kinds == ["newDevice", "newPort"]
    assert len(client.get("/api/devices").json()) == 7


def test_scan_refuse_si_un_scan_tourne(client):
    assert client.post("/api/scans").status_code == 202
    assert client.post("/api/scans").status_code == 409
    waitForScanEnd(client)


def test_acquitter_une_alerte_et_tout_acquitter(client):
    client.post("/api/scans")
    waitForScanEnd(client)
    alerts = client.get("/api/alerts?unacknowledged=true").json()

    response = client.post(f"/api/alerts/{alerts[0]['id']}/acknowledge")
    assert response.status_code == 200
    assert len(client.get("/api/alerts?unacknowledged=true").json()) == 1

    assert client.post("/api/alerts/acknowledge-all").json() == {"acknowledged": 1}
    assert client.get("/api/alerts?unacknowledged=true").json() == []


def test_compteur_d_alertes_donne_le_vrai_total_meme_si_la_liste_est_limitee(client):
    assert client.get("/api/alerts/count").json() == {"unacknowledged": 0}
    client.post("/api/scans")
    waitForScanEnd(client)

    assert client.get("/api/alerts/count").json() == {"unacknowledged": 2}
    # la liste limitee a 1 element ne change pas le compteur
    assert len(client.get("/api/alerts?unacknowledged=true&limit=1").json()) == 1
    assert client.get("/api/alerts/count").json() == {"unacknowledged": 2}

    client.post("/api/alerts/acknowledge-all")
    assert client.get("/api/alerts/count").json() == {"unacknowledged": 0}


def test_detail_et_nom_personnalise_d_un_appareil(client):
    nas = next(device for device in client.get("/api/devices").json() if device["hostname"] == "nas")
    detail = client.get(f"/api/devices/{nas['id']}").json()
    assert [port["port"] for port in detail["ports"]] == [22, 445, 5000, 8080]

    updated = client.patch(f"/api/devices/{nas['id']}", json={"label": "  Serveur maison  "}).json()
    assert updated["label"] == "Serveur maison"

    cleared = client.patch(f"/api/devices/{nas['id']}", json={"label": ""}).json()
    assert cleared["label"] is None


def test_appareil_inconnu_renvoie_404(client):
    assert client.get("/api/devices/9999").status_code == 404
    assert client.patch("/api/devices/9999", json={"label": "x"}).status_code == 404


def test_dates_serialisees_en_utc_sur_tous_les_endpoints(client):
    # format exact AAAA-MM-JJTHH:MM:SS(.ffffff)Z, sans "+00:00" (bug de double serialisation)
    datePattern = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")
    device = client.get("/api/devices").json()[0]
    detail = client.get(f"/api/devices/{device['id']}").json()
    client.post("/api/scans")
    waitForScanEnd(client)
    alert = client.get("/api/alerts").json()[0]
    scan = client.get("/api/scans").json()[0]

    dates = [
        device["firstSeen"], device["lastSeen"],
        detail["firstSeen"], detail["lastSeen"],
        detail["ports"][0]["firstSeen"], detail["ports"][0]["lastSeen"],
        alert["createdAt"], scan["startedAt"], scan["finishedAt"],
    ]
    for value in dates:
        assert datePattern.match(value), value


def test_csrf_post_sans_en_tete_json_est_refuse(client):
    # un formulaire ou un fetch sans preflight d'une autre page envoie text/plain ou rien
    for contentType in ("text/plain", "application/x-www-form-urlencoded", ""):
        headers = {"Content-Type": contentType}
        assert client.post("/api/scans", headers=headers).status_code == 415
        assert client.post("/api/alerts/acknowledge-all", headers=headers).status_code == 415
        assert client.patch("/api/devices/1", headers=headers).status_code == 415
    # rien n'a ete lance: pas de scan supplementaire
    assert len(client.get("/api/scans").json()) == 1


def test_csrf_post_avec_en_tete_json_est_accepte(client):
    assert client.post("/api/scans", headers={"Content-Type": "application/json"}).status_code == 202
    waitForScanEnd(client)


def test_page_d_accueil_est_servie(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "lan-monitor" in response.text
    assert client.get("/static/js/main.js").status_code == 200

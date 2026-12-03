# lan-monitor

A small home network monitor with a web dashboard. It finds the devices on your local network, checks their open TCP ports, keeps a history, and raises an alert when a new device or a new open port shows up.

Built with Python (FastAPI, asyncio, SQLAlchemy, SQLite) and a vanilla HTML, CSS and JavaScript dashboard in French, English and Spanish.

![Dashboard in demo mode](docs/screenshot.png)

## Features

- Automatic detection of the local network (default route, never the virtual adapters), capped to a /24
- Host discovery with a parallel ping sweep, a TCP probe, and the ARP table for hosts whose firewall blocks both
- MAC addresses read from the system ARP table, hostnames from reverse DNS
- TCP connect scan of about 40 common ports, concurrent and rate limited
- SQLite history, with a first scan used as the baseline (no alerts)
- Alerts for a new device and for a new open port on a known device
- REST API with automatic OpenAPI docs at `/docs`
- Demo mode with simulated data, no packet sent on the network

## Responsible use

Scan only a network you own or are allowed to test. The tool refuses public address ranges and never scans more than a /24 by default. Port scans on a school or company network can break its acceptable use policy.

## Run locally

Requires Python 3.12 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then open http://127.0.0.1:8000. The API has no authentication, so keep it on `127.0.0.1`.

Try it without touching the network:

```bash
set LANMON_DEMO=1
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In demo mode, click "Run a scan" twice to see a new device and a new open port appear as alerts.

## Settings

Environment variables:

- `LANMON_DEMO`: `1` for simulated data (default `0`)
- `LANMON_DB`: path of the SQLite file (default `data/lan-monitor.db`)
- `LANMON_INTERVAL`: minutes between automatic scans, `0` for manual scans only (default `0`)
- `LANMON_NETWORK`: force a network such as `192.168.1.0/24` (private IPv4, /22 or smaller)

## Docker

```bash
docker compose up --build
```

The image starts in demo mode. A container cannot see the real local network the way the host does (on Windows it runs inside a virtual machine), so real scans are meant to run directly on the host.

## API

- `GET /api/network`
- `GET /api/devices`, `GET /api/devices/{id}`, `PATCH /api/devices/{id}`
- `GET /api/alerts`, `POST /api/alerts/{id}/acknowledge`, `POST /api/alerts/acknowledge-all`
- `GET /api/scans`, `GET /api/scans/status`, `POST /api/scans`

## Structure

- `app/main.py`: application factory, startup, scheduled scans
- `app/routes.py`: REST endpoints
- `app/manager.py`: runs one scan at a time in the background
- `app/service.py`: stores scan results and creates alerts
- `app/models.py`, `app/database.py`, `app/schemas.py`: tables, engine, JSON shapes
- `app/scanner/`: network detection, ping and ARP, port scan, scan orchestration
- `app/demo.py`: simulated scans
- `static/`: dashboard (`index.html`, `css/style.css`, `js/main.js`, `js/lang.js`)
- `tests/`: pytest suite

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

Port scan tests only touch `127.0.0.1`, and API tests run in demo mode.

## Known limits

- Hosts that block ping and every probed port are found through the ARP table, but only if they are on the same network segment as this machine. Isolated Wi-Fi clients or other VLANs stay invisible.
- A stale ARP entry can briefly keep a device that just left marked as online.
- Devices are identified by MAC address. Phones that use a random Wi-Fi address and change it will show up as a new device.
- Wi-Fi client isolation blocks the port scan between clients. Those devices are listed (through ARP) with no open ports.
- IPv4 only, TCP only.
- On Windows a refused connection can take about 2 seconds, so the "refused means alive" shortcut is slow there.

(c) 2026 Guillermo Perez

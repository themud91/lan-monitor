# Defi: tester le scan de ports uniquement contre la boucle locale (127.0.0.1).
# https://docs.python.org/3/library/asyncio-stream.html#asyncio.start_server
import asyncio
import socket

from app.scanner.ports import describePort, isHostUp, probePort, scanPorts


def findFreePort() -> int:
    # https://docs.python.org/3/library/socket.html#socket.socket.bind
    # bind sur le port 0: le systeme choisit un port libre.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probeSocket:
        probeSocket.bind(("127.0.0.1", 0))
        return probeSocket.getsockname()[1]


async def withListener(openPort: int, action):
    async def ignoreClient(reader, writer):
        writer.close()

    server = await asyncio.start_server(ignoreClient, "127.0.0.1", openPort)
    try:
        return await action()
    finally:
        server.close()
        await server.wait_closed()


def test_scanPorts_trouve_le_port_ouvert_et_ignore_le_port_ferme():
    openPort = findFreePort()
    closedPort = findFreePort()

    async def action():
        limiter = asyncio.Semaphore(10)
        return await scanPorts("127.0.0.1", [openPort, closedPort], 1.0, limiter)

    assert asyncio.run(withListener(openPort, action)) == [openPort]


def test_probePort_distingue_open_et_closed():
    openPort = findFreePort()
    closedPort = findFreePort()

    async def action():
        # delai de 5 s: sous Windows le refus de connexion locale peut prendre environ 2 s
        opened = await probePort("127.0.0.1", openPort, 5.0)
        closed = await probePort("127.0.0.1", closedPort, 5.0)
        return opened, closed

    assert asyncio.run(withListener(openPort, action)) == ("open", "closed")


def test_isHostUp_considere_un_refus_de_connexion_comme_vivant():
    closedPort = findFreePort()

    async def action():
        # meme delai de 5 s que ci-dessus, pour le refus lent de Windows
        return await isHostUp("127.0.0.1", [closedPort], 5.0, asyncio.Semaphore(5))

    assert asyncio.run(action()) is True


def test_describePort():
    assert describePort(22) == "ssh"
    assert describePort(65000) == "unknown"

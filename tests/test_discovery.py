# Defi: tester la lecture du ping et de la table ARP (Windows et Linux).
# https://docs.pytest.org/en/stable/how-to/parametrize.html
import pytest

from app.scanner.discovery import buildPingCommand, findArpHosts, parseArpText, parsePingOutput

WINDOWS_PING_OK = "Reply from 192.168.1.1: bytes=32 time=1ms TTL=64"
# sortie reelle de Windows en francais, avec l'espace avant les deux points. é = e accent aigu
WINDOWS_PING_FR_OK = "Réponse de 192.168.1.1 : octets=32 temps=1 ms TTL=64"
WINDOWS_PING_UNREACHABLE = "Reply from 192.168.1.10: Destination host unreachable."
WINDOWS_PING_TIMEOUT = "Request timed out."
LINUX_PING_OK = "64 bytes from 192.168.1.1: icmp_seq=1 ttl=64 time=0.5 ms"

WINDOWS_ARP = """
Interface: 192.168.1.10 --- 0x6
  Internet Address      Physical Address      Type
  192.168.1.1           ac-02-01-aa-aa-11     dynamic
  192.168.1.20          9c-37-08-ff-ca-80     dynamic
  192.168.1.255         ff-ff-ff-ff-ff-ff     static
  224.0.0.22            01-00-5e-00-00-16     static
"""

LINUX_ARP = """IP address       HW type     Flags       HW address            Mask     Device
192.168.1.1      0x1         0x2         ac:02:01:aa:aa:11     *        eth0
192.168.1.30     0x1         0x0         00:00:00:00:00:00     *        eth0
"""


@pytest.mark.parametrize(
    "output, expected",
    [
        (WINDOWS_PING_OK, True),
        (WINDOWS_PING_FR_OK, True),
        (LINUX_PING_OK, True),
        (WINDOWS_PING_UNREACHABLE, False),
        (WINDOWS_PING_TIMEOUT, False),
        ("", False),
    ],
)
def test_parsePingOutput(output, expected):
    assert parsePingOutput(output) is expected


def test_buildPingCommand_windows():
    assert buildPingCommand("10.0.0.5", 1000, "Windows") == ["ping", "-n", "1", "-w", "1000", "10.0.0.5"]


def test_buildPingCommand_linux():
    assert buildPingCommand("10.0.0.5", 1000, "Linux") == ["ping", "-c", "1", "-W", "1", "10.0.0.5"]


def test_parseArpText_windows_ignore_broadcast_et_multicast():
    table = parseArpText(WINDOWS_ARP)
    assert table == {
        "192.168.1.1": "ac:02:01:aa:aa:11",
        "192.168.1.20": "9c:37:08:ff:ca:80",
    }


def test_findArpHosts_garde_seulement_le_reseau_scanne():
    arpTable = {"192.168.1.20": "aa:aa:aa:aa:aa:01", "10.0.0.5": "aa:aa:aa:aa:aa:02"}
    networkIps = ["192.168.1.1", "192.168.1.20", "192.168.1.30"]
    assert findArpHosts(arpTable, networkIps) == {"192.168.1.20"}


def test_parseArpText_linux_ignore_les_entrees_incompletes():
    table = parseArpText(LINUX_ARP)
    assert table == {"192.168.1.1": "ac:02:01:aa:aa:11"}

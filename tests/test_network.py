# Defi: tester le calcul du reseau a scanner et ses garde-fous.
# https://docs.pytest.org/en/stable/how-to/assert.html
import ipaddress

import pytest

from app.scanner.network import (
    NetworkError,
    checkPrivate,
    limitNetwork,
    listHosts,
    parseOverride,
)


def test_limitNetwork_reduit_un_slash20_en_slash24():
    # cas reel de ce PC: 10.0.194.41 avec le masque 255.255.240.0
    network = limitNetwork("10.0.194.41", "255.255.240.0")
    assert str(network) == "10.0.194.0/24"


def test_limitNetwork_garde_un_slash24():
    network = limitNetwork("192.168.1.10", "255.255.255.0")
    assert str(network) == "192.168.1.0/24"


def test_limitNetwork_garde_un_reseau_plus_petit():
    network = limitNetwork("192.168.1.10", "255.255.255.192")
    assert str(network) == "192.168.1.0/26"


def test_listHosts_slash24_donne_254_adresses():
    hosts = listHosts("192.168.1.0/24")
    assert len(hosts) == 254
    assert hosts[0] == "192.168.1.1"
    assert hosts[-1] == "192.168.1.254"


def test_parseOverride_accepte_un_reseau_valide():
    assert str(parseOverride("192.168.50.0/24")) == "192.168.50.0/24"


@pytest.mark.parametrize("text", ["pas-un-reseau", "10.0.0.0/8", "10.0.0.0/16", "2001:db8::/64"])
def test_parseOverride_refuse_les_valeurs_invalides_ou_trop_grandes(text):
    with pytest.raises(NetworkError):
        parseOverride(text)


def test_checkPrivate_refuse_un_reseau_public():
    with pytest.raises(NetworkError):
        checkPrivate(ipaddress.ip_network("8.8.8.0/24"))


def test_checkPrivate_accepte_un_reseau_prive():
    checkPrivate(ipaddress.ip_network("192.168.1.0/24"))

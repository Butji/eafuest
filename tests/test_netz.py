"""Wer die Alarmmonitor-Seite bekommt und welche Adresse der PC erhält."""

import asyncio
from types import SimpleNamespace

from multidict import CIMultiDict
import pytest

from custom_components.eafuest import netz
from homeassistant.components.http import KEY_HASS
from homeassistant.exceptions import HomeAssistantError

HAUS = {
    "X-Forwarded-For": "192.168.114.140",
    "X-Forwarded-Host": "192.168.115.202",
    "X-Forwarded-Proto": "http",
}


def _anfrage(koepfe=None, von="192.168.114.140", peer="127.0.0.1", rbac=True, intern=None):
    config = SimpleNamespace(components={"ha_rbac"} if rbac else set(), internal_url=intern)
    return SimpleNamespace(
        headers=CIMultiDict(koepfe or {}),
        remote=von,
        app={KEY_HASS: SimpleNamespace(config=config)},
        transport=SimpleNamespace(get_extra_info=lambda _: (peer, 5)),
    )


def test_direkt():
    assert netz.ist_lokal(_anfrage())
    assert not netz.ist_lokal(_anfrage(von="93.184.216.34"))
    assert not netz.ist_lokal(_anfrage(von="100.101.102.103"))
    assert not netz.ist_lokal(_anfrage(von="fd7a:115c:a1e0::5"))


def test_ueber_access_control():
    assert netz.ist_lokal(_anfrage(HAUS))
    assert not netz.ist_lokal(_anfrage(HAUS, rbac=False))
    assert not netz.ist_lokal(_anfrage(HAUS, peer="192.168.1.9"))
    name = HAUS | {"X-Forwarded-Host": "ha.feuerwehr.lan"}
    assert not netz.ist_lokal(_anfrage(name))
    assert netz.ist_lokal(_anfrage(name, intern="http://ha.feuerwehr.lan"))


@pytest.mark.parametrize(
    "anders",
    [
        {"X-Forwarded-For": "93.184.216.34"},
        {"X-Forwarded-For": "100.101.102.103"},
        {"X-Forwarded-For": "fd7a:115c:a1e0::5"},
        {"X-Forwarded-For": "127.0.0.1"},
        {"X-Forwarded-For": "93.184.216.34, 192.168.1.5"},
        {"X-Forwarded-For": "Unsinn"},
        {"X-Forwarded-Host": "homeassistant-1.example.ts.net"},
        {"X-Forwarded-Host": "[kaputt"},
        {"X-Forwarded-Proto": "https"},
        {"X-Real-IP": "1.2.3.4"},
        {"Forwarded": "for=1.2.3.4"},
        {"Tailscale-Funnel-Request": "?1"},
        {"Tailscale-User-Login": "x"},
    ],
)
def test_von_aussen(anders):
    assert not netz.ist_lokal(_anfrage(HAUS | anders))


def _adresse(monkeypatch, *, lauscht, port, intern, quelle="192.168.115.202"):
    async def ip(_hass):
        return quelle

    def holen(hass, **_):
        return hass.config.internal_url or f"http://172.30.32.1:{port}"

    monkeypatch.setattr(netz, "async_get_source_ip", ip)
    monkeypatch.setattr(netz, "get_url", holen)
    api = SimpleNamespace(use_ssl=False, port=port, local_ip="172.30.32.1")
    hass = SimpleNamespace(
        config=SimpleNamespace(api=api, internal_url=intern), http=SimpleNamespace(server_host=lauscht)
    )
    return asyncio.run(netz.lokale_adresse(hass))


def test_adresse(monkeypatch):
    # Access Control davor, Home Assistant kam vor dem Netz hoch
    davor = {"lauscht": ["127.0.0.1"], "port": 8124}
    assert _adresse(monkeypatch, **davor, intern="http://172.30.32.1:80") == "http://192.168.115.202"
    assert _adresse(monkeypatch, **davor, intern="http://172.30.32.1:8123") == "http://192.168.115.202:8123"
    assert _adresse(monkeypatch, **davor, intern=None) == "http://192.168.115.202"
    assert _adresse(monkeypatch, **davor, intern="http://192.168.115.202:80") == "http://192.168.115.202"
    assert _adresse(monkeypatch, **davor, intern="http://ha.lan/") == "http://ha.lan"
    # ohne etwas davor zählt der eigene Port
    assert _adresse(monkeypatch, lauscht=None, port=80, intern=None) == "http://192.168.115.202"
    assert _adresse(monkeypatch, lauscht=None, port=8123, intern=None) == "http://192.168.115.202:8123"


def test_keine_unerreichbare_adresse(monkeypatch):
    with pytest.raises(HomeAssistantError):
        _adresse(
            monkeypatch,
            lauscht=["127.0.0.1"],
            port=8124,
            intern="http://172.30.32.1:80",
            quelle="172.30.32.1",
        )

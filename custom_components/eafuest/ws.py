"""WebSocket-Befehle für die Karten in Home Assistant."""

from __future__ import annotations

import base64
import binascii
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.websocket_api import ActiveConnection
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .const import ART_EXTERN, CONF_ADRESSE, DOMAIN
from .postfach import AnmeldungFehlgeschlagen, PostfachFehler
from .protokoll import KeinProtokoll
from .zentrale import Zentrale

_ID = vol.All(str, vol.Length(min=1, max=64))
_TEXT = vol.All(str, vol.Length(max=5000))
MAX_PDF = 3 * 1024 * 1024

type _Antwort = Callable[[HomeAssistant, Zentrale, ActiveConnection, dict[str, Any]], Awaitable[Any]]


def zentrale(hass: HomeAssistant) -> Zentrale | None:
    """Laufende Zentrale."""
    for eintrag in hass.config_entries.async_loaded_entries(DOMAIN):
        return eintrag.runtime_data
    return None


def _befehl(schema: dict[Any, Any], *, dispo: bool = False) -> Callable[[_Antwort], Any]:
    """Gemeinsames: Zentrale suchen, Recht prüfen, Fehler als Klartext melden."""

    def huelle(funktion: _Antwort) -> Any:
        @websocket_api.websocket_command(schema)
        @websocket_api.async_response
        @wraps(funktion)
        async def befehl(hass: HomeAssistant, verbindung: ActiveConnection, msg: dict[str, Any]) -> None:
            if (z := zentrale(hass)) is None:
                verbindung.send_error(msg["id"], "nicht_bereit", "Die EAFüSt-Integration läuft gerade nicht")
                return
            if dispo and not z.ist_dispo(verbindung.user):
                verbindung.send_error(msg["id"], "unauthorized", "Das darf nur die EAFüSt")
                return
            try:
                ergebnis = await funktion(hass, z, verbindung, msg)
            except HomeAssistantError as err:
                verbindung.send_error(msg["id"], "fehler", str(err))
                return
            verbindung.send_result(msg["id"], ergebnis)

        return befehl

    return huelle


def _wer(verbindung: ActiveConnection) -> str:
    return verbindung.user.name or "HA"


@websocket_api.websocket_command({vol.Required("type"): "eafuest/abonnieren"})
@callback
def _abonnieren(hass: HomeAssistant, verbindung: ActiveConnection, msg: dict[str, Any]) -> None:
    """Erst der ganze Stand, danach nur noch Änderungen."""
    if (z := zentrale(hass)) is None:
        verbindung.send_error(msg["id"], "nicht_bereit", "Die EAFüSt-Integration läuft gerade nicht")
        return
    dispo = z.ist_dispo(verbindung.user)

    @callback
    def weiter(inhalt: dict[str, Any]) -> None:
        verbindung.send_message(websocket_api.event_message(msg["id"], inhalt))

    verbindung.subscriptions[msg["id"]] = z.hoeren(weiter, dispo)
    verbindung.send_result(msg["id"])
    weiter(z.ueberblick(dispo))


@_befehl(
    {
        vol.Required("type"): "eafuest/melden",
        vol.Required("einheit"): _ID,
        vol.Optional("einsatz"): vol.Any(None, _ID),
        vol.Optional("status"): vol.Any(None, vol.All(int, vol.Range(min=0, max=6))),
        vol.Optional("fertig", default=False): bool,
        vol.Optional("text"): vol.Any(None, _TEXT),
        vol.Optional("zeit"): vol.Any(None, str),
        vol.Optional("kennung"): vol.Any(None, _ID),
        vol.Optional("antwort"): vol.Any(None, vol.In(["ja", "nein"])),
    }
)
async def _melden(
    hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]
) -> None:
    if not z.ist_dispo(verbindung.user):
        einheit = next((e for e in z.daten["einheiten"] if e["id"] == msg["einheit"]), None)
        if einheit and einheit["art"] == ART_EXTERN:
            raise HomeAssistantError("Für externe Einheiten meldet nur die EAFüSt")
    z.melden(
        msg["einheit"],
        _wer(verbindung),
        **{k: msg.get(k) for k in ("einsatz", "status", "text", "zeit", "kennung", "antwort")},
        fertig=msg["fertig"],
    )


@_befehl(
    {
        vol.Required("type"): "eafuest/zuweisen",
        vol.Required("einsatz"): _ID,
        vol.Required("einheiten"): vol.All([_ID], vol.Length(max=100)),
    },
    dispo=True,
)
async def _zuweisen(
    hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]
) -> None:
    z.zuweisen(msg["einsatz"], msg["einheiten"], _wer(verbindung))


@_befehl(
    {
        vol.Required("type"): "eafuest/einsatz",
        vol.Required("aktion"): vol.In(["neu", "aendern", "erledigt", "oeffnen", "loeschen"]),
        vol.Optional("einsatz"): _ID,
        vol.Optional("werte", default=dict): dict,
    },
    dispo=True,
)
async def _einsatz(
    hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]
) -> Any:
    wer, aktion = _wer(verbindung), msg["aktion"]
    if aktion == "neu":
        return {"id": z.einsatz_von_hand(msg["werte"], wer)["id"]}
    if "einsatz" not in msg:
        raise HomeAssistantError("Einsatz fehlt")
    if aktion == "aendern":
        z.einsatz_aendern(msg["einsatz"], msg["werte"], wer)
    elif aktion == "loeschen":
        z.loeschen(msg["einsatz"])
    else:
        z.erledigt(msg["einsatz"], aktion == "erledigt", wer)
    return None


@_befehl(
    {
        vol.Required("type"): "eafuest/notiz",
        vol.Required("einsatz"): _ID,
        vol.Required("text"): _TEXT,
        vol.Optional("an_einheiten", default=False): bool,
    },
    dispo=True,
)
async def _notiz(hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]) -> None:
    z.notiz(msg["einsatz"], msg["text"], msg["an_einheiten"], _wer(verbindung))


@_befehl(
    {vol.Required("type"): "eafuest/erinnern", vol.Required("einsatz"): _ID, vol.Required("einheit"): _ID},
    dispo=True,
)
async def _erinnern(
    hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]
) -> None:
    z.erinnern(msg["einsatz"], msg["einheit"])


@_befehl({vol.Required("type"): "eafuest/testmeldung", vol.Required("einheit"): _ID}, dispo=True)
async def _testmeldung(
    hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]
) -> Any:
    return {"geraet": await z.testmeldung(msg["einheit"])}


@_befehl(
    {
        vol.Required("type"): "eafuest/bild_loeschen",
        vol.Required("einsatz"): _ID,
        vol.Required("bild"): _ID,
        vol.Optional("einheit"): vol.Any(None, _ID),
    }
)
async def _bild_loeschen(
    hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]
) -> None:
    dispo = z.ist_dispo(verbindung.user)
    if not dispo and not msg.get("einheit"):
        raise HomeAssistantError("Fremde Bilder löscht nur die EAFüSt")
    await z.bild_loeschen(
        msg["einsatz"], msg["bild"], _wer(verbindung), einheit=None if dispo else msg["einheit"]
    )


@_befehl({vol.Required("type"): "eafuest/quittieren", vol.Required("einheit"): _ID}, dispo=True)
async def _quittieren(
    hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]
) -> None:
    z.quittieren(msg["einheit"])


@_befehl(
    {
        vol.Required("type"): "eafuest/einheit",
        vol.Required("aktion"): vol.In(["anlegen", "aendern", "loeschen"]),
        vol.Optional("einheit"): _ID,
        vol.Optional("name"): _TEXT,
        vol.Optional("art"): str,
        vol.Optional("geraet"): _TEXT,
    },
    dispo=True,
)
async def _einheit(
    hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]
) -> Any:
    if msg["aktion"] == "anlegen":
        return {"id": z.einheit_anlegen(msg.get("name", ""), msg.get("art", ART_EXTERN))}
    if "einheit" not in msg:
        raise HomeAssistantError("Einheit fehlt")
    if msg["aktion"] == "aendern":
        z.einheit_aendern(msg["einheit"], msg.get("name"), msg.get("art"), msg.get("geraet"))
    else:
        z.einheit_loeschen(msg["einheit"])
    return None


@_befehl(
    {
        vol.Required("type"): "eafuest/zugang",
        vol.Required("einheit"): _ID,
        vol.Required("aktion"): vol.In(["setzen", "sperren", "zeigen"]),
        vol.Optional("passwort"): vol.Any(None, str),
        vol.Optional("tage"): vol.Any(None, vol.All(int, vol.Range(min=1, max=3650))),
        vol.Optional("neuer_link", default=False): bool,
    },
    dispo=True,
)
async def _zugang(hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]) -> Any:
    if msg["aktion"] == "sperren":
        z.zugang_sperren(msg["einheit"])
        return None
    if msg["aktion"] == "setzen":
        await z.zugang_setzen(msg["einheit"], msg.get("passwort"), msg.get("tage"), msg["neuer_link"])
    einheit = next((e for e in z.daten["einheiten"] if e["id"] == msg["einheit"]), None)
    if einheit is None or not einheit.get("zugang"):
        raise HomeAssistantError("Für diese Einheit gibt es noch keinen Zugang")
    basis = (z.eintrag.options.get(CONF_ADRESSE) or hass.config.external_url or "").rstrip("/")
    pfad = f"/{DOMAIN}/{einheit['zugang']['token']}"
    link = f"{basis}{pfad}" if basis else None
    return {
        "link": link,
        "pfad": pfad,
        "qr": await hass.async_add_executor_job(_qr, link) if link else None,
    }


def _qr(text: str) -> str:
    import segno  # noqa: PLC0415 - nur hier gebraucht

    return segno.make(text, error="m", micro=False).svg_data_uri(scale=6, border=3, light="#fff")


@_befehl(
    {
        vol.Required("type"): "eafuest/rueckmeldungen",
        vol.Required("liste"): vol.All([_TEXT], vol.Length(max=100)),
    },
    dispo=True,
)
async def _rueckmeldungen(
    hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]
) -> None:
    z.rueckmeldungen_setzen(msg["liste"])


@_befehl({vol.Required("type"): "eafuest/archiv"}, dispo=True)
async def _archiv(hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]) -> Any:
    return {"einsaetze": z.archiv()}


@_befehl(
    {
        vol.Required("type"): "eafuest/pdf",
        vol.Required("name"): _TEXT,
        vol.Required("daten"): vol.All(str, vol.Length(max=MAX_PDF * 4 // 3 + 8)),
    },
    dispo=True,
)
async def _pdf(hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]) -> Any:
    try:
        roh = base64.b64decode(msg["daten"], validate=True)
        art, einsatz = await z.pdf_lesen(roh, "pdf", _wer(verbindung))
    except (binascii.Error, KeinProtokoll) as err:
        raise HomeAssistantError(f"„{msg['name'][:80]}“ ist kein Alamos-Einsatzprotokoll") from err
    return {"ergebnis": art, "id": einsatz["id"] if einsatz else None}


@_befehl(
    {
        vol.Required("type"): "eafuest/nachlesen",
        vol.Required("stunden"): vol.All(int, vol.Range(min=1, max=168)),
    },
    dispo=True,
)
async def _nachlesen(
    hass: HomeAssistant, z: Zentrale, verbindung: ActiveConnection, msg: dict[str, Any]
) -> Any:
    if z.nachlesen is None:
        raise HomeAssistantError("Es ist noch kein Postfach eingerichtet")
    try:
        return await z.nachlesen(msg["stunden"])
    except (PostfachFehler, AnmeldungFehlgeschlagen) as err:
        raise HomeAssistantError(f"Postfach nicht lesbar: {err}") from err


@callback
def anmelden(hass: HomeAssistant) -> None:
    """Alle Befehle einmalig anmelden."""
    for befehl in (
        _abonnieren, _melden, _zuweisen, _einsatz, _notiz, _quittieren, _erinnern, _testmeldung, _bild_loeschen, _einheit, _zugang,
        _rueckmeldungen, _archiv, _pdf, _nachlesen,
    ):  # fmt: skip
        websocket_api.async_register_command(hass, befehl)

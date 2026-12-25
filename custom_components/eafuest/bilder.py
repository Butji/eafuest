"""Bilder zu den Einsätzen.

Sie liegen im Konfigurationsordner und nicht unter „www“ oder in den Medien.
Abrufbar sind sie nur mit HA-Anmeldung oder über den Link der Einheit, die sie
aufgenommen hat. Jedes Bild wird neu geschrieben: Damit verschwinden Standort
und Gerätedaten, und eine als Bild getarnte Datei kommt gar nicht erst an.
"""

from __future__ import annotations

from io import BytesIO
import logging
from pathlib import Path
import re
import secrets
import shutil

from PIL import Image, ImageOps

from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

MAX_DATEI = 12 * 1024 * 1024
_MAX_PUNKTE = 60_000_000
_FREI_MINDESTENS = 500 * 1024 * 1024
_GROESSEN = {"gross": (1920, 82), "klein": (480, 72)}
_KENNUNG = re.compile(r"^[0-9a-f]{8,32}$")


class BildFehler(Exception):
    """Bild passt nicht, der Text ist für den Benutzer bestimmt."""


class Bilder:
    """Ablage auf der Speicherkarte. Alle Methoden mit _ laufen im Hintergrund-Thread."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.ordner = Path(hass.config.path(f"{DOMAIN}_bilder"))

    def pfad(self, einsatz: str, bild: str, groesse: str) -> Path | None:
        """Datei zu einem Bild, nur für gültige Kennungen."""
        if not _KENNUNG.match(einsatz) or not _KENNUNG.match(bild) or groesse not in _GROESSEN:
            return None
        return self.ordner / einsatz / f"{bild}_{groesse}.jpg"

    async def speichern(self, einsatz: str, daten: bytes) -> str:
        """Prüfen, verkleinern, ablegen. Rückgabe: Kennung."""
        return await self.hass.async_add_executor_job(self._speichern, einsatz, daten)

    def _speichern(self, einsatz: str, daten: bytes) -> str:
        if len(daten) > MAX_DATEI:
            raise BildFehler("Das Bild ist zu groß")
        self.ordner.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(self.ordner).free < _FREI_MINDESTENS:
            raise BildFehler("Auf dem Server ist kein Platz mehr für Bilder")
        try:
            with Image.open(BytesIO(daten), formats=("JPEG", "PNG", "WEBP")) as quelle:
                if quelle.width * quelle.height > _MAX_PUNKTE:
                    raise BildFehler("Das Bild hat zu viele Bildpunkte")
                quelle.draft("RGB", (_GROESSEN["gross"][0],) * 2)
                bild = ImageOps.exif_transpose(quelle).convert("RGB")
        except BildFehler:
            raise
        except Exception as err:  # Pillow wirft bei kaputten Dateien alles Mögliche
            raise BildFehler("Das ist kein lesbares Bild") from err
        kennung = secrets.token_hex(8)
        for groesse, (kante, guete) in _GROESSEN.items():
            ziel = self.pfad(einsatz, kennung, groesse)
            if ziel is None:
                raise BildFehler("Diesen Einsatz gibt es nicht")
            ziel.parent.mkdir(exist_ok=True)
            bild.thumbnail((kante, kante))
            teil = ziel.with_suffix(".teil")
            bild.save(teil, "JPEG", quality=guete)
            teil.replace(ziel)
        return kennung

    async def loeschen(self, einsatz: str, bild: str) -> None:
        """Ein Bild entfernen."""

        def weg() -> None:
            for groesse in _GROESSEN:
                if ziel := self.pfad(einsatz, bild, groesse):
                    ziel.unlink(missing_ok=True)

        await self.hass.async_add_executor_job(weg)

    async def einsatz_loeschen(self, einsatz: str) -> None:
        """Alle Bilder eines Einsatzes entfernen."""
        if _KENNUNG.match(einsatz):
            await self.hass.async_add_executor_job(shutil.rmtree, self.ordner / einsatz, True)

    async def alles_loeschen(self) -> None:
        """Beim Entfernen der Integration."""
        await self.hass.async_add_executor_job(shutil.rmtree, self.ordner, True)

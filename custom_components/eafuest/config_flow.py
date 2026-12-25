"""Einrichtung über die Oberfläche."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_ABSENDER,
    CONF_ADRESSE,
    CONF_BENUTZER,
    CONF_DISPONENTEN,
    CONF_ORDNER,
    CONF_ORGANISATION,
    CONF_PASSWORT,
    CONF_PORT,
    CONF_SERVER,
    DOMAIN,
    NAME,
    STANDARD_ORGANISATION,
)
from .postfach import AnmeldungFehlgeschlagen, PostfachFehler, Verbindung

_LOGGER = logging.getLogger(__name__)


def _formular(werte: Mapping[str, Any]) -> vol.Schema:
    def optional(name: str, sonst: str = "") -> vol.Optional:
        return vol.Optional(name, description={"suggested_value": werte.get(name, sonst)})

    return vol.Schema(
        {
            optional(CONF_SERVER): TextSelector(),
            vol.Required(CONF_PORT, default=werte.get(CONF_PORT, 993)): NumberSelector(
                NumberSelectorConfig(min=1, max=65535, mode=NumberSelectorMode.BOX)
            ),
            optional(CONF_BENUTZER): TextSelector(TextSelectorConfig(autocomplete="username")),
            vol.Optional(CONF_PASSWORT): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
            ),
            optional(CONF_ORDNER, "INBOX"): TextSelector(),
            optional(CONF_ABSENDER): TextSelector(),
            optional(CONF_ORGANISATION, STANDARD_ORGANISATION): TextSelector(),
        }
    )


class EafuestFlow(ConfigFlow, domain=DOMAIN):
    """Postfach abfragen; ohne Server lässt es sich später nachtragen."""

    VERSION = 1

    async def _pruefen(
        self, eingabe: dict[str, Any], alt: Mapping[str, Any]
    ) -> tuple[dict[str, Any], dict[str, str]]:
        daten = {
            CONF_SERVER: (eingabe.get(CONF_SERVER) or "").strip(),
            CONF_PORT: int(eingabe[CONF_PORT]),
            CONF_BENUTZER: (eingabe.get(CONF_BENUTZER) or "").strip(),
            # Leer gelassen heißt: Passwort bleibt, wie es ist.
            CONF_PASSWORT: eingabe.get(CONF_PASSWORT) or alt.get(CONF_PASSWORT, ""),
            CONF_ORDNER: (eingabe.get(CONF_ORDNER) or "INBOX").strip(),
            CONF_ABSENDER: (eingabe.get(CONF_ABSENDER) or "").strip(),
            CONF_ORGANISATION: (eingabe.get(CONF_ORGANISATION) or "").strip(),
        }
        if not daten[CONF_SERVER]:
            return {**daten, CONF_PASSWORT: ""}, {}
        if not daten[CONF_BENUTZER] or not daten[CONF_PASSWORT]:
            return daten, {"base": "angaben_fehlen"}
        try:
            await self.hass.async_add_executor_job(Verbindung(daten).pruefen)
        except AnmeldungFehlgeschlagen:
            return daten, {"base": "anmeldung"}
        except PostfachFehler as err:
            _LOGGER.warning("Postfach nicht lesbar: %s", err)
            return daten, {"base": "ordner" if "Ordner" in str(err) else "verbindung"}
        return daten, {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Erste Einrichtung."""
        fehler: dict[str, str] = {}
        if user_input is not None:
            daten, fehler = await self._pruefen(user_input, {})
            if not fehler:
                return self.async_create_entry(title=NAME, data=daten)
        return self.async_show_form(step_id="user", data_schema=_formular(user_input or {}), errors=fehler)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Postfach nachtragen oder ändern."""
        eintrag = self._get_reconfigure_entry()
        fehler: dict[str, str] = {}
        if user_input is not None:
            daten, fehler = await self._pruefen(user_input, eintrag.data)
            if not fehler:
                return self.async_update_and_abort(eintrag, data=daten)
        return self.async_show_form(
            step_id="reconfigure", data_schema=_formular(user_input or eintrag.data), errors=fehler
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> EafuestOptionen:
        """Disponenten und öffentliche Adresse."""
        return EafuestOptionen()


class EafuestOptionen(OptionsFlow):
    """Wer disponieren darf und unter welcher Adresse die externe Seite liegt."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Einziger Schritt."""
        fehler: dict[str, str] = {}
        if user_input is not None:
            adresse = (user_input.get(CONF_ADRESSE) or "").strip().rstrip("/")
            if adresse and not adresse.startswith("https://"):
                fehler[CONF_ADRESSE] = "https"
            else:
                return self.async_create_entry(
                    data={CONF_DISPONENTEN: user_input.get(CONF_DISPONENTEN, []), CONF_ADRESSE: adresse}
                )
        optionen = user_input or self.config_entry.options
        benutzer = [
            SelectOptionDict(value=b.id, label=b.name or b.id)
            for b in await self.hass.auth.async_get_users()
            if b.is_active and not b.system_generated and not b.is_admin
        ]
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_DISPONENTEN, default=list(optionen.get(CONF_DISPONENTEN, []))
                    ): SelectSelector(
                        SelectSelectorConfig(options=benutzer, multiple=True, mode=SelectSelectorMode.LIST)
                    ),
                    vol.Optional(
                        CONF_ADRESSE,
                        description={
                            "suggested_value": optionen.get(CONF_ADRESSE)
                            or self.hass.config.external_url
                            or ""
                        },
                    ): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
                }
            ),
            errors=fehler,
        )

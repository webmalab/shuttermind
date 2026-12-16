"""Logbuch-Einträge zum Schlummermodus-Latch: wann gesetzt oder aufgehoben, und warum."""
from __future__ import annotations

from collections.abc import Callable

from homeassistant.components.logbook import (
    LOGBOOK_ENTRY_ENTITY_ID,
    LOGBOOK_ENTRY_MESSAGE,
    LOGBOOK_ENTRY_NAME,
)
from homeassistant.core import Event, HomeAssistant, callback

from .const import DOMAIN
from .logic.bezeichner import deutscher_wert
from .logic.markise import jalousie_text, markise_text
from .logic.sprache import ereignis_wort, ist_englisch, tr

# Technische Kürzel im Grund in lesbare Worte
_QUELLEN = {"(raum_cover)": "per Raum-Cover oder Gruppe", "(wandschalter)": "per Wandschalter", "(extern)": "am Rollladen"}


@callback
def async_describe_events(hass: HomeAssistant, async_describe_event: Callable) -> None:
    @callback
    def beschreibe(event: Event) -> dict[str, str]:
        daten = event.data
        grund = str(daten.get("reason") or "")
        for kurz, lang in _QUELLEN.items():
            grund = grund.replace(kurz, tr(lang))
        zustand = ereignis_wort(deutscher_wert("zustand", str(daten.get("state") or ""))) or tr("geändert")
        text = f"{daten.get('mode') or tr('Schlummermodus')}: {zustand}"
        # die Wortersetzung ist deutsch
        behang = None if ist_englisch() else deutscher_wert("behang", str(daten.get("cover_type") or ""))
        if behang == "jalousie":
            text, grund = (jalousie_text(t, [daten.get("mode")]) for t in (text, grund))
        if behang == "markise":
            text, grund = (markise_text(t, [daten.get("mode")]) for t in (text, grund))
        eintrag = {
            LOGBOOK_ENTRY_NAME: daten.get("name") or "Shuttermind",
            LOGBOOK_ENTRY_MESSAGE: f"{text} – {grund}" if grund else text,
        }
        if daten.get("entity_id"):
            eintrag[LOGBOOK_ENTRY_ENTITY_ID] = daten["entity_id"]
        return eintrag

    async_describe_event(DOMAIN, f"{DOMAIN}_slumber_latch", beschreibe)

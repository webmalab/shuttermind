"""Wandschalter anlernen: Meldungen eines Aufnahmefensters sammeln (Auswertung: logic/anlernen.py)."""
from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .logic.anlernen import TASTEN_DOMAINS, TEXT_DOMAINS, ZUSTAND_DOMAINS

STANDARD_RUHE_S = 4.0         # so lange nach der letzten Meldung endet die Aufnahme
STANDARD_RUHE_AN_S = 8.0      # ... solange etwas noch „an“ ist (Taste wird gehalten)
STANDARD_HOECHSTENS_S = 20.0
DOMAINS = ("event", *TASTEN_DOMAINS, *ZUSTAND_DOMAINS, *TEXT_DOMAINS)
# Bus-Ereignisse von Tastern ohne Entität: Art -> (Felder für das Gerät, Felder für die Meldung)
BUS_EREIGNISSE: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "zha_event": (("device_ieee",), ("command",)),
    "deconz_event": (("id",), ("event", "gesture")),
    "homematic.keypress": (("name", "channel"), ("param",)),
    "shelly.click": (("device", "channel"), ("click_type",)),
    "hue_event": (("id",), ("type", "subtype")),
}


def _ohne(hass: HomeAssistant, entity_id: str, attribute: dict[str, Any]) -> bool:
    """Eigene Entitäten und Messwert-Sensoren zählen nicht."""
    eintrag = er.async_get(hass).async_get(entity_id)
    if eintrag is not None and eintrag.platform == DOMAIN:
        return True
    return entity_id.startswith("sensor.") and any(
        k in attribute for k in ("device_class", "state_class", "unit_of_measurement")
    )


async def aufnehmen(
    hass: HomeAssistant, cover: str | None, ruhe_s: float = STANDARD_RUHE_S, ruhe_an_s: float = STANDARD_RUHE_AN_S,
    hoechstens_s: float = STANDARD_HOECHSTENS_S,
) -> tuple[list[dict[str, Any]], bool]:
    """Ein Druck: (Meldungen, ist das Cover dabei gefahren)."""
    meldungen: list[dict[str, Any]] = []
    an: set[str] = set()
    neu_da = asyncio.Event()
    gefahren = False
    getippt = False  # ein Taster-Ereignis kam: dann wartet niemand auf das „aus“ anderer Entitäten

    @callback
    def _zustand(ereignis: Event) -> None:
        nonlocal gefahren, getippt
        entity_id = ereignis.data["entity_id"]
        alt, neu = ereignis.data.get("old_state"), ereignis.data.get("new_state")
        if neu is None or alt is None:
            return
        if entity_id == cover:
            if neu.state in ("opening", "closing") or (
                alt.attributes.get("current_position") != neu.attributes.get("current_position")
            ):
                gefahren = True
            return
        if entity_id.split(".", 1)[0] not in DOMAINS or _ohne(hass, entity_id, neu.attributes):
            return
        if alt.state == neu.state:
            return
        getippt = getippt or entity_id.split(".", 1)[0] in ("event", *TASTEN_DOMAINS)
        if neu.state == "on" and entity_id.split(".", 1)[0] in ZUSTAND_DOMAINS:
            an.add(entity_id)
        else:
            an.discard(entity_id)
        meldungen.append({
            "entity_id": entity_id, "zeit": ereignis.time_fired.timestamp(), "zustand": neu.state,
            "event_type": neu.attributes.get("event_type"), "alt": alt.state,
        })
        neu_da.set()

    def _bus(art: str):
        @callback
        def _ereignis(vorfall: Event) -> None:
            nonlocal getippt
            geraet, meldung = BUS_EREIGNISSE[art]
            wer = ".".join(str(vorfall.data.get(f, "")) for f in geraet)
            was = "_".join(str(vorfall.data[f]) for f in meldung if f in vorfall.data)
            if not was:
                return
            getippt = True
            meldungen.append({
                "entity_id": f"bus:{art}:{wer}", "zeit": vorfall.time_fired.timestamp(),
                "zustand": dt_util.utcnow().isoformat(), "event_type": was, "alt": None,
            })
            neu_da.set()

        return _ereignis

    abbestellen = [hass.bus.async_listen("state_changed", _zustand)]
    abbestellen += [hass.bus.async_listen(art, _bus(art)) for art in BUS_EREIGNISSE]
    try:
        schleife = asyncio.get_running_loop()
        ende = schleife.time() + hoechstens_s
        while (rest := ende - schleife.time()) > 0:
            warten = rest if not meldungen else min(rest, ruhe_an_s if an and not getippt else ruhe_s)
            neu_da.clear()
            try:
                await asyncio.wait_for(neu_da.wait(), warten)
            except TimeoutError:
                break
    finally:
        for weg in abbestellen:
            weg()
    return meldungen, gefahren

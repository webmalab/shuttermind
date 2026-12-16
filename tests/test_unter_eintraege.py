"""Machbarkeitstest: Rollläden als Unter-Einträge (Subentries) der Zentrale.

Das spätere Panel schreibt über genau diese Schnittstellen (hinzufügen, ändern, entfernen).
"""
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttermind.const import DOMAIN
from custom_components.shuttermind.logic.modell import Rollladen


async def test_rollladen_als_unter_eintrag(hass: HomeAssistant) -> None:
    zentrale = MockConfigEntry(domain=DOMAIN, title="Shuttermind", data={})
    zentrale.add_to_hass(hass)
    assert await hass.config_entries.async_setup(zentrale.entry_id)
    await hass.async_block_till_done()

    daten = {"name": "Büro OG", "cover": {"entity_id": "cover.buero"}}
    unter = ConfigSubentry(data=daten, subentry_type="rollladen", title="Büro OG", unique_id="buero_og")
    assert hass.config_entries.async_add_subentry(zentrale, unter)
    await hass.async_block_till_done()
    assert len(zentrale.subentries) == 1

    # Ändern (so schreibt später das Panel)
    neu = {**daten, "standardposition": 80}
    hass.config_entries.async_update_subentry(zentrale, unter, data=neu)
    gespeichert = next(iter(zentrale.subentries.values()))
    assert Rollladen.aus_dict(dict(gespeichert.data)).standardposition == 80

    # Entfernen
    hass.config_entries.async_remove_subentry(zentrale, unter.subentry_id)
    assert len(zentrale.subentries) == 0

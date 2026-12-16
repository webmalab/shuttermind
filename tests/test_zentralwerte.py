"""Zentrale Werte: leer im Modus = zentral, eigener Wert überschreibt; einmalige Umstellung."""
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shuttermind import async_migrate_entry
from custom_components.shuttermind.const import DOMAIN, SUBENTRY_ROLLLADEN
from custom_components.shuttermind.logic.hitzeschutz import HitzeschutzEinstellungen
from custom_components.shuttermind.logic.wetterschutz import WetterschutzEinstellungen
from custom_components.shuttermind.logic.zentralwerte import (
    entferne_vorgaben,
    hitze_mit_zentrale,
    wetter_mit_zentrale,
    zentrale_werte,
)
from custom_components.shuttermind.verwaltung import (
    pruefe_zentrale,
    ws_helligkeitsverlauf,
)

ZENTRAL = {
    "hitze_sensor_faktor": 70, "hitze_startup_fenster_min": 3, "wetter_stichwort": "Eis",
    "wetter_schwellen": {"sturm": {"ausloesen": 70, "freigeben": 55}},
}


def _sturm(roh, optionen=ZENTRAL):
    einst = WetterschutzEinstellungen.aus_dict(wetter_mit_zentrale(roh, optionen))
    return einst, next(a for a in einst.ausloeser if a.art == "sturm")


def test_hitzeschutz_leer_nimmt_zentral_und_eigener_wert_gewinnt():
    e = HitzeschutzEinstellungen.aus_dict(hitze_mit_zentrale({}, ZENTRAL))
    assert (e.sensor_faktor, e.startup_fenster_min, e.startup_verzoegerung_min) == (70, 3, 0)
    assert HitzeschutzEinstellungen.aus_dict(hitze_mit_zentrale({"sensor_faktor": 90}, ZENTRAL)).sensor_faktor == 90
    # eigener Lux-Sensor: der zentrale Faktor gehört nicht zu ihm
    assert hitze_mit_zentrale({"lux_entity": "sensor.sued"}, ZENTRAL)["sensor_faktor"] == 100


def test_wetterschutz_schwellen_zentral_oder_eigen():
    einst, sturm = _sturm({"ausloeser": [{"art": "sturm", "aktiv": True, "position": 100}]})
    assert (einst.stichwort, sturm.ausloesen, sturm.freigeben, sturm.freigeben_nach_min) == ("Eis", 70, 55, 15)
    assert len(einst.ausloeser) == 4 and einst.ausloeser[0].art == "sturm"
    _, sturm = _sturm({"ausloeser": [{"art": "sturm", "ausloesen": 40}]})
    assert (sturm.ausloesen, sturm.freigeben) == (40, 40)  # Freigabe überholt die Auslösung nicht
    _, sturm = _sturm({"ausloeser": [{"art": "sturm", "freigeben": 80}]})
    assert (sturm.ausloesen, sturm.freigeben) == (80, 80)


def test_ein_einzelner_eigener_wert_ist_gueltig_ein_widerspruechliches_paar_nicht():
    assert WetterschutzEinstellungen.aus_dict({"ausloeser": [{"art": "sturm", "ausloesen": 20}]}).pruefe() == []
    paar = {"ausloeser": [{"art": "sturm", "ausloesen": 20, "freigeben": 30}]}
    assert WetterschutzEinstellungen.aus_dict(paar).pruefe()
    # zentral wie beim Rollladen: ein einzelner Wert ist gültig, die Freigabe weicht aus
    assert pruefe_zentrale({"wetter_schwellen": {"sturm": {"ausloesen": 20}}}) == []
    assert zentrale_werte({"wetter_schwellen": {"sturm": {"ausloesen": 20}}})["ausloeser"]["sturm"]["freigeben"] == 20
    assert pruefe_zentrale({"wetter_schwellen": {"sturm": {"ausloesen": 20, "freigeben": 30}}})
    assert pruefe_zentrale({"wetter_schwellen": {"sturm": {"ausloesen": 60}}, "hitze_sensor_faktor": 70}) == []
    assert pruefe_zentrale({"hitze_sensor_faktor": 5})


def test_umstellung_entfernt_nur_vorgabewerte():
    assert entferne_vorgaben("hitzeschutz", {"sensor_faktor": 100, "startup_fenster_min": 2, "position": 5}) == {
        "startup_fenster_min": 2, "position": 5,
    }
    neu = entferne_vorgaben("wetterschutz", {"stichwort": "Hagel", "blitz_max_alter_min": 45, "ausloeser": [
        {"art": "sturm", "aktiv": True, "position": 100, "ausloesen": 50, "freigeben": 35,
         "ausloesen_nach_min": 0, "freigeben_nach_min": 30},
        {"art": "regen", "ausloesen": 2.0, "freigeben": 0.2, "ausloesen_nach_min": 2, "freigeben_nach_min": 15},
    ]})
    assert neu == {"blitz_max_alter_min": 45, "ausloeser": [
        {"art": "sturm", "aktiv": True, "position": 100, "freigeben_nach_min": 30},
        {"art": "regen", "ausloesen": 2.0, "freigeben": 0.2},
    ]}


def test_gewitter_mischung_laeuft_in_die_andere_richtung():
    def gewitter(**eigen):
        einst = WetterschutzEinstellungen.aus_dict(wetter_mit_zentrale({"ausloeser": [{"art": "gewitter", **eigen}]}, {}))
        a = next(a for a in einst.ausloeser if a.art == "gewitter")
        return a.ausloesen, a.freigeben

    assert gewitter(ausloesen=30) == (30, 30)  # Freigabe mindestens so weit weg wie die Auslösung
    assert gewitter(freigeben=10) == (10, 10)


async def test_umstellung_wetterschutz_laeuft_nur_einmal(hass):
    def modus(**einst):
        return {"id": "wetter", "typ": "wetterschutz", "name": "Wetterschutz", "einstellungen": einst}

    eintrag = MockConfigEntry(
        domain=DOMAIN, data={}, options={}, version=1, minor_version=1,
        subentries_data=[ConfigSubentryData(
            data={"name": "Büro", "modi": [modus(stichwort="Hagel", blitz_max_alter_min=45)]},
            subentry_type=SUBENTRY_ROLLLADEN, title="Büro", subentry_id="buero", unique_id="buero",
        )],
    )
    eintrag.add_to_hass(hass)

    def einstellungen():
        return eintrag.subentries["buero"].data["modi"][0]["einstellungen"]

    assert await async_migrate_entry(hass, eintrag)
    assert (eintrag.minor_version, dict(einstellungen())) == (2, {"blitz_max_alter_min": 45})

    # nach der Umstellung bewusst eingetragene Vorgabewerte bleiben stehen
    subentry = eintrag.subentries["buero"]
    hass.config_entries.async_update_subentry(eintrag, subentry, data={**subentry.data, "modi": [modus(stichwort="Hagel")]})
    assert await async_migrate_entry(hass, eintrag)
    assert dict(einstellungen()) == {"stichwort": "Hagel"}


async def test_helligkeitsverlauf_rechnet_mit_dem_zentralen_sensor_faktor(hass, hass_ws_client):
    assert await async_setup_component(hass, "websocket_api", {})
    websocket_api.async_register_command(hass, ws_helligkeitsverlauf)
    eintrag = MockConfigEntry(domain=DOMAIN, data={}, options={}, minor_version=2)
    eintrag.add_to_hass(hass)
    client = await hass_ws_client(hass)

    async def hoechster_klarwert(nummer, faktor):
        hass.config_entries.async_update_entry(eintrag, options={"hitze_sensor_faktor": faktor})
        await client.send_json({"id": nummer, "type": f"{DOMAIN}/helligkeitsverlauf", "einstellungen": {}})
        antwort = await client.receive_json()
        return max(p[1] for p in antwort["result"]["punkte"])

    voll = await hoechster_klarwert(1, 100)
    assert abs(await hoechster_klarwert(2, 50) - voll / 2) <= 1


async def test_eintrag_mit_neuerer_unterversion_laedt(hass):
    """Ein Eintrag, den eine Fassung mit höherer Unterversion angelegt hat, muss weiter laden."""
    from homeassistant.config_entries import ConfigEntryState
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.shuttermind.const import DOMAIN

    entry = MockConfigEntry(domain=DOMAIN, version=1, minor_version=99, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.minor_version == 99
    assert await hass.config_entries.async_unload(entry.entry_id)

"""Sensoren je Rollladen: Status, Aktiver Modus, Fensterzustand."""
from __future__ import annotations

from typing import Any, ClassVar

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .entitaet import RollladenEntitaet
from .logic.sprache import tr


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    for subentry_id, koordinator in entry.runtime_data.items():
        entitaeten = [
            StatusSensor(koordinator),
            AktiverModusSensor(koordinator),
            FensterzustandSensor(koordinator),
            NaechsteAenderungSensor(koordinator),
            TestBisSensor(koordinator),
            AntriebstestSensor(koordinator),
            ProtokollSensor(koordinator),
        ]
        if koordinator.hat_manuell:
            entitaeten.append(ManuellBisSensor(koordinator))
        if koordinator.hat_spielschutz:
            entitaeten.append(GesperrtBisSensor(koordinator))
        if koordinator.hat_schlummer:
            entitaeten.append(SchlummerLatchSensor(koordinator))
        if koordinator.hat_hitze:
            entitaeten.append(HitzeschutzSensor(koordinator))
        if koordinator.hat_jahreszeit:
            entitaeten.append(JahreszeitSensor(koordinator))
        async_add_entities(entitaeten, config_subentry_id=subentry_id)
    # jetzt Teil des Antriebstests: den alten Sensor „Fahrzeit-Messung“ aus der Registry nehmen
    registry = er.async_get(hass)
    for subentry_id in entry.runtime_data:
        if alt := registry.async_get_entity_id("sensor", DOMAIN, f"{subentry_id}_fahrzeit_messung"):
            registry.async_remove(alt)


class StatusSensor(RollladenEntitaet, SensorEntity):
    """Lesbarer Status mit Entscheidungsspur als Attribute."""

    _attr_icon = "mdi:window-shutter-cog"
    _unrecorded_attributes = frozenset({"diagnosis", "trace"})  # Diagnose nur live, nicht in die Datenbank

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "status")

    @property
    def native_value(self) -> str:
        return self.koordinator.status_text[:255]

    def _zusatz(self) -> dict[str, Any]:
        karte = {"shuttermind_anzeigename": self.koordinator.rollladen.anzeigename,
                 "shuttermind_position": self.koordinator.position_fuer_karte}
        if self.koordinator.rollladen.behangtyp != "rollladen":
            karte["shuttermind_behang"] = self.koordinator.rollladen.behangtyp
        e = self.koordinator.entscheidung
        if e is None:
            return karte
        return {
            **karte,
            "shuttermind_kurz": self.koordinator.status_kurz,
            "ziel_position": e.position,
            "gewinner": e.gewinner,
            "grund": self.koordinator.anzeige(e.grund),
            "min_position": e.min_position,
            "max_position": e.max_position,
            "testbetrieb": self.koordinator.testbetrieb,
            "automatik": self.koordinator.automatik_an,
            "fahrplan": self.koordinator.anzeige(self.koordinator.fahrplan.grund) if self.koordinator.fahrplan else None,
            "spur": {s.modus_id: s.status for s in e.spur},
            "diagnose": self.koordinator.anzeige(e.zeilen),
            "sperren": self.koordinator.anzeige(self.koordinator.sperren_anzeige()),
            "warnungen": self.koordinator.anzeige(self.koordinator.warnungen()),
            "sperre_blockiert": self.koordinator.sperre_blockiert,
            "sperre_art": self.koordinator.sperre_art,
            "wetterschutz": self.koordinator.anzeige(self.koordinator.wetterschutz_text()),
            "automatik_gesperrt": self.koordinator.automatik_gesperrt_durch,
            "hand_vorrang": self.koordinator.anzeige(self.koordinator.hand_vorrang),
            "jahreszeit": self.koordinator.anzeige(self.koordinator.jahreszeit_info) or None,
            "schlummer_latch": (
                None if self.koordinator.schlummer_zustand() is None
                else ("gesetzt" if self.koordinator.schlummer_zustand().latch else "frei")
            ),
            "manuell_bis": self.koordinator.manuell_bis.isoformat() if self.koordinator.manuell_bis else None,
            "gesperrt_bis": self.koordinator.gesperrt_bis.isoformat() if self.koordinator.gesperrt_bis else None,
        }


class AktiverModusSensor(RollladenEntitaet, SensorEntity):
    _attr_icon = "mdi:format-list-numbered"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "aktiver_modus")

    @property
    def native_value(self) -> str | None:
        e = self.koordinator.entscheidung
        if e is None:
            return None
        return e.gewinner or "default"


class FensterzustandSensor(RollladenEntitaet, SensorEntity):
    _attr_icon = "mdi:window-open-variant"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "fensterzustand")

    @property
    def native_value(self) -> str:
        return self.koordinator.fenster_zustand

    def _zusatz(self) -> dict[str, Any]:
        return {"hat_kontakt": bool(self.koordinator.rollladen.kontakte)}  # ohne Kontakt zeigt die Karte nichts an


class JahreszeitSensor(RollladenEntitaet, SensorEntity):
    """Gilt gerade der Sommer- oder der Winter-Plan? Mit Begründung."""

    # Werte „summer“/„winter“; die Anzeige übersetzt Home Assistant (translations/)
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: ClassVar[list[str]] = ["summer", "winter"]
    _attr_translation_key = "jahreszeit"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "jahreszeit")

    @property
    def native_value(self) -> str | None:
        j = self.koordinator.jahreszeit
        return None if j is None else {"sommer": "summer"}.get(j.wert, j.wert)

    @property
    def icon(self) -> str:
        j = self.koordinator.jahreszeit
        return "mdi:white-balance-sunny" if j is not None and j.wert == "sommer" else "mdi:snowflake"

    def _zusatz(self) -> dict[str, Any]:
        j = self.koordinator.jahreszeit
        return {"grund": None if j is None else self.koordinator.anzeige(j.grund)}


class NaechsteAenderungSensor(RollladenEntitaet, SensorEntity):
    """Zeitpunkt der naechsten geplanten Aenderung (aus den Zeit-Modi)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-start"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "naechste_aenderung")

    @property
    def native_value(self):
        return self.koordinator.naechste_aenderung

    def _zusatz(self) -> dict[str, Any]:
        text = self.koordinator.anzeige(self.koordinator.naechste_aenderung_text) or None
        # Helligkeit: bekannt ist nur, was passiert, nicht wann
        return {"was": text, "ohne_uhrzeit": bool(text) and self.koordinator.naechste_aenderung is None}


class ManuellBisSensor(RollladenEntitaet, SensorEntity):
    """Ende der manuellen Pause (leer, wenn die Automatik nicht pausiert)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:hand-back-right"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "manuell_bis")

    @property
    def native_value(self):
        return self.koordinator.manuell_bis

    def _zusatz(self) -> dict[str, Any]:
        geplant = self.koordinator.geplante_fahrt
        return {
            "ende_grund": self.koordinator.anzeige(self.koordinator.manuell_grund) or None,
            "naechste_fahrt": geplant[0].isoformat() if geplant else None,
            "naechste_fahrt_modus": geplant[1] if geplant else None,
        }


class GesperrtBisSensor(RollladenEntitaet, SensorEntity):
    """Ende der Bediensperre (Spielschutz); leer, wenn nicht gesperrt."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:lock-clock"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "gesperrt_bis")

    @property
    def native_value(self):
        return self.koordinator.gesperrt_bis


class SchlummerLatchSensor(RollladenEntitaet, SensorEntity):
    """Zustand des Schlummermodus-Latch („set“ / „clear“) mit Protokoll aller Aenderungen."""

    _attr_icon = "mdi:teddy-bear"

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: ClassVar[list[str]] = ["set", "clear"]
    _attr_translation_key = "schlummer_latch"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "schlummer_latch")

    @property
    def native_value(self) -> str:
        z = self.koordinator.schlummer_zustand()
        return "set" if z is not None and z.latch is not None else "clear"

    def _zusatz(self) -> dict[str, Any]:
        z = self.koordinator.schlummer_zustand()
        if z is None:
            return {}
        return {
            "gesetzt_um": z.latch.gesetzt_um.isoformat() if z.latch else None,
            "ausloeser": z.latch.ausloeser.isoformat() if z.latch else None,
            "position": z.latch.position if z.latch else None,
            "verbraucht_ab": z.verbraucht_ab.isoformat() if z.verbraucht_ab else None,
            "nach_pause": self.koordinator.schlummer_nach_pause(),
            "protokoll": self.koordinator.anzeige(list(reversed(z.protokoll))),  # neueste zuerst
        }


# interner Status -> Wert der Entität; die Anzeige übersetzt Home Assistant (translations/)
_HITZE_WERT = {
    "zugefahren": "closed", "wartet_zu": "waiting_to_close", "entspannt_bald": "relaxing_soon", "bereit": "ready",
    "nacht": "night", "keine_sonne": "no_sun", "verschattet": "shaded", "zu_tief": "sun_too_low",
    "ausserhalb_zeit": "outside_hours", "daten": "no_data",
}


class HitzeschutzSensor(RollladenEntitaet, SensorEntity):
    """Zustand des Hitzeschutzes mit den Werten, auf denen die Entscheidung beruht."""

    _attr_icon = "mdi:weather-sunny-alert"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: ClassVar[list[str]] = list(_HITZE_WERT.values())

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "hitzeschutz")
        if koordinator.rollladen.behangtyp == "markise":  # eigene Wörter: „Ausgefahren“
            self._attr_translation_key = "hitzeschutz_markise"

    @property
    def native_value(self) -> str | None:
        info = self.koordinator.hitze_zustand()
        if info is None or info[3] is None:
            return None
        return _HITZE_WERT.get(info[3].status)

    def _zusatz(self) -> dict[str, Any]:
        info = self.koordinator.hitze_zustand()
        if info is None:
            return {}
        _modus, zustand, eingaben, ergebnis = info
        werte = {
            "zugefahren": zustand.zugefahren,
            "protokoll": self.koordinator.anzeige(list(reversed(zustand.protokoll)), hitze=True),  # neueste zuerst
        }
        if eingaben is not None and ergebnis is not None:
            werte |= {
                "grund": self.koordinator.anzeige(ergebnis.grund, hitze=True),
                "klarheit": round(ergebnis.klarheit, 1) if ergebnis.klarheit is not None else None,
                "lux_klar": round(ergebnis.lux_klar) if ergebnis.lux_klar is not None else None,
                "schwelle_zu_lux": round(ergebnis.schwelle_zu_lux) if ergebnis.schwelle_zu_lux is not None else None,
                "schwelle_auf_lux": round(ergebnis.schwelle_auf_lux) if ergebnis.schwelle_auf_lux is not None else None,
                "lux": eingaben.lux,
                "innentemperatur": eingaben.innen,
                "aussentemperatur": eingaben.aussen,
                "sonnenhoehe": round(eingaben.sonnenhoehe, 1) if eingaben.sonnenhoehe is not None else None,
                "sonnenrichtung": round(eingaben.sonnenrichtung, 1) if eingaben.sonnenrichtung is not None else None,
                "einstrahlung": eingaben.einstrahlung,
                "einstrahlung_kosinus": round(eingaben.einstrahlung_cos, 3) if eingaben.einstrahlung_cos is not None else None,
                "verschattet": eingaben.verschattet,
                "verschatter": eingaben.verschatter,
                "naechste_bewertung": ergebnis.naechster.isoformat() if ergebnis.naechster else None,
            }
        return werte


_MESSUNG_WERT = {"bereit": "ready", "laeuft": "running", "fertig": "done", "fehler": "error", "abgebrochen": "aborted"}
_WARTET_HAND, _WARTET_ANKUNFT = "waiting_for_manual", "waiting_for_arrival"


class AntriebstestSensor(RollladenEntitaet, SensorEntity):
    """Antriebstest: laufender Ablauf oder Ergebnis des letzten Tests (siehe Panel, Reiter „Testen“)."""

    _attr_icon = "mdi:test-tube"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options: ClassVar[list[str]] = [*_MESSUNG_WERT.values(), _WARTET_HAND, _WARTET_ANKUNFT]

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "antriebstest")

    @property
    def native_value(self) -> str:
        a = self.koordinator.antriebstest_anzeige()
        if a.get("wartet_auf_hand"):
            return _WARTET_HAND
        if a.get("wartet_auf_ankunft"):
            return _WARTET_ANKUNFT
        return _MESSUNG_WERT.get(a["status"])

    def _zusatz(self) -> dict[str, Any]:
        return self.koordinator.antriebstest_anzeige()


class ProtokollSensor(RollladenEntitaet, SensorEntity):
    """Die letzten Ereignisse des Rollladens (neueste zuerst), zu sehen im Panel, Reiter „Testen“."""

    _attr_icon = "mdi:text-box-search-outline"
    _attr_entity_registry_enabled_default = True
    _unrecorded_attributes = frozenset({"entries"})  # nicht in die Datenbank (zu gross)

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "protokoll")

    @property
    def native_value(self) -> str:
        p = self.koordinator.protokoll
        return p[-1]["text"][:255] if p else tr("Noch keine Einträge")

    def _zusatz(self) -> dict[str, Any]:
        k = self.koordinator
        return {"anzahl": k.protokoll_anzahl, "eintraege": list(reversed(k.protokoll))}


class TestBisSensor(RollladenEntitaet, SensorEntity):
    """Ende des Tests („Test: Modus festhalten“); leer, wenn kein Test laeuft."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:flask-outline"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "test_bis")

    @property
    def native_value(self):
        return self.koordinator.test_bis if self.koordinator.test_aktiv else None

    def _zusatz(self) -> dict[str, Any]:
        k = self.koordinator
        return {"modus": k._test_modus_name() if k.test_aktiv else None}

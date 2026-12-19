"""Schalter je Rollladen: Automatik und Probebetrieb."""
from __future__ import annotations

from hashlib import md5
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import slugify

from .const import DOMAIN
from .entitaet import RollladenEntitaet
from .gruppen import GruppenEntitaet, entferne_verwaiste
from .logic.bezeichner import attribute
from .logic.gruppen import gruppe_von
from .logic.symbole import symbol_und_farbe
from .zentrale import STANDARD_ZUKLAPPEN_S


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    zentrale = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([HauptSchalter(entry, zentrale)])
    for steuerung in zentrale.gruppen_steuerung.values():
        schluessel = list(steuerung.modi())
        kurz = [(typ, slugify(name), herkunft) for typ, name, herkunft in schluessel]
        modi = []
        for (typ, name, herkunft), k in zip(schluessel, kurz, strict=True):
            # „Schlafen“ und „schlafen“ ergäben dieselbe Kennung: dann eine Prüfsumme anhängen
            zusatz = f"_{md5(name.encode()).hexdigest()[:6]}" if not herkunft and kurz.count(k) > 1 else ""
            modi.append(GruppenModus(steuerung, typ, name, zusatz, herkunft))
        _uebernimm_alte_kennungen(hass, entry, steuerung, modi, schluessel)
        if any(k.hat_hitze for k in steuerung.mitglieder):
            modi.append(GruppenHitzeAussetzen(steuerung))
        gruppen_entitaeten = [GruppenAutomatik(steuerung), *modi]
        entferne_verwaiste(hass, entry.entry_id, "switch", steuerung.gruppe.id, gruppen_entitaeten)
        async_add_entities(gruppen_entitaeten)
    for subentry_id, koordinator in entry.runtime_data.items():
        entitaeten = [AutomatikSchalter(koordinator), ProbebetriebSchalter(koordinator)]
        entitaeten += [ModusSchalter(koordinator, m.id, m.name) for m in koordinator.rollladen.modi if m.aktiv]
        if koordinator.hat_hitze:
            entitaeten.append(HitzeAussetzenSchalter(koordinator))
        async_add_entities(entitaeten, config_subentry_id=subentry_id)


class GruppenAutomatik(GruppenEntitaet, SwitchEntity):
    """Fernbedienung der Automatik-Schalter aller Mitglieder; „an“, wenn alle an sind."""

    _attr_icon = "mdi:robot"

    def __init__(self, steuerung) -> None:
        super().__init__(steuerung, "automatik")

    @property
    def is_on(self) -> bool:
        mitglieder = self.steuerung.mitglieder
        return bool(mitglieder) and all(k.automatik_an for k in mitglieder)

    async def _setze(self, an: bool) -> None:
        for k in self.steuerung.mitglieder:
            await k.async_setze_automatik(an)
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._setze(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._setze(False)


class GruppenHitzeAussetzen(GruppenEntitaet, SwitchEntity):
    """Hitzeschutz bei allen betroffenen Mitgliedern für heute aussetzen."""

    _attr_icon = "mdi:sun-thermometer-outline"

    def __init__(self, steuerung) -> None:
        super().__init__(steuerung, "hitze_aussetzen")

    def _betroffen(self) -> list:
        return [k for k in self.steuerung.mitglieder if k.hitze_aussetzbar]

    @property
    def available(self) -> bool:
        return bool(self._betroffen())

    @property
    def is_on(self) -> bool:
        betroffen = self._betroffen()
        return bool(betroffen) and all(k.hitze_ausgesetzt for k in betroffen)

    @property
    def extra_state_attributes(self) -> dict:
        namen = [k.rollladen.anzeigename or k.rollladen.name for k in self._betroffen()]
        return {**super().extra_state_attributes, **attribute({"shuttermind_namen": namen})}

    async def _setze(self, an: bool) -> None:
        for k in self._betroffen():
            await k.async_setze_hitze_aussetzen(an)
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._setze(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._setze(False)


class HitzeAussetzenSchalter(RollladenEntitaet, SwitchEntity):
    """Nur verfügbar, solange der Hitzeschutz gerade wirkt oder ausgesetzt ist."""

    _attr_icon = "mdi:sun-thermometer-outline"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "hitze_aussetzen")

    @property
    def available(self) -> bool:
        return self.koordinator.hitze_aussetzbar

    @property
    def is_on(self) -> bool:
        return self.koordinator.hitze_ausgesetzt

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.koordinator.async_setze_hitze_aussetzen(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.koordinator.async_setze_hitze_aussetzen(False)
        self.async_write_ha_state()


def _uebernimm_alte_kennungen(hass, entry, steuerung, modi, schluessel) -> None:
    """Bis 0.73 hieß der Sammelschalter eines Gruppenmodus ``modus_<typ>_<name>``: Die Entität zieht auf die
    neue Kennung um (Entitäts-ID und Einstellungen in HA bleiben), sofern es keinen gleichnamigen eigenen Modus
    gibt – dann gehört die alte Kennung weiter den eigenen Modi."""
    registry = er.async_get(hass)
    praefix = f"{entry.entry_id}_gruppe_{steuerung.gruppe.id}_"
    for m in modi:
        typ, name, herkunft = m.schluessel
        if not herkunft or (typ, name, "") in schluessel:
            continue
        alt = registry.async_get_entity_id("switch", DOMAIN, praefix + m.alte_rolle)
        if alt and not registry.async_get_entity_id("switch", DOMAIN, m.unique_id):
            registry.async_update_entity(alt, new_unique_id=m.unique_id)


class GruppenModus(GruppenEntitaet, SwitchEntity):
    """Sammelschalter: alle gleichnamigen eigenen Modi der Mitglieder, oder ein Modus aus einer Gruppenregel.

    Eigene Modi behalten ihre Kennung ``modus_<typ>_<name>``; ein Modus aus einer Gruppe heißt
    ``modus_<g_gruppe_regel>`` und bleibt beim Umbenennen der Regel derselbe.
    """

    def __init__(self, steuerung, typ: str, name: str, zusatz: str = "", herkunft: str = "") -> None:
        rolle = f"modus_{herkunft}" if herkunft else f"modus_{typ}_{slugify(name)}{zusatz}"
        super().__init__(steuerung, rolle, name)
        self._schluessel = (typ, name, herkunft)
        # Rolle bis 0.73 (Karten mit „Modus-Kacheln ausblenden“ und Umzug der Kennung kennen nur sie)
        self.alte_rolle = f"modus_{typ}_{slugify(name)}" if herkunft else ""
        self._attr_icon = symbol_und_farbe(typ)[0]

    @property
    def schluessel(self) -> tuple[str, str, str]:
        return self._schluessel

    def _modi(self) -> list:
        return self.steuerung.modi().get(self._schluessel, [])

    @property
    def extra_state_attributes(self) -> dict:
        """Für die Gruppenkarte: Name, Symbol, wie viele an sind und ob ein Sonderzeitraum gerade ruht."""
        modi = self._modi()
        typ, name, herkunft = self._schluessel
        erster = next((m for k, mid in modi for m in k.rollladen.modi if m.id == mid), None)
        symbol, farbe = symbol_und_farbe(typ, erster.symbol if erster else None, erster.farbe if erster else None)
        ruht = False
        if typ == "sonderzeitraum" and modi:
            ruht = all(
                bool((next(m for m in k.rollladen.modi if m.id == mid).einstellungen or {}).get("karte_nur_im_zeitraum", True))
                and not k.sonder_im_zeitraum.get(mid, True)
                for k, mid in modi
            )
        # Gruppenkachel: bestätigen, sobald es bei einem Mitglied verlangt wird
        mit = [m for k, mid in modi for m in k.rollladen.modi if m.id == mid]
        verlangt = {m.karte_bestaetigen for m in mit}
        arten = {m.karte_bestaetigen_art for m in mit if m.karte_bestaetigen != "nein"}
        aus, ein = bool(verlangt & {"aus", "immer"}), bool(verlangt & {"ein", "immer"})
        return {
            **super().extra_state_attributes,
            **attribute({
                "shuttermind_karte_bestaetigen": "immer" if aus and ein else "aus" if aus else "ein" if ein else "nein",
                "shuttermind_karte_bestaetigen_art": arten.pop() if len(arten) == 1 else "beides" if arten else "tippen",
                "shuttermind_modus_name": name,
                "shuttermind_symbol": symbol,
                "shuttermind_farbe": farbe,
                "shuttermind_an": sum(1 for k, mid in modi if k.modus_an.get(mid, True)),
                "shuttermind_gesamt": len(modi),
                "shuttermind_ausblenden": ruht,
                **self._herkunft(herkunft),
                **self._frist(modi),
            }),
        }

    @staticmethod
    def _frist(modi: list) -> dict:
        """Gemeinsames Ende einer Frist (Dienst „set_mode_temporarily“), wenn alle Mitglieder dieselbe haben."""
        enden = {k.modus_frist[mid][0] for k, mid in modi if mid in k.modus_frist}
        if len(enden) == 1 and all(mid in k.modus_frist for k, mid in modi):
            return {"shuttermind_bis": enden.pop().isoformat()}
        return {}

    async def async_modus_frist(self, an: bool, bis) -> None:
        for k, mid in self._modi():
            await k.async_modus_frist(mid, an, bis)
        self.async_write_ha_state()

    def _herkunft(self, herkunft: str) -> dict:
        gruppe = gruppe_von(self.steuerung.zentrale.gruppen, herkunft) if herkunft else None
        if gruppe is None:
            return {}
        return {"shuttermind_aus_gruppe": gruppe.id, "shuttermind_aus_gruppe_name": gruppe.name or gruppe.id,
                "shuttermind_alte_rolle": self.alte_rolle}

    @property
    def is_on(self) -> bool:
        modi = self._modi()
        return bool(modi) and all(k.modus_an.get(mid, True) for k, mid in modi)

    async def _setze(self, an: bool) -> None:
        for k, mid in self._modi():
            await k.async_setze_modus(mid, an)
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._setze(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._setze(False)


class AutomatikSchalter(RollladenEntitaet, SwitchEntity):
    """Hauptschalter der Automatik."""

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "automatik")

    @property
    def is_on(self) -> bool:
        return self.koordinator.automatik_an

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.koordinator.async_setze_automatik(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.koordinator.async_setze_automatik(False)
        self.async_write_ha_state()


class ProbebetriebSchalter(RollladenEntitaet, SwitchEntity):
    """Probebetrieb: berechnen und anzeigen, aber nicht fahren."""

    _attr_icon = "mdi:test-tube"

    def __init__(self, koordinator) -> None:
        super().__init__(koordinator, "testbetrieb")

    @property
    def is_on(self) -> bool:
        return self.koordinator.testbetrieb

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.koordinator.async_setze_testbetrieb(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.koordinator.async_setze_testbetrieb(False)
        self.async_write_ha_state()


class ModusSchalter(RollladenEntitaet, SwitchEntity):
    """Schalter eines Modus (Modus ein/aus)."""

    def __init__(self, koordinator, modus_id: str, name: str) -> None:
        super().__init__(koordinator, f"modus_{modus_id}", name)
        self._modus_id = modus_id
        modus = next((m for m in koordinator.rollladen.modi if m.id == modus_id), None)
        self._typ = modus.typ if modus else ""
        self._symbol, self._farbe = symbol_und_farbe(self._typ, modus.symbol if modus else None, modus.farbe if modus else None)
        self._attr_icon = self._symbol

    def _zusatz(self) -> dict:
        werte = {
            "shuttermind_modus": self._modus_id,
            "shuttermind_modus_name": self._attr_name,
            "shuttermind_typ": self._typ,
            "shuttermind_symbol": self._symbol,
            "shuttermind_farbe": self._farbe,
        }
        modus = next((m for m in self.koordinator.rollladen.modi if m.id == self._modus_id), None)
        werte["shuttermind_karte_immer"] = bool(modus and modus.karte_immer)
        if self._modus_id in self.koordinator.modus_frist:  # Dienst „set_mode_temporarily“: bis wann
            werte["shuttermind_bis"] = self.koordinator.modus_frist[self._modus_id][0].isoformat()
        # Kommt der Modus aus einer Gruppe? Die Karte markiert ihn dann (eigener Name: „shuttermind_gruppe“
        # kennzeichnet die Entitäten der Gruppe selbst)
        gruppe = gruppe_von(self.koordinator.zentrale.gruppen, self._modus_id)
        if gruppe is not None:
            werte["shuttermind_aus_gruppe"] = gruppe.id
            werte["shuttermind_aus_gruppe_name"] = gruppe.name or gruppe.id
        werte["shuttermind_karte_bestaetigen"] = modus.karte_bestaetigen if modus else "nein"
        werte["shuttermind_karte_bestaetigen_art"] = modus.karte_bestaetigen_art if modus else "tippen"
        if self._typ == "sonderzeitraum":
            einst = modus.einstellungen if modus and isinstance(modus.einstellungen, dict) else {}
            # Karten blenden die Kachel aus, wenn der Zeitraum nicht gilt und das so eingestellt ist
            werte["shuttermind_karte_nur_im_zeitraum"] = bool(einst.get("karte_nur_im_zeitraum", True))
            werte["shuttermind_im_zeitraum"] = self.koordinator.sonder_im_zeitraum.get(self._modus_id, True)
        return werte

    @property
    def is_on(self) -> bool:
        return self.koordinator.modus_an.get(self._modus_id, True)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.koordinator.async_setze_modus(self._modus_id, True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.koordinator.async_setze_modus(self._modus_id, False)
        self.async_write_ha_state()

    async def async_modus_frist(self, an: bool, bis) -> None:
        """Dienst „set_mode_temporarily“: bis ``bis`` ein/aus, danach wieder wie vorher."""
        await self.koordinator.async_modus_frist(self._modus_id, an, bis)
        self.async_write_ha_state()


class HauptSchalter(SwitchEntity):
    """Hauptschalter der Zentrale: aus = nirgends wird automatisch gefahren."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "hauptschalter"
    _attr_icon = "mdi:power"

    def __init__(self, entry: ConfigEntry, zentrale) -> None:
        self._zentrale = zentrale
        self._attr_unique_id = f"{entry.entry_id}_hauptschalter"
        zuklappen = (entry.options or {}).get("karten_zuklappen_s")
        self._attr_extra_state_attributes = attribute({
            "shuttermind_rolle": "hauptschalter",
            # für die Karten (auch ohne Admin-Rechte lesbar); Änderungen laden die Zentrale neu
            "shuttermind_zuklappen_s": zuklappen if isinstance(zuklappen, (int, float)) else STANDARD_ZUKLAPPEN_S,
        })
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="Shuttermind", manufacturer="Shuttermind"
        )

    @property
    def is_on(self) -> bool:
        return self._zentrale.hauptschalter_an

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._zentrale.registriere_zuhoerer(self.async_write_ha_state))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._zentrale.async_setze_hauptschalter(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._zentrale.async_setze_hauptschalter(False)

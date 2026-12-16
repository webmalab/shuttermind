"""Gruppen zur Laufzeit: Sammelbedienung der Mitglieder und die Basis der Gruppen-Entitäten."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, NAME_AUS_UEBERSETZUNG
from .logic.bezeichner import attribute
from .logic.gruppen import Gruppe, gruppe_von, sicheres_ziel
from .logic.sprache import tr

_LOGGER = logging.getLogger(__name__)


class GruppenSteuerung:
    def __init__(self, zentrale, gruppe: Gruppe) -> None:
        self.zentrale = zentrale
        self.gruppe = gruppe
        self._fahrt: asyncio.Task | None = None
        self._ziel = 0
        self._offen: list = []
        self._extra: dict[str, Any] = {}  # Dienst „fahren“: Pause, Vorgabe und Grund für jeden Rollladen der Fahrt

    @property
    def mitglieder(self) -> list:
        koordinatoren = self.zentrale.koordinatoren
        return [koordinatoren[sid] for sid in self.gruppe.rollladen if sid in koordinatoren]

    def abbrechen(self) -> None:
        if self._fahrt is not None and not self._fahrt.done():
            self._fahrt.cancel()
        self._fahrt = None
        self._offen = []

    def entferne(self, koordinator) -> None:
        """Nimmt einen Rollladen aus der laufenden Gruppenfahrt (er wurde einzeln bedient)."""
        if koordinator in self._offen:
            self._offen.remove(koordinator)

    def rest(self) -> tuple[int, list[str]] | None:
        """Ziel und noch ausstehende Rollläden einer laufenden Gruppenfahrt (für das Neuladen)."""
        if self._fahrt is None or self._fahrt.done() or not self._offen:
            return None
        return self._ziel, [k.subentry.subentry_id for k in self._offen]

    async def async_fahre(self, ziel: int) -> None:
        """Alle auf (100) oder zu (0): wirkt wie Handbedienung, gestaffelt im Hintergrund."""
        self._extra = {}
        self._starte(ziel, self.mitglieder)

    async def async_dienst_fahren(self, ziel: int, pause: bool = True, ende=None, grund: str = "") -> None:
        """Dienst „fahren“ für die Gruppe: gestaffelt wie die Gruppentasten, zählt nicht für den Spielschutz."""
        vorgabe = (ende, grund) if (ende is not None or grund) else None
        self._extra = {"quelle": "dienst", "pause": pause, "vorgabe": vorgabe, "zusatz": {"grund": grund} if grund else None}
        self._starte(ziel, self.mitglieder)

    async def async_dienst_pause(self, ende=None, grund: str = "") -> None:
        fehler = []
        for k in self.mitglieder:
            if not k.hat_manuell:
                continue
            try:
                await k.async_dienst_pause(ende, grund)
            except HomeAssistantError as err:  # z. B. „Manuell“ ausgeschaltet: die übrigen pausieren trotzdem
                fehler.append(str(err))
        if fehler:
            raise HomeAssistantError("; ".join(fehler))

    async def async_dienst_fortsetzen(self) -> None:
        self.abbrechen()
        for k in self.mitglieder:
            await k.async_dienst_fortsetzen()

    def setze_fort(self, ziel: int, ids: list[str]) -> None:
        self._starte(ziel, [k for k in self.mitglieder if k.subentry.subentry_id in ids], erst_warten=True)

    def _starte(self, ziel: int, mitglieder: list, erst_warten: bool = False) -> None:
        self.abbrechen()
        self._ziel, self._offen = ziel, list(mitglieder)
        self._fahrt = self.zentrale.entry.async_create_background_task(
            self.zentrale.hass, self._fahre_nacheinander(ziel, erst_warten), f"{DOMAIN}_gruppe_{self.gruppe.id}"
        )

    async def _fahre_nacheinander(self, ziel: int, gefahren: bool) -> None:
        while self._offen:
            k = self._offen[0]
            if k.entscheidung is not None and k.entscheidung.gesperrt:
                self._offen.pop(0)
                continue  # Alarm: keine Bedienung
            if gefahren and self.gruppe.staffelung_s > 0:
                await asyncio.sleep(self.gruppe.staffelung_s)
                gefahren = False
                continue  # während der Pause kann ein Rollladen herausgenommen worden sein
            self._offen.pop(0)
            try:
                gefahren = await self._fahre_einen(k, ziel) or gefahren
            except HomeAssistantError as err:  # z. B. Spielschutz: die übrigen fahren trotzdem
                _LOGGER.info("%s: Gruppenfahrt übersprungen: %s", k.rollladen.name, err)

    async def _fahre_einen(self, k, ziel: int) -> bool:
        if ziel == 0:
            ziel = sicheres_ziel(ziel, k.rollladen.fenster_aktion(k.fenster_zustand))
            position = k._logische_position()
            if ziel > 0 and (position is None or position <= ziel):
                k._verwerfe_wartenden()
                return False  # „Schließen“ öffnet nie
        invertiert = bool(k.rollladen.cover.invertiert)
        if ziel in (0, 100):
            auf = (ziel == 100) != invertiert
            await k.async_bediene("open_cover" if auf else "close_cover", ziel=ziel, zaehlt=False, einzeln=False, **self._extra)
        elif k._hat_position():
            echt = 100 - ziel if invertiert else ziel
            await k.async_bediene("set_cover_position", {"position": echt}, ziel=ziel, zaehlt=False, einzeln=False,
                                  **self._extra)
        else:
            return False  # nur Auf/Zu und das Fenster verlangt eine Mindestöffnung: stehen lassen
        return True

    async def async_stopp(self) -> None:
        self.abbrechen()
        for k in self.mitglieder:
            k._verwerfe_wartenden()  # auch ohne Stopp-Funktion darf nichts mehr nachkommen
            if k._hat_stopp():
                await k.async_bediene("stop_cover", einzeln=False)

    async def async_reset(self) -> None:
        self.abbrechen()
        for k in self.mitglieder:
            await k.async_reset()

    async def async_beende_pause(self) -> None:
        for k in self.mitglieder:
            await k.async_beende_pause()

    async def async_schlummer_latch_aufheben(self) -> None:
        for k in self.mitglieder:
            if k.hat_schlummer:
                await k.async_schlummer_latch_aufheben()

    async def async_wetterschutz_aufheben(self) -> None:
        for k in self.mitglieder:
            await k.async_wetterschutz_aufheben()

    async def async_hebe_sperre_auf(self) -> None:
        for k in self.mitglieder:
            if k.hat_spielschutz:
                await k.async_hebe_sperre_auf()

    def modi(self) -> dict[tuple[str, str, str], list[tuple[Any, str]]]:
        """Für die Sammelschalter: (Typ, Name, Herkunft) -> [(Koordinator, Modus-Kennung)] über alle Mitglieder.

        Herkunft "" = eigene Modi der Rollläden (gleichnamige zusammen); sonst die Modus-Kennung der
        Gruppenregel (``g_<gruppe>_<regel>``), damit eigene und Gruppenmodi getrennte Schalter bekommen.
        Regeln anderer Gruppen (ein Mitglied ist in zwei Gruppen) gehören auf deren Karte, nicht hierher.
        """
        ergebnis: dict[tuple[str, str, str], list[tuple[Any, str]]] = {}
        for k in self.mitglieder:
            for m in k.rollladen.modi:
                if m.aktiv:
                    gruppe = gruppe_von(self.zentrale.gruppen, m.id)
                    if gruppe is not None and gruppe.id != self.gruppe.id:
                        continue
                    ergebnis.setdefault((m.typ, m.name or m.typ, m.id if gruppe else ""), []).append((k, m.id))
        return ergebnis


@callback
def entferne_verwaiste(hass, entry_id: str, plattform: str, gid: str, entitaeten: list) -> None:
    """Entitäten einer Gruppe, die es nicht mehr gibt (Modus umbenannt/entfernt), aus der Registrierung nehmen."""
    registry = er.async_get(hass)
    behalten = {e.unique_id for e in entitaeten}
    for eintrag in er.async_entries_for_config_entry(registry, entry_id):
        if (eintrag.domain == plattform and eintrag.unique_id.startswith(f"{entry_id}_gruppe_{gid}_")
                and eintrag.unique_id not in behalten):
            registry.async_remove(eintrag.entity_id)


class GruppenEntitaet(Entity):
    """Entität am Gerät einer Gruppe."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, steuerung: GruppenSteuerung, rolle: str, name: Any = NAME_AUS_UEBERSETZUNG,
                 schluessel: str | None = None) -> None:
        self.steuerung = steuerung
        gid = steuerung.gruppe.id
        self._rolle = rolle
        self._attr_unique_id = f"{steuerung.zentrale.entry.entry_id}_gruppe_{gid}_{rolle}"
        if name is NAME_AUS_UEBERSETZUNG:
            self._attr_translation_key = schluessel or f"gruppe_{rolle}"
        else:
            self._attr_name = name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"gruppe_{gid}")}, name=steuerung.gruppe.name,
            manufacturer="Shuttermind", model=tr("Gruppe"),
        )

    @property
    def extra_state_attributes(self) -> dict:
        return attribute({
            "shuttermind_gruppe": self.steuerung.gruppe.id,
            "shuttermind_gruppe_name": self.steuerung.gruppe.name,
            "shuttermind_rolle": self._rolle,
            "shuttermind_mitglieder": [k.subentry.subentry_id for k in self.steuerung.mitglieder],
        })

    async def async_added_to_hass(self) -> None:
        for k in self.steuerung.mitglieder:
            self.async_on_remove(k.registriere_zuhoerer(self._aktualisiert))

    @callback
    def _aktualisiert(self) -> None:
        self.async_write_ha_state()

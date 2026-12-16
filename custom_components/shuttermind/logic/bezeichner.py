"""Englische Bezeichner nach außen (Ereignisse, Attribute); innen bleiben die deutschen Namen. Reines Python.

Wer in Automationen etwas verwendet, sieht nur die englische Seite. Selbst vergebene Namen und übersetzte Texte
(Grund, Meldung) werden nicht angefasst.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

EREIGNISSE = {
    "cover_failed": "cover_failed",
    "cover_moved": "cover_moved",
    "manual_override": "manual_override",
    "reset": "reset",
    "hitzeschutz": "heat_protection",
    "schlummer_latch": "slumber_latch",
    "spielschutz": "play_protection",
    "wetterschutz": "weather_protection",
}

FELDER = {
    "behang": "cover_type",
    "bis": "until",
    "dienst": "service",
    "ende_grund": "end_reason",
    "grund": "reason",
    "meldung": "message",
    "modus": "mode",
    "quelle": "source",
    "richtung": "direction",
    "rollladen": "name",
    "versuche": "attempts",
    "wandschalter": "wall_switch",
    "zustand": "state",
}

# Feste Werte je (deutschem) Feld
WERTE = {
    "behang": {"rollladen": "roller_shutter", "jalousie": "venetian_blind", "markise": "awning"},
    "quelle": {"raum_cover": "room_cover", "wandschalter": "wall_switch", "extern": "external", "dienst": "automation"},
    "richtung": {"auf": "up", "zu": "down"},
    "zustand": {"gesetzt": "set", "aufgehoben": "cleared", "entspannt": "relaxed", "zugefahren": "closed",
                "gesperrt": "locked", "frei": "unlocked"},
}


def ereignisdaten(daten: Mapping[str, Any]) -> dict[str, Any]:
    """Daten eines Ereignisses mit englischen Feldnamen und Werten. Unbekanntes bleibt, wie es ist."""
    neu = {}
    for feld, wert in daten.items():
        if isinstance(wert, str):
            wert = WERTE.get(feld, {}).get(wert, wert)
        neu[FELDER.get(feld, feld)] = wert
    return neu


def deutscher_wert(feld: str, wert: str) -> str:
    """Rückweg für Anzeigen (Logbuch): aus dem englischen Wert wieder der interne."""
    return next((deutsch for deutsch, englisch in WERTE.get(feld, {}).items() if englisch == wert), wert)


# --- Attribute ------------------------------------------------------------------------------
# Panel und Karten führen dieselben Tabellen und übersetzen beim Einlesen zurück (Test prüft die Gleichheit).

ATTRIBUTE = {
    "aktuell": "current", "anzahl": "count", "anzeige": "display", "art": "kind", "auf": "up", "auf2": "up2",
    "ausloeser": "trigger", "aussentemperatur": "outdoor_temperature", "automatik": "automation",
    "automatik_gesperrt": "automation_locked", "beobachten": "observe", "blockaden": "blockers",
    "diagnose": "diagnosis", "durchlaeufe": "runs", "einstrahlung": "irradiance",
    "einstrahlung_kosinus": "irradiance_cosine", "eintraege": "entries", "ende_grund": "end_reason",
    "endlage_auf": "end_position_open", "endlage_zu": "end_position_closed", "ereignis": "event",
    "ergebnis": "result", "erledigt": "completed", "faehrt": "moves", "fahrplan": "schedule",
    "fahrstatus": "movement_status", "fahrzeit_auf_s": "travel_time_up_s", "fahrzeit_zu_s": "travel_time_down_s",
    "feld": "field", "fremd": "external", "fremd_hin": "external_out", "fremd_zurueck": "external_back",
    "gesetzt_um": "set_at", "gesperrt_bis": "locked_until", "gewinner": "winner", "grund": "reason", "hand": "manual",
    "hand_gemeldet": "manual_reported", "hand_vorrang": "manual_priority", "handbedienung": "manual_detection",
    "hat_kontakt": "has_contact", "hinweis": "hint", "hinweise": "hints", "innentemperatur": "indoor_temperature",
    "jahreszeit": "season", "klarheit": "clearness", "lux_klar": "clear_sky_lux", "manuell_bis": "paused_until",
    "meldeabstand_s": "report_interval_s", "meldeverzoegerung_s": "report_delay_s", "meldungen": "messages",
    "messwerte": "measurements", "modus": "mode", "nach_pause": "after_pause",
    "naechste_bewertung": "next_evaluation", "naechste_fahrt": "next_move", "naechste_fahrt_modus": "next_move_mode",
    "ohne_uhrzeit": "without_time", "phase_dauer_s": "phase_duration_s", "phase_seit": "phase_since",
    "protokoll": "log", "schlummer_latch": "slumber_latch", "schritte": "steps",
    "schwelle_auf_lux": "open_threshold_lux", "schwelle_zu_lux": "close_threshold_lux",
    "sonnenhoehe": "sun_elevation", "sonnenrichtung": "sun_azimuth", "sperre_art": "lock_type",
    "sperre_blockiert": "lock_blocking", "sperren": "locks", "spruenge": "jumps", "spur": "trace",
    "stichwort": "keyword", "stopp": "stop", "stoppuhr": "stopwatch", "stufe": "level", "test_bis": "test_until",
    "testbetrieb": "test_mode", "um": "at", "umfang": "scope", "verbraucht_ab": "used_from", "verlauf": "history",
    "verschatter": "shading_source", "verschattet": "shaded", "vorbereitung": "preparation", "vorher": "before",
    "vorschlaege": "suggestions", "warnungen": "warnings", "wartet_auf_ankunft": "waiting_for_arrival",
    "wartet_auf_hand": "waiting_for_manual", "was": "what", "wert": "value", "wetterschutz": "weather_protection",
    "zeit": "time", "ziel": "target", "ziel_position": "target_position", "zu": "down", "zu2": "down2",
    "zugefahren": "closed_by_protection", "zurueck": "back", "zustand": "state",
    "shuttermind_alte_rolle": "shuttermind_old_role", "shuttermind_an": "shuttermind_on_count",
    "shuttermind_anzeigename": "shuttermind_display_name", "shuttermind_aus_gruppe": "shuttermind_from_group",
    "shuttermind_aus_gruppe_name": "shuttermind_from_group_name", "shuttermind_ausblenden": "shuttermind_hidden",
    "shuttermind_behang": "shuttermind_cover_type", "shuttermind_bis": "shuttermind_until",
    "shuttermind_farbe": "shuttermind_color", "shuttermind_gesamt": "shuttermind_total",
    "shuttermind_gruppe": "shuttermind_group", "shuttermind_gruppe_name": "shuttermind_group_name",
    "shuttermind_im_zeitraum": "shuttermind_in_period", "shuttermind_karte_bestaetigen": "shuttermind_card_confirm",
    "shuttermind_karte_bestaetigen_art": "shuttermind_card_confirm_kind",
    "shuttermind_karte_immer": "shuttermind_card_always",
    "shuttermind_karte_nur_im_zeitraum": "shuttermind_card_only_in_period", "shuttermind_kurz": "shuttermind_short",
    "shuttermind_mitglieder": "shuttermind_members", "shuttermind_modus": "shuttermind_mode",
    "shuttermind_modus_name": "shuttermind_mode_name", "shuttermind_namen": "shuttermind_names",
    "shuttermind_rolle": "shuttermind_role", "shuttermind_rollladen": "shuttermind_cover",
    "shuttermind_symbol": "shuttermind_icon", "shuttermind_typ": "shuttermind_type",
    "shuttermind_zuklappen_s": "shuttermind_collapse_s",
}

# je deutschem Attributnamen: feste Werte (auch für Listen davon)
ATTRIBUT_WERTE: dict[str, dict[str, str]] = {
    "art": {
        "hagel": "hail", "sturm": "storm", "gewitter": "thunderstorm", "regen": "heavy_rain", "glaette": "ice",
        "schnee": "snow", "hitze": "heat",
    },
    "ereignis": {"gesetzt": "set", "aufgehoben": "cleared", "entspannt": "relaxed", "zugefahren": "closed"},
    "phase": {
        "auf": "up", "auf2": "up2", "zu": "down", "zu2": "down2", "beobachten": "observe",
        "fremd_hin": "external_out", "fremd_zurueck": "external_back", "hand": "manual", "stopp": "stop",
        "vorbereitung": "preparation", "zurueck": "back",
    },
    "erledigt": {
        "auf": "up", "auf2": "up2", "zu": "down", "zu2": "down2", "beobachten": "observe",
        "fremd_hin": "external_out", "fremd_zurueck": "external_back", "hand": "manual", "stopp": "stop",
        "vorbereitung": "preparation", "zurueck": "back",
    },
    "schritte": {
        "auf": "up", "auf2": "up2", "zu": "down", "zu2": "down2", "beobachten": "observe",
        "fremd_hin": "external_out", "fremd_zurueck": "external_back", "hand": "manual", "stopp": "stop",
        "vorbereitung": "preparation", "zurueck": "back",
    },
    "status": {
        "abgebrochen": "aborted", "bereit": "ready", "fehler": "error", "fertig": "done", "laeuft": "running",
        "fenster": "window", "gewinner": "winner", "grenzen": "limits", "inaktiv": "inactive", "sperre": "lock",
        "stumm": "silent", "ueberstimmt": "overruled",
    },
    "spur": {
        "abgebrochen": "aborted", "bereit": "ready", "fehler": "error", "fertig": "done", "laeuft": "running",
        "fenster": "window", "gewinner": "winner", "grenzen": "limits", "inaktiv": "inactive", "sperre": "lock",
        "stumm": "silent", "ueberstimmt": "overruled",
    },
    "schlummer_latch": {"gesetzt": "set", "frei": "clear"},
    "sperre_art": {"motorschutz": "motor_protection"},
    "umfang": {"fahrzeit": "travel_time", "hand": "manual", "komplett": "full", "spruenge": "jumps"},
    "wert": {"befehle": "commands", "ja": "yes", "nein": "no"},
    "aktuell": {"befehle": "commands", "ja": "yes", "nein": "no"},
    "feld": {
        "fahrstatus": "movement_status", "fahrzeit_auf_s": "travel_time_up_s", "fahrzeit_zu_s": "travel_time_down_s",
        "handbedienung": "manual_detection", "meldeverzoegerung_s": "report_delay_s", "stopp": "stop",
    },
    "shuttermind_behang": {"jalousie": "venetian_blind", "markise": "awning"},
}
_ATTRIBUTE_INTERN = {englisch: deutsch for deutsch, englisch in ATTRIBUTE.items()}
_WERTE_INTERN = {feld: {e: d for d, e in werte.items()} for feld, werte in ATTRIBUT_WERTE.items()}


def _wandle(wert: Any, feld: str, namen: Mapping[str, str], werte: Mapping[str, Mapping[str, str]],
            deutsch: Mapping[str, str]) -> Any:
    """``feld``: deutscher Name des Attributs, unter dem ``wert`` steht (bestimmt die festen Werte)."""
    if isinstance(wert, Mapping):
        if feld == "spur":  # Schlüssel sind Modus-Kennungen und bleiben
            return {k: _wandle(v, "spur", namen, werte, deutsch) for k, v in wert.items()}
        return {namen.get(k, k): _wandle(v, deutsch.get(k, k), namen, werte, deutsch) for k, v in wert.items()}
    if isinstance(wert, list | tuple):
        return [_wandle(v, feld, namen, werte, deutsch) for v in wert]
    if isinstance(wert, str):
        return werte.get(feld, {}).get(wert, wert)
    return wert


def attribute(werte: Mapping[str, Any]) -> dict[str, Any]:
    """Attribute einer Entität mit englischen Namen und festen Werten."""
    return _wandle(werte, "", ATTRIBUTE, ATTRIBUT_WERTE, {})


def attribute_intern(werte: Mapping[str, Any]) -> Mapping[str, Any]:
    """Rückweg (Tests): nur für Attribute von Shuttermind, alles andere bleibt, wie es ist."""
    if not any(str(k).startswith("shuttermind_") for k in werte):
        return werte
    return _wandle(werte, "", _ATTRIBUTE_INTERN, _WERTE_INTERN, _ATTRIBUTE_INTERN)

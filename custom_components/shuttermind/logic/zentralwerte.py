"""Werte, die zentral gelten und je Rollladen überschrieben werden können.

Fehlt ein Wert in den Modus-Einstellungen (oder ist er leer), gilt der aus den „Einstellungen für alle Rollläden“,
sonst die Vorgabe. Reines Python, keine Home-Assistant-Importe.
"""
from __future__ import annotations

from typing import Any

from .wetterschutz import VORGABEN

# Schlüssel im Modus -> (Schlüssel der Zentrale, Vorgabe)
HITZE = {
    "sensor_faktor": ("hitze_sensor_faktor", 100),
    "startup_fenster_min": ("hitze_startup_fenster_min", 10),
    "startup_verzoegerung_min": ("hitze_startup_verzoegerung_min", 0),
}
WETTER = {"stichwort": ("wetter_stichwort", "Hagel"), "blitz_max_alter_min": ("wetter_blitz_max_alter_min", 30)}
ZENTRAL_JE_AUSLOESER = ("ausloesen", "freigeben", "ausloesen_nach_min", "freigeben_nach_min")


def _leer(wert: Any) -> bool:
    return wert is None or wert == ""


def _paar_anpassen(art: str, werte: dict[str, Any], eigen: set[str]) -> None:
    """Ist nur eine der beiden Schwellen selbst gesetzt, weicht die andere aus: die Freigabe überholt die Auslösung nie."""
    gesetzt = eigen & {"ausloesen", "freigeben"}
    if art == "hagel" or len(gesetzt) != 1:
        return
    andere = "freigeben" if "ausloesen" in gesetzt else "ausloesen"
    # Gewitter zählt in km Entfernung, dort läuft die Richtung umgekehrt
    nimm = max if (art == "gewitter") == (andere == "freigeben") else min
    werte[andere] = nimm(werte[andere], werte[gesetzt.pop()])


def zentrale_werte(optionen: dict[str, Any]) -> dict[str, Any]:
    """Die wirksamen zentralen Werte (mit Vorgaben), auch für die Anzeige im Panel."""
    def wert(schluessel: str, vorgabe: Any) -> Any:
        return vorgabe if _leer(optionen.get(schluessel)) else optionen[schluessel]

    schwellen = optionen.get("wetter_schwellen") or {}
    ausloeser = {}
    for art, vorgaben in VORGABEN.items():
        eigene = schwellen.get(art) or {}
        eigen = {k for k in ZENTRAL_JE_AUSLOESER if not _leer(eigene.get(k))}
        ausloeser[art] = {k: eigene[k] if k in eigen else vorgaben[k] for k in ZENTRAL_JE_AUSLOESER}
        _paar_anpassen(art, ausloeser[art], eigen)
    return {
        **{k: wert(*v) for k, v in HITZE.items()},
        **{k: wert(*v) for k, v in WETTER.items()},
        "ausloeser": ausloeser,
    }


def hitze_mit_zentrale(roh: dict[str, Any], optionen: dict[str, Any]) -> dict[str, Any]:
    zentral = zentrale_werte(optionen)
    d = dict(roh)
    for k in HITZE:
        if _leer(d.get(k)):
            # der zentrale Sensor-Faktor gehört zum zentralen Lux-Sensor, nicht zu einem eigenen
            eigener_sensor = k == "sensor_faktor" and d.get("lux_entity")
            d[k] = HITZE[k][1] if eigener_sensor else zentral[k]
    return d


def wetter_mit_zentrale(roh: dict[str, Any], optionen: dict[str, Any]) -> dict[str, Any]:
    zentral = zentrale_werte(optionen)
    d = dict(roh)
    for k in WETTER:
        if _leer(d.get(k)):
            d[k] = zentral[k]
    vorhanden = [dict(a) for a in d.get("ausloeser") or [] if isinstance(a, dict) and a.get("art") in VORGABEN]
    vorhanden += [{"art": art} for art in VORGABEN if all(a["art"] != art for a in vorhanden)]
    for a in vorhanden:
        art = a["art"]
        eigen = {k for k in ZENTRAL_JE_AUSLOESER if not _leer(a.get(k))}
        for k in ZENTRAL_JE_AUSLOESER:
            if k not in eigen:
                a[k] = zentral["ausloeser"][art][k]
        _paar_anpassen(art, a, eigen)
    d["ausloeser"] = vorhanden
    return d


def entferne_vorgaben(typ: str, einstellungen: dict[str, Any]) -> dict[str, Any]:
    """Einmalige Umstellung: Werte, die der Vorgabe entsprechen, entfallen (dann gilt die Zentrale)."""
    d = dict(einstellungen)
    felder = HITZE if typ == "hitzeschutz" else WETTER if typ == "wetterschutz" else {}
    for k, (_, vorgabe) in felder.items():
        if k in d and (_leer(d[k]) or d[k] == vorgabe):
            del d[k]
    if typ == "wetterschutz" and d.get("ausloeser"):
        liste = []
        for a in d["ausloeser"]:
            vorgaben = VORGABEN.get(a.get("art"), {})
            # Schwellen gehören zusammen: nur gemeinsam entfernen
            paar_vorgabe = all(a.get(k) == vorgaben.get(k) for k in ("ausloesen", "freigeben"))
            weg = {k for k in ZENTRAL_JE_AUSLOESER[2:] if a.get(k) == vorgaben.get(k)}
            if paar_vorgabe:
                weg |= {"ausloesen", "freigeben"}
            liste.append({k: v for k, v in a.items() if k not in weg})
        d["ausloeser"] = liste
    return d

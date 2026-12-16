"""Mindestabstand zwischen Fahrbefehlen je Modus."""
from types import SimpleNamespace

import pytest

from custom_components.shuttermind.koordinator import RollladenKoordinator
from custom_components.shuttermind.logic.modell import Rollladen


def _rollladen(**modi_abstand) -> Rollladen:
    return Rollladen.aus_dict({
        "name": "X",
        "cover": {"entity_id": "cover.x"},
        "mindest_abstand_s": 60,
        "modi": [
            {"id": mid, "typ": "zeit", "name": mid.title(), "mindest_abstand_s": wert,
             "einstellungen": {}}
            for mid, wert in modi_abstand.items()
        ],
    })


def _abstand(rollladen: Rollladen, gewinner: str | None) -> float:
    return RollladenKoordinator._mindestabstand(SimpleNamespace(rollladen=rollladen), gewinner)


def test_modus_wert_ueberschreibt_standard_des_rollladens():
    r = _rollladen(hitze=300, zeit=None, schnell=0)
    assert _abstand(r, "hitze") == 300
    assert _abstand(r, "schnell") == 0  # 0 = kein Abstand (zählt als eigener Wert)
    assert _abstand(r, "zeit") == 60  # kein eigener Wert -> Standard
    assert _abstand(r, "fenster") == 60
    assert _abstand(r, None) == 60


def test_wert_wird_gespeichert_und_geprueft():
    r = _rollladen(hitze=300)
    assert r.zu_dict()["modi"][0]["mindest_abstand_s"] == 300
    assert Rollladen.aus_dict(r.zu_dict()).pruefe() == []
    for kaputt in (-1, 99999, "abc"):
        r = _rollladen(hitze=kaputt)
        assert any("Mindestabstand" in f for f in r.pruefe()), kaputt


@pytest.mark.parametrize("leer", [None])
def test_ohne_angabe_bleibt_alles_wie_vorher(leer):
    assert _rollladen(zeit=leer).modi[0].mindest_abstand_s is None

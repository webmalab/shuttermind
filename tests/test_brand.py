"""Icon der Integration (Home Assistant liest es ab 2026.3 aus dem Ordner brand/)."""

import struct
from pathlib import Path

import pytest

BRAND = Path(__file__).parents[1] / "custom_components" / "shuttermind" / "brand"
PNG_KENNUNG = bytes([137, 80, 78, 71, 13, 10, 26, 10])


@pytest.mark.parametrize(("name", "kante"), [("icon.png", 256), ("icon@2x.png", 512)])
def test_icon_hat_die_vorgeschriebene_groesse(name, kante):
    kopf = (BRAND / name).read_bytes()[:26]
    assert kopf[:8] == PNG_KENNUNG
    assert struct.unpack(">II", kopf[16:24]) == (kante, kante)
    assert kopf[25] == 6  # mit Transparenz (RGBA)

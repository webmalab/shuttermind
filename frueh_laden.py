"""Vor allen Test-Erweiterungen geladen (pytest.ini: ``-p frueh_laden``).

Das Testwerkzeug ist noch für Home Assistant 2026.10 gebaut, getestet wird gegen die Version in requirements_ha.txt:

- ``import homeassistant`` ersetzt dort httpx durch httpx2; das geht nur, solange noch niemand httpx geladen hat.
- Das Testwerkzeug importiert eine Hilfsfunktion des Loggers, die es nicht mehr gibt.

Beides entfällt, sobald das Testwerkzeug die neue Version unterstützt.
"""

import homeassistant  # noqa: F401
import homeassistant.components.logger as _logger

if not hasattr(_logger, "_clear_logger_overwrites"):
    _logger._clear_logger_overwrites = lambda *args, **kwargs: None

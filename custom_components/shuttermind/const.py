"""Konstanten der Shuttermind."""

DOMAIN = "shuttermind"
UMBENANNT = f"{DOMAIN}_umbenannt"  # Entität alt → neu (Reparaturen), damit ein umbenanntes Cover derselbe Antrieb bleibt
# Plausibilitätshinweise neu prüfen (Probebetrieb umgeschaltet, Hinweis aus- oder eingeblendet)
SIGNAL_PLAUSIBEL = f"{DOMAIN}_plausibel"

SUBENTRY_ROLLLADEN = "rollladen"

PLATTFORMEN = ["switch", "sensor", "button", "select", "binary_sensor"]
# nur geladen, wenn ein Rollladen den manuellen Modus nutzt (Raum-Cover)
MANUELL_PLATTFORMEN = ["cover"]

# Sekunden: Ereignisse innerhalb dieser Zeit werden zu einer Berechnung gebuendelt
BUENDELUNG_S = 1.0
# Minuten: regelmaessige Neuberechnung auch ohne Aenderung
TAKT_MINUTEN = 5

# Minuten: so lange haelt das Testwerkzeug einen Modus fest
TEST_DAUER_MIN = 30

STORE_VERSION = 1
PROTOKOLL_MAX = 20  # Einträge am Rollladen (Sensor, Reiter „Testen“); alles steht im langen Protokoll

# True: jede Version gilt als Beta, experimentelle Funktionen sind wählbar (Entwicklungsstand).
# False: nur Versionen mit Vorabkennung (z. B. 1.1.0b1) gelten als Beta.
VOR_VEROEFFENTLICHUNG = False

# Entität ohne eigenen Namen: Home Assistant nimmt ihn aus translations/ (Schlüssel = Rolle)
NAME_AUS_UEBERSETZUNG = object()

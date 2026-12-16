"""Platzhalter fuer das unter Windows fehlende Modul fcntl (nur fuer lokale Tests)."""
LOCK_EX = 2
LOCK_NB = 4
LOCK_UN = 8


def flock(*args, **kwargs):
    return None


def fcntl(*args, **kwargs):
    return 0

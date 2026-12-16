"""Platzhalter fuer das unter Windows fehlende Modul resource (nur fuer lokale Tests)."""
RLIMIT_NOFILE = 7
RLIM_INFINITY = -1


def getrlimit(*args):
    return (1024, 1024)


def setrlimit(*args):
    return None

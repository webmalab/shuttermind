"""Dienste für Automationen: reine Hilfsfunktionen (ohne Home Assistant)."""
from __future__ import annotations

from datetime import UTC, datetime, time, timedelta, tzinfo

from .sprache import tr


def ende_aus(jetzt: datetime, zeitzone: tzinfo, dauer: timedelta | None = None,
             bis: time | datetime | None = None) -> datetime | None:
    """Ende einer Pause oder Frist in UTC.

    ``dauer``: ab jetzt. ``bis`` als Uhrzeit: heute, oder morgen, wenn sie heute schon vorbei ist.
    ``bis`` als Zeitpunkt ohne Zeitzone: Ortszeit. ``None``, wenn nichts angegeben ist.
    """
    if dauer is not None and bis is not None:
        raise ValueError(tr("Bitte entweder eine Dauer oder ein Ende angeben, nicht beides."))
    if dauer is not None:
        if dauer <= timedelta(0):
            raise ValueError(tr("Die Dauer muss größer als 0 sein."))
        return jetzt + dauer
    if bis is None:
        return None
    if isinstance(bis, datetime):
        ende = bis if bis.tzinfo is not None else bis.replace(tzinfo=zeitzone)
        ende = ende.astimezone(UTC)
        if ende <= jetzt:
            raise ValueError(tr("Das Ende liegt in der Vergangenheit."))
        return ende
    lokal = jetzt.astimezone(zeitzone)
    ende = datetime.combine(lokal.date(), bis, tzinfo=zeitzone)
    if ende <= lokal:
        ende = datetime.combine(lokal.date() + timedelta(days=1), bis, tzinfo=zeitzone)
    return ende.astimezone(UTC)

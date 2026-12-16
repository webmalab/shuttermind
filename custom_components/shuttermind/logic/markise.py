"""Wörter für den Behangtyp Markise: aus „zu-/auffahren“ wird „ein-/ausfahren“, aus dem Rollladen die Markise.

Die Zahlen bleiben die von Home Assistant (100 % = ausgefahren). Die Texte entstehen überall für den Rollladen und
werden erst bei der Ausgabe umgestellt. Dieselbe Liste steht in ``frontend/panel.js`` und
``frontend/shuttermind-karten.js``; ``frontend_tests/markise_beispiele.json`` prüft, dass alle gleich übersetzen.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

from .sprache import ist_englisch

# Reihenfolge zählt
_REGELN = tuple((re.compile(muster), ersatz) for muster, ersatz in (
    (r"bevor der Rollladen wieder zufährt", r"bevor die Markise wieder fährt"),
    (r"einmal ganz zu und ganz auf", r"einmal ganz ein- und ganz ausfahren"),
    (r"Rollladenkarte", r"Markisenkarte"),
    (r" \(z\. B\. im Sommer bleibt abends offen, damit Wärme entweichen kann\)", r""),
    (r" \(z\. B\. nur auf 50 % zufahren, wenn niemand auf dem Balkon ist\)", r""),
    (r"auf eine je Auslöser eingestellte Position", r"ein"),
    (r"\bRollladen-", r"Markisen-"),
    (r"\b([Dd])en neuen Rollladen\b", r"\1ie neue Markise"),
    (r"\b([Ee])inen neuen Rollladen\b", r"\1ine neue Markise"),
    (r"\b([Ee])inem neuen Rollladen\b", r"\1iner neuen Markise"),
    (r"\b([Jj])edem Rollladen\b", r"\1eder Markise"),
    (r"\b([Dd])er jeweilige Rollladen\b", r"\1ie jeweilige Markise"),
    (r"\beinen festgefrorenen Rollladen\b", r"eine festgefrorene Markise"),
    (r"\bein vorhandener Rollladen\b", r"eine vorhandene Markise"),
    (r"\bkann ein Rollladen festfrieren\. Erreicht er sein\b", r"kann eine Markise festfrieren. Erreicht sie ihr"),
    (r"\bfährt die Automatik ihn neu\b", r"fährt die Automatik sie neu"),
    (r"\bNamen öffnet dessen Diagnose\b", r"Namen öffnet deren Diagnose"),
    (r"\bDer Rollladen schließt nie weiter als bis hierher\b", r"Die Markise fährt nie weiter als bis hierher ein"),
    (r"\bAuf und zu nach\b", r"Aus und ein nach"),
    (r"\bim Sommer bleibt abends offen\b", r"im Sommer bleibt die Markise abends ausgefahren"),
    (r"\babends länger offen\b", r"abends länger ausgefahren"),
    (r"\bGanz auf/zu\b", r"Ganz aus/ein"),
    (r"Öffnen bei offenem Fenster", r"Ausfahren bei offenem Fenster"),
    (r"An: Öffnen hebt", r"An: Ausfahren hebt"),
    (r"Taste „Auf“", r"Taste „Ausfahren“"),
    (r"Taste „Zu“", r"Taste „Einfahren“"),
    (r"„Zu“ und „Stopp“", r"„Einfahren“ und „Stopp“"),
    (r"„Auf“ hebt ihn auf, „Zu“ tut nichts", r"„Ausfahren“ hebt ihn auf, „Einfahren“ tut nichts"),
    (r"\bBei Türen kannst du dich aussperren\b", r"Offene Tür beachten"),
    (r", damit niemand ausgesperrt wird", r""),
    (r" – dann wird niemand ausgesperrt", r""),
    (r"Lüftungsspalt, (?=z\.)", r""),
    (r"auf eine niedrige Position und", r"aus und"),
    (r"Sonnenhöhe\. Fährt nie von selbst auf\.", r"Sonnenhöhe. Fährt nie von selbst ein."),
    (r"und fährt nie selbst auf\b", r"und fährt nie selbst ein"),
    (r"aufzufahren", r"auszufahren"),
    (r"\b([Kk])ein(?:en)? Rollladen\b", r"\1eine Markise"),
    (r"\b([Dd])ieses Rollladens?\b", r"\1ieser Markise"),
    (r"\b([Nn])eue[rn] Rollladen\b", r"\1eue Markise"),
    (r"\b([Nn])ächster Rollladen\b", r"\1ächste Markise"),
    (r"\b([Ww])elcher Rollladen\b", r"\1elche Markise"),
    (r"\b([Jj])eder Rollladen\b", r"\1ede Markise"),
    (r"\bdesselben Rollladens\b", r"derselben Markise"),
    (r"\bim Rollladen\b", r"bei der Markise"),
    (r"\bein festgefrorener Rollladen\b", r"eine festgefrorene Markise"),
    (r"\bder fahrende Rollladen\b", r"die fahrende Markise"),
    (r"\bden stehenden Rollladen\b", r"die stehende Markise"),
    (r"\b([Dd])er Rollladen\b", r"\1ie Markise"),
    (r"\b([Dd])en Rollladen\b", r"\1ie Markise"),
    (r"\b([Dd])em Rollladen\b", r"\1er Markise"),
    (r"\b([Dd])es Rollladens\b", r"\1er Markise"),
    (r"\b([Ee])in(?:en)? Rollladen\b", r"\1ine Markise"),
    (r"\b([Ee])ines Rollladens\b", r"\1iner Markise"),
    (r"\b([Ee])inem Rollladen\b", r"\1iner Markise"),
    (r"\b([Dd])iesem Rollladen\b", r"\1ieser Markise"),
    (r"\b([Dd])iese[nr] Rollladen\b", r"\1iese Markise"),
    (r"\bNeuen Rollladen\b", r"Neue Markise"),
    (r"\b([Zz])um Rollladen\b", r"\1ur Markise"),
    (r"\b([Aa])m Rollladen\b", r"\1n der Markise"),
    (r"\b([Bb])eim Rollladen\b", r"\1ei der Markise"),
    (r"\b([Vv])om Rollladen\b", r"\1on der Markise"),
    (r"\bRollladens?\b", r"Markise"),
    (r"\bbis ihn jemand von Hand öffnet\b", r"bis sie jemand von Hand ausfährt"),
    (r"\bso fährt er\b", r"so fährt sie"),
    (r"\bfährt er danach\b", r"fährt sie danach"),
    (r"\bdamit er nicht (ständig|ganz)\b", r"damit sie nicht \1"),
    (r"\bwenn er wieder steht\b", r"wenn sie wieder steht"),
    (r"\bangehalten, ist er\b", r"angehalten, ist sie"),
    (r"\bMarkise öffnet nie weiter als bis hierher\b", r"Markise fährt nie weiter als bis hierher aus"),
    (r"\bganz hochfährt\b", r"ganz ausfährt"),
    (r"\bzu festen Zeiten zu\b", r"zu festen Zeiten ein"),
    (r"\bmorgens wieder auf\b", r"morgens wieder aus"),
    (r"\baktiv auf\b", r"aktiv aus"),
    (r"\bnie von selbst auf\b", r"nie von selbst aus"),
    (r"\bTür zu –", r"Tür ein –"),
    (r"\bauf-, zu- und\b", r"aus-, ein- und"),
    (r"\bzu- und\b", r"ein- und"),
    (r"\bzu / auf\b", r"ein / aus"),
    (r"\bFahrzeit auf\b", r"Fahrzeit aus"),
    (r"\bFahrzeit zu\b", r"Fahrzeit ein"),
    (r"\bzu ab(?= \d)", r"Einfahren ab"),
    (r"\bauf ab(?= \d)", r"Ausfahren ab"),
    (r"^Markise auf$", r"Markise ausfahren"),
    (r"^Markise zu$", r"Markise einfahren"),
    (r"\bMarkise auf/zu\b", r"Markise aus/ein"),
    (r"\b(Tagen|Wochenende) zu\b", r"\1 eingefahren"),
    (r"\bMarkise bleibt abends offen\b", r"Markise bleibt abends ausgefahren"),
    (r"\b([Dd]urch|[Ee]in) Öffnen\b", r"\1 Ausfahren"),
    (r"Öffnen von Hand\b", r"Ausfahren von Hand"),
    (r"\bStandardposition öffnet\b", r"Standardposition gilt"),
    (r"\bwann er wieder aufhört\b", r"wann sie wieder aufhört"),
    (r"\bohne dass Shuttermind ihn\b", r"ohne dass Shuttermind sie"),
    (r"\bfährt er ganz\b", r"fährt sie ganz"),
    (r"\brückwirkend zu\b", r"rückwirkend ein"),
    (r"\bganz auf oder zu fahren\b", r"ganz aus- oder einfahren"),
    (r"\bbis ganz zu weitergefahren\b", r"bis ganz hinein weitergefahren"),
    (r"\bfährt( wieder)? ganz auf\b", r"fährt\1 ganz aus"),
    (r"\bfährt( wieder)? ganz zu\b", r"fährt\1 ganz ein"),
    (r"\b([Bb])leibt (die Markise )?zu\b", r"\1leibt \2eingefahren"),
    (r"\bzubleiben\b", r"eingefahren bleiben"),
    (r"\b([Ff]ährt(?: (?!auf\b|zu\b)[^ .,;]+){0,4}?) zu(?= und\b|[.,;)]|$)", r"\1 ein"),
    (r"zugefahr", r"eingefahr"),
    (r"Zugefahr", r"Eingefahr"),
    (r"aufgefahr", r"ausgefahr"),
    (r"Aufgefahr", r"Ausgefahr"),
    (r"zufahr(?!t)", r"einfahr"),
    (r"Zufahr(?!t)", r"Einfahr"),
    (r"auffahr(?!t)", r"ausfahr"),
    (r"Auffahr(?!t)", r"Ausfahr"),
    (r"zufährt", r"einfährt"),
    (r"auffährt", r"ausfährt"),
    (r"\bganz aus bzw\. zu\b", r"ganz aus bzw. ein"),
    (r"% offen\b", r"% ausgefahren"),
    (r"\bganz offen\b", r"ganz ausgefahren"),
    (r"\bganz zu\b", r"ganz eingefahren"),
    (r"\bganz auf\b", r"ganz ausgefahren"),
))
def _ab(muster_teil: str) -> int:
    return next(i for i, (muster, _) in enumerate(_REGELN) if muster_teil in muster.pattern)


# Jalousie: Die Fahrworte bleiben wie beim Rollladen, nur das Hauptwort wechselt. Es ist weiblich wie „Markise“,
# deshalb gelten dieselben Regeln zu Artikeln und Beugung.
_FUERWORT = ("festfrieren", "fährt die Automatik ihn", "so fährt er", "fährt er danach", "damit er nicht", "wenn er wieder steht", "angehalten, ist er", "wann er wieder aufhört", "ohne dass Shuttermind ihn", "fährt er ganz")  # „er/ihn“ wird „sie“, wie bei der Markise

_JALOUSIE = (
    (re.compile(r"\bbis ihn jemand von Hand öffnet\b"), "bis sie jemand von Hand öffnet"),
    (re.compile(r"\bbleibt er dort\b"), "bleibt sie dort"),
) + tuple(
    (muster, ersatz.replace("Markisen", "Jalousien").replace("Markise", "Jalousie"))
    for muster, ersatz in (
        *(r for r in _REGELN if any(teil in r[0].pattern for teil in _FUERWORT)),
        *(r for r in _REGELN if r[0].pattern in ("Rollladenkarte", r"\bRollladen-")),
        *_REGELN[_ab("en neuen Rollladen"):_ab("ein vorhandener Rollladen") + 1],
        *_REGELN[_ab("([Kk])ein"):_ab(r"\bRollladens?\b") + 1],  # danach folgen die Fahrworte
    )
)

# Beim Hitzeschutz beschattet die Markise durch Ausfahren: diese Liste läuft vor der allgemeinen
_HITZE = tuple((re.compile(muster), ersatz) for muster, ersatz in (
    (r"meist fast ganz zu \(z\.\sB\.\s5\s%\)", r"meist ganz ausgefahren (z. B. 100 %)"),
    (r"aufzufahren", r"einzufahren"),
    (r"zugefahr", r"ausgefahr"),
    (r"Zugefahr", r"Ausgefahr"),
    (r"zufahr(?!t)", r"ausfahr"),
    (r"Zufahr(?!t)", r"Ausfahr"),
    (r"zufährt", r"ausfährt"),
    (r"\bfährt der Rollladen zu\b", r"fährt die Markise aus"),
    (r"\bfährt nicht zu\b", r"fährt nicht aus"),
    (r"\b([Bb])leibt zu\b", r"\1leibt ausgefahren"),
))
_HITZE_ERKANNT = re.compile(r"Hitzeschutz(:| zufahr| zugefahr| entspannt)")
_KENNUNG = re.compile(r"\b[a-z_]+\.[a-z0-9_]+\b")


def jalousie_text(text: str, namen: Iterable[str | None] = ()) -> str:
    """``text`` für eine Jalousie; Entitäts-Kennungen und eigene Namen bleiben."""
    if ist_englisch():
        return englisch_text(text, "jalousie", namen)
    return _ersetze(text, namen, _JALOUSIE)


def markise_text(text: str, namen: Iterable[str | None] = (), hitze: bool = False) -> str:
    """``text`` für eine Markise; Entitäts-Kennungen und eigene Namen (``namen``) bleiben, wie sie sind.

    ``hitze``: der Text gehört zum Hitzeschutz (er wird auch am Wortlaut erkannt).
    """
    if ist_englisch():
        return englisch_text(text, "markise", namen, hitze)
    hitze = hitze or bool(_HITZE_ERKANNT.search(text))
    return _ersetze(text, namen, (*_HITZE, *_REGELN) if hitze else _REGELN)


def _ersetze(text: str, namen: Iterable[str | None], regeln, schutz=()) -> str:
    geschuetzt: list[str] = []

    def merke(treffer: re.Match) -> str:
        geschuetzt.append(treffer.group(0))
        return f"\x01{len(geschuetzt) - 1}\x01"

    text = _KENNUNG.sub(merke, text)
    for name in sorted({n for n in namen if isinstance(n, str) and n.strip()}, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", merke, text)
    for muster in schutz:
        text = muster.sub(merke, text)
    for muster, ersatz in regeln:
        text = muster.sub(ersatz, text)
    for i in reversed(range(len(geschuetzt))):
        text = text.replace(f"\x01{i}\x01", geschuetzt[i])
    return text


def gemeinsam_text(text: str, markisen: int, gesamt: int, namen: Iterable[str | None] = ()) -> str:
    """Überschriften, die alle meinen („alle Rollläden“): je nach Bestand auch oder nur die Markisen nennen."""
    if not markisen:
        return text
    namen = list(namen)
    if ist_englisch():
        if markisen == gesamt:
            return re.sub(r"(?i)\broller shutters\b", lambda t: _wie(t.group(0), "awnings"), markise_text(text, namen))
        return re.sub(r"(?i)\broller shutters\b(?! and awnings)", lambda t: t.group(0) + " and awnings", text)
    if markisen == gesamt:
        return re.sub(r"\bRollläden\b", "Markisen", markise_text(text, namen))
    return re.sub(r"\bRollläden\b(?! und Markisen)", "Rollläden und Markisen", text)

# --- Englisch -------------------------------------------------------------------------------------------------------
# Englisch kennt kein grammatisches Geschlecht: Hauptwort tauschen, aus „open/close“ wird „extend/retract“. Alles, was
# Fenster, Türen oder offene Angaben meint, wird vorher beiseitegelegt. Dieselben Listen stehen in Panel und Karten.
_EN_SCHUTZ = tuple(re.compile(muster, re.IGNORECASE) for muster in (
    r"opening/closing",
    r"\b(?:windows?|doors?|sensors?|contacts?|handles?)\b[^.;:,()]{0,25}?\bopen(?:ed|s)?\b",
    r"\bwindows?:? (?:is |are |counts as )?closed\b",
    r"\bopen(?:ed)?(?: or tilted)? (?:patio |balcony )?(?:windows?|doors?)\b",
    r"\btilted\b[^.;]{0,25}?\bopen\b",
    r"\bopen\b[^.;]{0,15}?\btilted\b",
    r"\b(?:reports?|means?) “(?:open|closed)”",
    r"\b(?:none|one) is open\b",
    r"\b(?:still|is set to) open\b|\bsomething is open\b",
    r"\bbehaviour is open\b",
    r"\bopen (?:the diagnostics|them\b|the integration)",
    r"\breopen\w*",
    r"\bclose the group\b",
    r"\bclose gear settings\b",
    r"\bstay open this long\b",
    r"\bContact \(closed / open\)",
    r"\bbehaviour open\b",
    r"\bopens its diagnostics\b",
    r"\broller shutter / awning\b",
    r"\broller shutter \(or awning\)",
    r"\broller shutter or awning\b",
    r"\bHandle \(closed / tilted / open\)",
))
_EN_REGELN = tuple((re.compile(muster, re.IGNORECASE), ersatz) for muster, ersatz in (
    (r"\ba roller shutter\b", r"an awning"),
    (r"\broller shutter\b(?!s)", r"awning"),
    (r"\b(movement|travel) time up\b", r"\1 time out"),
    (r"\b(movement|travel) time down\b", r"\1 time in"),
    (r"\bwall switch up\b", r"wall switch extend"),
    (r"\bwall switch down\b", r"wall switch retract"),
    (r"^up$", r"extend"),
    (r"^down$", r"retract"),
    (r"(?<=\bfully )open\b", r"extended"),
    (r"(?<= = )open\b", r"extended"),
    (r"(?<=% )open\b", r"extended"),
    (r"(?<=\bposition )open\b", r"extended"),
    (r"(?<=closed / )open\b", r"extended"),
    (r"(?<=\bwhat is )open\b", r"extended"),
    (r"\bkeep open\b", r"keep extended"),
    (r"\b(stays?|stayed|remains?) open\b", r"\1 extended"),
    (r"\bopen longer\b", r"extended longer"),
    (r"\bopened\b", r"extended"),
    (r"\bopening\b", r"extending"),
    (r"\bopens\b", r"extends"),
    (r"\bopen\b", r"extend"),
    (r"\bclosed\b", r"retracted"),
    (r"\bcloses\b", r"retracts"),
    (r"\bclosing\b", r"retracting"),
    (r"\bclose\b", r"retract"),
))
_EN_HITZE = tuple((re.compile(muster, re.IGNORECASE), ersatz) for muster, ersatz in (
    (r"\bstays? closed\b", r"stays extended"),
    (r"\bclosed\b", r"extended"),
    (r"\bcloses\b", r"extends"),
    (r"\bclosing\b", r"extending"),
    (r"\bclose\b", r"extend"),
))
_EN_JALOUSIE = tuple((re.compile(muster, re.IGNORECASE), ersatz) for muster, ersatz in (
    (r"\broller shutter\b(?!s)", r"venetian blind"),
))
_EN_HITZE_ERKANNT = re.compile(r"Heat protection(?::| closing| closed| relax)")


def _wie(vorbild: str, wort: str) -> str:
    """Großschreibung des ersetzten Worts übernehmen."""
    return wort[:1].upper() + wort[1:] if vorbild[:1].isupper() else wort


def englisch_text(text: str, art: str, namen: Iterable[str | None] = (), hitze: bool = False) -> str:
    """Englische Texte für „markise“ oder „jalousie“; Kennungen, eigene Namen und Fenster-Angaben bleiben."""
    if art == "jalousie":
        regeln = _EN_JALOUSIE
    else:
        hitze = hitze or bool(_EN_HITZE_ERKANNT.search(text))
        regeln = (*_EN_HITZE, *_EN_REGELN) if hitze else _EN_REGELN
    schutz = _EN_SCHUTZ if art == "markise" else ()
    return _ersetze(text, namen, tuple((m, lambda t, neu=neu: _wie(t.group(0), t.expand(neu))) for m, neu in regeln), schutz)

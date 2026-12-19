# Shuttermind – Handbuch

**Deutsch** · [English](HANDBUCH_EN.md) · [Seitenreferenz: jedes Feld erklärt](HANDBUCH_SEITEN.md)

Custom Integration für Home Assistant, die Rollläden nach Zeit, Sonne, Fensterzustand und weiteren Modi steuert.

**Funktionsumfang:** Zentrale + Rollläden als Unter-Einträge, Verwaltungs-Panel und Lovelace-Karten; Modi Manuell, Zeit, Sonderzeitraum, Schlummer, Grenze/Sperre, Hitzeschutz und Wetterschutz; Alarm-Eingänge; Gruppen mit gemeinsamen Regeln; Einrichtungsassistent; zentrale Wetterstation mit Werten, die je Rollladen überschrieben werden können; Probebetrieb; Sichern und Wiederherstellen.

<!-- inhalt -->
**Inhalt**

- [Einrichtung](#einrichtung)
- [Begriffe kurz erklärt](#begriffe-kurz-erklärt)
- [Das Panel im Überblick](#das-panel-im-überblick)
  - [Übersicht](#übersicht)
  - [Neuer Rollladen: der Einrichtungsassistent](#neuer-rollladen-der-einrichtungsassistent)
  - [Rollladen bearbeiten](#rollladen-bearbeiten)
  - [Die Modi](#die-modi)
  - [Gruppen](#gruppen)
  - [Einstellungen für alle Rollläden](#einstellungen-für-alle-rollläden)
  - [Sichern und Wiederherstellen](#sichern-und-wiederherstellen)
- [Entitäten je Rollladen](#entitäten-je-rollladen)
- [Jalousie/Raffstore (experimentell, nur in Beta-Versionen mit Expertenmodus und „Experimentelle Funktionen“)](#jalousieraffstore-experimentell-nur-in-beta-versionen-mit-expertenmodus-und-experimentelle-funktionen)
- [Sprache](#sprache)
- [Fahren](#fahren)
- [Karten (Lovelace)](#karten-lovelace)
- [Benachrichtigungen](#benachrichtigungen)
- [Protokoll, Diagnose und Reparaturen](#protokoll-diagnose-und-reparaturen)
- [Struktur](#struktur)
- [Wandschalter anlernen](#wandschalter-anlernen)
  - [Einstellungen je Taste](#einstellungen-je-taste)
- [Dienste (für eigene Automationen)](#dienste-für-eigene-automationen)
- [Ereignisse (für eigene Automationen)](#ereignisse-für-eigene-automationen)
<!-- /inhalt -->

## Einrichtung
1. Ordner `custom_components/shuttermind/` in `<HA-config>/custom_components/` kopieren, HA neu starten.
2. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Shuttermind* (legt die Zentrale an).
3. Rollläden verwaltest du im **Seitenleisten-Panel „Shuttermind“** (anlegen, bearbeiten, löschen: Kontakte, Fensterzustände, Fenster-Verhalten, Modi). „+ Rollladen“ öffnet den **Einrichtungsassistenten**: Er übernimmt einen vorhandenen Rollladen als Vorlage oder führt mit Fragen durch die Einrichtung; „Ohne Assistent“ zeigt das leere Formular. Auf der Integrationsseite von Home Assistant lassen sich Rollläden nicht anlegen oder ändern.
4. Jeder Rollladen startet im **Probebetrieb** (berechnet, fährt aber nicht). Schalter „Probebetrieb“ am Gerät ausschalten, um zu fahren.

**Ansicht** (Panel → ⚙ Einstellungen → Reiter „Allgemein“ → Karte „Darstellung“, dort auch die Zeit, nach der die Zahnrad-Einstellungen der Dashboard-Karten wieder zuklappen): Ohne **Expertenmodus** zeigt das Panel nur, was man zum Einrichten braucht; Feineinstellungen (z. B. Mindeständerung, Pausen zwischen Fahrten, Frost-Wiederholungen, Erkennung der Handbedienung, Symbole, „Modus festhalten“) sind ausgeblendet, gelten aber weiter und erscheinen markiert, sobald sie vom Standard abweichen. Ohne Expertenmodus weist ein Hinweis (🎓) im Reiter „Allgemein“ des Rollladens und in den Grundeinstellungen jedes Modus darauf hin, dass es ausgeblendete Feineinstellungen gibt und wo man sie einschaltet.

## Begriffe kurz erklärt

- **Entität:** Alles, was Home Assistant kennt und anzeigen oder schalten kann: ein Rollladen (`cover.…`), ein Sensor, ein Schalter, ein Licht. Überall, wo Shuttermind nach einer Entität fragt, tippst du den Namen ein und wählst einen Vorschlag.
- **Cover:** Home-Assistant-Wort für Rollladen, Jalousie oder Tor. Dein Rollladen ist eine „Cover“-Entität.
- **Probebetrieb:** Ein neuer Rollladen rechnet und zeigt an, fährt aber noch nicht. So kannst du alles prüfen, bevor etwas fährt. Beenden im Reiter „Allgemein“.
- **Testen (Reiter):** Dort prüfst du von Hand: Modus festhalten, Schlummermodus auslösen, Messfahrt. Das ist nicht der Probebetrieb.
- **Blaue und Goldene Stunde:** Dämmerungszeiten rund um Sonnenauf- und -untergang. Du brauchst sie nur, wenn du Zeiten an die Sonne koppeln willst; sonst reicht eine feste Uhrzeit.

## Das Panel im Überblick

Alle Bilder stammen aus Beispieldaten; die Namen („Büro“, „Bad“, „Wohnzimmer“, „Dachfenster“) sind erfunden.

**Jede Seite im Einzelnen:** Die [Seitenreferenz](HANDBUCH_SEITEN.md) zeigt zu jeder Seite und jedem Reiter, auch zu jedem Schritt des Einrichtungsassistenten, ein Bild je Bereich und darunter die Erklärung aller Felder. Dieses Kapitel gibt den Überblick.

### Übersicht

![Übersicht](bilder/panel-uebersicht.png)

Unter der Überschrift „Shuttermind“ steht klein die installierte Version, zum Beispiel „v1.1.0“.

Zwei Blöcke: **🏠 Rollläden** und **👥 Gruppen**, je mit Karten nach ABC. Jede Rollladenkarte zeigt den Zustand des Antriebs, die Modi als Kurzzeichen und das Etikett „Probebetrieb“, solange der Rollladen nur rechnet. Oben rechts öffnet **⚙ Einstellungen** die Einstellungen für alle Rollläden; „+ Rollladen“ und „+ Gruppe“ legen Neues an.

Oben erscheint ein gelbes Kästchen **„Noch zu tun“**, solange zur Einrichtung etwas fehlt (Außentemperatur, in Deutschland das Bundesland); „Jetzt einstellen“ springt in den passenden Reiter der Einstellungen. Fehlt bei einem Rollladen die **Messfahrt** (die Antriebswerte sind noch offen), steht das auf seiner Karte; ist es bekannt und der Rollladen noch im Probebetrieb, steht dort, dass der Probebetrieb ausgeschaltet werden kann. Den **Probebetrieb** beendest du mit dem Knopf „Probebetrieb beenden“ an der Rollladenkarte oder im Reiter „Allgemein“ des Rollladens; solange die Antriebswerte offen sind, bleibt der Knopf gesperrt. Bei ausgeschaltetem „Modus aktiv“ ist der ganze Modus ausgegraut (nur Name, „Modus aktiv“ und Entfernen bleiben bedienbar); ebenso die Position bei „Selbst auffahren (statt Standardposition)“, solange es aus ist. In den Plänen (Zeit, Schlummermodus), bei Wetterschutz-Auslösern und beim Spielschutz sind die Einstellungen **ausgegraut und gesperrt**, solange der Plan, Auslöser oder Schutz ausgeschaltet ist; man sieht trotzdem, was einzustellen wäre. Ebenso ausgegraut: die Tastenaktionen der Wandschalter, solange „Shuttermind fährt den Rollladen auf Tastendruck“ aus ist, sowie Anlässe und Ruhezeit der Benachrichtigungen, solange kein Dienst gewählt ist. Beim Zeit- und Schlummermodus übernimmt der Haken **„Wie im Winter-Plan“** im Sommer-Plan alle Einstellungen des Winter-Plans (auch spätere Änderungen); der Assistent fragt im Zeit-Schritt danach und warnt, wenn der Sommer-Plan aus ist.

### Neuer Rollladen: der Einrichtungsassistent

![Einrichtungsassistent](bilder/assistent.png)

„+ Rollladen“ fragt zuerst, womit du anfangen willst: mit **geführten Fragen** (Antrieb, Fenster, Modi – Schritt für Schritt), mit einer **Vorlage** („Wie Büro“: ein vorhandener Rollladen wird einmalig kopiert, spätere Änderungen dort wirken nicht auf den neuen) oder **ohne Assistent** mit dem leeren Formular.

### Rollladen bearbeiten

Oben stehen die Reiter *Allgemein*, *Fenster*, *Wandschalter*, *Modi*, *Testen* und *Diagnose*. „Speichern“ übernimmt alles; „Abbrechen“ verwirft die Änderungen.

**Allgemein**: Name, Anzeigename für die Karten, das Cover, die Standardposition (wohin der Rollladen fährt, wenn kein Modus etwas will), eine optionale **Sperre** (eine Entität, die das automatische Fahren stoppt) und die **Antriebswerte** (was der Antrieb meldet und kann; wird von der Messfahrt gefüllt, siehe „Fahren“).

![Reiter Allgemein](bilder/editor-allgemein.png)

**Fenster**: Hier legst du fest, welche Sensoren zum Rollladen gehören (Kontakt, Griff mit „gekippt“) und welche benannten **Fensterzustände** daraus entstehen („offen“, „gekippt“ …). Die Liste wird von oben nach unten geprüft, der erste Treffer gilt; trifft keiner zu, gilt „geschlossen“. Je Zustand stellst du ein, was passiert: feste Position, Mindestposition oder nichts. Jeder Modus kann das übernehmen („Standard“) oder etwas Eigenes festlegen. Die Wartezeit gegen Doppelmeldungen verhindert, dass kurzes Kippen sofort fährt; mit dem Haken unten gilt die Fenster-Einstellung auch bei ausgeschalteter Automatik.

![Reiter Fenster](bilder/editor-fenster.png)

**Wandschalter**: siehe „Wandschalter anlernen“ weiter unten.

![Reiter Wandschalter](bilder/editor-wandschalter.png)

**Modi**: siehe nächster Abschnitt.

**Testen**: Die **Messfahrt** (siehe „Fahren“) und die **Vorschau** („Was gilt zu einer anderen Uhrzeit?“: es wird nur gerechnet, nichts gefahren und nichts gespeichert). Der Rollladen muss vorher gespeichert sein.

![Reiter Testen](bilder/editor-testen.png)

**Diagnose**: Auffälligkeiten, beteiligte Entitäten und der innere Zustand des Rollladens (siehe „Protokoll, Diagnose und Reparaturen“).

### Die Modi

Jeder Rollladen hat eine **Liste von Modi**. Die Reihenfolge ist die Priorität: Wollen mehrere gleichzeitig etwas, gewinnt der oberste. Wollen alle nichts (oder pausieren sie wegen eines offenen Fensters), gilt die Standardposition. Grenzen/Sperren wirken zusätzlich als Mindest- und Höchstgrenze. Mit ▲ und ▼ änderst du die Reihenfolge, „Bearbeiten“ öffnet den Modus. Jeder Modus hat einen **Schalter** am Gerät, ist ein Modus nicht aktiv, ist er ausgeblendet und wird nicht ausgewertet. Unter der Liste fügen Kacheln einen Modus hinzu; mit der Maus auf einer Kachel steht mehr dazu.

![Reiter Modi: Reihenfolge und Zusammenfassungen](bilder/editor-modi.png)

Zu jedem Modus gehört außerdem „Verhalten bei offenem Fenster“ (je Fensterzustand: Standard, nichts ändern, feste Position, Mindestposition …) und der Schalter „In der Karte immer sichtbar“ (sonst liegt die Kachel hinter dem Zahnrad der Karte).

| Modus | Was er tut |
|---|---|
| 🕒 **Zeit** | Fährt abends zu und morgens wieder auf – nach Sonnenstand oder Uhrzeit, getrennt für Winter und Sommer, am Wochenende auf Wunsch später. Die Jahreszeit wählst du fest oder lässt sie automatisch bestimmen (lange Tage = Sommer, kurze = Winter, dazwischen die 7-Tage-Durchschnittstemperatur; Schwellen unter „Einstellungen für alle Rollläden“). Es gibt außerdem eine **Alternative Position** unter einer Bedingung. |
| 📅 **Sonderzeitraum** | Gilt nur in einem festen Zeitraum (z. B. ab 1. Advent bis Heilige Drei Könige, auch jährlich wiederkehrend) mit eigenem Zeitfenster und eigener Position, etwa abends länger offen halten. |
| ✋ **Manuell** | Erkennt Bedienung von Hand (Raum-Cover, Wandschalter, App) und pausiert dann die Automatik – bis zu einem Sonnen-Zeitpunkt, spätestens nach einigen Stunden. Dazu gehören auch der **Spielschutz** (eine Sperre der Bedienung, sichtbar als „Bedienung gesperrt bis“) und die **Wandschalter**. |
| 🧸 **Schlummermodus** | Fährt zu festen Zeiten zu und bleibt zu, bis jemand ihn aufhebt – durch Öffnen von Hand, per Schalter, Reset oder automatisch zu einer Uhrzeit (z. B. Kinderzimmer). |
| 🚧 **Grenze/Sperre** | Hält eine feste Position (z. B. Mittagsschlaf), begrenzt den Rollladen auf einen Bereich mit Mindest- und/oder Höchstposition (z. B. Katzenschutz) oder sperrt automatische Fahrten (z. B. bei Frost) – per Schalter, optional nur, wenn eine Bedingung erfüllt ist. |
| ☀️ **Hitzeschutz** | Fährt bei starker Sonne und Hitze auf eine niedrige Position und entspannt, wenn es wieder dunkler wird – nach der Klarheit des Himmels (Helligkeit im Verhältnis zum Klarhimmel-Wert) und der Sonnenhöhe, auch mit Vordächern und Horizont. Fährt nie von selbst auf. |
| 🌪️ **Wetterschutz** | Fährt bei Sturm, Regen, Gewitter oder Hagel auf eine je Auslöser eingestellte Position – mit Freigabe-Schwellen und Ruhezeiten, damit nichts hin- und herfährt. Stelle ihn in der Liste weit nach oben. Die Auslöser kommen von Warnmeldungen (z. B. den NINA-Sensoren) oder eigenen Sensoren. |

Die Einstellungen sind je Modus in Reiter unterteilt, hier die Beispiele Zeit, Hitzeschutz, Grenze/Sperre, Schlummermodus und Wetterschutz:

![Modus Zeit](bilder/modus-zeit.png)

![Modus Hitzeschutz](bilder/modus-hitzeschutz.png)

![Modus Grenze/Sperre](bilder/modus-begrenzer.png)

**Grenze/Sperre mit Bedingung (z. B. Einbruchschutz):** Mit einer Bedingung auf eine oder mehrere Entitäten (Schalter, Sensor, Zahl, Text) fährt der Rollladen nur dann auf eine feste Position oder wird nur dann begrenzt. Beispiel: Art „Feste Position“ 0 %, Bedingung auf eine beliebige Entität, z. B. ein abgeschlossenes Türschloss, dazu mit UND „Licht aus“ oder „niemand zu Hause“. „Erst nach“ (z. B. 2 Minuten) verhindert, dass ein versehentliches Abschließen sofort fährt. Steht die Grenze/Sperre in der Modus-Liste über dem Zeit-Modus, fährt sie schon vor der regulären Schließzeit zu; endet die Bedingung, entscheiden die anderen Modi wieder neu, und Verpasstes wird so nachgeholt. Mit der Art „Grenze“ lässt sich ebenso begrenzen, z. B. nie ganz zu, solange eine Entität an ist.

![Modus Schlummermodus](bilder/modus-schlummer.png)

![Modus Wetterschutz](bilder/modus-wetterschutz.png)

### Gruppen

![Gruppe bearbeiten](bilder/gruppe.png)

Eine Gruppe fasst Rollläden zusammen (ein Rollladen darf in mehreren Gruppen sein). Im Editor gibt es die Reiter *Gruppe* (Name, **versetztes Fahren** zwischen den Fahrten, Mitglieder), *Modi* (gemeinsame Regeln: Grenze/Sperre, Zeit, Schlummer; je Regel „Gilt für“) und *Reihenfolge* (je Rollladen alle Modi als Kärtchen, links gewinnt). Bedient wird die Gruppe über die Gruppenkarte im Dashboard; Details stehen unter „Fahren“.

**Wie Gruppenregeln und eigene Modi zusammenspielen:** Eine Gruppenregel ersetzt nicht die Modi des Rollladens. Sie erscheint im Reiter „Modi“ jedes Mitglieds als violette Zeile zwischen dessen eigenen Modi. Es gilt, was der oberste Modus will, der überhaupt etwas will; die Reihenfolge ist die Priorität. Hat ein Rollladen zusätzlich einen eigenen Modus derselben Art (z. B. einen eigenen Zeit-Modus neben der Gruppen-Zeit), laufen beide, und die Reihenfolge entscheidet; der Editor warnt dann. Geändert wird die Regel selbst in der Gruppe und wirkt dort für alle Mitglieder. Für einen einzelnen Rollladen gibt es „gilt hier“ (abschalten), Anpassungen (z. B. andere Position oder verschobene Zeiten) oder „Als eigenen Modus übernehmen“ (Kopie, die danach unabhängig ist).

### Einstellungen für alle Rollläden

Über **⚙ Einstellungen** in der Übersicht. Reiter:

- **Allgemein**: Standort (Land, Bundesland für Feiertage), Jahreszeit-Schwellen, **Darstellung** (Expertenmodus; Zeit, nach der die Zahnrad-Einstellungen der Karten zuklappen).
- **Wetter**: die zentrale **Wetterstation** (Außentemperatur, Lux-Sensor, Sensoren für Hagel, Wind, Regen und Gewitter, Warnsensoren wie die NINA-Warnungen), deren Werte jeder Rollladen im Modus überschreiben kann, und die **Wetterschutz-Schwellen** (ab wann Sturm, Gewitter und Regen gelten und wie lange gewartet wird).
- **Fahrbefehle**: Abstand zwischen Rollläden, Position prüfen nach …, Wiederholungen, Frostgrenze.
- **Alarme & Meldungen**: Alarm-Eingänge (z. B. bei Rauch auffahren) und Benachrichtigungen.
- **Protokoll** und **Diagnose**: siehe „Protokoll, Diagnose und Reparaturen“.
- **Sichern**: Einstellungen und Rollläden als Datei sichern und wiederherstellen.

![Einstellungen: Allgemein](bilder/einstellungen.png)

![Einstellungen: Wetter](bilder/einstellungen-wetter.png)

![Einstellungen: Fahrbefehle](bilder/einstellungen-fahrbefehle.png)

![Einstellungen: Alarme und Meldungen](bilder/einstellungen-meldungen.png)

### Sichern und Wiederherstellen

![Sichern und Wiederherstellen](bilder/einstellungen-sichern.png)

Die Sicherung enthält die Einstellungen für alle Rollläden und alle Rollläden mit ihren Modi, nicht den laufenden Zustand (Pausen, Schlummermodus, Protokolle). Beim Wiederherstellen siehst du zuerst eine **Vorschau**; geändert wird erst nach dem Bestätigen. Du wählst, was zurückkommt, und ordnest bei einer Sicherung von einem anderen System die **Entitäten** neu zu. Wiederhergestellte Rollläden starten im Probebetrieb. „Letztes Wiederherstellen rückgängig“ stellt den Stand davor wieder her.

## Entitäten je Rollladen
- Schalter *Automatik*, *Probebetrieb* und je aktiviertem Modus einen Schalter; Knopf *Zurücksetzen*.
- Raum-Cover: steuert den Rollladen über Shuttermind (Bedienung zählt als Handbedienung, Grenzen gelten).
- Bei Manuell: Sensor *Manuell bis*, Knopf *Manuelle Pause beenden* (gibt auch Zeit- und Schlummermodus wieder frei); mit Spielschutz zusätzlich Sensor *Bedienung gesperrt bis* und Knopf *Bedienungssperre aufheben*.
- Bei Schlummermodus: Sensor *Schlummermodus-Zustand* (mit Protokoll) und Knopf *Schlummermodus aufheben*.
- Bei Hitzeschutz: Sensor *Hitzeschutz* (Zustand, Entscheidungswerte, Protokoll).
- Bei Wetterschutz: Knopf *Wetterschutz aufheben* (wirkt bis zur Entwarnung des gerade aktiven Ereignisses).
- Sensoren *Status* (mit Entscheidungsspur als Attribute), *Aktiver Modus*, *Fensterzustand*, *Nächste Änderung*, *Jahreszeit*, *Messfahrt*, *Protokoll*.
- Feste Werte sind englische Schlüssel (in Automationen so abfragen) und werden in der Sprache des Benutzers angezeigt: *Jahreszeit* `summer`/`winter`, *Schlummermodus-Zustand* `set`/`clear`, *Hitzeschutz* `closed`, `waiting_to_close`, `relaxing_soon`, `ready`, `night`, `no_sun`, `shaded`, `sun_too_low`, `outside_hours`, `no_data`, *Messfahrt* `ready`, `running`, `done`, `error`, `aborted`, `waiting_for_manual`, `waiting_for_arrival`, *Manuelle Pause endet* `sun_event`/`next_move`, *Test: Modus festhalten* `off` oder der Modusname, *Aktiver Modus* die Modus-Kennung oder `default`.

Am Gerät „Shuttermind“ (Zentrale): Hauptschalter, „Alle Rollläden zurücksetzen“ und – sobald Warnsensoren eingetragen sind – je Warnart ein Binärsensor *Warnung …* (Sturm, Gewitter, Hagel, Starkregen, Frost, Glätte, Schnee, Hitze, UV). Er ist „an“, solange eine Warnung mit einem Stichwort dieser Art anliegt; nutzbar als Bedingung einer Grenze/Sperre (z. B. bei Glätte nicht zufahren) und in eigenen Automationen. Gruppen bekommen Sammelknöpfe und -schalter.

## Jalousie/Raffstore (experimentell, nur in Beta-Versionen mit Expertenmodus und „Experimentelle Funktionen“)
Anlegen über „+ Jalousie“; der Typ ist danach nicht änderbar, Gruppen mischen keine Typen. Es gibt zwei Werte: die **Höhe** wie beim Rollladen (100 % = ganz oben) und die **Lamellen** wie in Home Assistant (0 % = geschlossen, 100 % = offen).
- Eigene Lamellen-Felder gibt es bei Zeit-Modus, Hitzeschutz, Schlummermodus, Sonderzeitraum, fester Position der Grenze/Sperre, „Feste Position“ beim Fenster und je Alarm. Überall sonst, auch bei leerem Feld, gilt die Einstellung der Jalousie unter „Allgemein“: „Standardwert nehmen“ (Vorgabe, Standardwert 0 %) oder „Lamellen so lassen“.
- Reihenfolge: erst die Höhe, dann die Lamellen. Ganz oben (100 %) wird nichts gestellt. Jeder Wert wird einmal gesendet; von Hand verstellte Lamellen bleiben, bis sich die Entscheidung ändert.
- Bietet der Antrieb in Home Assistant keine Lamellen-Verstellung (`cover.set_cover_tilt_position`), steht ein Hinweis am Rollladen. Bei „invertiert“ wird nur die Höhe umgedreht, nicht die Lamellen.
- **Außen oder innen** wird beim Anlegen gefragt. **Außen (Raffstore)** geht der Wetterschutz allem vor wie bei der Markise, auch bei Sensorausfall, und fährt **ganz hoch**; jeder Auslöser muss auf 100 % stehen, Herunterfahren von Hand wird währenddessen abgelehnt, ein Alarm weicht ihm. Innen gilt er wie beim Rollladen.
- **Von Hand verstellte Lamellen** zählen als Handbedienung und starten die manuelle Pause: bei „Rückmeldungen“ über die gemeldete Lamellen-Stellung, bei „Befehlen“ über die Lamellen-Dienste am Cover. Ein haltender Schlummermodus bleibt dabei bestehen.
- **Nachprüfen:** Meldet der Antrieb die Lamellen-Stellung, prüft Shuttermind sie nach (Zeit und Anzahl wie bei der Fahrtkontrolle) und meldet, wenn sie nicht ankommen.
- **Bedienung**: Das Raum-Cover hat die Lamellen-Funktionen von Home Assistant, die Einzel-Karte zeigt die Stellung und einen Lamellen-Regler. Verstellen gilt als Handbedienung. Wie ein Fahrbefehl wird es abgelehnt, solange der Wettervorrang wirkt oder ein Modus über „Manuell“ die Position festhält. In Panel, Karte, Protokoll und Meldungen heißt es „Jalousie“.
- **Noch nicht gebaut:** Messfahrt für die Lamellen, Lamellen in Gruppen- und Verwaltungs-Karte. Gemeinsame Seiten mit Rollläden sagen nur „Rollläden“. Mit keinem echten Gerät erprobt.

## Sprache

Dashboard-Karten und Panel richten sich nach der Sprache im Benutzerprofil von Home Assistant: Deutsch bei deutscher Sprache, sonst Englisch. Texte aus der Steuerung selbst richten sich nach der Systemsprache von Home Assistant; Status, Begründungen, Protokoll, Logbuch, Benachrichtigungen, Hinweise, Diagnose, Messfahrt und Fehlermeldungen gibt es auf Englisch (schon geschriebene Protokolleinträge bleiben, wie sie sind). Auch die Entitätsnamen folgen der Systemsprache (bestehende Entitäts-IDs bleiben). Auch die Namen und Beschreibungen der Dienste (Entwicklerwerkzeuge) gibt es auf Deutsch und Englisch.

## Fahren
- **Wie wird dieser Rollladen bedient?** (je Rollladen, bestimmt, woran Shuttermind Handbedienung erkennt): „Nur über Home Assistant“ (der Rollladen wird nur über Karten, Gruppen, Wandschalter, Automationen und Home Assistant gesteuert; nur Befehle dort zählen als Handbedienung; im Zweifel diese Einstellung, auch für Antriebe, die falsche oder späte Positionen melden, z. B. Velux über KLF200) oder „Auch am Antrieb selbst“ (der Rollladen hat eigene Bedienmöglichkeiten wie Funkfernbedienung, Taster am Motor oder Hersteller-App; jede Bewegung ohne Befehl von Shuttermind zählt als Handbedienung). Bestehende Einstellungen bleiben erhalten, nur die Beschriftung ist neu (früher „Handbedienung erkennen an“: „Befehlen in Home Assistant“ bzw. „Rückmeldungen des Antriebs“).
- **Fahrtkontrolle:** Nach jedem Befehl prüft Shuttermind die Position und wiederholt den Befehl (Anzahl und Prüfzeit unter „Einstellungen für alle Rollläden“); bei Frost ohne sofortige Wiederholung, mit Hinweis „gestoppt (Frost, Hindernis oder von Hand angehalten)“ und Versuchen nach wachsenden Pausen. **Stopp-Probe:** Bleibt ein Rollladen, der auch am Antrieb bedient wird („Auch am Antrieb selbst“, mit Positionsmeldung), vor seinem Ziel stehen, fährt Shuttermind ein kleines Stück weiter (Schritt unter „Einstellungen für alle Rollläden“, Expertenmodus, Standard 5 %, 0 = aus). Folgt der Rollladen mindestens zur Hälfte, war er nur von Hand angehalten: Shuttermind fährt zurück an die Stopp-Position, wiederholt nichts und pausiert wie bei jeder Handbedienung. Kommt er nicht weiter, ist es ein Hindernis oder Frost, und der Ablauf mit Wiederholungen (bei Frost mit den Pausen) läuft wie bisher; die Meldung lautet dann „vermutlich festgefroren oder blockiert“. Die Probe läuft auch bei Frost, höchstens einmal je Befehl, nicht im Probebetrieb und nicht bei Alarm oder Wetterschutz. Wurde der Rollladen während der Probe erneut bedient, gilt das als Handbedienung, ohne Rückfahrt. Fahrten, die ihr Ziel nicht erreichen, merkt sie mit Außentemperatur. Sie übersteht Speichern und Neustart, schickt keinen Befehl mehr, den die Automatik inzwischen nicht mehr will, und endet bei Handbedienung.
- **Verzögerung der Rückmeldung:** Für Antriebe, deren Position nur in Abständen abgefragt wird (z. B. FRITZ!Box alle 30 Sekunden), unter „Antriebswerte“. Meldungen gehören dann so viel länger zur eigenen Fahrt (statt als Handbedienung zu gelten), und die Fahrtkontrolle prüft entsprechend später. Bei FRITZ!Box-Covers schlägt das Panel beim Wählen des Covers 30 Sekunden vor.
- **Antriebswerte** („Meldet öffnet/schließt“, „Position anfahrbar“, „Stopp möglich“, „Art der Bedienung“) sind bei einem neuen Rollladen leer und wird mit der Messfahrt gefüllt. Solange etwas offen ist, lässt sich der Probebetrieb nicht ausschalten. Beim Wechsel des Covers leert „Antriebswerte leeren“ alles, was zum alten Antrieb gehörte (außer „invertiert“). Ohne „öffnet/schließt“ sind Fahrzeiten und Verzögerung der Rückmeldung Pflicht, ohne „Position anfahrbar“ sind Zwischenwerte nicht erlaubt.
- **Messfahrt** (Panel, Reiter „Testen“): Oben wählt man, was gemessen wird: *Komplett*, *Nur Fahrzeiten* (1–5 Durchläufe ganz zu und auf mit Pause gegen Überhitzung; die Ankunft meldet der Antrieb oder man bestätigt sie per Stoppuhr, gut für FRITZ!Box; vorgeschlagen wird die längste Zeit plus Puffer), *Nur Stopp und Position*, *Nur Handbedienung* oder *Nur Sprünge beobachten*; vorgeschlagen wird nur, was gemessen wurde. „Fahrzeiten zurücksetzen“ steht ebenfalls dort. Komplett: Der Rollladen fährt ganz zu, ganz auf, wird beim Zufahren angehalten (Stopp-Test), fährt wenn möglich auf 50 % und wird danach eine Weile beobachtet; jede Meldung des Antriebs wird mit Zeit aufgezeichnet. Auf Wunsch kommt ein Schritt „von Hand“ dazu (zeigt, ob Handbedienung gemeldet wird); ohne Bedienung am Rollladen wählt man „Keine Bedienung am Rollladen“ und bekommt „Befehlen in Home Assistant“ vorgeschlagen und ein anderes Cover derselben Plattform fährt kurz hin und zurück (zeigt falsche Sprünge, wie bei Velux an der KLF200). Ergebnis sind Vorschläge für „Meldet öffnet/schließt“, Verzögerung der Rückmeldung, Fahrzeiten (ohne Fahrstatus aus den Zwischenmeldungen hochgerechnet), „Position anfahrbar“, „Stopp möglich“ und „Handbedienung erkennen an“; übernommen wird nur, was man auswählt. Darunter stehen die zuletzt nicht angekommenen Fahrten mit Außentemperatur. Während des Tests zeigt das Panel eine Schrittleiste, wie lange der Schritt schon läuft, bei fester Dauer einen Countdown und die letzte Meldung des Covers; in der Rollladen-Liste steht „🔧 Test läuft“.
- **Positionssprünge ohne Befehl:** Meldet ein Antrieb ohne Befehl eine andere Position und springt kurz darauf zurück, zählt Shuttermind das. Ab 2 Sprüngen in 7 Tagen (einstellbar unter „Einstellungen für alle Rollläden“) empfiehlt ein Plausibilitätshinweis „Handbedienung erkennen an: Befehlen in Home Assistant“.
- **Motorschutz:** Höchstens so viel Fahrzeit je Stunde lässt die Automatik zu (Vorgabe 10 Minuten, 0 = aus), danach wartet sie. Von Hand, Wetterschutz, Alarm und Öffnen bei offenem Fenster werden nie gebremst. Mitgezählt werden alle Befehle über Home Assistant und, bei „Handbedienung erkennen an: Rückmeldungen“, auch Fahrten mit Fernbedienung oder Schalter direkt am Antrieb (nach der gemeldeten Strecke).
- **Gruppen-Editor in drei Reitern:** „👥 Gruppe“ (Name, versetztes Fahren, Mitglieder), „🚧 Regeln“ (gemeinsame Grenze/Sperre; je Regel „Gilt für“ mit einem Chip je Rollladen, zugeklappt „gilt für 2 von 3“) und „☰ Reihenfolge“ (je Rollladen alle Modi als Kärtchen, links gewinnt: violett Gruppenregeln, blau eigene Modi, grau aus; ziehen oder antippen und ◀ ▶, „für diesen Rollladen aus“). Was dort am Rollladen geändert wird, speichert „Speichern“ der Gruppe mit; wurde der Rollladen inzwischen anderswo gespeichert, meldet das Panel das und überschreibt nichts.
- **Zeit- und Schlummermodus in der Gruppe:** Im Gruppen-Editor unter „🧩 Modi“ neben Grenzen/Sperren auch „+ Zeit“ und „+ Schlummer“. Jeder Rollladen bekommt den Modus mit eigenem Schalter und eigenem Zustand (Zustand je Rollladen). Bei offenem Fenster gilt ein Verhalten für alle Fensterzustände („Standard“ = was der Rollladen im Reiter Fenster eingestellt hat). Beim Rollladen unter Modi → „Anpassen“: Position zu, Position auf (nur Zeit) und Zeitpunkte verschieben (±720 Min.), leer = wie in der Gruppe; „Als eigenen Modus übernehmen“ kopiert ihn samt Anpassungen als unabhängigen eigenen Modus „… (eigen)“. „Zeitpunkte verschieben“ wirkt auf Zeitpunkte nach Sonne oder Uhrzeit (zusammen mit dem Versatz der Gruppe höchstens ±720 Min.), nicht auf Helligkeit und das Ende des Schlummermodus. Die Karten der Übersicht zeigen die Modi aus Gruppen violett, in der Reihenfolge der Priorität; die Plausibilitätshinweise prüfen sie mit. In der Dashboard-Karte des Rollladens sind Gruppenmodi violett umrandet und nennen ihre Gruppe (👥 Name); die Kachel schaltet nur diesen Rollladen, alle Mitglieder zusammen schaltet die Gruppenkarte. Auch dort hat ein Modus aus der Gruppe eine eigene, violett umrandete Kachel; gleichnamige eigene Modi der Rollläden haben eine getrennte Kachel („x von y ein“). Der Sammelschalter eines Gruppenmodus heißt intern `modus_g_<gruppe>_<regel>` und bleibt beim Umbenennen der Regel erhalten; ein Sammelschalter aus der Zeit vor 0.74 zieht beim Start auf diese Kennung um (Entitäts-ID bleibt), und alte Einträge unter „Modus-Kacheln ausblenden“ gelten weiter. Die Gruppenkarte zeigt nur Modi ihrer eigenen Gruppe, auch wenn ein Mitglied noch in einer anderen Gruppe ist. Wird eine Gruppe gelöscht oder ein Rollladen aus ihr genommen, bleiben Regeln anderer Gruppen beim Rollladen an ihrem Platz. Hat ein Rollladen schon einen gleichartigen eigenen Modus, gelten beide (die Reihenfolge entscheidet); das Panel weist darauf hin.
- **Gruppenregeln beim Rollladen:** Im Reiter Modi stehen die Regeln seiner Gruppen einzeln in der Liste (violett, „👥 Gruppenname“), frei verschiebbar mit ▲▼, mit „gilt hier“ und „In der Gruppe bearbeiten“. Eine Sperre wirkt unabhängig vom Platz.
- **Reihenfolge in Gruppen:** Im Gruppen-Editor lassen sich die Mitglieder am Griff ⠿ ziehen oder mit ▲▼ verschieben. Gruppentasten fahren in dieser Reihenfolge, die Automatik ebenfalls, sobald versetztes Fahren eingestellt ist: Die versetztes Fahren sammelt eine Sekunde lang, wer fahren will, und vergibt die Plätze dann nach der Reihenfolge der Gruppe.
- **Pause zwischen Fahrten** (Vorgabe 5 s, je Modus änderbar) und **Abstand zwischen Rollläden** (für Funkempfänger, die gleichzeitige Befehle verschlucken).

## Karten (Lovelace)

Nach der Installation erscheinen in der Kartenauswahl drei Karten (die Datei wird automatisch für alle Benutzer geladen, es muss keine Ressource eingetragen werden):

- **Shuttermind – Rollladen** (`custom:shuttermind-card`): ein Rollladen mit Cover-Steuerung (Raum-Cover), Statustext, Nächste Änderung, manueller Pause, Spielschutz-Sperre, Fensterzustand und Kacheln für Automatik, Probebetrieb, Modi und Zurücksetzen. Die Kacheln liegen hinter dem Zahnrad; einzelne Modi lassen sich je Rollladen „immer sichtbar“ schalten (Panel, Grundeinstellungen des Modus). Solange der Wetterschutz wirkt, zeigt die Karte ihn mit einem Knopf „Aufheben“ (bis zur Entwarnung).
- **Shuttermind – Gruppe** (`custom:shuttermind-group-card`): Auf/Stopp/Zu für alle Mitglieder, Hinweise mit Knopf zum Aufheben (Pause, Bediensperre, Schlummermodus), Sammelschalter der Modi und eine Liste der Rollläden. Im Editor wählst du immer sichtbare Rollläden und ab wie vielen weiteren die Liste zuklappt (Vorgabe 4, 0 = nie).
- **Shuttermind – Verwaltung** (`custom:shuttermind-admin-card`): Hauptschalter, „Alle zurücksetzen“ und eine Liste aller Rollläden mit Schaltern.

![Karte „Rollladen“ mit manueller Pause und Bediensperre](bilder/karte-kinderzimmer.png)

![Karte „Verwaltung“](bilder/karte-verwaltung.png)

Im Editor schaltest du je Bereich nur ein oder aus, **ob er angezeigt wird**. Wer die Karte sehen darf, regelst du wie bei jeder Karte in Home Assistant über den Reiter „Sichtbarkeit“ (je Benutzer). Wer zum Beispiel keine Cover-Steuerung sehen soll, bekommt eine zweite Karte ohne diesen Bereich. Die Entitäten finden die Karten selbst über die Attribute `shuttermind_cover` und `shuttermind_role`.

**Kartenschlüssel (englisch):** In YAML und im Dashboard-Speicher stehen die Kartentypen `shuttermind-card`, `shuttermind-group-card`, `shuttermind-admin-card` und die Schlüssel `cover`, `group`, `title`, `collapse`, `position_slider` (`off`/`toggle`/`below`), `confirm_reset` (`dialog`/`tap`/`both`/`no`), `hide_modes`, `pinned_covers`, `collapse_list_from`, `only_covers`, `list_status`, `list_automation`, `list_test_mode`, `list_reset`, `list_test` sowie `show_<bereich>` (`show_status`, `show_next_change`, `show_manual_pause`, `show_play_protection`, `show_slumber_latch`, `show_weather_protection`, `show_heat_skip`, `show_window`, `show_automation`, `show_test_mode`, `show_modes`, `show_pause_kind`, `show_reset`, `show_test`, `show_master_switch`, `show_reset_all`, `show_list`, `show_cover`). **Bestehende Karten mit den alten deutschen Namen (`custom:shuttermind-karte`, `rollladen`, `gruppe`, `titel` …) laufen unverändert weiter**; der Karten-Editor schreibt beim nächsten Speichern die englischen Schlüssel. Ein Umschreiben der Dashboards ist deshalb nicht nötig.

Je Rollladen gibt es einen optionalen **Anzeigenamen** für die Karten; ein Titel im Karten-Editor hat Vorrang.

## Benachrichtigungen

Unter „Einstellungen für alle Rollläden“ → *Benachrichtigungen*: einen oder mehrere Benachrichtigungsdienste von Home Assistant wählen (z. B. Companion-App, Pushover) und festlegen, wann eine Nachricht kommt: Fahrt fehlgeschlagen, Wetterschutz, Alarm, Motorschutz, Sensor ausgefallen, neuer Hinweis zu den Einstellungen. In der Ruhezeit (Vorgabe 22–7 Uhr) wird gesammelt und am Ende geschickt, nur der Alarm kommt sofort. Dieselbe Meldung kommt höchstens einmal pro Stunde; Meldungen mehrerer Rollläden zur selben Zeit kommen als eine Nachricht. Mit „Probenachricht schicken“ lässt sich die Einrichtung prüfen.

## Protokoll, Diagnose und Reparaturen

- **Protokoll:** Alles, was die Rollläden tun und erkennen, steht im Panel unter ⚙ Einstellungen → Reiter „📜 Protokoll“: Zeitraum (heute, gestern, 7 oder 30 Tage, von–bis), Filter nach Rollladen, Suche, CSV-Download. Gespeichert wird eine Datei je Tag in `config/shuttermind_protokoll/` (Standard 30 Tage, einstellbar im selben Reiter). Der Sensor *Protokoll* je Rollladen zeigt die letzten 20 Einträge (im Panel: Rollladen → Reiter „🩺 Diagnose“).
- **Hilfetexte:** Im Expertenmodus zeigen lange Hilfetexte nur den ersten Satz; „?“ klappt den Rest auf. Ohne Expertenmodus stehen sie ganz da.
- **Wetterschutz-Hinweis:** Hat ein Rollladen keinen Modus „Wetterschutz“, weist der Reiter „Allgemein“ darauf hin. Ob er nötig ist, entscheidest du (manche Antriebe haben selbst einen Windschutz).

- **Markise (experimentell):** In der Übersicht über „+ Markise“ anlegen (nur in Beta-Versionen; in den Einstellungen Expertenmodus und „Experimentelle Funktionen“ einschalten). Der Behang steht damit fest; Rollladen und Markise lassen sich nicht ineinander umstellen, und die Übersicht zeigt beide in eigenen Blöcken. Beim Wetterschutz muss jeder Auslöser auf 0 % (eingefahren) stehen. Solange er wirkt, geht er allen Modi, der Handbedienung, Grenzen/Sperren, Sperren und der Fenster-Einstellung vor (nicht dem Alarm, dem Hauptschalter, der Sperr-Entität, dem Probebetrieb, „Wetterschutz aufheben“ und dem Ausschalten des Modus). Ausfahren und Stopp am Wandschalter wirken solange nicht, „Stopp“ in der Karte bleibt möglich; ist der NINA-Überschrift-Sensor deaktiviert, weist das Panel darauf hin, dass eine Warnung allein sie nicht einfährt. Fällt eine Quelle eines eingeschalteten Auslösers länger als „Sensorausfall: einfahren nach“ (Vorgabe 5 Minuten) aus, fährt die Markise ebenfalls ein. Die Zahlen gelten wie in Home Assistant: 0 % = eingefahren, 100 % = ganz ausgefahren. Jeder Alarm, der für sie gilt (ohne Auswahl: alle), fährt sie ein. Eine andere Position (z. B. Hitzealarm) gilt für sie erst, wenn sie beim Alarm bestätigt ist; ein wirkender Wetterschutz geht auch dann vor. Gruppen mischen keine Behangtypen. Panel, Karten, Gruppentasten, Sensoren, Protokoll und Meldungen sprechen bei ihr von ein- und ausfahren. Gemeinsame Seiten sagen „Rollläden und Markisen“ (gibt es nur Markisen: „Markisen“). An einem echten Gerät ist die Markise noch nicht erprobt.
- **Übersicht im Panel:** zwei Blöcke „🏠 Rollläden“ und „👥 Gruppen“, je mit Karten nach ABC und dem Knopf „+ Rollladen“ bzw. „+ Gruppe“ oben im Block. Gruppenkarten zeigen versetztes Fahren, die gemeinsamen Modi als violette Badges (abgeschaltete grau durchgestrichen) und die enthaltenen Rollläden (nach ABC) sowie Bearbeiten und Löschen; bedient werden Gruppen über die Dashboard-Karte.
- **Diagnose im Panel:** Rollladen → Reiter „🩺 Diagnose“ und ⚙ Einstellungen → Reiter „🩺 Diagnose“: Auffälligkeiten (fehlende, deaktivierte, nicht verfügbare oder seit 24 Stunden stumme Sensoren, unvollständiges Antriebswerte, nicht angekommene Fahrten, Motorschutz, Hinweise, Probebetrieb, Pausen), warum der Rollladen so steht, Stand, Antriebswerte, beteiligte Entitäten und Protokoll; gesamt alle Rollläden in Kürze, Gruppen, Sonnenzeiten. „Als Text kopieren“ für Nachrichten, „Vollständig herunterladen“ für die Diagnose-Datei.
- **Diagnose-Datei:** Einstellungen → Geräte & Dienste → Shuttermind → ⋮ → *Diagnose herunterladen* (alle Rollläden) oder am Gerät eines Rollladens ⋮ → *Diagnose herunterladen* (nur dieser). Enthält Version, Einstellungen, aktuelle Entscheidung, inneren Zustand, beteiligte Entitäten und die letzten Protokolleinträge je Rollladen; Koordinaten und Benutzer werden geschwärzt. Bitte an Fehlermeldungen anhängen.
- **Plausibilitätshinweise:** Beim Bearbeiten eines Rollladens prüft das Panel die Einstellungen auf Dinge, die gültig sind, aber vermutlich nicht wirken wie gedacht, z. B. ein Modus, der nie zum Zug kommt, ein Modus über „Manuell“ (Handbefehle werden dann abgelehnt), eine Grenze/Sperre ohne Wirkung, ein fehlender Sensor, widersprüchliche Zeitpunkte, Probebetrieb, Zwischenpositionen bei einem Antrieb, der nur auf und zu kann, ein Antrieb ohne „öffnet/schließt“, für den weder Fahrzeit noch Verzögerung der Rückmeldung eingetragen ist, oder wiederholte Positionssprünge ohne Befehl. Die Liste zeigt die Zahl der Hinweise (⚠), dieselben Hinweise stehen unter Reparaturen. Ist eine Einstellung so gewollt, lässt sich der Hinweis ausblenden; er kommt wieder, wenn sich daran etwas ändert.
- **Reparaturen:** Fehlt eine eingetragene Entität oder ist sie deaktiviert, erscheint unter Einstellungen → System → Reparaturen ein Hinweis mit den Stellen, an denen sie verwendet wird; dort lässt sich eine Ersatz-Entität wählen, die überall eingetragen wird. Wird eine Entität in Home Assistant umbenannt, zieht Shuttermind den neuen Namen selbst nach (mit Protokolleintrag).

## Struktur
```
custom_components/shuttermind/
  logic/            reine Fachlogik ohne HA-Importe (z. B. sonne, modell, fenster, arbiter, gruppen, die einzelnen Modi)
  koordinator.py    verbindet HA mit der Logik (ein Rollladen)
  verwaltung.py     WebSocket-Schnittstelle + Panel-Anmeldung
  frontend/panel.js Verwaltungs-Panel (reines JavaScript)
  config_flow.py    Einrichten der Zentrale (Rollläden nur im Panel)
  switch.py, sensor.py, binary_sensor.py, button.py, cover.py, select.py, entitaet.py   Entitäten
  zentrale.py, gruppen.py, warnquellen.py, sicherung.py   gemeinsame Einstellungen, Gruppen, Warnsensoren, Sichern
  protokollbuch.py, diagnostics.py, reparaturen.py, repairs.py   langes Protokoll, Diagnose-Datei, Reparaturhinweise
  benachrichtigung.py   Benachrichtigungen über notify-Dienste
tests/              pytest (Logik und Ende-zu-Ende im simulierten HA)
```
Tests: zuerst `requirements_dev.txt`, dann `requirements_ha.txt` installieren; `python -m pytest` und `ruff check .` (unter Windows mit `PYTHONPATH=tests/windows_stubs`), dazu `node --test` in `frontend_tests/` (siehe `.github/workflows/tests.yml`).

## Wandschalter anlernen

Jeder Rollladen hat den Reiter **„Wandschalter“** (die Schalter gehören zum Modus „Manuell“). Dort führt **„Anlernen“** durch drei Drücke je Taste (kurz, etwa 3 Sekunden, kurz). Shuttermind bestimmt daraus den Schaltertyp und fragt nur nach, was sich von außen nicht unterscheiden lässt. Nach „Los“ startet jede Aufnahme von selbst; gedrückt wird, sobald „Jetzt drücken“ erscheint. Währenddessen fährt Shuttermind auf keinen Wandschalter. Gespeichert wird erst mit „Übernehmen“ und anschließendem Speichern.

- Erkannt werden: Taster, die „an“ melden, solange man drückt (mit gemessener Dauer), feste Impulse, Ereignis-Taster mit beliebigen Meldungsnamen, `button`, Sensoren mit Text (`up_single`/`up_hold`), eine eigene Entität für den langen Druck, eine Entität für beide Richtungen und Schalter direkt am Antrieb.
- Noch nicht unterstützt: Ein-Taster-Bedienung und Schalter ohne Entität.
- Nicht angelernte Schalter arbeiten wie bisher: jede Meldung zählt als „Auf“ bzw. „Zu“.

### Einstellungen je Taste

Nach dem Anlernen wählst du pro Taste („Auf“, „Zu“), was ein **kurzer** und ein **langer** Druck tut (bei Schaltern ohne Unterschied nur „Druck“). Vorgabe ist „Rollladen auf“ bzw. „Rollladen zu“. Ohne Anlernen sind die Felder gesperrt.

- **Aktionen:** Rollladen auf, zu, Stopp, Position anfahren (0–100 %), einen Modus ein-/ausschalten, Automatik pausieren, etwas aufheben (siehe unten), nichts tun. Rollladen auf/zu halten wie bisher an, wenn der Rollladen gerade fährt.
- **Aufheben:** „Schlummermodus aufheben“ (wie der Knopf auf der Karte), „Hitzeschutz heute aussetzen / wieder ein“ (bis Mitternacht, derselbe Druck nimmt es zurück), „Alles aufheben“ (manuelle Pause, Schlummermodus und Hitzeschutz für heute, ohne Zurücknehmen) und „Manuelle Pause aufheben“. Die Taste fährt dabei nicht selbst, danach entscheidet die Automatik neu. Die Modi bleiben eingeschaltet. Angeboten wird nur, was der Rollladen hat (auch Modi aus seinen Gruppen). Während einer Spielschutz-Sperre ohne Wirkung; Wetterschutz und Spielschutz lassen sich so nicht aufheben.
- **Ereignis-Taster:** „Welche Meldungen zählen?“ zeigt alle `event_types` der Entität. Jede Meldung ist „Kurzer Druck“, „Langer Druck“ oder „Ignorieren“. Vorgabe: was angelernt wurde; `press_long_start`, `press_long` und `press_cont` sind ignoriert, sonst löst ein langer Druck mehrfach aus.
- **Taster mit Beginn und Ende** (an/aus oder Beginn-/Ende-Meldung): Dauer gegen die gemessene Schwelle ergibt kurz oder lang, entschieden beim Loslassen. Tun kurz und lang dasselbe, fährt er schon beim Drücken.
- **Rast- und Stromstoßschalter:** „Betrieb“ wählt, ob nur „an“ zählt (Vorgabe beim Rastschalter), jede Änderung zählt (Vorgabe beim Stromstoßschalter) oder der Rollladen fährt, solange der Schalter „an“ ist. Beim Ausschalten kommt der Stopp: nur wenn der Rollladen noch fährt, sofern das Cover „öffnet/schließt“ meldet, sonst immer.
- **Eigene Entität für den langen Druck:** Für Geräte, die kurz und lang als getrennte Entitäten melden; auch ohne Anlernen.

## Dienste (für eigene Automationen)

Ziel ist jeweils ein Rollladen (eine beliebige seiner Entitäten, sein Gerät oder ein Bereich) oder eine Gruppe (eine ihrer Entitäten oder ihr Gerät; dann gestaffelt wie die Gruppentasten). Es gilt der Vorrang wie bei der Bedienung von Hand (Wetterschutz, Alarm, Fenster, Motorschutz); Dienste zählen nicht für den Spielschutz, eine bestehende Sperre gilt aber auch für sie.

Bei einem einzelnen Rollladen meldet der Aufruf als Fehler, wenn er nicht ausgeführt werden kann; die anderen Ziele werden trotzdem bedient. Beim **Fahren einer Gruppe** gibt es für übersprungene Mitglieder keine Fehlermeldung: Wegen des Spielschutzes gesperrte stehen nur im Home-Assistant-Log (Stufe Info), bei Alarm gesperrte werden stillschweigend übergangen.

- `shuttermind.move`: auf `position` (0–100) fahren. `pause`: `configured` (Standard, wie beim Rollladen eingestellt) oder `none` (die Automatik übernimmt beim nächsten Ereignis wieder); statt des eingestellten Endes `duration` oder `until` (Uhrzeit, nächstes Mal, oder Datum mit Uhrzeit); `reason` erscheint im Status und im Protokoll.
- `shuttermind.pause`: Automatik anhalten, ohne zu fahren (`duration` oder `until`, sonst wie eingestellt; `reason`). Braucht einen eingeschalteten Modus „Manuell“. Bei einer Gruppe pausieren alle Mitglieder, bei denen er eingeschaltet ist; ist er bei einem ausgeschaltet, nennt ihn die Fehlermeldung (Mitglieder ganz ohne den Modus werden übergangen).
- `shuttermind.resume`: Pause beenden und sofort die berechnete Position anfahren.
- `shuttermind.set_mode_temporarily`: einen Modus-Schalter (Rollladen oder Sammelschalter einer Gruppe) mit `enabled` und `duration` oder `until` zeitweise schalten, z. B. „Katzenschutz an bis 18:00“. Danach gilt wieder der Zustand von vorher; wer zwischendurch selbst schaltet, beendet die Frist. Die Frist übersteht einen Neustart; die Kachel zeigt „Ein bis …“ bzw. „Aus bis …“. In den Karten geht dasselbe ohne Automation: **Modus-Kachel lange drücken** (oder Rechtsklick), dann „für 1 / 2 / 4 Std.“ oder „bis“ eine Uhrzeit wählen.

## Ereignisse (für eigene Automationen)
- `shuttermind_cover_moved`: nach jedem automatischen Fahrbefehl. Felder: `entity_id`, `name`, `position`, `service`, `reason`, `mode`.
- `shuttermind_cover_failed`: wenn ein Rollladen seine Position auch nach den Wiederholungen nicht erreicht. Felder: `entity_id`, `name`, `requested`, `actual`, `attempts`.
- `shuttermind_manual_override`: Beginn einer manuellen Pause. Felder: `entity_id`, `name`, `source` (`room_cover`, `wall_switch`, `external`, `automation`), `until`, `end_reason`.
- `shuttermind_slumber_latch`, `shuttermind_play_protection`, `shuttermind_heat_protection`, `shuttermind_weather_protection`, `shuttermind_reset`: Zustandswechsel der jeweiligen Funktion, mit `name` und `entity_id`, je nach Ereignis auch `state` (`set`, `cleared`, `relaxed`, `closed`, `locked`, `unlocked`), `reason` und `mode`. Bezeichner sind englisch; Texte wie `reason` folgen der Systemsprache.

Im Probebetrieb werden diese Ereignisse nicht ausgelöst, weil nicht gefahren wird.

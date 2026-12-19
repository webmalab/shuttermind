# Shuttermind

**Deutsch** · [English](README_EN.md)

Shuttermind steuert Rollläden in Home Assistant: nach Zeit und Sonnenstand, nach dem Zustand von Fenstern und Türen, bei Hitze und Unwetter – und respektiert dabei, was du von Hand tust.

Eingerichtet wird alles in einem eigenen Panel in der Seitenleiste, ohne YAML und ohne eigene Automationen.

![Das Panel: Übersicht der Rollläden und Gruppen](bilder/panel-uebersicht.png)

## Was es kann

Jeder Rollladen bekommt eine Liste von **Modi**. Wollen mehrere gleichzeitig etwas anderes, gewinnt der weiter oben stehende. Die Reihenfolge legst du selbst fest.

| Modus | Wozu |
|---|---|
| Manuell | Bedienst du den Rollladen selbst, pausiert die Automatik, z. B. bis zum nächsten Sonnenereignis. |
| Zeit | Zu- und Auffahren nach Uhrzeit, Sonnenereignis oder Helligkeit, getrennt für Sommer und Winter. |
| Sonderzeitraum | Abweichendes Verhalten in einem Zeitraum, z. B. Urlaub. |
| Schlummer | Fährt zu und bleibt zu, bis jemand öffnet oder den Modus aufhebt. |
| Grenze/Sperre | Mindest- oder Höchstposition oder feste Position unter einer Bedingung, z. B. beim Mittagsschlaf. |
| Hitzeschutz | Beschattet nach Helligkeit, Temperatur und Sonnenstand, auch mit Vordächern und Horizont. |
| Wetterschutz | Reagiert auf Warnmeldungen oder eigene Sensoren. |

Dazu kommen:

- **Fenster und Türen:** je Zustand (gekippt, offen) eine feste Position, eine Mindestposition oder nichts.
- **Alarme:** z. B. bei Rauch auffahren.
- **Gruppen:** gemeinsame Regeln, gemeinsames Fahren, gestaffelt.
- **Wandschalter:** beliebige Taster anlernen, kurzer und langer Druck getrennt belegbar.
- **Fahrtkontrolle:** prüft nach jedem Befehl die Position und wiederholt ihn, mit Rücksicht auf Frost und Motor.
- **Nachvollziehbar:** Status mit Begründung, Protokoll, Diagnose, Hinweise auf unpassende Einstellungen.
- **Karten** für das Dashboard, **Dienste und Ereignisse** für eigene Automationen, **Sichern und Wiederherstellen**.

Markisen und Jalousien/Raffstores gibt es als **experimentelle** Funktion in Beta-Versionen; sie sind mit keinem echten Gerät erprobt.

## Voraussetzungen

- Home Assistant 2026.12 oder neuer.
- Rollläden, die in Home Assistant als `cover` erscheinen.
- Optional: Fensterkontakte, Helligkeits-, Temperatur- und Wettersensoren.

Panel und Dashboard-Karten gibt es auf Deutsch und Englisch (nach der Sprache im Benutzerprofil), die Texte der Steuerung und die Beschreibungen der Dienste ebenso (nach der Systemsprache von Home Assistant).

## Installation

### Über den Marketplace (HACS)

1. *Einstellungen → Marketplace* öffnen und *Über Link hinzufügen* wählen.
2. Als GitHub-Link `https://github.com/webmalab/shuttermind` eintragen (falls gefragt: Typ *Integration*).
3. „Shuttermind“ herunterladen und Home Assistant neu starten.

### Von Hand

Den Ordner `custom_components/shuttermind/` nach `<config>/custom_components/` kopieren und Home Assistant neu starten.

## So sieht es aus

Neue Rollläden legst du mit dem **Einrichtungsassistenten** an: Er fragt Schritt für Schritt nach Antrieb, Fenstern und Modi und legt den Rollladen im Probebetrieb an.

![Einrichtungsassistent: erster Schritt](bilder/seiten/assistent-start-1.png)

*Der erste Schritt des Assistenten: leer anfangen oder einen vorhandenen Rollladen als Vorlage kopieren. Danach folgen Fragen zu Antrieb, Fenster, Zeit, Hitzeschutz und weiteren Modi; jeder Schritt ist im Handbuch erklärt ([Seitenreferenz](HANDBUCH_SEITEN.md#einrichtungsassistent)).*

Jeder Rollladen hat einen Editor mit den Reitern *Allgemein*, *Fenster*, *Wandschalter*, *Modi*, *Testen* und *Diagnose*. Im Reiter *Modi* legst du die Reihenfolge fest; Kacheln darunter fügen neue Modi hinzu.

![Reiter „Modi“: Reihenfolge und Zusammenfassung jedes Modus](bilder/editor-modi.png)

Jeder Modus hat eigene Einstellungen und sagt in einem Satz, was er gerade tut, hier der Hitzeschutz:

![Der Hitzeschutz im Editor](bilder/modus-hitzeschutz.png)

Die **Messfahrt** findet heraus, was dein Antrieb meldet und kann, und wie lange er fährt:

![Reiter „Testen“ mit Messfahrt und Vorschau](bilder/editor-testen.png)

Zu jeder Seite und jedem Schritt des Assistenten gibt es ein Bild je Bereich mit der Erklärung aller Felder in der [Seitenreferenz](HANDBUCH_SEITEN.md); den Überblick gibt das [Handbuch](HANDBUCH.md#das-panel-im-überblick).

## Die ersten Schritte

1. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Shuttermind*. In der Seitenleiste erscheint **Shuttermind**.
2. Im Panel **„+ Rollladen“** wählen. Der Assistent fragt Schritt für Schritt: welches Cover, welche Fenster, welche Modi.
3. Im Reiter **„Testen“** die **Messfahrt** starten. Sie findet heraus, was dein Antrieb meldet und kann, und wie lange er fährt.
4. Ein paar Tage im **Probebetrieb** lassen: Shuttermind rechnet, fährt aber nicht. Der Sensor *Status* und das Protokoll zeigen, was es getan hätte und warum.
5. Passt alles, den Schalter **„Probebetrieb“** ausschalten.

> [!WARNING]
> **Türen:** Ohne Einstellung für „offen“ fährt ein Rollladen auch bei offener Balkon- oder Terrassentür zu – du kannst dich aussperren. Lege das Fenster-Verhalten an, bevor du den Probebetrieb ausschaltest.

Shuttermind ist keine Sicherheitseinrichtung. Verlass dich beim Schutz vor Sturm, Feuer oder Einbruch nicht allein darauf.

## Karten

In der Kartenauswahl des Dashboards stehen nach der Installation drei Karten: **Rollladen**, **Gruppe** und **Verwaltung**. Eine Ressource muss nicht eingetragen werden.

![Karte „Rollladen“](bilder/karte-buero.png)

*Die Karte „Rollladen“: Position, Auf/Stopp/Zu, aktueller Status und nächste Änderung.*

![Karte „Verwaltung“](bilder/karte-verwaltung.png)

*Die Karte „Verwaltung“: Überblick und zentrale Schalter.*

## Mehr

- [Handbuch](HANDBUCH.md): alle Funktionen im Einzelnen, Entitäten, Dienste, Ereignisse.
- [Seitenreferenz](HANDBUCH_SEITEN.md): jede Seite des Panels mit Bild und der Erklärung aller Felder.
- [Fehler melden](https://github.com/webmalab/shuttermind/issues): bitte die Diagnose-Datei anhängen (*Geräte & Dienste → Shuttermind → ⋮ → Diagnose herunterladen*).
- Lizenz: [MIT](LICENSE).

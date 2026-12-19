# Shuttermind

[Deutsch](README.md) · **English**

Shuttermind controls roller shutters in Home Assistant: by time and sun position, by the state of windows and doors, in heat and storms – while respecting what you do by hand.

Everything is set up in its own sidebar panel, without YAML and without writing automations.

![The panel: overview of roller shutters and groups](bilder/en/panel-uebersicht.png)

## Features

Every roller shutter has a list of **modes**. If several want something different at the same time, the one higher in the list wins. You choose the order.

| Mode | Purpose |
|---|---|
| Manual | When you operate the roller shutter yourself, automation pauses, e.g. until the next sun event. |
| Time | Close and open by clock time, sun event or brightness, separately for summer and winter. |
| Special period | Different behaviour during a period, e.g. vacation. |
| Slumber | Closes and stays closed until someone opens it or lifts the mode. |
| Limit/lock | Minimum, maximum or fixed position under a condition, e.g. during a nap. |
| Heat protection | Shades by brightness, temperature and sun position, including overhangs and horizon. |
| Weather protection | Reacts to weather warnings or your own sensors. |

In addition:

- **Windows and doors:** per state (tilted, open) a fixed position, a minimum position or nothing.
- **Alarms:** e.g. open on smoke.
- **Groups:** shared rules, moving together, staggered.
- **Wall switches:** teach in any button, with separate actions for short and long press.
- **Move supervision:** checks the position after each command and retries, with care for frost and motors.
- **Traceable:** status with reason, event log, diagnostics, hints about settings that will not work as expected.
- **Dashboard cards**, **services and events** for your automations, **backup and restore**.

Awnings and venetian blinds are **experimental** features in beta versions; they have not been tried on real hardware.

## Requirements

- Home Assistant 2026.12 or newer.
- Roller shutters that show up as `cover` entities.
- Optional: window contacts, brightness, temperature and weather sensors.

Panel and dashboard cards come in German and English (following the language of your user profile); so do the texts of the control logic and the descriptions of the services (following the Home Assistant system language).

## Installation

### Via the Marketplace (HACS)

1. Open *Settings → Marketplace* and choose *Add from link*.
2. Enter `https://github.com/webmalab/shuttermind` as the GitHub link (if asked: type *Integration*).
3. Download “Shuttermind” and restart Home Assistant.

### Manually

Copy `custom_components/shuttermind/` to `<config>/custom_components/` and restart Home Assistant.

## How it looks

You add new roller shutters with the **setup assistant**: it asks step by step about the drive, windows and modes and creates the shutter in trial mode.

![Setup assistant: first step](bilder/en/seiten/assistent-start-1.png)

*The first step of the assistant: start empty or copy an existing shutter as a template. Questions about drive, window, time, heat protection and other modes follow; every step is explained in the manual ([page reference](HANDBUCH_SEITEN_EN.md#setup-assistant)).*

Every roller shutter has an editor with the tabs *General*, *Window*, *Wall switches*, *Modes*, *Test* and *Diagnostics*. In the *Modes* tab you set the order; tiles below add new modes.

![“Modes” tab: order and summary of each mode](bilder/en/editor-modi.png)

Every mode has its own settings and says in one sentence what it is doing right now, here heat protection:

![Heat protection in the editor](bilder/en/modus-hitzeschutz.png)

The **measurement run** finds out what your motor reports and supports, and how long it runs:

![“Test” tab with measurement run and preview](bilder/en/editor-testen.png)

For every page and every step of the assistant there is a picture per section with an explanation of all fields in the [page reference](HANDBUCH_SEITEN_EN.md); the [manual](HANDBUCH_EN.md#the-panel-at-a-glance) gives the overview.

## First steps

1. *Settings → Devices & services → Add integration → Shuttermind*. **Shuttermind** appears in the sidebar.
2. In the panel choose **“+ Roller shutter”**. The assistant asks step by step: which cover, which windows, which modes.
3. In the **“Test”** tab, start the **measurement run**. It finds out what your motor reports and supports, and how long it runs.
4. Keep it in **trial mode** for a few days: Shuttermind calculates but does not move anything. The *Status* sensor and the log show what it would have done and why.
5. When everything fits, turn off the **“Trial mode”** switch.

> [!WARNING]
> **Doors:** Without a setting for “open”, a roller shutter also closes while a balcony or patio door is open – you can lock yourself out. Set up the window behaviour before turning off the trial mode.

Shuttermind is not a safety device. Do not rely on it alone for protection against storms, fire or burglary.

## Cards

After installation the dashboard card picker offers three cards: **Roller shutter**, **Group** and **Administration**. No resource has to be added.

![Card “Roller shutter”](bilder/en/karte-buero.png)

*The “Roller shutter” card: position, open/stop/close, current status and next change.*

![Card “Administration”](bilder/en/karte-verwaltung.png)

*The “Administration” card: overview and central switches.*

## More

- [Manual](HANDBUCH_EN.md): all features in detail, entities, services, events.
- [Page reference](HANDBUCH_SEITEN_EN.md): every page of the panel with a picture and an explanation of all fields.
- [Report a problem](https://github.com/webmalab/shuttermind/issues): please attach the diagnostics file (*Devices & services → Shuttermind → ⋮ → Download diagnostics*).
- License: [MIT](LICENSE).

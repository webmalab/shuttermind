# Shuttermind – Manual

[Deutsch](HANDBUCH.md) · **English** · [Page reference: every field explained](HANDBUCH_SEITEN_EN.md)

Custom integration for Home Assistant that controls roller shutters by time, sun, window state and further modes.

**Scope:** a central entry plus roller shutters as sub-entries, an administration panel and Lovelace cards; modes Manual, Time, Special period, Slumber, Limit/lock, Heat protection and Weather protection; alarm inputs; groups with shared rules; setup assistant; a central weather station whose values can be overridden per roller shutter; trial mode; backup and restore.

Terms: **roller shutter**, **awning** and **venetian blind** are the three kinds of cover; “cover” is the umbrella term (a Home Assistant `cover` entity). German labels are not needed to follow this manual; the panel and the cards follow your user language.

<!-- inhalt -->
**Contents**

- [Setup](#setup)
- [Terms in short](#terms-in-short)
- [The panel at a glance](#the-panel-at-a-glance)
  - [Overview](#overview)
  - [New roller shutter: the setup assistant](#new-roller-shutter-the-setup-assistant)
  - [Editing a roller shutter](#editing-a-roller-shutter)
  - [The modes](#the-modes)
  - [Groups](#groups)
  - [Settings for all roller shutters](#settings-for-all-roller-shutters)
  - [Backup and restore](#backup-and-restore)
- [Entities per roller shutter](#entities-per-roller-shutter)
- [Venetian blind (experimental, beta versions only, with expert mode and “Experimental features”)](#venetian-blind-experimental-beta-versions-only-with-expert-mode-and-experimental-features)
- [Language](#language)
- [Moving](#moving)
- [Cards (Lovelace)](#cards-lovelace)
- [Notifications](#notifications)
- [Log, diagnosis and repairs](#log-diagnosis-and-repairs)
- [Structure](#structure)
- [Teaching in wall switches](#teaching-in-wall-switches)
  - [Settings per button](#settings-per-button)
- [Services (for your own automations)](#services-for-your-own-automations)
- [Events (for your own automations)](#events-for-your-own-automations)
<!-- /inhalt -->

## Setup
1. Copy the folder `custom_components/shuttermind/` to `<HA-config>/custom_components/` and restart HA.
2. *Settings → Devices & services → Add integration → Shuttermind* (creates the central entry).
3. You manage roller shutters in the **sidebar panel “Shuttermind”** (create, edit, delete: contacts, window states, window behaviour, modes). “+ Roller shutter” opens the **setup assistant**: it takes an existing roller shutter as a template or leads through the setup with questions; “Without assistant” shows the empty form. Roller shutters cannot be created or changed on the integration page of Home Assistant.
4. Every roller shutter starts in **trial mode** (it calculates but does not move). Turn off the “Trial mode” switch on the device to let it move.

**View** (panel → ⚙ Settings → tab “General” → card “Display”, which also holds the time after which the gear settings of the dashboard cards fold up again): Without **expert mode** the panel shows only what you need for setup; fine settings (e.g. minimum change, pauses between moves, frost retries, detection of manual operation, icons, “Force mode”) are hidden but remain in effect, and show up marked as soon as they differ from the default. Without expert mode, a hint (🎓) in the shutter's “General” tab and in each mode's basic settings says that fine settings are hidden and where to switch them on.

## Terms in short

- **Entity:** Anything Home Assistant knows and can show or switch: a roller shutter (`cover.…`), a sensor, a switch, a light. Wherever Shuttermind asks for an entity, type the name and pick a suggestion.
- **Cover:** Home Assistant's word for roller shutter, blind or gate. Your shutter is a "cover" entity.
- **Trial mode:** A new shutter calculates and displays but does not move yet, so you can check everything first. End it in the "General" tab.
- **Test (tab):** Where you check by hand: hold a mode, trigger snooze mode, measuring run. This is not trial mode.
- **Blue and golden hour:** Twilight periods around sunrise and sunset. You only need them to tie times to the sun; otherwise a fixed time is enough.

## The panel at a glance

All pictures come from sample data; the names (“Office”, “Bathroom”, “Living room”, “Roof windows”) are made up.

**Every page in detail:** the [page reference](HANDBUCH_SEITEN_EN.md) shows for every page and tab, including every step of the setup assistant, a picture of each section followed by an explanation of all its fields. This chapter gives the overview.

### Overview

![Overview](bilder/en/panel-uebersicht.png)

Below the heading “Shuttermind”, the installed version is shown in small print, for example “v1.1.0”.

Two blocks: **🏠 Roller shutters** and **👥 Groups**, each with cards in alphabetical order. Every roller shutter card shows the state of the motor, the modes as short symbols and the label “Trial mode” while the roller shutter only calculates. **⚙ Settings** at the top right opens the settings for all roller shutters; “+ Roller shutter” and “+ Group” create new ones.

A yellow box **“Still to do”** appears at the top while something is missing from the setup (outdoor temperature, and in Germany the federal state); “Set it now” jumps to the matching tab of the settings. If a shutter is missing its **measurement run** (the drive values are still open), its card says so; once it is known and the shutter is still in trial mode, the card says trial mode can be switched off. You end **trial mode** with the “End trial mode” button on the shutter card or in the “General” tab of the shutter; while the drive values are open the button stays locked. With “Mode active” switched off the whole mode is greyed out (only the name, “Mode active” and remove stay usable); likewise the position under “Actively raise” while that is off. In plans (Time, Slumber mode), weather protection triggers and play protection the settings are **greyed out and locked** while the plan, trigger or protection is switched off; you can still see what would be set. Also greyed out: the key actions of wall switches while “Shuttermind moves the shutter on a key press” is off, and the occasions and quiet time of notifications while no service is chosen. In the Time and Slumber modes the box **“Same as winter schedule”** in the summer schedule takes over all settings of the winter schedule (later changes too); the assistant asks about it in the Time step and warns when the summer schedule is off.

### New roller shutter: the setup assistant

![Setup assistant](bilder/en/assistent.png)

“+ Roller shutter” first asks where you want to start: with **guided questions** (motor, windows, modes – step by step), with a **template** (“Like Office”: an existing roller shutter is copied once; later changes there do not affect the new one) or **without assistant** with the empty form.

### Editing a roller shutter

The tabs at the top are *General*, *Window*, *Wall switches*, *Modes*, *Test* and *Diagnostics*. “Save” applies everything; “Cancel” discards the changes.

**General**: name, display name for the cards, the cover, the default position (where the roller shutter goes when no mode wants anything), an optional **lock** (an entity that stops automatic moving) and the **drive values** (what the motor reports and can do; filled by the measurement run, see “Moving”).

![General tab](bilder/en/editor-allgemein.png)

**Window**: here you define which sensors belong to the roller shutter (contact, handle with “tilted”) and which named **window states** result from them (“open”, “tilted” …). The list is checked from top to bottom, the first match wins; if none matches, the state is “closed”. For each state you set what happens: fixed position, minimum position or nothing. Every mode can take that over (“Default”) or define something of its own. Debouncing prevents a brief tilt from moving the roller shutter at once; with the checkbox at the bottom the window setting also applies while automation is switched off.

![Window tab](bilder/en/editor-fenster.png)

**Wall switches**: see “Teaching in wall switches” below.

![Wall switch tab](bilder/en/editor-wandschalter.png)

**Modes**: see the next section.

**Test**: the **measurement run** (see “Moving”) and the **preview** (“What applies at another time of day?”: it only calculates, nothing is moved and nothing is saved). The roller shutter must be saved first.

![Testing tab](bilder/en/editor-testen.png)

**Diagnostics**: anomalies, involved entities and the inner state of the roller shutter (see “Log, diagnosis and repairs”).

### The modes

Every roller shutter has a **list of modes**. The order is the priority: if several want something at the same time, the topmost wins. If none wants anything (or they pause because of an open window), the default position applies. Limit/locks additionally act as minimum and maximum limits. ▲ and ▼ change the order, “Edit” opens the mode. Every mode has a **switch** on the device; a mode that is not active is hidden and not evaluated. Below the list, tiles add a mode; hover over a tile for more information.

![Modes tab: order and summaries](bilder/en/editor-modi.png)

Every mode also has “Behaviour with the window open” (per window state: default, change nothing, fixed position, minimum position …) and the switch “Always visible in the card” (otherwise the tile sits behind the card’s gear).

| Mode | What it does |
|---|---|
| 🕒 **Time** | Closes in the evening and opens in the morning – by sun position or clock time, separately for winter and summer, later at the weekend if you like. You choose the season by hand or let it be determined automatically (long days = summer, short = winter, in between the 7-day average temperature; thresholds under “Settings for all roller shutters”). There is also an **alternative position** under a condition. |
| 📅 **Special period** | Applies only in a fixed period (e.g. from the first Sunday of Advent to Epiphany, optionally recurring yearly) with its own time window and position, e.g. to keep it open longer in the evening. |
| ✋ **Manual** | Detects operation by hand (room cover, wall switch, app) and then pauses automation – until a sun event, at the latest after a few hours. This also includes **play protection** (a lock on operation, visible as “Operation locked until”) and the **wall switches**. |
| 🧸 **Slumber mode** | Closes at fixed times and stays closed until someone lifts it – by opening it by hand, by switch, by reset or automatically at a time of day (e.g. nursery). |
| 🚧 **Limit/lock** | Holds a fixed position (e.g. nap), limits the roller shutter to a range with a minimum and/or maximum position (e.g. cat protection) or blocks automatic moves (e.g. in frost) – by switch, optionally only when a condition is met. |
| ☀️ **Heat protection** | Moves to a low position in strong sun and heat and relaxes when it gets darker again – by the clarity of the sky (brightness relative to the clear-sky value) and the sun elevation, also with overhangs and horizon. Never opens on its own. |
| 🌪️ **Weather protection** | Moves to a position set per trigger in storm, rain, thunderstorm or hail – with release thresholds and rest times so nothing moves back and forth. Put it far up in the list. The triggers come from warnings (e.g. the NINA sensors) or your own sensors. |

The settings of each mode are split into tabs; here are the examples Time, Heat protection, Limit/lock, Slumber mode and Weather protection:

![Time mode](bilder/en/modus-zeit.png)

![Heat protection mode](bilder/en/modus-hitzeschutz.png)

![Limit/lock mode](bilder/en/modus-begrenzer.png)

**Limit/lock with a condition (e.g. burglary protection):** With a condition on one or more entities (switch, sensor, number, text) the roller shutter only moves to a fixed position or is only limited when it is met. Example: type “Fixed position” 0 %, condition on any entity, e.g. a locked door lock, plus with AND “light off” or “nobody home”. “Only after” (e.g. 2 minutes) keeps an accidental lock from moving it immediately. If the limit/lock is above the Time mode in the mode list, it closes before the regular closing time; when the condition ends, the other modes decide anew and anything missed is caught up. With the type “Limit” you can limit in the same way, e.g. never fully closed while an entity is on.

![Slumber mode](bilder/en/modus-schlummer.png)

![Weather protection mode](bilder/en/modus-wetterschutz.png)

### Groups

![Editing a group](bilder/en/gruppe.png)

A group bundles roller shutters (a roller shutter may be in several groups). The editor has the tabs *Group* (name, **staggered driving** between moves, members), *Modes* (shared rules: limit/lock, time, slumber; per rule “Applies to”) and *Order* (per roller shutter all modes as small cards, the leftmost wins). The group is operated with the group card on the dashboard; details are under “Moving”.

**How group rules and a shutter's own modes work together:** A group rule does not replace the shutter's own modes. It appears in each member's "Modes" tab as a purple row between its own modes. What counts is the topmost mode that wants anything at all; the order is the priority. If a shutter also has its own mode of the same kind (e.g. its own time mode next to the group's time mode), both run and the order decides; the editor shows a warning. The rule itself is changed in the group and then applies to all members. For a single shutter there is "applies here" (switch off), adjustments (e.g. a different position or shifted times) or "Take over as own mode" (a copy that is independent afterwards).

### Settings for all roller shutters

Via **⚙ Settings** in the overview. Tabs:

- **General**: location (country, state for public holidays), season thresholds, **display** (expert mode; time after which the gear settings of the cards fold up).
- **Weather**: the central **weather station** (outdoor temperature, lux sensor, sensors for hail, wind, rain and thunderstorm, warning sensors such as the NINA warnings), whose values each roller shutter can override in the mode, and the **weather protection thresholds** (from when storm, thunderstorm and rain count and how long to wait).
- **Move commands**: gap between roller shutters, check position after …, retries, frost limit.
- **Alarms & messages**: alarm inputs (e.g. open on smoke) and notifications.
- **Log** and **Diagnostics**: see “Log, diagnosis and repairs”.
- **Backup**: back up and restore settings and roller shutters as a file.

![Settings: General](bilder/en/einstellungen.png)

![Settings: Weather](bilder/en/einstellungen-wetter.png)

![Settings: Move commands](bilder/en/einstellungen-fahrbefehle.png)

![Settings: Alarms and notifications](bilder/en/einstellungen-meldungen.png)

### Backup and restore

![Backup and restore](bilder/en/einstellungen-sichern.png)

The backup contains the settings for all roller shutters and all roller shutters with their modes, not the running state (pauses, slumber mode, logs). When restoring you first see a **preview**; nothing is changed until you confirm. You choose what comes back and, for a backup from another system, reassign the **entities**. Restored roller shutters start in trial mode. “Undo last restore” brings back the state before.

## Entities per roller shutter
- Switches *Automation*, *Trial mode* and one switch per enabled mode; button *Reset*.
- Room cover: controls the roller shutter through Shuttermind (operation counts as manual operation, limits apply).
- With Manual: sensor *Manual until*, button *End manual pause* (also releases Time and Slumber mode again); with play protection additionally the sensor *Operation locked until* and the button *Lift operation lock*.
- With Slumber mode: sensor *Slumber mode state* (with log) and button *Lift slumber mode*.
- With Heat protection: sensor *Heat protection* (state, decision values, log).
- With Weather protection: button *Lift weather protection* (effective until the all-clear of the currently active event).
- Sensors *Status* (with decision trace as attributes), *Active mode*, *Window state*, *Next change*, *Season*, *Measurement run*, *Log*.
- Fixed values are English keys (query them like this in automations) and are displayed in the user’s language: *Season* `summer`/`winter`, *Slumber mode state* `set`/`clear`, *Heat protection* `closed`, `waiting_to_close`, `relaxing_soon`, `ready`, `night`, `no_sun`, `shaded`, `sun_too_low`, `outside_hours`, `no_data`, *Measurement run* `ready`, `running`, `done`, `error`, `aborted`, `waiting_for_manual`, `waiting_for_arrival`, *Manual pause ends* `sun_event`/`next_move`, *Test: hold mode* `off` or the mode name, *Active mode* the mode identifier or `default`.

On the “Shuttermind” device (central entry): main switch, “Reset all roller shutters” and – as soon as warning sensors are entered – one binary sensor *Warning …* per kind of warning (storm, thunderstorm, hail, heavy rain, frost, black ice, snow, heat, UV). It is “on” while a warning with a keyword of that kind is present; usable as the condition of a limit/lock (e.g. do not close on black ice) and in your own automations. Groups get collective buttons and switches.

## Venetian blind (experimental, beta versions only, with expert mode and “Experimental features”)
Create via “+ Venetian blind”; the type cannot be changed afterwards, groups do not mix types. There are two values: the **height** as with the roller shutter (100 % = fully up) and the **slats** as in Home Assistant (0 % = closed, 100 % = open).
- Separate slat fields exist for Time mode, Heat protection, Slumber mode, Special period, the fixed position of the Limit/lock, “Fixed position” for the window and per alarm. Everywhere else, even with an empty field, the blind’s setting under “General” applies: “Use default value” (preset, default value 0 %) or “Leave slats as they are”.
- Order: first the height, then the slats. At the very top (100 %) nothing is set. Every value is sent once; slats adjusted by hand stay until the decision changes.
- If the motor offers no slat adjustment in Home Assistant (`cover.set_cover_tilt_position`), a note appears on the roller shutter. With “inverted” only the height is inverted, not the slats.
- **Outside or inside** is asked when creating. With **outside (raffstore)**, weather protection takes precedence over everything as with the awning, even on sensor failure, and moves **fully up**; every trigger must be set to 100 %, moving down by hand is refused meanwhile, an alarm yields to it. Inside it works as with the roller shutter.
- **Slats adjusted by hand** count as manual operation and start the manual pause: with “feedback” via the reported slat position, with “commands” via the slat services on the cover. A holding slumber mode remains in place.
- **Checking:** if the motor reports the slat position, Shuttermind checks it (time and number as with move supervision) and reports when it does not arrive.
- **Operation**: the room cover has the slat functions of Home Assistant, the single card shows the position and a slat slider. Adjusting counts as manual operation. Like a move command it is refused while weather precedence is in effect or a mode holds the position via “Manual”. In panel, card, log and messages it is called “Venetian blind”.
- **Not built yet:** measurement run for the slats, slats in the group and administration cards. Shared pages only say “roller shutters”. Not tried on any real device.

## Language

Dashboard cards and panel follow the language in the Home Assistant user profile: German for German, otherwise English. Texts from the control logic itself follow the Home Assistant system language; status, reasons, log, logbook, notifications, hints, diagnosis, measurement run and error messages exist in English (log entries already written stay as they are). Entity names also follow the system language (existing entity IDs stay). The names and descriptions of the services (developer tools) exist in German and English.

## Moving
- **How is this roller shutter operated?** (per roller shutter, decides how Shuttermind recognises manual operation): “Only via Home Assistant” (the roller shutter is controlled only through cards, groups, wall switches, automations and Home Assistant; only commands there count as manual operation; the choice when in doubt, also for motors that report wrong or late positions, e.g. Velux via KLF200) or “Also on the drive itself” (the roller shutter has controls of its own such as a radio remote, a button on the motor or the manufacturer app; every movement without a Shuttermind command counts as manual operation). Existing settings are kept, only the label is new (formerly “Detect manual operation by”: “Commands in Home Assistant” or “Feedback from the drive”).
- **Move supervision:** after each command Shuttermind checks the position and repeats the command (number and check time under “Settings for all roller shutters”); in frost without an immediate retry, with the note “stopped (frost, obstacle or stopped by hand)” and attempts after growing pauses. **Stop test:** If a roller shutter that can also be operated at the drive (“Also at the drive itself”, with position feedback) stops short of its target, Shuttermind moves a little further (step under “Settings for all roller shutters”, expert mode, default 5 %, 0 = off). If the shutter follows by at least half, it was only stopped by hand: Shuttermind moves back to the stop position, repeats nothing and pauses like for any hand operation. If it does not get further, it is an obstacle or frost and the retry sequence (with the pauses when freezing) runs as before; the message then reads “probably frozen or blocked”. The test also runs when it is freezing, at most once per command, not in trial mode and not for alarm or weather protection. If the shutter was operated again during the test, that counts as hand operation, without moving back. Moves that do not reach their target are noted with the outdoor temperature. It survives saving and restarts, no longer sends a command the automation no longer wants, and ends on manual operation.
- **Feedback delay:** for motors whose position is only polled at intervals (e.g. FRITZ!Box every 30 seconds), under “Drive values”. Reports then belong to the own move for that much longer (instead of counting as manual operation), and move supervision checks correspondingly later. For FRITZ!Box covers the panel suggests 30 seconds when you choose the cover.
- **Drive values** (“Reports opening/closing”, “Position can be set”, “Stop possible”, “Type of operation”) are empty for a new roller shutter and is filled by the measurement run. While something is open, trial mode cannot be switched off. When changing the cover, “Clear drive values” empties everything that belonged to the old motor (except “inverted”). Without “opening/closing”, travel times and feedback delay are mandatory; without “Position can be set”, intermediate values are not allowed.
- **Measurement run** (panel, tab “Test”): at the top you choose what is measured: *Everything*, *Travel times only* (1–5 runs fully closed and open with a pause against overheating; the motor reports arrival or you confirm it with a stopwatch, good for FRITZ!Box; the longest time plus a buffer is suggested), *Stop and position only*, *Manual operation only* or *Observe jumps only*; only what was measured is suggested. “Reset travel times” is also there. Everything: the roller shutter moves fully closed, fully open, is stopped while closing (stop test), moves to 50 % if possible and is then observed for a while; every report of the motor is recorded with the time. On request a “by hand” step is added (shows whether manual operation is reported); without a control on the roller shutter you choose “No control at the roller shutter” and get “Commands in Home Assistant” suggested, and another cover of the same platform briefly moves there and back (shows false jumps, as with Velux on the KLF200). The result is suggestions for “Reports opening/closing”, feedback delay, travel times (extrapolated from intermediate reports without move status), “Position can be set”, “Stop possible” and “Detect manual operation by”; only what you select is applied. Below are the most recent moves that did not arrive, with the outdoor temperature. During the test the panel shows a step bar, how long the step has been running, a countdown for a fixed duration and the last report of the cover; in the roller shutter list it says “🔧 Test running”.
- **Position jumps without a command:** if a motor reports a different position without a command and jumps back shortly after, Shuttermind counts it. From 2 jumps in 7 days (adjustable under “Settings for all roller shutters”) a plausibility hint recommends “Detect manual operation by: Commands in Home Assistant”.
- **Motor protection:** the automation allows at most this much travel time per hour (default 10 minutes, 0 = off), after that it waits. Manual operation, weather protection, alarm and opening with an open window are never slowed down. All commands via Home Assistant count, and, with “Detect manual operation by: Feedback”, also moves with a remote control or a switch directly on the motor (by the reported distance).
- **Group editor in three tabs:** “👥 Group” (name, staggered driving, members), “🧩 Modes” (shared limits/locks; per rule “Applies to” with a chip per roller shutter, folded “applies to 2 of 3”) and “☰ Order” (per roller shutter all modes as small cards, leftmost wins: purple group rules, blue own modes, grey off; drag or tap and ◀ ▶, “off for this roller shutter”). What is changed there on the roller shutter is saved by the group’s “Save”; if the roller shutter has meanwhile been saved elsewhere, the panel reports that and overwrites nothing.
- **Time and Slumber mode in the group:** in the group editor under “🧩 Modes”, besides limits/locks, also “+ Time” and “+ Slumber”. Every roller shutter gets the mode with its own switch and its own state (state per roller shutter). With an open window one behaviour applies to all window states (“Default” = what the roller shutter has set in the Window tab). On the roller shutter under Modes → “Adjust”: closed position, open position (Time only) and shifting the times (±720 min.), empty = as in the group; “Take over as own mode” copies it with its adjustments as an independent own mode “… (own)”. “Shift times” acts on times by sun or clock time (together with the group’s offset at most ±720 min.), not on brightness and the end of slumber mode. The cards of the overview show the modes from groups in purple, in order of priority; the plausibility hints check them as well. In the roller shutter’s dashboard card group modes have a purple outline and name their group (👥 name); the tile switches only this roller shutter, the group card switches all members together. There, too, a mode from the group has its own purple-outlined tile; own modes of the roller shutters with the same name have a separate tile (“x of y on”). The collective switch of a group mode is internally called `modus_g_<group>_<rule>` and survives renaming the rule; a collective switch from before 0.74 moves to this identifier at startup (entity ID stays), and old entries under “Hide mode tiles” continue to apply. The group card shows only modes of its own group, even if a member is still in another group. If a group is deleted or a roller shutter removed from it, rules of other groups stay in place on the roller shutter. If a roller shutter already has a similar own mode, both apply (the order decides); the panel points this out.
- **Group rules on the roller shutter:** in the Modes tab the rules of its groups are listed individually (purple, “👥 group name”), freely movable with ▲▼, with “applies here” and “Edit in the group”. A lock works regardless of position.
- **Order in groups:** in the group editor the members can be dragged by the handle ⠿ or moved with ▲▼. Group buttons move in this order, and so does the automation as soon as a staggered driving is set: the staggered driving collects for one second who wants to move and then assigns the places by the order of the group.
- **Pause between moves** (default 5 s, adjustable per mode) and **gap between roller shutters** (for radio receivers that swallow simultaneous commands).

## Cards (Lovelace)

After installation three cards appear in the card picker (the file is loaded automatically for all users; no resource has to be added):

- **Shuttermind – Roller shutter** (`custom:shuttermind-card`): one roller shutter with cover control (room cover), status text, next change, manual pause, play-protection lock, window state and tiles for automation, trial mode, modes and reset. The tiles sit behind the gear; individual modes can be set “always visible” per roller shutter (panel, basic settings of the mode). While weather protection is in effect, the card shows it with a “Lift” button (until the all-clear).
- **Shuttermind – Group** (`custom:shuttermind-group-card`): Open/Stop/Close for all members, notes with a button to lift (pause, operation lock, slumber mode), collective switches of the modes and a list of roller shutters. In the editor you choose always-visible roller shutters and from how many further ones the list folds (default 4, 0 = never).
- **Shuttermind – Administration** (`custom:shuttermind-admin-card`): main switch, “Reset all” and a list of all roller shutters with switches.

![Card “Roller shutter” with manual pause and operation lock](bilder/en/karte-kinderzimmer.png)

![Card “Administration”](bilder/en/karte-verwaltung.png)

In the editor you only switch each area on or off, **whether it is shown**. Who may see the card is controlled as with any card in Home Assistant via the “Visibility” tab (per user). Someone who should not see cover control, for example, gets a second card without that area. The cards find the entities themselves via the attributes `shuttermind_cover` and `shuttermind_role`.

**Card keys (English):** in YAML and in the dashboard storage the card types are `shuttermind-card`, `shuttermind-group-card`, `shuttermind-admin-card` and the keys `cover`, `group`, `title`, `collapse`, `position_slider` (`off`/`toggle`/`below`), `confirm_reset` (`dialog`/`tap`/`both`/`no`), `hide_modes`, `pinned_covers`, `collapse_list_from`, `only_covers`, `list_status`, `list_automation`, `list_test_mode`, `list_reset`, `list_test` and `show_<area>` (`show_status`, `show_next_change`, `show_manual_pause`, `show_play_protection`, `show_slumber_latch`, `show_weather_protection`, `show_heat_skip`, `show_window`, `show_automation`, `show_test_mode`, `show_modes`, `show_pause_kind`, `show_reset`, `show_test`, `show_master_switch`, `show_reset_all`, `show_list`, `show_cover`). **Existing cards with the old German names (`custom:shuttermind-karte`, `rollladen`, `gruppe`, `titel` …) keep working unchanged**; the next time you save, the card editor writes the English keys. Rewriting dashboards is therefore not necessary.

Each roller shutter has an optional **display name** for the cards; a title in the card editor takes precedence.

## Notifications

Under “Settings for all roller shutters” → *Notifications*: choose one or more notification services of Home Assistant (e.g. Companion app, Pushover) and set when a message is sent: move failed, weather protection, alarm, motor protection, sensor failed, new hint about the settings. During quiet hours (default 22–7) messages are collected and sent at the end, only the alarm comes at once. The same message comes at most once an hour; messages from several roller shutters at the same time arrive as one message. “Send test message” lets you check the setup.

## Log, diagnosis and repairs

- **Log:** everything the roller shutters do and detect is in the panel under ⚙ Settings → tab “📜 Log”: period (today, yesterday, 7 or 30 days, from–to), filter by roller shutter, search, CSV download. One file per day is stored in `config/shuttermind_protokoll/` (default 30 days, adjustable in the same tab). The *Log* sensor of each roller shutter shows the last 20 entries (in the panel: roller shutter → tab “🩺 Diagnostics”).
- **Help texts:** in expert mode, long help texts show only the first sentence; “?” unfolds the rest. Without expert mode they are shown in full.
- **Weather protection hint:** if a roller shutter has no “Weather protection” mode, the “General” tab points that out. Whether it is needed is up to you (some motors have their own wind protection).

- **Awning (experimental):** create it in the overview via “+ Awning” (beta versions only; turn on expert mode and “Experimental features” in the settings). The type of covering is thereby fixed; roller shutter and awning cannot be converted into each other, and the overview shows both in their own blocks. With weather protection every trigger must be at 0 % (retracted). While it is in effect it takes precedence over all modes, manual operation, limits/locks, locks and the window setting (not over the alarm, the main switch, the lock entity, trial mode, “Lift weather protection” and switching the mode off). Extending and stop at the wall switch have no effect meanwhile, “Stop” in the card remains possible; if the NINA headline sensor is disabled, the panel points out that a warning alone does not retract it. If a source of an enabled trigger fails for longer than “Sensor failure: retract after” (default 5 minutes), the awning retracts as well. The numbers apply as in Home Assistant: 0 % = retracted, 100 % = fully extended. Every alarm that applies to it (without a selection: all) retracts it. A different position (e.g. heat alarm) applies to it only once it is confirmed for the alarm; weather protection in effect takes precedence even then. Groups do not mix types of covering. Panel, cards, group buttons, sensors, log and messages speak of retracting and extending for it. Shared pages say “Roller shutters and awnings” (if there are only awnings: “Awnings”). The awning has not yet been tried on a real device.
- **Overview in the panel:** two blocks “🏠 Roller shutters” and “👥 Groups”, each with cards in alphabetical order and the button “+ Roller shutter” or “+ Group” at the top of the block. Group cards show staggered driving, the shared modes as purple badges (switched-off ones struck through in grey) and the included roller shutters (alphabetical) as well as Edit and Delete; groups are operated via the dashboard card.
- **Diagnosis in the panel:** roller shutter → tab “🩺 Diagnostics” and ⚙ Settings → tab “🩺 Diagnostics”: anomalies (missing, disabled, unavailable or for 24 hours silent sensors, incomplete drive values, moves that did not arrive, motor protection, hints, trial mode, pauses), why the roller shutter stands where it does, state, drive values, involved entities and log; overall all roller shutters in brief, groups, sun times. “Copy as text” for messages, “Download full report” for the diagnostics file.
- **Diagnostics file:** Settings → Devices & services → Shuttermind → ⋮ → *Download diagnostics* (all roller shutters) or on the device of a roller shutter ⋮ → *Download diagnostics* (only this one). It contains version, settings, current decision, inner state, involved entities and the last log entries per roller shutter; coordinates and users are redacted. Please attach it to bug reports.
- **Plausibility hints:** while editing a roller shutter the panel checks the settings for things that are valid but probably do not work as intended, e.g. a mode that never gets its turn, a mode via “Manual” (manual commands are then refused), a limit/lock without effect, a missing sensor, contradictory times, trial mode, intermediate positions for a motor that can only open and close, a motor without “opening/closing” for which neither travel time nor feedback delay is entered, or repeated position jumps without a command. The list shows the number of hints (⚠), the same hints appear under Repairs. If a setting is intended, the hint can be hidden; it returns if anything about it changes.
- **Repairs:** if an entered entity is missing or disabled, a note appears under Settings → System → Repairs with the places where it is used; there you can choose a replacement entity that is entered everywhere. If an entity is renamed in Home Assistant, Shuttermind follows the new name itself (with a log entry).

## Structure
```
custom_components/shuttermind/
  logic/            pure domain logic without HA imports (e.g. `sonne`, `modell`, `fenster`, `arbiter`, `gruppen`, the individual modes)
  koordinator.py    connects HA with the logic (one roller shutter)
  verwaltung.py     WebSocket interface + panel registration
  frontend/panel.js administration panel (plain JavaScript)
  config_flow.py    setting up the central entry (roller shutters only in the panel)
  switch.py, sensor.py, binary_sensor.py, button.py, cover.py, select.py, entitaet.py   entities
  zentrale.py, gruppen.py, warnquellen.py, sicherung.py   shared settings, groups, warning sensors, backup
  protokollbuch.py, diagnostics.py, reparaturen.py, repairs.py   long log, diagnostics file, repair hints
  benachrichtigung.py   notifications via notify services
tests/              pytest (logic and end-to-end in a simulated HA)
```
Tests: install `requirements_dev.txt` first, then `requirements_ha.txt`; `python -m pytest` and `ruff check .` (on Windows with `PYTHONPATH=tests/windows_stubs`), plus `node --test` in `frontend_tests/` (see `.github/workflows/tests.yml`). The internal file and data names are German.

## Teaching in wall switches

Every roller shutter has the tab **“Wall switches”** (the switches belong to the mode “Manual”). There **“Teach in”** leads through three presses per button (short, about 3 seconds, short). From these Shuttermind determines the switch type and asks only what cannot be told from outside. After “Go” each recording starts by itself; press as soon as “Press now” appears. Meanwhile Shuttermind does not react to any wall switch. Nothing is saved until “Apply” and then saving.

- Recognised: buttons that report “on” while pressed (with measured duration), fixed pulses, event buttons with arbitrary message names, `button`, sensors with text (`up_single`/`up_hold`), a separate entity for the long press, one entity for both directions and switches directly on the motor.
- Not yet supported: single-button operation and switches without an entity.
- Switches that are not taught in work as before: every message counts as “Up” or “Down”.

### Settings per button

After teaching in, you choose per button (“Up”, “Down”) what a **short** and a **long** press does (for switches without a difference just “Press”). The default is “Roller shutter up” or “Roller shutter down”. Without teaching in, the fields are locked.

- **Actions:** roller shutter up, down, stop, move to position (0–100 %), switch a mode on/off, pause automation, lift something (see below), do nothing. Roller shutter up/down stop the roller shutter as before if it is currently moving.
- **Lifting:** “Lift slumber mode” (like the button on the card), “Suspend heat protection today / resume” (until midnight, the same press takes it back), “Lift everything” (manual pause, slumber mode and heat protection for today, without taking back) and “Lift manual pause”. The button does not move anything itself, afterwards the automation decides anew. The modes stay switched on. Only what the roller shutter has is offered (also modes from its groups). Without effect during a play-protection lock; weather protection and play protection cannot be lifted this way.
- **Event buttons:** “Which reports count?” shows all `event_types` of the entity. Every message is “Short press”, “Long press” or “Ignore”. Default: what was taught in; `press_long_start`, `press_long` and `press_cont` are ignored, otherwise a long press triggers several times.
- **Buttons with start and end** (on/off or start/end message): the duration against the measured threshold gives short or long, decided on release. If short and long do the same, it moves already on pressing.
- **Latching and impulse switches:** “Operation” chooses whether only “on” counts (default for the latching switch), every change counts (default for the impulse switch) or the roller shutter moves as long as the switch is “on”. On switching off comes the stop: only if the roller shutter is still moving, provided the cover reports “opening/closing”, otherwise always.
- **Separate entity for the long press:** for devices that report short and long as separate entities; also without teaching in.

## Services (for your own automations)

The target is always a roller shutter (any of its entities, its device or an area) or a group (one of its entities or its device; then staggered like the group buttons). The precedence is the same as for operation by hand (weather protection, alarm, window, motor protection); services do not count for play protection, but an existing lock applies to them too.

For a single roller shutter the call reports an error if it cannot be carried out; the other targets are served anyway. When **moving a group** there is no error message for skipped members: those locked because of play protection appear only in the Home Assistant log (level info), those locked by an alarm are silently skipped.

- `shuttermind.move`: move to `position` (0–100). `pause`: `configured` (default, as set on the roller shutter) or `none` (the automation takes over again at the next event); instead of the configured end `duration` or `until` (time of day, next time, or date with time); `reason` appears in the status and the log.
- `shuttermind.pause`: stop automation without moving (`duration` or `until`, otherwise as configured; `reason`). Needs an enabled “Manual” mode. For a group all members pause where it is enabled; if it is switched off on one, the error message names it (members without the mode altogether are skipped).
- `shuttermind.resume`: end the pause and move to the calculated position at once.
- `shuttermind.set_mode_temporarily`: switch a mode switch (roller shutter or collective switch of a group) temporarily with `enabled` and `duration` or `until`, e.g. “cat protection on until 18:00”. Afterwards the previous state applies again; whoever switches it meanwhile ends the period. The period survives a restart; the tile shows “On until …” or “Off until …”. In the cards the same works without an automation: **long-press a mode tile** (or right-click), then choose “for 1 / 2 / 4 h” or “until” a time.

## Events (for your own automations)
- `shuttermind_cover_moved`: after every automatic move command. Fields: `entity_id`, `name`, `position`, `service`, `reason`, `mode`.
- `shuttermind_cover_failed`: when a roller shutter does not reach its position even after the retries. Fields: `entity_id`, `name`, `requested`, `actual`, `attempts`.
- `shuttermind_manual_override`: start of a manual pause. Fields: `entity_id`, `name`, `source` (`room_cover`, `wall_switch`, `external`, `automation`), `until`, `end_reason`.
- `shuttermind_slumber_latch`, `shuttermind_play_protection`, `shuttermind_heat_protection`, `shuttermind_weather_protection`, `shuttermind_reset`: state changes of the respective function, with `name` and `entity_id`, depending on the event also `state` (`set`, `cleared`, `relaxed`, `closed`, `locked`, `unlocked`), `reason` and `mode`. Identifiers are English; texts such as `reason` follow the system language.

In trial mode these events are not triggered because nothing is moved.

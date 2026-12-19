# Page reference

For each page of the panel a picture per section, followed by an explanation of its fields. The texts come from the interface itself. Fields only shown in expert mode follow the picture as an addition. The guide: [Manual](HANDBUCH_EN.md).

<!-- inhalt -->
**Contents**

- [Overview](#overview)
  - [Roller shutters and groups](#roller-shutters-and-groups)
- [Setup assistant](#setup-assistant)
  - [Step 0: Start – begin empty or copy](#step-0-start--begin-empty-or-copy)
  - [Step 1: Drive](#step-1-drive)
  - [Step 2: Window](#step-2-window)
  - [Step 3: Time](#step-3-time)
  - [Step 4: Manual operation](#step-4-manual-operation)
  - [Step 5: Slumber mode](#step-5-slumber-mode)
  - [Step 6: Heat protection](#step-6-heat-protection)
  - [Step 7: Weather protection](#step-7-weather-protection)
  - [Step 8: Limit/lock](#step-8-limitlock)
  - [Step 9: Special periods](#step-9-special-periods)
  - [Step 10: Order of the modes](#step-10-order-of-the-modes)
  - [Step 11: Check and create](#step-11-check-and-create)
  - [After creating](#after-creating)
- [Edit a roller shutter](#edit-a-roller-shutter)
  - [Tab “General”](#tab-general)
  - [Tab “Window”](#tab-window)
  - [Tab “Wall switches”](#tab-wall-switches)
  - [Tab “Modes”](#tab-modes)
  - [Tab “Test”](#tab-test)
  - [Tab “Diagnostics”](#tab-diagnostics)
- [The modes in detail](#the-modes-in-detail)
  - [Mode “Special period” – ⚙ General](#mode-special-period---general)
  - [Mode “Special period” – 📆 Period](#mode-special-period---period)
  - [Mode “Special period” – 🕓 Time of day and position](#mode-special-period---time-of-day-and-position)
  - [Mode “Time” – ⚙ General](#mode-time---general)
  - [Mode “Time” – ❄ Winter schedule](#mode-time---winter-schedule)
  - [Mode “Time” – ☀ Summer schedule](#mode-time---summer-schedule)
  - [Mode “Time” – ⚖ Alternative position](#mode-time---alternative-position)
  - [Mode “Manual” – ⚙ General](#mode-manual---general)
  - [Mode “Manual” – ⏱ Pause](#mode-manual---pause)
  - [Mode “Manual” – 🛡 Play protection](#mode-manual---play-protection)
  - [Mode “Limit/lock” – ⚙ General](#mode-limitlock---general)
  - [Mode “Limit/lock” – 📏 Positions](#mode-limitlock---positions)
  - [Mode “Limit/lock” – ⚖ Condition](#mode-limitlock---condition)
  - [Mode “Heat protection” – ⚙ General](#mode-heat-protection---general)
  - [Mode “Heat protection” – ☀ Trigger](#mode-heat-protection---trigger)
  - [Mode “Heat protection” – ↕ Position & times](#mode-heat-protection---position--times)
  - [Mode “Heat protection” – 🖼 Orientation & shade](#mode-heat-protection---orientation--shade)
  - [Mode “Heat protection” – 🌤 Weather station](#mode-heat-protection---weather-station)
  - [Mode “Slumber mode” – ⚙ General](#mode-slumber-mode---general)
  - [Mode “Slumber mode” – ❄ Winter schedule](#mode-slumber-mode---winter-schedule)
  - [Mode “Slumber mode” – ☀ Summer schedule](#mode-slumber-mode---summer-schedule)
  - [Mode “Slumber mode” – 🔒 Stays closed](#mode-slumber-mode---stays-closed)
  - [Mode “Weather protection” – ⚙ General](#mode-weather-protection---general)
  - [Mode “Weather protection” – 🌪 Triggers](#mode-weather-protection---triggers)
  - [Mode “Weather protection” – 📡 Sensors](#mode-weather-protection---sensors)
- [Groups](#groups-1)
  - [Tab “Group”](#tab-group)
  - [Tab “Modes”](#tab-modes-1)
  - [Tab “Order”](#tab-order)
- [Settings for all roller shutters](#settings-for-all-roller-shutters)
  - [Tab “General”](#tab-general-1)
  - [Tab “Weather”](#tab-weather)
  - [Tab “Move commands”](#tab-move-commands)
  - [Tab “Alarms & messages”](#tab-alarms--messages)
  - [Tab “Log”](#tab-log)
  - [Tab “Diagnostics”](#tab-diagnostics-1)
  - [Tab “Backup”](#tab-backup)
<!-- /inhalt -->

## Overview

The panel's start page shows all roller shutters and groups. From here you add new ones and open them for editing.

### Roller shutters and groups

#### Roller shutters

![Roller shutters (3)](bilder/en/seiten/uebersicht-liste-1.png)

Buttons:

- **+ Roller shutter** – Starts the assistant for a new roller shutter.
- **To the measurement run** – Jumps to the “Test” tab for the measurement run of the roller shutter.
- **Edit** – Opens the entry for editing.
- **Delete** – Deletes the entry (after confirmation).
- **End trial mode** – Ends trial mode: the roller shutter now really moves.

#### Groups

![Groups (1)](bilder/en/seiten/uebersicht-liste-2.png)

Operate several roller shutters together and give them shared rules, e.g. all roof windows. You operate them with the group card on the dashboard.

Buttons:

- **+ Group** – Creates a new group.
- **Edit** – Opens the entry for editing.
- **Delete** – Deletes the entry (after confirmation).

## Setup assistant

The assistant guides you step by step through a new roller shutter and creates it in trial mode at the end. Every step can be changed with “Back”; nothing is saved until “Create”.

### Step 0: Start – begin empty or copy

#### How do you want to start?

![How do you want to start?](bilder/en/seiten/assistent-start-1.png)

> The assistant asks short questions, usually about 5 minutes. Nothing is created until the very end with “Create”; until then you can go back at any time. A rule that tells the roller shutter what to do (e.g. time, heat protection, weather protection) is called a “mode” here; the assistant asks about them one by one.

> A template is copied once; later changes there do not affect the new roller shutter. You go through the same steps as with the guided questions, just already filled in.

Buttons:

- **📋 Like “Office”** – Takes over the settings of this existing roller shutter as a template. You go through the same steps, just with the values of that roller shutter already filled in.
- **✨ Guided questions** – The assistant guides you through the setup step by step with questions.
- **Without assistant (empty form)** – Opens the empty form, without questions.

### Step 1: Drive

#### Which roller shutter?

![Which roller shutter?](bilder/en/seiten/assistent-antrieb-1.png)

- **Roller shutter (cover)** – The cover entity of the shutter that Shuttermind controls.
- **Name** – The roller shutter's name in Shuttermind, e.g. “Living room left”.
- **Display name in the cards** – Empty = same as “Name”. Applies only in the cards; device, entities and panel keep the name.
- **Default position (required)** (number, %) – Required. The position the roller shutter stays at when no mode wants anything else, e.g. during the day after opening. 100 % = fully open, so nobody is locked out.
- **How is this roller shutter operated?** (choice) – How the roller shutter is operated; if unsure, leave the choice as it is: the measurement run finds out later. “Only via Home Assistant”: the roller shutter is controlled only through cards, groups, wall switches, automations and Home Assistant. “Also on the drive itself”: the roller shutter has controls of its own (radio remote, button on the motor, manufacturer app); every movement without a Shuttermind command counts as manual operation and can trigger wrongly when frozen or blocked. The measurement run can determine this later. Choices: – still open (measurement run) – · Also on the drive itself · Only via Home Assistant.

> 🔎 Choose the cover first – then Shuttermind shows here what it can do.

- **Position can be set** (choice) – Can the drive move to any percentage? With “no”, intermediate values (e.g. 30 %) are not allowed. Determined by the measurement run. Choices: – still open (measurement run) – · Yes · No.
- **Stop possible** (choice) – Does the drive really stop on “Stop”? The measurement run stops it while closing. Choices: – still open (measurement run) – · Yes · No.
- **Reports “opening/closing”** (choice) – Does the drive report “opening/closing”? If not, after a command Shuttermind assumes a movement for the travel time below (display, stop, position check); travel times and delay are then required. Choices: – still open (measurement run) – · Yes · No.
- **Feedback delay** (number, s) – For drives whose position is only polled at intervals (e.g. FRITZ!Box every 30 seconds): feedback arrives this much later. Shuttermind then counts reports as its own movement that much longer (instead of manual operation) and checks the target accordingly later. 0 = immediate feedback.
- **Direction inverted (0 % = open)** (tick box) – Only for drives where 0 % means “open”. Shuttermind then converts.

**⏱️ Travel times**

- **Travel time up** (number, s) – Time the roller shutter needs from fully closed to fully open. Partial movements are calculated proportionally.
- **Travel time down** (number, s) – Seconds the drive needs from fully open to fully closed (the measurement run fills it in).

**🛡️ Pauses and protection**

- **Motor protection: travel time per hour** (number, min) – The automation drives at most this long per hour, then it waits. Never slowed: manual operation, weather protection, alarm and opening with the window open. Without a measured travel time, 45 seconds count for the full way. 0 = off.

> 🎓 More fine settings (e.g. pauses, minimum change, icons) are hidden and available in expert mode: ⚙ Settings → “General” tab → “Display” card.

### Step 2: Window

#### Is there a window or door contact?

![Is there a window or door contact?](bilder/en/seiten/assistent-fenster-1.png)

> So that the roller shutter does not close e.g. while the patio door is open. If the window has several sensors (e.g. door and window), enter all of them.

Buttons:

- **Yes** – Answers the assistant's question with yes and shows the related settings.
- **No** – Answers the question with no; the step is skipped.

<!-- -->

- **Sensor** – The sensor on the window or door.
- **Type of sensor** (choice) – Choices: Contact (closed / open) · Handle (closed / tilted / open).

Buttons:

- **+ Another sensor** – Adds another sensor.

<!-- -->

- **Roller shutter** (choice) – With the window open the roller shutter moves to this fixed position instead (e.g. 100 % = fully open so nobody gets locked out). Choices: Move to fixed position · Keep minimum position · Change nothing.
- **Position** (number, %) – Target position in percent (0 % = fully closed, 100 % = fully open).

### Step 3: Time

#### Should the roller shutter close in the evening and open in the morning?

![Should the roller shutter close in the evening and open in the morning?](bilder/en/seiten/assistent-zeit-1.png)

> Winter and summer schedule are switched on separately. In the morning closing ends, then the default position (100 %) takes over; “Open by itself (instead of default position)” is only needed for a different position.

Buttons:

- **Yes** – Answers the assistant's question with yes and shows the related settings.
- **No** – Answers the question with no; the step is skipped.

<!-- -->

- **Drive the same way in summer (summer schedule like winter schedule)** (tick box) – Otherwise the summer schedule of its own applies in summer (see tab below).

> The summer schedule is switched off: in summer this mode does not move. Switch it on below in the “Summer schedule” tab or tick the box above.

**Winter schedule** – When the roller shutter closes in this season and when it stops staying closed.

- **Switch schedule on** (tick box) – Off: in this season the mode reports nothing (e.g. in summer it stays open in the evening so heat can escape).

**Close from** – From this time it closes and stays closed until the opening time is reached (also past midnight).

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time · By brightness.
- **Sun event** (choice) – Blue and golden hour are twilight times around sunrise and sunset (sun just below or above the horizon). Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.
- **Position when closing** (number, %) – 0 % = fully closed.

**Closing ends / open from** – From this time the closed state is over.

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time · By brightness.
- **Sun event** (choice) – Blue and golden hour are twilight times around sunrise and sunset (sun just below or above the horizon). Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.
- **Open by itself (instead of default position)** (tick box) – Off (default): the mode reports nothing afterwards, the default position takes over. On: the mode moves to the position below itself and holds it until the evening.
- **Position when opening** (number, %) – Position the mode moves to when opening; only effective with “Open by itself”.

**Weekends and public holidays**

- **On weekends and public holidays** (choice) – Public holidays follow the federal state under “Settings for all roller shutters”. “Not at all” keeps the roller shutter closed over the whole free weekend until a working day begins. Choices: Like working days · Open later · Do not open at all.

> IN ONE SENTENCE Close from Blue hour end (evening) to ? %. From Golden hour start (morning) the mode reports nothing more and the default position takes over.

**Summer schedule** – When the roller shutter closes in this season and when it stops staying closed.

- **Same as winter schedule** (tick box) – On: the summer schedule takes over all settings of the winter schedule (later changes too). Off: you set it separately.
- **Switch schedule on** (tick box) – Off: in this season the mode reports nothing (e.g. in summer it stays open in the evening so heat can escape).

> IN ONE SENTENCE The Summer schedule is switched off – in this season the mode reports nothing.

- **Alternative position (winter)** (number, %) – Applies instead of the normal position while the condition under “Alternative position” is met (e.g. only close to 50 % when nobody is on the balcony). Empty = not used.
- **Alternative position (summer)** (number, %) – Applies instead of the normal position while the condition under “Alternative position” is met (e.g. only close to 50 % when nobody is on the balcony). Empty = not used.

**When does the alternative closing position apply?** – Only while a condition is met is the schedule's “alternative position” used, otherwise the normal one. Example: motion sensor on the balcony must be “off” for 10 minutes.

> No condition set – the alternative position is then never used.

Buttons:

- **+ Add condition** – Creates a condition. You choose the entity (sensor or switch) and the kind of comparison (switch on/off, number above/below a threshold, text state, age of an event). “Only after” requires it to be met without interruption for that long, “Follow-on time” keeps it active after it ends, and “If the entity fails” decides whether it then counts (recommended: does not count). With several conditions you choose AND (all) or OR (one is enough).

### Step 4: Manual operation

#### Should manual operation pause the automation?

![Should manual operation pause the automation?](bilder/en/seiten/assistent-manuell-1.png)

> Otherwise the automation overrides what you set by hand.

Buttons:

- **Yes** – Answers the assistant's question with yes and shows the related settings.
- **No** – Answers the question with no; the step is skipped.

**How long does the automation pause?** – As soon as someone operates the roller shutter by hand, the automation stops. Choose here when it takes over again; at the latest after the maximum duration the pause always ends. The same choice exists as the entity “Manual pause ends” on the device and in the card.

<!-- -->

- **The pause ends** (choice) – The automation takes over at the next of the sun events below. Choices: at the sun event · at the next movement of the automation.
- **Event 1** (choice) – Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).

Buttons:

- **×** – Remove event.

<!-- -->

- **Event 2** (choice) – Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).

Buttons:

- **+ Add event** – Adds another sun event.

<!-- -->

- **At the latest after** (number, h) – Even without an event the pause ends after this time (default 12 hours).
- **Pause ends when the automation switch is turned off and on** (tick box) – On: turning the automation off and on ends the pause immediately.

**How does Shuttermind detect manual operation?**

**Wall switches** – Buttons on the wall (e.g. Homematic) control the roller shutter through Shuttermind. For each wall switch you give the entity of the open and the close button. After teaching in you choose per button what a short and a long press does; until then every report counts as “open” or “close”. With “Teach in” Shuttermind detects the switch type itself; no entities need to be entered for that.

- **Shuttermind moves the roller shutter on button press** (tick box) – Off if the switch is wired directly to the drive: then the button only pauses the automation.

> No wall switch yet. Without one Shuttermind only detects movements of the cover itself.

Buttons:

- **+ Add wall switch** – Adds another wall switch for this roller shutter.

**Play protection** – If it is operated too often in a short time, Shuttermind locks the room cover for a while – against children playing with it. Operations via the room cover and wall switch buttons are counted. The room cover is locked; a switch wired to the drive cannot be locked by Shuttermind. Stop always remains possible.

<!-- -->

- **Switch play protection on** (tick box) – Off: operation is never locked.
- **Operations** (number) – This many operations trigger the lock.
- **within** (number, s) – Period in which the operations are counted.
- **Lock lasts** (number, min) – Afterwards operation is free again. The “Lift operation lock” button does it immediately.

> The lock also remains after a restart. It is visible in the sensor “Operation locked until” and in the event shuttermind_play_protection.

### Step 5: Slumber mode

#### Should the roller shutter stay closed, e.g. in the morning, until someone opens it by hand?

![Should the roller shutter stay closed, e.g. in the morning, until someone opens it by hand?](bilder/en/seiten/assistent-schlummer-1.png)

> Unlike the time schedule it does not open by itself in the morning: slumber mode closes at the time you set next and stays closed until someone lifts it (e.g. by opening by hand) – even if other modes would open.

Buttons:

- **Yes** – Answers the assistant's question with yes and shows the related settings.
- **No** – Answers the question with no; the step is skipped.

**Winter schedule** – When the roller shutter closes in this season. A time applies from when it occurs until the event “Trigger valid until” (“More settings” section) – so after a restart in the middle of the day it does not close retroactively.

<!-- -->

- **Switch schedule on** (tick box) – Off: in this season slumber mode triggers nothing.

**Close from** – From this time the roller shutter closes and stays closed.

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time.
- **Sun event** (choice) – Blue and golden hour are twilight times around sunrise and sunset (sun just below or above the horizon). Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.

Buttons:

- **Remove time** – Removes this closing time.
- **+ Add closing time** – Adds another time at which to close; the earliest applies.

<!-- -->

- **Position when closing** (number, %) – 0 % = fully closed. Slumber mode moves to this position and holds it.

> IN ONE SENTENCE Close from Blue hour end (evening) to ? %.

**Summer schedule** – When the roller shutter closes in this season. A time applies from when it occurs until the event “Trigger valid until” (“More settings” section) – so after a restart in the middle of the day it does not close retroactively.

- **Same as winter schedule** (tick box) – On: the summer schedule takes over all settings of the winter schedule (later changes too). Off: you set it separately.
- **Switch schedule on** (tick box) – Off: in this season slumber mode triggers nothing.

> IN ONE SENTENCE Close from Nautical dawn to ? %.

**How long does the roller shutter stay closed?** – Slumber mode never opens on its own. As soon as it closes, it holds the roller shutter. This then applies regardless of time of day and season – until it is lifted.

> If something else took over the roller shutter (manual pause, higher mode, limit/lock), it then returns to the slumber mode position provided the trigger still applies (“Trigger valid until”). Otherwise holding ends.

- **Trigger valid until** (choice) – Up to this event (after the trigger) it may still trigger. Default: end of golden hour (morning) – so it does not close retroactively during the day. Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).

Buttons:

- **+ Set automatic end** – Sets when a slumber or hold state ends by itself (time or sun event).

> Every change is logged with time and reason: sensor “Slumber mode state” (attribute log), in the logbook and as event shuttermind_slumber_latch. The “Cancel slumber mode” button lifts it by hand.

**After lifting** – How slumber mode can be lifted and what happens afterwards.

<!-- -->

- **Opening by hand lifts it** (tick box) – On: opening lifts it, the next mode applies immediately. “Close” and “Stop” leave it in place. Off: operating only starts the manual pause, it keeps holding.
- **Pause after lifting slumber mode** (tick box) – On: after lifting, the time mode reports nothing until its next time – otherwise it would close again right away. Off: it decides immediately.
- **No pause after lifting slumber mode** (number, s) – Wall switches: this long afterwards a button moves without pausing the automation (against accidental double presses).

### Step 6: Heat protection

#### Should there be shading in heat and sun?

![Should there be shading in heat and sun?](bilder/en/seiten/assistent-hitze-1.png)

> This needs a brightness sensor (lux) and the outdoor temperature; both apply to all shutters and are entered only once (settings → “Weather” tab). Without them this mode never moves.

Buttons:

- **Yes** – Answers the assistant's question with yes and shows the related settings.
- **No** – Answers the question with no; the step is skipped.

> The settings for all roller shutters are still missing: Lux sensor, Outdoor temperature. You can continue anyway and add it later.

**Where does heat protection move to?**

<!-- -->

- **Position when closing** (number, %) – Heat protection moves to this position, usually almost fully closed (e.g. 5 %).
- **Never open further (only shade what is open)** (tick box) – On: if the roller shutter is already lower than the closing position, it stays there instead of opening for it. After relaxing, the next mode or the default position decides as usual.

**How warm must it be?** – It only closes when it is bright enough and inside and outside are above the thresholds at the same time. The sun must also be above the horizon.

- **Indoor temperature of this room** – Temperature sensor in the room.
- **Inside above** (number, °C) – Only close if the room is warmer.
- **Stays closed while inside above** (number, °C) – Optional (hysteresis): heat protection stays closed until the indoor temperature drops below this value – then it relaxes after the delay. Must be below “Inside above”. Empty = temperature only counts for closing.
- **Outside above** (number, °C) – And at the same time it is warmer outside (outdoor temperature from the weather station). Both conditions must be met.
- **Stays closed while outside above** (number, °C) – Optional (hysteresis): the same for the outdoor temperature. Must be below “Outside above”. Empty = temperature only counts for closing.

**The window** – Where the sun falls on the window from. Without an orientation the sun is not checked: heat protection then works only with brightness, sun height and temperatures.

- **Orientation** (number, °) – Direction the window faces: 0 = north, 90 = east, 180 = south, 270 = west. Empty = do not check.
- **Tilt** (number, °) – 90 = vertical wall, small values = flat roof window.
- **Window width** (number, m) – Only for roof shading: the whole window must be in the shade.
- **Minimum irradiation** (number) – Cosine of the angle of incidence (1 = sun straight from the front). Grazing light below it does not count. Default 0.1.

> 🧭 Sun now: not yet known (the roller shutter must be saved and have a heat protection mode).

**Shading** – What takes the sun away from the window. You can combine several (e.g. roof and neighbouring house): the window is shaded as soon as one of them shades it. A shaded heat protection behaves like “too dark”: it does not close, and a closed one only relaxes after the relax delay.

> No shading.

Buttons:

- **+ Canopy** – Adds an obstacle that blocks the sun (overhang, roof or horizon) with its own dimensions.
- **+ Roof** – Adds an obstacle that blocks the sun (overhang, roof or horizon) with its own dimensions.
- **+ Horizon** – Adds an obstacle that blocks the sun (overhang, roof or horizon) with its own dimensions.

**Sun path** – Where the sun is over the year (today, solstices, equinox) – with what takes the sun away from the window. The chart follows your input immediately, even without saving. Without a window orientation you only see the horizon profile.

> Calculating …

**How bright must it be?** – Brightness is measured relative to what would be expected under a clear sky at the current sun height (clarity in percent). The thresholds move continuously with the sun – there are no steps at which the roller shutter moves back and forth in the evening.

> 🌤 Brightness now: not yet known (the roller shutter must be saved and the weather station set up).

<!-- -->

- **Close from** (number, %) – From this clarity (without interruption, see delay) it closes. 100 % = as bright as under a clear sky.
- **Delay when closing** (number, min) – The brightness must stay above “Close from” this long without interruption. Every interruption restarts – a brief cloud shadow triggers nothing.
- **Relax below** (number, %) – Below this clarity (without interruption) it relaxes. Must be less than “Close from” (hysteresis).
- **Delay when relaxing** (number, min) – The brightness must stay below “Relax below” this long without interruption. Afterwards heat protection reports nothing; the next mode or the default position opens.
- **Sensor factor** (number, %) – Adjusts your lux sensor to the model. If on a clear day the sensor measures only 70 % of the expected value (clarity about 70 %), enter 70. Empty = central value (with own lux sensor: 100 %).

**History** – This is how the thresholds look over the day – today and on recent days – compared with your real brightness. If the orange line stays above the red one for long, the roller shutter closes; if on a clear day it is clearly below the grey curve, the sensor factor helps. The chart follows your input immediately, even without saving.

Buttons:

- **◀ earlier** – Moves the entry forward in the order.
- **later ▶** – Moves the entry back in the order.

> Calculating …

**When is heat protection active?** – Outside these conditions heat protection does nothing; one already closed only relaxes after the delay (no flapping).

<!-- -->

- **Minimum sun height in the morning** (number, °) – Before noon (sun east of south) only from this height. Below it the clarity is too inaccurate.
- **Minimum sun height in the evening** (number, °) – In the afternoon and evening (sun west of south) heat protection is only active while the sun is at least this high.

Buttons:

- **+ Set start time** – Gives the period a start time; without one it starts at the beginning of the day.
- **+ Set end time** – Gives the period an end time; without one it lasts until the end of the day.

**After a restart** – Right after Home Assistant starts, heat protection should not have to wait the full delay.

<!-- -->

- **Start-up phase lasts** (number, min) – This long after the start the shortened delay applies. 0 = no special treatment. Empty = central.
- **Delay during start-up phase** (number, min) – Applies in the start phase to closing and relaxing. 0 = immediately. Empty = central.

**Weather station of this roller shutter** – Normally the weather station you set once under “Settings for all roller shutters” applies. Only if this roller shutter needs other sensors (e.g. a lux sensor on the south side), enter them here.

- **Lux sensor** – Empty = central.
- **Outdoor temperature** – Empty = central.

> 💡 The current state and the values the decision is based on are in the sensor “Heat protection” on the device (with a log of the last changes).

### Step 7: Weather protection

#### Should there be protection in storm, rain, thunderstorm or hail?

![Should there be protection in storm, rain, thunderstorm or hail?](bilder/en/seiten/assistent-wetter-1.png)

> This needs at least one weather sensor (e.g. wind, rain or a warning); they apply to all shutters and are entered only once (settings → “Weather” tab). Without a sensor the protection never triggers.

Buttons:

- **Yes** – Answers the assistant's question with yes and shows the related settings.
- **No** – Answers the question with no; the step is skipped.

> If several are active at once, the topmost trigger applies; change the order with ▲▼.

**Hail** – An active warning that mentions the keyword (e.g. NINA), or an own hail sensor.

<!-- -->

- **Switch trigger on** (tick box) – Switches this trigger on or off. When off the settings stay visible but have no effect.
- **Position when triggered** (number, %) – 0 % = fully closed, 100 % = fully open.
- **Keyword for hail** – If this word is in the headline of an active warning, it counts as a hail warning. Separate several with commas. Empty = central.
- **Trigger only after** (number, min) – The condition must be present this long without interruption (0 = immediately). Empty = central.
- **Release only after** (number, min) – It must be calm this long before the protection ends. Empty = central.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

**Storm** – Wind gusts from the weather station. Trigger above the upper, release below the lower threshold.

<!-- -->

- **Switch trigger on** (tick box) – Switches this trigger on or off. When off the settings stay visible but have no effect.
- **Position when triggered** (number, %) – 0 % = fully closed, 100 % = fully open.
- **Also on a weather warning** (tick box) – Also while a matching warning is active (often hours before). It only ends when sensor and warning are calm. Keywords: “Settings for all roller shutters”, card “Weather station”.
- **Trigger above** (number, km/h) – Empty = central.
- **Release below** (number, km/h) – The gap to the trigger threshold prevents moving back and forth. Empty = central.
- **Trigger only after** (number, min) – The condition must be present this long without interruption (0 = immediately). Empty = central.
- **Release only after** (number, min) – It must be calm this long before the protection ends. Empty = central.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

**Thunderstorm** – Distance of the last lightning. Trigger when it comes closer, release when it is farther away or has become old.

<!-- -->

- **Switch trigger on** (tick box) – Switches this trigger on or off. When off the settings stay visible but have no effect.
- **Position when triggered** (number, %) – 0 % = fully closed, 100 % = fully open.
- **Also on a weather warning** (tick box) – Also while a matching warning is active (often hours before). It only ends when sensor and warning are calm. Keywords: “Settings for all roller shutters”, card “Weather station”.
- **Trigger when closer than** (number, km) – Empty = central.
- **Release when farther than** (number, km) – The gap to the trigger threshold prevents moving back and forth. Empty = central.
- **Lightning counts at most** (number, min) – Older lightning no longer counts as a thunderstorm. Empty = central.
- **Trigger only after** (number, min) – The condition must be present this long without interruption (0 = immediately). Empty = central.
- **Release only after** (number, min) – It must be calm this long before the protection ends. Empty = central.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

**Rain** – Precipitation rate from the weather station (rain now, not the daily amount).

<!-- -->

- **Switch trigger on** (tick box) – Switches this trigger on or off. When off the settings stay visible but have no effect.
- **Position when triggered** (number, %) – 0 % = fully closed, 100 % = fully open.
- **Also on a weather warning** (tick box) – Also while a matching warning is active (often hours before). It only ends when sensor and warning are calm. Keywords: “Settings for all roller shutters”, card “Weather station”.
- **Trigger above** (number, mm/h) – Empty = central.
- **Release below** (number, mm/h) – The gap to the trigger threshold prevents moving back and forth. Empty = central.
- **Trigger only after** (number, min) – The condition must be present this long without interruption (0 = immediately). Empty = central.
- **Release only after** (number, min) – It must be calm this long before the protection ends. Empty = central.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

**Sensors of this roller shutter** – Normally the sensors from “Settings for all roller shutters” (weather station) apply. Only if this roller shutter needs others, enter them here.

<!-- -->

- **Wind gusts** – Empty = central.
- **Precipitation rate** – Empty = central.
- **Lightning distance** – Empty = central.
- **Time of last lightning** – Empty = central.
- **Hail sensor** – Optional: on = hail. Empty = central.

**Own warning sensors**

> None of its own: the central warning sensors apply.

Buttons:

- **+ Add warning sensor** – Adds a sensor that provides a weather warning (e.g. storm, hail).

> 💡 If a sensor or the warning source fails during a running protection, the protection stays until values arrive again. A failed sensor never triggers anew. You end it by hand in the card with “Reset” or by switching the mode off.

### Step 8: Limit/lock

#### Is there anything that should limit the roller shutter?

![Is there anything that should limit the roller shutter?](bilder/en/seiten/assistent-begrenzer-1.png)

> Several are possible. If none fits, just “Next”.

> Any limit/lock can also be tied to a condition: an entity such as a light, a door lock or presence. It then only applies while the condition is met. You set this after adding it, under “When does the limit/lock apply?”.

- **Name** – Display name.

**What should the limit/lock do?** – It holds a fixed position, limits the roller shutter to a range or blocks automatic movements. 0 % = fully closed, 100 % = fully open.

- **Type of limit/lock** (choice) – Choices: Fixed position (e.g. midday nap) · Limits (e.g. cat protection) · Block (e.g. frost).
- **Fixed position** (number, %) – The roller shutter moves to this position and holds it while the limit/lock is active – e.g. 10 % for a midday nap. Counts like a normal mode by its place in the mode list: the higher it is, the more it wins.

> ✋ Order decides: if it is above “Manual”, the wall buttons have no effect while it is active, not even afterwards. If it is below, your hand comes first.

> 💡 Example midday nap: fixed position 10 %. Place the limit/lock in the mode list above slumber mode and time mode, then it holds its position until you switch the switch off.

**When does the limit/lock apply?** – Without a condition the limit/lock applies while its switch is on. With a condition additionally only while it is met. If an entity fails, the condition counts as not met (default) – so nobody gets locked out.

> No condition – the limit/lock applies while its switch is on.

Buttons:

- **+ Add condition** – Creates a condition. You choose the entity (sensor or switch) and the kind of comparison (switch on/off, number above/below a threshold, text state, age of an event). “Only after” requires it to be met without interruption for that long, “Follow-on time” keeps it active after it ends, and “If the entity fails” decides whether it then counts (recommended: does not count). With several conditions you choose AND (all) or OR (one is enough).

> 💡 Example burglary protection: type “Fixed position” at 0 %, condition on any entity, e.g. a locked door lock (more conditions with AND, e.g. light off or nobody home). With “Only after” (e.g. 2 min) an accidental lock does nothing. If the limit/lock is above the Time mode in the mode list, it closes before the regular closing time; when the condition ends, the other modes decide anew and anything missed is caught up. With the type “Limit” you can limit in the same way, e.g. never fully closed while an entity is on.

**Should “Midday nap” be on or off after creating?**

Buttons:

- **On** – The limit/lock is switched on after creating and takes effect immediately (with a condition: as soon as it is met).
- **Off** – The limit/lock is switched off after creating and only takes effect when you switch it on (card, device or automation).

> It only takes effect once you switch its switch on (card, device or automation).

<!-- -->

- **Always visible in the card** (tick box) – Otherwise the switch is behind the gear.
- **Confirm when switching in the card** (choice) – Against accidental taps in the roller shutter and group card. Device page and automations still switch directly. Choices: No · When switching off · When switching on · Always.

Buttons:

- **Remove “Midday nap”** – Removes this mode from the assistant draft immediately, without asking; nothing is created until the end.
- **+ Midday nap (fixed position)** – Adds a limit/lock as a fixed position (e.g. nap).
- **+ Pet / airing (limit)** – Adds a limit that confines the roller shutter to a range (e.g. pet, ventilation).
- **+ Frost (block)** – Adds a lock that prevents automatic moves (e.g. in frost).

### Step 9: Special periods

#### Are there special periods?

![Are there special periods?](bilder/en/seiten/assistent-sonder-1.png)

> For example Christmas: open longer in the evening. If not, just “Next”.

- **Name** – Display name.

**Period** – On which days should the special period apply?

- **Starts on** (choice) – First day of the period. Choices: Named date · Specific date · Public holiday.
- **Date** (choice) – Calculated anew every year (e.g. the 1st of Advent). Choices: 1st Advent · Epiphany · Silvester.
- **Shift days** (number, days) – −1 = one day before, +1 = one day after.
- **Ends on (inclusive)** (choice) – Last day. If it is before the start, the period ends in the following year (e.g. 1st of Advent to 6 January). Choices: Named date · Specific date · Public holiday.
- **Repeat every year** (tick box) – On: applies every year. Off: once – after the last day this mode switches itself off.

**Time of day and position** – At what time on these days and to which position?

**Time window from** – Start of the daily window.

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time.
- **Time** (time) – Fixed time of day at which the event occurs.
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.

**Time window to** – End of the window. If it is before the start (e.g. 00:00), the window ends on the following day.

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time.
- **Time** (time) – Fixed time of day at which the event occurs.
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.
- **Position in the time window** (number, %) – Outside the time window the mode reports nothing – then the other modes decide.

> 💡 Example Christmas: 1st of Advent to Epiphany, 16:00 to 00:00, position 100 %. The roller shutter stays open in the evening; at midnight time or slumber mode take over.

Buttons:

- **Remove “Special period”** – Removes this mode from the assistant draft immediately, without asking; nothing is created until the end.
- **+ Special period** – Adds another special period.

### Step 10: Order of the modes

#### In which order do the modes apply?

![In which order do the modes apply?](bilder/en/seiten/assistent-reihenfolge-1.png)

> A mode is a rule that tells the shutter what to do (e.g. Time, Heat protection, Weather protection). If several want something at once, the top one wins. The preset suits most rooms; to change it drag the handle ⠿ or use ▲▼.

Buttons:

- **▲** – Up
- **▼** – Down

### Step 11: Check and create

#### Is everything right?

![Is everything right?](bilder/en/seiten/assistent-pruefen-1.png)

> The roller shutter starts in trial mode: it calculates and displays but does not move yet.

### After creating

#### “Living room” has been created

![“Living room” has been created](bilder/en/seiten/assistent-fertig-1.png)

> 💡 More shutters go faster: choose “+ Next roller shutter” and then “Like …” with this shutter as a template. You go through the same steps already filled in and only change name and cover.

Buttons:

- **🔧 Go to measurement run** – Jumps to the “Test” tab for the measurement run of the roller shutter.
- **+ Next roller shutter** – Starts the assistant for the next roller shutter.
- **To the overview** – Back to the overview of all roller shutters.

## Edit a roller shutter

Each roller shutter has tabs at the top. “General”, “Window”, “Wall switches” and “Modes” define what the shutter does; “Test” and “Diagnostics” check it.

### Tab “General”

#### Roller shutter

![Roller shutter](bilder/en/seiten/editor-allgemein-1.png)

What is the roller shutter called, and which Home Assistant entity should Shuttermind control?

- **Name** – Used as device name and in the entities (e.g. “Office”).
- **Display name in the cards** – Empty = same as “Name”. Applies only in the cards; device, entities and panel keep the name.
- **Roller shutter (cover)** – The roller shutter as Home Assistant knows it (an "entity" named cover.…). Shuttermind opens, closes and moves it to a position.
- **Default position** (number, %) – The roller shutter moves here when no mode wants anything (e.g. in the morning after closing). 100 % = fully open. Only applies while the automation switch is on.

> ⛈ No weather protection set up: Shuttermind does not react to storm, hail or rain for this roller shutter. If needed, add the “Weather protection” mode in the “Modes” tab. Some drives already have their own wind protection.

**🔒 Lock (optional)**

> A switch or sensor from Home Assistant (an "entity") that stops automatic movement.

- **Lock entity** – While it is “on”, Shuttermind does not move this roller shutter automatically (e.g. switch “Cleaning windows”). It catches up afterwards. To block only one direction or with a condition: mode “Limit/lock”, type “Block”.

> 🔧 Trial mode: on – the roller shutter only calculates and does not move. End trial mode

Buttons:

- **End trial mode** – Ends trial mode: the roller shutter now really moves.

#### Drive values

![Drive values](bilder/en/seiten/editor-allgemein-2.png)

Fine settings for how and when commands go to the roller shutter. The defaults suit most drives.

> 🔎 Home Assistant reports for “cover.buero_rollladen” (currently “open”, Position 100 %): Position can be set ✓ yes · set by you: yes Stop possible ✓ yes · set by you: yes Reports “opening/closing” ⏳ not seen yet · set by you: yes Shuttermind detects “opening/closing” during the next movement. If “not seen yet” is still shown afterwards, the drive does not report it: then enter the travel time below.

- **Position can be set** (choice) – Can the drive move to any percentage? With “no”, intermediate values (e.g. 30 %) are not allowed. Determined by the measurement run. Choices: – still open (measurement run) – · Yes · No.
- **Stop possible** (choice) – Does the drive really stop on “Stop”? The measurement run stops it while closing. Choices: – still open (measurement run) – · Yes · No.
- **Reports “opening/closing”** (choice) – Does the drive report “opening/closing”? If not, after a command Shuttermind assumes a movement for the travel time below (display, stop, position check); travel times and delay are then required. Choices: – still open (measurement run) – · Yes · No.
- **How is this roller shutter operated?** (choice) – How the roller shutter is operated; if unsure, leave the choice as it is: the measurement run finds out later. “Only via Home Assistant”: the roller shutter is controlled only through cards, groups, wall switches, automations and Home Assistant. “Also on the drive itself”: the roller shutter has controls of its own (radio remote, button on the motor, manufacturer app); every movement without a Shuttermind command counts as manual operation and can trigger wrongly when frozen or blocked. The measurement run can determine this later. Choices: – still open (measurement run) – · Also on the drive itself · Only via Home Assistant.
- **Feedback delay** (number, s) – For drives whose position is only polled at intervals (e.g. FRITZ!Box every 30 seconds): feedback arrives this much later. Shuttermind then counts reports as its own movement that much longer (instead of manual operation) and checks the target accordingly later. 0 = immediate feedback.
- **Direction inverted (0 % = open)** (tick box) – Only for drives where 0 % means “open”. Shuttermind then converts.

**⏱️ Travel times**

- **Travel time up** (number, s) – Time the roller shutter needs from fully closed to fully open. Partial movements are calculated proportionally.
- **Travel time down** (number, s) – Seconds the drive needs from fully open to fully closed (the measurement run fills it in).

**🛡️ Pauses and protection**

- **Pause between movements (default)** (number, s) – Default for automatic commands of this roller shutter. Each mode can set its own value; otherwise this applies.
- **Motor protection: travel time per hour** (number, min) – The automation drives at most this long per hour, then it waits. Never slowed: manual operation, weather protection, alarm and opening with the window open. Without a measured travel time, 45 seconds count for the full way. 0 = off.

> 🎓 More fine settings (e.g. pauses, minimum change, icons) are hidden and available in expert mode: ⚙ Settings → “General” tab → “Display” card.

*Additionally in expert mode:*

- **Minimum change** – Smaller position changes are not driven (protects the motor). Fully open/closed is always driven.
- **Wait after HA start** – After a restart of Home Assistant, automation and wall switches only act after this time, so that all sensors are available. It does not apply after saving or reloading.
- **Position correction after restart from** – If after the restart the roller shutter differs by more than this many percent from where it was last driven (power failure, wrong drive state, moved by hand), the automation drives it to the calculated target again. 100 = off. Without a position report from the drive nothing is corrected.

### Tab “Window”

#### Window contacts

![Window contacts](bilder/en/seiten/editor-fenster-1.png)

Set here which sensors belong to this roller shutter. A window can have several, e.g. door handle plus a contact per wing of a balcony door.

Buttons:

- **+ Sensor** – Adds another sensor.
- **Remove** – Removes the entry.

<!-- -->

- **Name** – For display only, e.g. “Window”, “Door handle”, “Left wing”.
- **Sensor** – The sensor on the window or door.
- **Type of sensor** (choice) – A door handle sensor can additionally report “tilted”. Choices: Contact (closed / open) · Handle (closed / tilted / open).

#### Window states

![Window states](bilder/en/seiten/editor-fenster-2.png)

The sensors form named states, e.g. “Open” and “Tilted”. The list is checked from top to bottom, the first match applies (this is how you set which sensor “leads”). If none matches, “closed” applies. You set what happens in a state right here; in every mode you can take it over with “Default” or set something of its own.

- **Name of the state** – Name of the window state, e.g. “open” or “tilted”.
- **Conditions** (choice) – Choices: AND (all must match) · OR (one is enough).

Buttons:

- **▲** – Check earlier
- **▼** – Check later
- **Remove** – Removes the entry.
- **×** – Remove condition.
- **+ Condition** – Creates a condition. You choose the entity (sensor or switch) and the kind of comparison (switch on/off, number above/below a threshold, text state, age of an event). “Only after” requires it to be met without interruption for that long, “Follow-on time” keeps it active after it ends, and “If the entity fails” decides whether it then counts (recommended: does not count). With several conditions you choose AND (all) or OR (one is enough).

<!-- -->

- **Roller shutter** (choice) – With the window open the roller shutter moves to this fixed position instead (e.g. 100 % = fully open so nobody gets locked out). Choices: Move to fixed position · Keep minimum position · Change nothing.
- **Position** (number, %) – Target position in percent (0 % = fully closed, 100 % = fully open).

Buttons:

- **+ Add window state** – Adds another window state (e.g. “tilted”) with its own behaviour.

#### Behaviour

![Behaviour](bilder/en/seiten/editor-fenster-3.png)

When a window counts as open or closed and whether it also works without automation.

**⏱️ Wait against double reports**

> Prevents brief tilting or rattling from moving the roller shutter right away.

- **Window counts as open after** (number, s) – The sensor must report “open” this long before the state changes (0 = immediately).
- **Window counts as closed after** (number, s) – Waits after closing before the roller shutter closes again – helpful if the handle briefly reports “closed” when changing from “tilted” to “open”.

**🛡️ Also with automation off**

> With the automation switch off the modes are silent. With this option the window setting still works (e.g. an open balcony door always moves to 100 %).

- **Window setting also applies with automation off** (tick box) – On: the window setting also applies with automation off (fixed position is moved to, minimum position is kept). Off: with automation off nothing moves.

### Tab “Wall switches”

#### Wall switches

![Wall switches](bilder/en/seiten/editor-wandschalter-1.png)

Buttons on the wall (e.g. Homematic) control the roller shutter through Shuttermind. For each wall switch you give the entity of the open and the close button. After teaching in you choose per button what a short and a long press does; until then every report counts as “open” or “close”. With “Teach in” Shuttermind detects the switch type itself; no entities need to be entered for that.

- **Shuttermind moves the roller shutter on button press** (tick box) – Off if the switch is wired directly to the drive: then the button only pauses the automation.
- **Name** – For display only, e.g. “Hallway switch”.

Buttons:

- **Remove** – Removes the entry.

**“Open” button**

<!-- -->

- **Entity** – Detected: Event entity (every report counts).
- **Short press** (choice) – Choices: Roller shutter open · Roller shutter close · Stop · Move to position … · Mode “Christmas” on/off · Mode “Time” on/off · Mode “Manual” on/off · Mode “Nap” on/off · Mode “Heat protection” on/off · Mode “Slumber mode” on/off · Pause automation · Lift slumber mode · Suspend heat protection today / resume · Lift everything · Lift manual pause · Do nothing.
- **Long press** (choice) – Choices: Roller shutter open · Roller shutter close · Stop · Move to position … · Mode “Christmas” on/off · Mode “Time” on/off · Mode “Manual” on/off · Mode “Nap” on/off · Mode “Heat protection” on/off · Mode “Slumber mode” on/off · Pause automation · Lift slumber mode · Suspend heat protection today / resume · Lift everything · Lift manual pause · Do nothing.

> Selectable only after teaching in. Until then every report counts as “open” or “close”.

- **Own entity for long press** – Only for devices that report the long press as a separate entity.

**“Close” button**

- **Entity** – Detected: Event entity (every report counts).
- **Short press** (choice) – Choices: Roller shutter open · Roller shutter close · Stop · Move to position … · Mode “Christmas” on/off · Mode “Time” on/off · Mode “Manual” on/off · Mode “Nap” on/off · Mode “Heat protection” on/off · Mode “Slumber mode” on/off · Pause automation · Lift slumber mode · Suspend heat protection today / resume · Lift everything · Lift manual pause · Do nothing.
- **Long press** (choice) – Choices: Roller shutter open · Roller shutter close · Stop · Move to position … · Mode “Christmas” on/off · Mode “Time” on/off · Mode “Manual” on/off · Mode “Nap” on/off · Mode “Heat protection” on/off · Mode “Slumber mode” on/off · Pause automation · Lift slumber mode · Suspend heat protection today / resume · Lift everything · Lift manual pause · Do nothing.

> Selectable only after teaching in. Until then every report counts as “open” or “close”.

- **Own entity for long press** – Only for devices that report the long press as a separate entity.

Buttons:

- **🎓 Teach in** – Starts learning: you press the keys on the wall switch and the panel recognises them.

<!-- -->

- **Name** – For display only, e.g. “Hallway switch”.

Buttons:

- **Remove** – Removes the entry.

<!-- -->

- **Entity** – Optional – leave empty if this direction does not exist.

Buttons:

- **🎓 Teach in again** – Starts learning: you press the keys on the wall switch and the panel recognises them.
- **+ Add wall switch** – Adds another wall switch for this roller shutter.

### Tab “Modes”

#### Order of the modes

![Order of the modes](bilder/en/seiten/editor-modi-1.png)

The order is the priority: if several modes want something at once, the topmost wins. If no mode wants anything (or they pause with the window open), the default position applies. Limit/locks additionally act as minimum/maximum limits.

Buttons:

- **▲** – Raise priority
- **▼** – Lower priority
- **Edit** – Opens the entry for editing.

#### Add mode

![Add mode](bilder/en/seiten/editor-modi-2.png)

Click a tile to create the mode. Several modes can be combined; hover over a tile to read more.

Buttons:

- **🕒 Time + Open and close by clock or sun.** – Closes in the evening and opens again in the morning – by sun position or clock, separately for winter and summer, later at weekends if you like.
- **📅 Special period + Own times within a period.** – Applies only in a fixed period (e.g. from the 1st of Advent) with its own time window and position – e.g. stay open longer in the evening.
- **✋ Manual + Notices manual operation and pauses.** – Detects operation by hand (room cover, wall switch, app) and then pauses the automation – until a sun time, at the latest after a few hours.
- **🧸 Slumber mode + Stays closed until someone lifts it.** – Closes at fixed times and stays closed until someone lifts it – by opening by hand, by switch, reset or automatically at a time (e.g. children's room).
- **☀️ Heat protection + Shade in sun and heat.** – Moves to a low position in strong sun and heat and relaxes when it gets darker again – based on the clarity of the sky (brightness relative to the clear-sky value) and the height of the sun. Never opens on its own.
- **🌪️ Weather protection + Protects in storm, rain, hail.** – In storm, rain, thunderstorm or hail moves to a position set per trigger – with release thresholds and quiet times so nothing moves back and forth. Place it high up in the mode list.
- **🚧 Limit/lock + Fixed position, limit or block.** – Holds a fixed position (e.g. midday nap) or limits the roller shutter to a range with minimum and/or maximum position (e.g. cat protection) or blocks automatic movements (e.g. frost) – by switch, optionally only while a condition is met.

### Tab “Test”

#### Measurement run

![Measurement run](bilder/en/seiten/editor-testen-1.png)

Test runs during which Shuttermind records every report of the drive. From them it suggests the drive values: reports “opening/closing”, feedback delay, travel times, position can be set, stop possible and how manual operation is detected. You can measure everything at once or only a part; only what you select is applied.

- **What should be measured?** (choice) – Everything: runs with all reports, stop, position, manual operation and observation. Gives suggestions for the whole drive values. Choices: Everything · Travel times only · Stop and position only · Manual operation only · Observe jumps only.
- **Cycles** (number) – Each cycle fully closed and fully open once. More cycles = more accurate travel time.
- **Manual operation** (choice) – The test asks you to operate the roller shutter once directly (wall switch, remote control or the manufacturer’s app). This shows whether manual operation is reported. Press “Done” only when it has stopped again. Choices: Operate by hand · No control at the roller shutter · Do not test.
- **Let another cover of the same platform run No other cover of** (tick box) – No other cover of the same platform found.

Buttons:

- **Start measurement run** – Starts the chosen measurement run (travel times, stop and position, manual operation or jumps). The roller shutter really moves.
- **Reset travel times** – Forgets the measured travel times.

#### Preview

![Preview](bilder/en/seiten/editor-testen-2.png)

**What applies at another time?**

> Calculation only – nothing is moved and nothing is saved. It uses the saved settings and the current state (switches, slumber mode, pauses). Heat protection and future points in time “By brightness” depend on sensor values and are not predicted; conditions (alternative position, limit/lock) apply as last evaluated.

- **Date** (date) – Day for which the preview is calculated.
- **Time** (time) – Fixed time of day at which the event occurs.
- **Window state** (choice) – Choices: Closed · open.

Buttons:

- **Calculate preview** – Calculates what the automation would do at a chosen time, without moving.

### Tab “Diagnostics”

#### Findings

![Findings](bilder/en/seiten/editor-diagnose-1.png)

What currently stands out, most important first. With “Copy as text” you can paste everything into a message, e.g. for a bug report.

Buttons:

- **↻ Reload** – Reloads the diagnostics report (anomalies).
- **📋 Copy as text** – Copies the diagnostics report as text to the clipboard, e.g. for a bug report.
- **⬇ Download full report** – Downloads the complete diagnostics as a file (JSON).

> Loading …

#### Diagnostics – why is the roller shutter like this?

![Diagnostics – why is the roller shutter like this?](bilder/en/seiten/editor-diagnose-2.png)

Live from the running control: which mode currently decides, which was overruled and why the others report nothing.

> No decision known yet – the roller shutter must be saved and loaded.

#### Log

![Log](bilder/en/seiten/editor-diagnose-3.png)

The last 20 events of this roller shutter, newest first: cover changes (state and position), own runs, detected manual operation with reason and messages. Everything else is in the log (⚙ Settings → “📜 Log” tab).

> The roller shutter has not been saved or loaded yet.

## The modes in detail

Each mode is a rule with its own entry on the “Modes” tab. At the top it shows how the mode is working right now; below are the settings in sub-tabs. A mode higher in the list wins against those below.

### Mode “Special period” – ⚙ General

#### Christmas

![Christmas](bilder/en/seiten/modi-modus0-sonderzeitraum-allgemein-1.png)

Applies only in a fixed period (e.g. from the 1st of Advent) with its own time window and position – e.g. stay open longer in the evening.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

> HOW THIS MODE WORKS NOW From 1st Advent to Epiphany (every year), daily from 16:00 to 00:00: roller shutter to 100 %. Outside of that the mode reports nothing. When “open”: moves to 100 %.

#### Settings

![Settings](bilder/en/seiten/modi-modus0-sonderzeitraum-allgemein-2.png)

**Basic settings** – Apply to the whole mode.

- **Name** – Name of the mode; also the name of the switch on the device.
- **Mode active** (tick box) – An inactive mode is hidden: it has no switch and is not evaluated.
- **Always visible in the card** (tick box) – On: this mode's switch is shown directly in the roller shutter card (the group card is not affected). Off: it is behind the gear. What you hide in the card editor stays hidden.
- **Show in the cards only during the period** (tick box) – On: the tile only appears on the days of the period (not just within the time window) – even if “always visible” is set. Off: it is always there, e.g. to switch the mode outside the period.

> 🎓 More fine settings (e.g. pauses, minimum change, icons) are hidden and available in expert mode: ⚙ Settings → “General” tab → “Display” card.

Buttons:

- **Remove this mode** – Removes this mode from the draft immediately, without asking. It is only saved with “Save”; “Discard” brings it back.

**Behaviour with the window open** – What should this mode do when a window is open? Every window state from the “Window” tab is listed here. “Default” takes over what is set there (fixed or minimum position); with the other options you set something of its own for this mode.

<!-- -->

- **When “open”** (choice) – With the window open the roller shutter moves to this fixed position instead (e.g. 100 % = fully open so nobody gets locked out). Choices: Default (as on the “Window” tab) · Change nothing · Move to fixed position · Keep minimum position · Pause mode.
- **Position** (number, %) – Target position in percent (0 % = fully closed, 100 % = fully open).

*Additionally in expert mode:*

- **Confirm when switching in the card** – Against accidental taps in the roller shutter and group card. Device page and automations still switch directly. Choices: No · When switching off · When switching on · Always.
- **Pause between movements (this mode)** – The roller shutter waits this long after a command before this mode may move it again – e.g. longer for heat protection so it does not keep moving back and forth. Empty = roller shutter default (the roller shutter's “General” tab). Manual operation is not affected.
- **Controlled by the automation switch** – On: with the automation switch off this mode is silent. Off: it always works (useful e.g. for manual operation or safety functions).

### Mode “Special period” – 📆 Period

#### Settings

![Settings](bilder/en/seiten/modi-modus0-sonderzeitraum-zeitraum-1.png)

**Period** – On which days should the special period apply?

- **Starts on** (choice) – First day of the period. Choices: Named date · Specific date · Public holiday.
- **Date** (choice) – Calculated anew every year (e.g. the 1st of Advent). Choices: 1st Advent · Epiphany · Silvester.
- **Shift days** (number, days) – −1 = one day before, +1 = one day after.
- **Ends on (inclusive)** (choice) – Last day. If it is before the start, the period ends in the following year (e.g. 1st of Advent to 6 January). Choices: Named date · Specific date · Public holiday.
- **Repeat every year** (tick box) – On: applies every year. Off: once – after the last day this mode switches itself off.

### Mode “Special period” – 🕓 Time of day and position

#### Settings

![Settings](bilder/en/seiten/modi-modus0-sonderzeitraum-tageszeit-1.png)

**Time of day and position** – At what time on these days and to which position?

**Time window from** – Start of the daily window.

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time.
- **Time** (time) – Fixed time of day at which the event occurs.
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.

**Time window to** – End of the window. If it is before the start (e.g. 00:00), the window ends on the following day.

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time.
- **Time** (time) – Fixed time of day at which the event occurs.
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.
- **Position in the time window** (number, %) – Outside the time window the mode reports nothing – then the other modes decide.

> 💡 Example Christmas: 1st of Advent to Epiphany, 16:00 to 00:00, position 100 %. The roller shutter stays open in the evening; at midnight time or slumber mode take over.

### Mode “Time” – ⚙ General

#### Time

![Time](bilder/en/seiten/modi-modus1-zeit-allgemein-1.png)

Closes in the evening and opens again in the morning – by sun position or clock, separately for winter and summer, later at weekends if you like.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

> HOW THIS MODE WORKS NOW Winter: Close from Blue hour start (evening) to 0 %. From Golden hour end (morning) the mode reports nothing more and the default position takes over. Summer: The Summer schedule is switched off – in this season the mode reports nothing. When “open”: moves to 100 %.

#### Settings

![Settings](bilder/en/seiten/modi-modus1-zeit-allgemein-2.png)

**Basic settings** – Apply to the whole mode.

- **Name** – Name of the mode; also the name of the switch on the device.
- **Mode active** (tick box) – An inactive mode is hidden: it has no switch and is not evaluated.
- **Always visible in the card** (tick box) – On: this mode's switch is shown directly in the roller shutter card (the group card is not affected). Off: it is behind the gear. What you hide in the card editor stays hidden.

> 🎓 More fine settings (e.g. pauses, minimum change, icons) are hidden and available in expert mode: ⚙ Settings → “General” tab → “Display” card.

Buttons:

- **Remove this mode** – Removes this mode from the draft immediately, without asking. It is only saved with “Save”; “Discard” brings it back.

**Which season applies?** – Decides whether the winter or the summer schedule is used.

<!-- -->

- **Determine season** (choice) – Automatic: long days = summer, short days = winter; in between the 7-day average temperature decides. Set the thresholds under “Settings for all roller shutters”. Choices: Automatic · Always summer · Always winter · By an entity.

**Behaviour with the window open** – What should this mode do when a window is open? This applies to all schedules without behaviour of their own – winter and summer schedule can override it on their tab (also separately for the alternative position). Every window state from the “Window” tab is listed here. “Default” takes over what is set there for the state.

- **When “open”** (choice) – With the window open the roller shutter moves to this fixed position instead (e.g. 100 % = fully open so nobody gets locked out). Choices: Default (as on the “Window” tab) · Change nothing · Move to fixed position · Keep minimum position · Pause mode.
- **Position** (number, %) – Target position in percent (0 % = fully closed, 100 % = fully open).

*Additionally in expert mode:*

- **Confirm when switching in the card** – Against accidental taps in the roller shutter and group card. Device page and automations still switch directly. Choices: No · When switching off · When switching on · Always.
- **Pause between movements (this mode)** – The roller shutter waits this long after a command before this mode may move it again – e.g. longer for heat protection so it does not keep moving back and forth. Empty = roller shutter default (the roller shutter's “General” tab). Manual operation is not affected.
- **Controlled by the automation switch** – On: with the automation switch off this mode is silent. Off: it always works (useful e.g. for manual operation or safety functions).

### Mode “Time” – ❄ Winter schedule

#### Settings

![Settings](bilder/en/seiten/modi-modus1-zeit-winter-1.png)

Buttons:

- **›** – Expands the settings of the entry.

**Winter schedule** – When the roller shutter closes in this season and when it stops staying closed.

<!-- -->

- **Switch schedule on** (tick box) – Off: in this season the mode reports nothing (e.g. in summer it stays open in the evening so heat can escape).

**Close from** – From this time it closes and stays closed until the opening time is reached (also past midnight).

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time · By brightness.
- **Sun event** (choice) – Blue and golden hour are twilight times around sunrise and sunset (sun just below or above the horizon). Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.
- **Position when closing** (number, %) – 0 % = fully closed.
- **Alternative position** (number, %) – Applies instead of the normal position while the condition under “Alternative position” is met (e.g. only close to 50 % when nobody is on the balcony). Empty = not used.

**Closing ends / open from** – From this time the closed state is over.

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time · By brightness.
- **Sun event** (choice) – Blue and golden hour are twilight times around sunrise and sunset (sun just below or above the horizon). Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.
- **Open by itself (instead of default position)** (tick box) – Off (default): the mode reports nothing afterwards, the default position takes over. On: the mode moves to the position below itself and holds it until the evening.
- **Position when opening** (number, %) – Position the mode moves to when opening; only effective with “Open by itself”.

**Weekends and public holidays**

- **On weekends and public holidays** (choice) – Public holidays follow the federal state under “Settings for all roller shutters”. “Not at all” keeps the roller shutter closed over the whole free weekend until a working day begins. Choices: Like working days · Open later · Do not open at all.

> IN ONE SENTENCE Close from Blue hour start (evening) to 0 %. From Golden hour end (morning) the mode reports nothing more and the default position takes over.

**Behaviour with the window open – Winter schedule** – In the Winter schedule the mode's general behaviour (“General” tab) applies. You can set your own here, e.g. keep closing with an open window in summer but pause in winter.

Buttons:

- **Set own behaviour** – Sets a behaviour of its own for this schedule when the window is open. The same fields as on the “General” tab then appear: per window state “Default”, “Change nothing”, “Move to fixed position”, “Hold minimum position” or “Pause mode”, with a percentage for the positions. While it applies, the general behaviour of the mode is ignored in this schedule.

### Mode “Time” – ☀ Summer schedule

#### Settings

![Settings](bilder/en/seiten/modi-modus1-zeit-sommer-1.png)

Buttons:

- **›** – Expands the settings of the entry.

**Summer schedule** – When the roller shutter closes in this season and when it stops staying closed.

<!-- -->

- **Same as winter schedule** (tick box) – On: the summer schedule takes over all settings of the winter schedule (later changes too). Off: you set it separately.
- **Switch schedule on** (tick box) – Off: in this season the mode reports nothing (e.g. in summer it stays open in the evening so heat can escape).

**Close from** – From this time it closes and stays closed until the opening time is reached (also past midnight).

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time · By brightness.
- **Sun event** (choice) – Blue and golden hour are twilight times around sunrise and sunset (sun just below or above the horizon). Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.
- **Position when closing** (number, %) – 0 % = fully closed.
- **Alternative position** (number, %) – Applies instead of the normal position while the condition under “Alternative position” is met (e.g. only close to 50 % when nobody is on the balcony). Empty = not used.

**Closing ends / open from** – From this time the closed state is over.

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time · By brightness.
- **Sun event** (choice) – Blue and golden hour are twilight times around sunrise and sunset (sun just below or above the horizon). Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.
- **Open by itself (instead of default position)** (tick box) – Off (default): the mode reports nothing afterwards, the default position takes over. On: the mode moves to the position below itself and holds it until the evening.
- **Position when opening** (number, %) – Position the mode moves to when opening; only effective with “Open by itself”.

**Weekends and public holidays**

- **On weekends and public holidays** (choice) – Public holidays follow the federal state under “Settings for all roller shutters”. “Not at all” keeps the roller shutter closed over the whole free weekend until a working day begins. Choices: Like working days · Open later · Do not open at all.

> IN ONE SENTENCE The Summer schedule is switched off – in this season the mode reports nothing.

**Behaviour with the window open – Summer schedule** – In the Summer schedule the mode's general behaviour (“General” tab) applies. You can set your own here, e.g. keep closing with an open window in summer but pause in winter.

Buttons:

- **Set own behaviour** – Sets a behaviour of its own for this schedule when the window is open. The same fields as on the “General” tab then appear: per window state “Default”, “Change nothing”, “Move to fixed position”, “Hold minimum position” or “Pause mode”, with a percentage for the positions. While it applies, the general behaviour of the mode is ignored in this schedule.

### Mode “Time” – ⚖ Alternative position

#### Settings

![Settings](bilder/en/seiten/modi-modus1-zeit-bedingung-1.png)

Buttons:

- **›** – Expands the settings of the entry.

**When does the alternative closing position apply?** – Only while a condition is met is the schedule's “alternative position” used, otherwise the normal one. Example: motion sensor on the balcony must be “off” for 10 minutes.

> No condition set – the alternative position is then never used.

Buttons:

- **+ Add condition** – Creates a condition. You choose the entity (sensor or switch) and the kind of comparison (switch on/off, number above/below a threshold, text state, age of an event). “Only after” requires it to be met without interruption for that long, “Follow-on time” keeps it active after it ends, and “If the entity fails” decides whether it then counts (recommended: does not count). With several conditions you choose AND (all) or OR (one is enough).

### Mode “Manual” – ⚙ General

#### Manual

![Manual](bilder/en/seiten/modi-modus2-manuell-allgemein-1.png)

Detects operation by hand (room cover, wall switch, app) and then pauses the automation – until a sun time, at the latest after a few hours.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

> HOW THIS MODE WORKS NOW When the roller shutter is operated by hand (room cover, wall switch, app), the automation pauses until the next of these events: Sunrise start, Sunset end – at the latest after 12 hours. The pause also ends when the automation switch is turned off and on again. When “open”: moves to 100 %.

#### Settings

![Settings](bilder/en/seiten/modi-modus2-manuell-allgemein-2.png)

**Basic settings** – Apply to the whole mode.

- **Name** – Name of the mode; also the name of the switch on the device.
- **Mode active** (tick box) – An inactive mode is hidden: it has no switch and is not evaluated.
- **Always visible in the card** (tick box) – On: this mode's switch is shown directly in the roller shutter card (the group card is not affected). Off: it is behind the gear. What you hide in the card editor stays hidden.

> 🎓 More fine settings (e.g. pauses, minimum change, icons) are hidden and available in expert mode: ⚙ Settings → “General” tab → “Display” card.

Buttons:

- **Remove this mode** – Removes this mode from the draft immediately, without asking. It is only saved with “Save”; “Discard” brings it back.

**Behaviour with the window open** – What should this mode do when a window is open? Every window state from the “Window” tab is listed here. “Default” takes over what is set there (fixed or minimum position); with the other options you set something of its own for this mode.

<!-- -->

- **When “open”** (choice) – With the window open the roller shutter moves to this fixed position instead (e.g. 100 % = fully open so nobody gets locked out). Choices: Default (as on the “Window” tab) · Change nothing · Move to fixed position · Keep minimum position · Pause mode.
- **Position** (number, %) – Target position in percent (0 % = fully closed, 100 % = fully open).

*Additionally in expert mode:*

- **Confirm when switching in the card** – Against accidental taps in the roller shutter and group card. Device page and automations still switch directly. Choices: No · When switching off · When switching on · Always.
- **Pause between operating commands** – For commands via the room cover: a command that comes too soon after the last one waits and runs after the gap (with several, the last wins). Stop is never delayed. Empty = no gap.
- **Controlled by the automation switch** – On: with the automation switch off this mode is silent. Off: it always works (useful e.g. for manual operation or safety functions).

### Mode “Manual” – ⏱ Pause

#### Settings

![Settings](bilder/en/seiten/modi-modus2-manuell-pause-1.png)

**How long does the automation pause?** – As soon as someone operates the roller shutter by hand, the automation stops. Choose here when it takes over again; at the latest after the maximum duration the pause always ends. The same choice exists as the entity “Manual pause ends” on the device and in the card.

- **The pause ends** (choice) – The automation takes over at the next of the sun events below. Choices: at the sun event · at the next movement of the automation.
- **Event 1** (choice) – Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).

Buttons:

- **×** – Remove event.

<!-- -->

- **Event 2** (choice) – Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).

Buttons:

- **+ Add event** – Adds another sun event.

<!-- -->

- **At the latest after** (number, h) – Even without an event the pause ends after this time (default 12 hours).
- **Pause ends when the automation switch is turned off and on** (tick box) – On: turning the automation off and on ends the pause immediately.

**How does Shuttermind detect manual operation?**

### Mode “Manual” – 🛡 Play protection

#### Settings

![Settings](bilder/en/seiten/modi-modus2-manuell-spielschutz-1.png)

**Play protection** – If it is operated too often in a short time, Shuttermind locks the room cover for a while – against children playing with it. Operations via the room cover and wall switch buttons are counted. The room cover is locked; a switch wired to the drive cannot be locked by Shuttermind. Stop always remains possible.

- **Switch play protection on** (tick box) – Off: operation is never locked.
- **Operations** (number) – This many operations trigger the lock.
- **within** (number, s) – Period in which the operations are counted.
- **Lock lasts** (number, min) – Afterwards operation is free again. The “Lift operation lock” button does it immediately.

> The lock also remains after a restart. It is visible in the sensor “Operation locked until” and in the event shuttermind_play_protection.

### Mode “Limit/lock” – ⚙ General

#### Nap

![Nap](bilder/en/seiten/modi-modus3-begrenzer-allgemein-1.png)

Holds a fixed position (e.g. midday nap) or limits the roller shutter to a range with minimum and/or maximum position (e.g. cat protection) or blocks automatic movements (e.g. frost) – by switch, optionally only while a condition is met.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

> HOW THIS MODE WORKS NOW Moves to 10 % and holds this position. Applies while the switch is on. When “open”: continues unchanged.

#### Settings

![Settings](bilder/en/seiten/modi-modus3-begrenzer-allgemein-2.png)

**Basic settings** – Apply to the whole mode.

- **Name** – Name of the mode; also the name of the switch on the device.
- **Mode active** (tick box) – An inactive mode is hidden: it has no switch and is not evaluated.
- **Always visible in the card** (tick box) – On: this mode's switch is shown directly in the roller shutter card (the group card is not affected). Off: it is behind the gear. What you hide in the card editor stays hidden.

> 🎓 More fine settings (e.g. pauses, minimum change, icons) are hidden and available in expert mode: ⚙ Settings → “General” tab → “Display” card.

Buttons:

- **Remove this mode** – Removes this mode from the draft immediately, without asking. It is only saved with “Save”; “Discard” brings it back.

**Behaviour with the window open** – What should this mode do when a window is open? Every window state from the “Window” tab is listed here. “Default” takes over what is set there (fixed or minimum position); with the other options you set something of its own for this mode.

<!-- -->

- **When “open”** (choice) – The mode moves regardless of whether the window is open. Choices: Default (as on the “Window” tab) · Change nothing · Move to fixed position · Keep minimum position · Pause mode.

*Additionally in expert mode:*

- **Confirm when switching in the card** – Against accidental taps in the roller shutter and group card. Device page and automations still switch directly. Choices: No · When switching off · When switching on · Always.
- **Pause between movements (this mode)** – The roller shutter waits this long after a command before this mode may move it again – e.g. longer for heat protection so it does not keep moving back and forth. Empty = roller shutter default (the roller shutter's “General” tab). Manual operation is not affected.
- **Controlled by the automation switch** – On: with the automation switch off this mode is silent. Off: it always works (useful e.g. for manual operation or safety functions).

### Mode “Limit/lock” – 📏 Positions

#### Settings

![Settings](bilder/en/seiten/modi-modus3-begrenzer-positionen-1.png)

**What should the limit/lock do?** – It holds a fixed position, limits the roller shutter to a range or blocks automatic movements. 0 % = fully closed, 100 % = fully open.

- **Type of limit/lock** (choice) – Choices: Fixed position (e.g. midday nap) · Limits (e.g. cat protection) · Block (e.g. frost).
- **Fixed position** (number, %) – The roller shutter moves to this position and holds it while the limit/lock is active – e.g. 10 % for a midday nap. Counts like a normal mode by its place in the mode list: the higher it is, the more it wins.

> ✋ Order decides: if it is above “Manual”, the wall buttons have no effect while it is active, not even afterwards. If it is below, your hand comes first.

> 💡 Example midday nap: fixed position 10 %. Place the limit/lock in the mode list above slumber mode and time mode, then it holds its position until you switch the switch off.

### Mode “Limit/lock” – ⚖ Condition

#### Settings

![Settings](bilder/en/seiten/modi-modus3-begrenzer-bedingung-1.png)

**When does the limit/lock apply?** – Without a condition the limit/lock applies while its switch is on. With a condition additionally only while it is met. If an entity fails, the condition counts as not met (default) – so nobody gets locked out.

> No condition – the limit/lock applies while its switch is on.

Buttons:

- **+ Add condition** – Creates a condition. You choose the entity (sensor or switch) and the kind of comparison (switch on/off, number above/below a threshold, text state, age of an event). “Only after” requires it to be met without interruption for that long, “Follow-on time” keeps it active after it ends, and “If the entity fails” decides whether it then counts (recommended: does not count). With several conditions you choose AND (all) or OR (one is enough).

> 💡 Example burglary protection: type “Fixed position” at 0 %, condition on any entity, e.g. a locked door lock (more conditions with AND, e.g. light off or nobody home). With “Only after” (e.g. 2 min) an accidental lock does nothing. If the limit/lock is above the Time mode in the mode list, it closes before the regular closing time; when the condition ends, the other modes decide anew and anything missed is caught up. With the type “Limit” you can limit in the same way, e.g. never fully closed while an entity is on.

### Mode “Heat protection” – ⚙ General

#### Heat protection

![Heat protection](bilder/en/seiten/modi-modus4-hitzeschutz-allgemein-1.png)

Moves to a low position in strong sun and heat and relaxes when it gets darker again – based on the clarity of the sky (brightness relative to the clear-sky value) and the height of the sun. Never opens on its own.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

> HOW THIS MODE WORKS NOW Moves to 30 % when the brightness is at 65 % of the clear-sky value or above for at least 5 min without interruption and both temperatures are above their thresholds (from 5° sun height). Relaxes when it is below 45 % for 5 min without interruption, and never opens on its own – then the next mode or the default position takes over. When “open”: continues unchanged.

#### Settings

![Settings](bilder/en/seiten/modi-modus4-hitzeschutz-allgemein-2.png)

Buttons:

- **›** – Expands the settings of the entry.

**Basic settings** – Apply to the whole mode.

<!-- -->

- **Name** – Name of the mode; also the name of the switch on the device.
- **Mode active** (tick box) – An inactive mode is hidden: it has no switch and is not evaluated.
- **Always visible in the card** (tick box) – On: this mode's switch is shown directly in the roller shutter card (the group card is not affected). Off: it is behind the gear. What you hide in the card editor stays hidden.

> 🎓 More fine settings (e.g. pauses, minimum change, icons) are hidden and available in expert mode: ⚙ Settings → “General” tab → “Display” card.

Buttons:

- **Remove this mode** – Removes this mode from the draft immediately, without asking. It is only saved with “Save”; “Discard” brings it back.

**Behaviour with the window open** – What should this mode do when a window is open? Every window state from the “Window” tab is listed here. “Default” takes over what is set there (fixed or minimum position); with the other options you set something of its own for this mode.

<!-- -->

- **When “open”** (choice) – The mode moves regardless of whether the window is open. Choices: Default (as on the “Window” tab) · Change nothing · Move to fixed position · Keep minimum position · Pause mode.

*Additionally in expert mode:*

- **Confirm when switching in the card** – Against accidental taps in the roller shutter and group card. Device page and automations still switch directly. Choices: No · When switching off · When switching on · Always.
- **Pause between movements (this mode)** – The roller shutter waits this long after a command before this mode may move it again – e.g. longer for heat protection so it does not keep moving back and forth. Empty = roller shutter default (the roller shutter's “General” tab). Manual operation is not affected.
- **Controlled by the automation switch** – On: with the automation switch off this mode is silent. Off: it always works (useful e.g. for manual operation or safety functions).

### Mode “Heat protection” – ☀ Trigger

#### Settings

![Settings](bilder/en/seiten/modi-modus4-hitzeschutz-ausloesen-1.png)

Buttons:

- **›** – Expands the settings of the entry.

**How bright must it be?** – Brightness is measured relative to what would be expected under a clear sky at the current sun height (clarity in percent). The thresholds move continuously with the sun – there are no steps at which the roller shutter moves back and forth in the evening.

> 🌤 Brightness now: not yet known (the roller shutter must be saved and the weather station set up).

<!-- -->

- **Close from** (number, %) – From this clarity (without interruption, see delay) it closes. 100 % = as bright as under a clear sky.
- **Delay when closing** (number, min) – The brightness must stay above “Close from” this long without interruption. Every interruption restarts – a brief cloud shadow triggers nothing.
- **Relax below** (number, %) – Below this clarity (without interruption) it relaxes. Must be less than “Close from” (hysteresis).
- **Delay when relaxing** (number, min) – The brightness must stay below “Relax below” this long without interruption. Afterwards heat protection reports nothing; the next mode or the default position opens.
- **Sensor factor** (number, %) – Adjusts your lux sensor to the model. If on a clear day the sensor measures only 70 % of the expected value (clarity about 70 %), enter 70. Empty = central value (with own lux sensor: 100 %).

**How warm must it be?** – It only closes when it is bright enough and inside and outside are above the thresholds at the same time. The sun must also be above the horizon.

- **Indoor temperature of this room** – Temperature sensor in the room.
- **Inside above** (number, °C) – Only close if the room is warmer.
- **Stays closed while inside above** (number, °C) – Optional (hysteresis): heat protection stays closed until the indoor temperature drops below this value – then it relaxes after the delay. Must be below “Inside above”. Empty = temperature only counts for closing.
- **Outside above** (number, °C) – And at the same time it is warmer outside (outdoor temperature from the weather station). Both conditions must be met.
- **Stays closed while outside above** (number, °C) – Optional (hysteresis): the same for the outdoor temperature. Must be below “Outside above”. Empty = temperature only counts for closing.

**History** – This is how the thresholds look over the day – today and on recent days – compared with your real brightness. If the orange line stays above the red one for long, the roller shutter closes; if on a clear day it is clearly below the grey curve, the sensor factor helps. The chart follows your input immediately, even without saving.

Buttons:

- **◀ earlier** – Moves the entry forward in the order.
- **later ▶** – Moves the entry back in the order.

### Mode “Heat protection” – ↕ Position & times

#### Settings

![Settings](bilder/en/seiten/modi-modus4-hitzeschutz-zufahren-1.png)

Buttons:

- **›** – Expands the settings of the entry.

**Where does heat protection move to?**

<!-- -->

- **Position when closing** (number, %) – Heat protection moves to this position, usually almost fully closed (e.g. 5 %).
- **Never open further (only shade what is open)** (tick box) – On: if the roller shutter is already lower than the closing position, it stays there instead of opening for it. After relaxing, the next mode or the default position decides as usual.

**When is heat protection active?** – Outside these conditions heat protection does nothing; one already closed only relaxes after the delay (no flapping).

- **Minimum sun height in the morning** (number, °) – Before noon (sun east of south) only from this height. Below it the clarity is too inaccurate.
- **Minimum sun height in the evening** (number, °) – In the afternoon and evening (sun west of south) heat protection is only active while the sun is at least this high.

Buttons:

- **+ Set start time** – Gives the period a start time; without one it starts at the beginning of the day.
- **+ Set end time** – Gives the period an end time; without one it lasts until the end of the day.

**After a restart** – Right after Home Assistant starts, heat protection should not have to wait the full delay.

<!-- -->

- **Start-up phase lasts** (number, min) – This long after the start the shortened delay applies. 0 = no special treatment. Empty = central.
- **Delay during start-up phase** (number, min) – Applies in the start phase to closing and relaxing. 0 = immediately. Empty = central.

### Mode “Heat protection” – 🖼 Orientation & shade

#### Settings

![Settings](bilder/en/seiten/modi-modus4-hitzeschutz-fenster-1.png)

Buttons:

- **›** – Expands the settings of the entry.

**The window** – Where the sun falls on the window from. Without an orientation the sun is not checked: heat protection then works only with brightness, sun height and temperatures.

<!-- -->

- **Orientation** (number, °) – Direction the window faces: 0 = north, 90 = east, 180 = south, 270 = west. Empty = do not check.
- **Tilt** (number, °) – 90 = vertical wall, small values = flat roof window.
- **Window width** (number, m) – Only for roof shading: the whole window must be in the shade.
- **Minimum irradiation** (number) – Cosine of the angle of incidence (1 = sun straight from the front). Grazing light below it does not count. Default 0.1.

> 🧭 Sun now: not yet known (the roller shutter must be saved and have a heat protection mode).

**Shading** – What takes the sun away from the window. You can combine several (e.g. roof and neighbouring house): the window is shaded as soon as one of them shades it. A shaded heat protection behaves like “too dark”: it does not close, and a closed one only relaxes after the relax delay.

> No shading.

Buttons:

- **+ Canopy** – Adds an obstacle that blocks the sun (overhang, roof or horizon) with its own dimensions.
- **+ Roof** – Adds an obstacle that blocks the sun (overhang, roof or horizon) with its own dimensions.
- **+ Horizon** – Adds an obstacle that blocks the sun (overhang, roof or horizon) with its own dimensions.

**Sun path** – Where the sun is over the year (today, solstices, equinox) – with what takes the sun away from the window. The chart follows your input immediately, even without saving. Without a window orientation you only see the horizon profile.

### Mode “Heat protection” – 🌤 Weather station

#### Settings

![Settings](bilder/en/seiten/modi-modus4-hitzeschutz-wetter-1.png)

Buttons:

- **›** – Expands the settings of the entry.

**Weather station of this roller shutter** – Normally the weather station you set once under “Settings for all roller shutters” applies. Only if this roller shutter needs other sensors (e.g. a lux sensor on the south side), enter them here.

<!-- -->

- **Lux sensor** – Empty = central.
- **Outdoor temperature** – Empty = central.

> 💡 The current state and the values the decision is based on are in the sensor “Heat protection” on the device (with a log of the last changes).

### Mode “Slumber mode” – ⚙ General

#### Slumber mode

![Slumber mode](bilder/en/seiten/modi-modus5-schlummer-allgemein-1.png)

Closes at fixed times and stays closed until someone lifts it – by opening by hand, by switch, reset or automatically at a time (e.g. children's room).

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

> HOW THIS MODE WORKS NOW Winter: close from Blue hour end (evening) to 0 %. Summer: close from Nautical dawn to 0 %. Afterwards the roller shutter stays closed until someone lifts it – by opening by hand, by switch or by reset. When “open”: continues unchanged.

#### Settings

![Settings](bilder/en/seiten/modi-modus5-schlummer-allgemein-2.png)

**Basic settings** – Apply to the whole mode.

- **Name** – Name of the mode; also the name of the switch on the device.
- **Mode active** (tick box) – An inactive mode is hidden: it has no switch and is not evaluated.
- **Always visible in the card** (tick box) – On: this mode's switch is shown directly in the roller shutter card (the group card is not affected). Off: it is behind the gear. What you hide in the card editor stays hidden.

> 🎓 More fine settings (e.g. pauses, minimum change, icons) are hidden and available in expert mode: ⚙ Settings → “General” tab → “Display” card.

Buttons:

- **Remove this mode** – Removes this mode from the draft immediately, without asking. It is only saved with “Save”; “Discard” brings it back.

**Which season applies?** – Decides whether the winter or the summer schedule is used.

<!-- -->

- **Determine season** (choice) – Automatic: long days = summer, short days = winter; in between the 7-day average temperature decides. Set the thresholds under “Settings for all roller shutters”. Choices: Automatic · Always summer · Always winter · By an entity.

**Behaviour with the window open** – What should this mode do when a window is open? Every window state from the “Window” tab is listed here. “Default” takes over what is set there (fixed or minimum position); with the other options you set something of its own for this mode.

- **When “open”** (choice) – The mode moves regardless of whether the window is open. Choices: Default (as on the “Window” tab) · Change nothing · Move to fixed position · Keep minimum position · Pause mode.

*Additionally in expert mode:*

- **Confirm when switching in the card** – Against accidental taps in the roller shutter and group card. Device page and automations still switch directly. Choices: No · When switching off · When switching on · Always.
- **Pause between movements (this mode)** – The roller shutter waits this long after a command before this mode may move it again – e.g. longer for heat protection so it does not keep moving back and forth. Empty = roller shutter default (the roller shutter's “General” tab). Manual operation is not affected.
- **Controlled by the automation switch** – On: with the automation switch off this mode is silent. Off: it always works (useful e.g. for manual operation or safety functions).

### Mode “Slumber mode” – ❄ Winter schedule

#### Settings

![Settings](bilder/en/seiten/modi-modus5-schlummer-winter-1.png)

**Winter schedule** – When the roller shutter closes in this season. A time applies from when it occurs until the event “Trigger valid until” (tab “Stays closed”) – so after a restart in the middle of the day it does not close retroactively.

- **Switch schedule on** (tick box) – Off: in this season slumber mode triggers nothing.

**Close from** – From this time the roller shutter closes and stays closed.

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time.
- **Sun event** (choice) – Blue and golden hour are twilight times around sunrise and sunset (sun just below or above the horizon). Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.

Buttons:

- **Remove time** – Removes this closing time.
- **+ Add closing time** – Adds another time at which to close; the earliest applies.

<!-- -->

- **Position when closing** (number, %) – 0 % = fully closed. Slumber mode moves to this position and holds it.

> IN ONE SENTENCE Close from Blue hour end (evening) to 0 %.

### Mode “Slumber mode” – ☀ Summer schedule

#### Settings

![Settings](bilder/en/seiten/modi-modus5-schlummer-sommer-1.png)

**Summer schedule** – When the roller shutter closes in this season. A time applies from when it occurs until the event “Trigger valid until” (tab “Stays closed”) – so after a restart in the middle of the day it does not close retroactively.

- **Same as winter schedule** (tick box) – On: the summer schedule takes over all settings of the winter schedule (later changes too). Off: you set it separately.
- **Switch schedule on** (tick box) – Off: in this season slumber mode triggers nothing.

**Close from** – From this time the roller shutter closes and stays closed.

- **How is the time determined?** (choice) – Choices: By sun position · Fixed time.
- **Sun event** (choice) – Blue and golden hour are twilight times around sunrise and sunset (sun just below or above the horizon). Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).
- **Offset** (number, min) – Shifts the time: + later, − earlier (e.g. 30 = half an hour after).
- **Not before** (time) – Not before this time (empty = no limit).
- **At the latest** (time) – Not after this time (empty = no limit).
- **Random ±** (number, min) – Random offset per day – looks as if someone is at home (presence simulation). 0 = off.

Buttons:

- **Remove time** – Removes this closing time.
- **+ Add closing time** – Adds another time at which to close; the earliest applies.

<!-- -->

- **Position when closing** (number, %) – 0 % = fully closed. Slumber mode moves to this position and holds it.

> IN ONE SENTENCE Close from Nautical dawn to 0 %.

### Mode “Slumber mode” – 🔒 Stays closed

#### Settings

![Settings](bilder/en/seiten/modi-modus5-schlummer-latch-1.png)

**How long does the roller shutter stay closed?** – Slumber mode never opens on its own. As soon as it closes, it holds the roller shutter. This then applies regardless of time of day and season – until it is lifted.

> If something else took over the roller shutter (manual pause, higher mode, limit/lock), it then returns to the slumber mode position provided the trigger still applies (“Trigger valid until”). Otherwise holding ends.

- **Trigger valid until** (choice) – Up to this event (after the trigger) it may still trigger. Default: end of golden hour (morning) – so it does not close retroactively during the day. Choices, e.g.: Sunrise start · Sunset start · Golden hour start (evening) and others (20 events; the time changes daily).

Buttons:

- **+ Set automatic end** – Sets when a slumber or hold state ends by itself (time or sun event).

> Every change is logged with time and reason: sensor “Slumber mode state” (attribute log), in the logbook and as event shuttermind_slumber_latch. The “Cancel slumber mode” button lifts it by hand.

**After lifting** – How slumber mode can be lifted and what happens afterwards.

<!-- -->

- **Opening by hand lifts it** (tick box) – On: opening lifts it, the next mode applies immediately. “Close” and “Stop” leave it in place. Off: operating only starts the manual pause, it keeps holding.
- **Pause after lifting slumber mode** (tick box) – On: after lifting, the time mode reports nothing until its next time – otherwise it would close again right away. Off: it decides immediately.
- **No pause after lifting slumber mode** (number, s) – Wall switches: this long afterwards a button moves without pausing the automation (against accidental double presses).

### Mode “Weather protection” – ⚙ General

#### Weather protection

![Weather protection](bilder/en/seiten/modi-modusw0-wetterschutz-allgemein-1.png)

In storm, rain, thunderstorm or hail moves to a position set per trigger – with release thresholds and quiet times so nothing moves back and forth. Place it high up in the mode list.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

> HOW THIS MODE WORKS NOW Hail (warning containing “Hagel”): 0 %; Storm (gusts above 50 km/h): 0 %. With several, the topmost trigger applies; if a sensor is gone, a running protection stays in place. When “open”: continues unchanged.

#### Settings

![Settings](bilder/en/seiten/modi-modusw0-wetterschutz-allgemein-2.png)

**Basic settings** – Apply to the whole mode.

- **Name** – Name of the mode; also the name of the switch on the device.
- **Mode active** (tick box) – An inactive mode is hidden: it has no switch and is not evaluated.
- **Always visible in the card** (tick box) – On: this mode's switch is shown directly in the roller shutter card (the group card is not affected). Off: it is behind the gear. What you hide in the card editor stays hidden.
- **Pause between movements (this mode)** (number, s) – The roller shutter waits this long after a command before this mode may move it again – e.g. longer for heat protection so it does not keep moving back and forth. Empty = roller shutter default (the roller shutter's “General” tab). Manual operation is not affected.

> 🎓 More fine settings (e.g. pauses, minimum change, icons) are hidden and available in expert mode: ⚙ Settings → “General” tab → “Display” card.

Buttons:

- **Remove this mode** – Removes this mode from the draft immediately, without asking. It is only saved with “Save”; “Discard” brings it back.

**Behaviour with the window open** – What should this mode do when a window is open? Every window state from the “Window” tab is listed here. “Default” takes over what is set there (fixed or minimum position); with the other options you set something of its own for this mode.

<!-- -->

- **When “open”** (choice) – The mode moves regardless of whether the window is open. Choices: Default (as on the “Window” tab) · Change nothing · Move to fixed position · Keep minimum position · Pause mode.

*Additionally in expert mode:*

- **Confirm when switching in the card** – Against accidental taps in the roller shutter and group card. Device page and automations still switch directly. Choices: No · When switching off · When switching on · Always.
- **Controlled by the automation switch** – On: with the automation switch off this mode is silent. Off: it always works (useful e.g. for manual operation or safety functions).

### Mode “Weather protection” – 🌪 Triggers

#### Settings

![Settings](bilder/en/seiten/modi-modusw0-wetterschutz-ausloeser-1.png)

> If several are active at once, the topmost trigger applies; change the order with ▲▼.

**Hail** – An active warning that mentions the keyword (e.g. NINA), or an own hail sensor.

- **Switch trigger on** (tick box) – Switches this trigger on or off. When off the settings stay visible but have no effect.
- **Position when triggered** (number, %) – 0 % = fully closed, 100 % = fully open.
- **Keyword for hail** – If this word is in the headline of an active warning, it counts as a hail warning. Separate several with commas. Empty = central.
- **Trigger only after** (number, min) – The condition must be present this long without interruption (0 = immediately). Empty = central.
- **Release only after** (number, min) – It must be calm this long before the protection ends. Empty = central.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

**Storm** – Wind gusts from the weather station. Trigger above the upper, release below the lower threshold.

<!-- -->

- **Switch trigger on** (tick box) – Switches this trigger on or off. When off the settings stay visible but have no effect.
- **Position when triggered** (number, %) – 0 % = fully closed, 100 % = fully open.
- **Also on a weather warning** (tick box) – Also while a matching warning is active (often hours before). It only ends when sensor and warning are calm. Keywords: “Settings for all roller shutters”, card “Weather station”.
- **Trigger above** (number, km/h) – Empty = central.
- **Release below** (number, km/h) – The gap to the trigger threshold prevents moving back and forth. Empty = central.
- **Trigger only after** (number, min) – The condition must be present this long without interruption (0 = immediately). Empty = central.
- **Release only after** (number, min) – It must be calm this long before the protection ends. Empty = central.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

**Thunderstorm** – Distance of the last lightning. Trigger when it comes closer, release when it is farther away or has become old.

<!-- -->

- **Switch trigger on** (tick box) – Switches this trigger on or off. When off the settings stay visible but have no effect.
- **Position when triggered** (number, %) – 0 % = fully closed, 100 % = fully open.
- **Also on a weather warning** (tick box) – Also while a matching warning is active (often hours before). It only ends when sensor and warning are calm. Keywords: “Settings for all roller shutters”, card “Weather station”.
- **Trigger when closer than** (number, km) – Empty = central.
- **Release when farther than** (number, km) – The gap to the trigger threshold prevents moving back and forth. Empty = central.
- **Lightning counts at most** (number, min) – Older lightning no longer counts as a thunderstorm. Empty = central.
- **Trigger only after** (number, min) – The condition must be present this long without interruption (0 = immediately). Empty = central.
- **Release only after** (number, min) – It must be calm this long before the protection ends. Empty = central.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

**Rain** – Precipitation rate from the weather station (rain now, not the daily amount).

<!-- -->

- **Switch trigger on** (tick box) – Switches this trigger on or off. When off the settings stay visible but have no effect.
- **Position when triggered** (number, %) – 0 % = fully closed, 100 % = fully open.
- **Also on a weather warning** (tick box) – Also while a matching warning is active (often hours before). It only ends when sensor and warning are calm. Keywords: “Settings for all roller shutters”, card “Weather station”.
- **Trigger above** (number, mm/h) – Empty = central.
- **Release below** (number, mm/h) – The gap to the trigger threshold prevents moving back and forth. Empty = central.
- **Trigger only after** (number, min) – The condition must be present this long without interruption (0 = immediately). Empty = central.
- **Release only after** (number, min) – It must be calm this long before the protection ends. Empty = central.

Buttons:

- **▲ higher** – Moves the entry up in the order (higher priority).
- **▼ lower** – Moves the entry down in the order (lower priority).

### Mode “Weather protection” – 📡 Sensors

#### Settings

![Settings](bilder/en/seiten/modi-modusw0-wetterschutz-sensoren-1.png)

**Sensors of this roller shutter** – Normally the sensors from “Settings for all roller shutters” (weather station) apply. Only if this roller shutter needs others, enter them here.

- **Wind gusts** – Empty = central.
- **Precipitation rate** – Empty = central.
- **Lightning distance** – Empty = central.
- **Time of last lightning** – Empty = central.
- **Hail sensor** – Optional: on = hail. Empty = central.

**Own warning sensors**

> None of its own: the central warning sensors apply.

Buttons:

- **+ Add warning sensor** – Adds a sensor that provides a weather warning (e.g. storm, hail).

> 💡 If a sensor or the warning source fails during a running protection, the protection stays until values arrive again. A failed sensor never triggers anew. You end it by hand in the card with “Reset” or by switching the mode off.

## Groups

A group moves several roller shutters together and can have shared rules.

### Tab “Group”

#### Group

![Group](bilder/en/seiten/gruppe-gruppe-1.png)

A roller shutter may be in several groups.

- **Name** – Also the name of the device in Home Assistant.
- **Stagger between movements** (number, s) – Applies to automation and group buttons, not to alarm, weather protection and individual manual operation. 0 = only the “gap between roller shutters”.

**🏠 Roller shutters in this group (1)**

> Tap to add or remove a roller shutter.

#### Delete group

![Delete group](bilder/en/seiten/gruppe-gruppe-2.png)

The roller shutters themselves remain, the group's rules are removed.

Buttons:

- **Delete** – Deletes the entry (after confirmation).

### Tab “Modes”

#### Shared modes

![Shared modes](bilder/en/seiten/gruppe-regeln-1.png)

Limit/lock, time and slumber mode for the roller shutters of this group; every roller shutter gets its own switch for it. Where it applies is set under “Applies to”, its place under “☰ Order”. A group rule does not replace the roller shutter's own modes: it appears in each member's “Modes” tab as a purple row between its own modes, and the topmost mode that wants something always wins. If a roller shutter also has its own mode of the same kind, both run; the order decides.

Buttons:

- **+ Limit/lock** – Adds a limit or lock.
- **+ Time** – Adds the Time mode (open and close by clock or sun).
- **+ Slumber** – Adds the slumber mode (stays closed until someone lifts it or it ends automatically).
- **Edit** – Opens the entry for editing.
- **✕** – Remove rule.

### Tab “Order”

#### Order of the modes per roller shutter

![Order of the modes per roller shutter](bilder/en/seiten/gruppe-reihenfolge-1.png)

Left wins: if several modes want something at once, the one further left applies. Drag to move, or tap and use ◀ ▶. Purple: rules from groups, blue: the roller shutter's own modes, grey: off. Saved with the group.

Buttons:

- **Open roller shutter** – Switches to the editor of this roller shutter. If the group has unsaved changes, the panel first asks whether to discard them.
- **1 🚧 Frost lock Lock: do not move automatically. Applies only while the switch is on and the condition is met.** – Lock: do not move automatically. Applies only while the switch is on and the condition is met.
- **2 📅 Christmas Special period** – Special period
- **3 🕒 Time Time** – Time
- **4 ✋ Manual Manual** – Manual
- **5 🚧 Nap Limit/lock** – Limit/lock
- **6 ☀️ Heat protection Heat protection** – Heat protection
- **7 🧸 Slumber mode Slumber mode** – Slumber mode

> The details of a mode are at the roller shutter (tab “Modes”).

## Settings for all roller shutters

What applies to the whole house: location, weather, move commands, notifications, log and backup.

### Tab “General”

#### Location and holidays

![Location and holidays](bilder/en/seiten/einstellungen-allgemein-1.png)

For weekends/holidays in time mode and for named holidays in special periods.

- **Country** (choice) – Determines the public holidays. Your country not in the list? Pick the nearest one; in a special period you can also enter holidays as dates. Choices: – Home Assistant default – · Germany (DE) · Austria (AT) · Switzerland (CH) · Liechtenstein (LI) · Luxembourg (LU) · Belgium (BE) · Netherlands (NL) · France (FR) · Italy (IT) · Spain (ES) · Portugal (PT) · Poland (PL) · Czechia (CZ) · Slovakia (SK) · Hungary (HU) · Slovenia (SI) · Croatia (HR) · Denmark (DK) · Sweden (SE) · Norway (NO) · Finland (FI) · Ireland (IE) · United Kingdom (GB).
- **State / region** (choice) – Determines regional holidays. Choices: – not set – · North Rhine-Westphalia · Bavaria.

#### Season

![Season](bilder/en/seiten/einstellungen-allgemein-2.png)

This decides between summer and winter schedule when “Automatic” is selected. The outdoor temperature for it is set on the “Weather” tab, card “Weather station”.

- **Summer from day length** (number, h) – From this day length (sunrise to sunset) it is summer.
- **Winter up to day length** (number, h) – Up to this day length it is winter.
- **Temperature threshold** (number, °C) – If the day length is between the two values, the 7-day average temperature decides: from this threshold it is summer.

#### Display

![Display](bilder/en/seiten/einstellungen-allgemein-3.png)

How much the panel shows and how the dashboard cards behave. Applies to all users and devices.

**🎓 Panel**

- **Expert mode** (tick box) – Shows all fine settings (e.g. pauses between movements, frost retries, detection of manual operation, symbols, “hold mode”). Off: only what is needed for setup; hidden values still apply and are shown marked if they differ from the default.

**📱 Dashboard cards**

- **Close gear settings after** (number, s) – The settings behind the gear ⚙ in the dashboard cards stay open this long after the last operation. Empty = 60 s, 0 = keep open.

### Tab “Weather”

#### Weather station

![Weather station](bilder/en/seiten/einstellungen-wetter-1.png)

All weather sensors in one place. Once set here they apply to all roller shutters; individual roller shutters can enter their own sensors in the respective mode. Only enter what you use.

**Temperature and brightness**

- **Outdoor temperature** – For heat protection, season (average of the last 7 days) and frost for move commands.
- **Lux sensor** – Brightness in lux, for heat protection and times “By brightness”.

**Hail**

- **Hail sensor** – Optional: on = hail. Shuttermind also detects hail warnings via the warning sensors below.

**Storm and rain**

- **Wind gusts** – In km/h, for weather protection (storm).
- **Precipitation rate** – Current rain in mm/h (not the daily amount), for weather protection (rain).

**Thunderstorm**

- **Lightning distance** – In km, for weather protection (thunderstorm).
- **Time of last lightning** – So that old strikes do not count as a thunderstorm.

**Weather warnings**

> No warning sensor yet. E.g. the NINA warnings (binary_sensor.warning_…); Shuttermind reads the matching headline itself.

Buttons:

- **+ Add warning sensor** – Adds a sensor that provides a weather warning (e.g. storm, hail).

*Additionally in expert mode:*

- **Sensor factor (lux)** – Adapts the lux sensor to the heat protection model. If it measures only 70 % of the expected value on a clear day, enter 70. Empty = 100.
- **Brightness must persist** – For times “By brightness”: it must be continuously brighter or darker this long, so clouds and headlights trigger nothing.
- **Hail** – Keywords (separate with commas) by which a warning is recognised as “Hail”.
- **Storm** – Keywords (separate with commas) by which a warning is recognised as “Storm”.
- **Thunderstorm** – Keywords (separate with commas) by which a warning is recognised as “Thunderstorm”.
- **Heavy rain** – Keywords (separate with commas) by which a warning is recognised as “Heavy rain”.
- **Frost** – Keywords (separate with commas) by which a warning is recognised as “Frost”.
- **Black ice** – Keywords (separate with commas) by which a warning is recognised as “Black ice”.
- **Snow** – Keywords (separate with commas) by which a warning is recognised as “Snow”.
- **Heat** – Keywords (separate with commas) by which a warning is recognised as “Heat”.
- **UV** – Keywords (separate with commas) by which a warning is recognised as “UV”.

#### Weather protection thresholds

![Weather protection thresholds](bilder/en/seiten/einstellungen-wetter-2.png)

When storm, thunderstorm and rain apply and how long to wait (hail only has the waiting times) – for all roller shutters. Empty fields = default (grey). A roller shutter can enter its own values in the “Weather protection” mode; you set position and “enable trigger” there.

**🧊 Hail**

- **Trigger only after** (number, min) – The condition must hold without interruption for this long (0 = immediately).
- **Release only after** (number, min) – It must stay calm for this long before the protection ends.

**💨 Storm**

- **Trigger above** (number, km/h) – Value above which the protection triggers.
- **Release below** (number, km/h) – Value below which the protection ends (lower than the trigger threshold).
- **Trigger only after** (number, min) – The condition must hold without interruption for this long (0 = immediately).
- **Release only after** (number, min) – It must stay calm for this long before the protection ends.

**⚡ Thunderstorm**

- **Trigger when closer than** (number, km) – Distance from which the protection triggers.
- **Release when farther than** (number, km) – Distance from which the protection ends.
- **Trigger only after** (number, min) – The condition must hold without interruption for this long (0 = immediately).
- **Release only after** (number, min) – It must stay calm for this long before the protection ends.
- **Lightning counts at most** (number, min) – An older lightning strike no longer counts as a thunderstorm.

**🌧️ Rain**

- **Trigger above** (number, mm/h) – Value above which the protection triggers.
- **Release below** (number, mm/h) – Value below which the protection ends (lower than the trigger threshold).
- **Trigger only after** (number, min) – The condition must hold without interruption for this long (0 = immediately).
- **Release only after** (number, min) – It must stay calm for this long before the protection ends.

#### Heat protection after a restart

![Heat protection after a restart](bilder/en/seiten/einstellungen-wetter-experte-1.png)

*Only visible in expert mode:*

- **Start-up phase lasts** – 0 = no special treatment.
- **Delay during start-up phase** – Applies to closing and relaxing. 0 = immediately.

### Tab “Move commands”

#### Move commands

![Move commands](bilder/en/seiten/einstellungen-fahrbefehle-1.png)

Applies to all roller shutters together.

- **Gap between roller shutters** (number, s) – Across all roller shutters. Protects radio receivers that drop simultaneous commands. Nothing gets lost.
- **Check position after** (number, s) – After a movement it checks whether the position was reached. 0 = do not check.
- **Stop test: step** (number, %) – If a roller shutter with operation at the drive stops short of its target, Shuttermind moves this far on to tell a hand stop from an obstacle: if it follows, it was only stopped, and Shuttermind moves back and counts it as manual operation. If it does not get further, it is an obstacle. 0 = off. The test also runs when it is freezing; only if it does not get further does the frost case apply.
- **Retries** (number) – The command is repeated this often if the position was missed – even if the roller shutter moved part of the way. After that it stops trying and fires the event “shuttermind_cover_failed”.
- **Frost up to** (number, °C) – At this outdoor temperature (“Weather station” card) or below a roller shutter can freeze stuck. If it does not reach its target, Shuttermind does not retry right away but reports “probably frozen” (notification “movement failed”) and tries again only after the pauses. Without an outdoor temperature there is never frost.

*Additionally in expert mode:*

- **Frost: first pause** – Waiting time after the failure. The pause doubles with every further failure (30, 60, 120, 240 minutes …).
- **Frost: quick retries** – Retries right after the check time, before the pauses start. Default 0: do not drive against a frozen roller shutter (protects motor and curtain).
- **Frost: delayed attempts** – How often to try again after the pauses (to thaw). 0 = give up right away.
- **Late reports after movement end** – Position reports this long after a movement ends do not count as manual operation.
- **Late position reports up to** – If the drive still reports “moving” and only corrects the position, this counts as its own movement up to this time after the command.
- **Jump from** – The reported position must jump this far without a command.
- **Back within** – If the old position returns within this time it was a jump, otherwise a real movement.
- **Hint from** – This many jumps in the period trigger the plausibility hint. 0 = no hint.
- **Period** – Period in which the jumps are counted.
- **Observe** – The measurement run watches the standing roller shutter this long for reports without a command.
- **Observe another cover** – This long per movement of the other cover (there and back).

### Tab “Alarms & messages”

#### Alarm inputs

![Alarm inputs](bilder/en/seiten/einstellungen-meldungen-1.png)

An alarm moves roller shutters to a fixed position and overrides all modes and manual operation; it overrides limit/lock limits and the window setting only if you set that on the input. If several alarms apply at once, the topmost in the list decides the position. When the alarm is over, the automation recalculates.

> No alarm input yet.

Buttons:

- **+ Add alarm input** – Adds an input (e.g. smoke detector); on alarm the roller shutter moves to the fixed position set for it.

#### Notifications

![Notifications](bilder/en/seiten/einstellungen-meldungen-2.png)

Messages to your phone via Home Assistant's notification services. Nothing is sent without a selected service.

**📨 To whom**

> Home Assistant has no notification service. Set up e.g. the Companion app or Pushover.

Buttons:

- **Send test message** – Sends a test message to the chosen service.

**🌙 Quiet hours and frequency**

<!-- -->

- **Quiet hours from** (time) – During quiet hours messages are collected and sent as one message at the end. Both fields empty = no quiet hours.
- **Quiet hours until** (time) – End of the quiet hours; collected messages then arrive as one notification.
- **Same message at most every** (number, min) – Identical messages of the same roller shutter are not sent more often. Messages of several roller shutters at the same time arrive as one.
- **Report outage after** (number, min) – An entered entity must be missing or unavailable this long. Each outage is reported once.

### Tab “Log”

#### Retention

![Retention](bilder/en/seiten/einstellungen-protokoll-1.png)

Everything the roller shutters do and detect is in the log above, one file per day in the shuttermind_protokoll folder of the Home Assistant configuration.

- **Keep log for** (number, days) – Older days are deleted. Default: 30.

### Tab “Diagnostics”

#### Findings

![Findings](bilder/en/seiten/einstellungen-diagnose-1.png)

What stands out in the settings for all roller shutters, below that all roller shutters in brief. A click on the name opens its diagnostics.

Buttons:

- **↻ Reload** – Reloads the diagnostics report (anomalies).
- **📋 Copy as text** – Copies the diagnostics report as text to the clipboard, e.g. for a bug report.
- **⬇ Download full report** – Downloads the complete diagnostics as a file (JSON).

> Loading …

#### Diagnostics setting

![Diagnostics setting](bilder/en/seiten/einstellungen-diagnose-experte-1.png)

*Only visible in expert mode:*

- **Reading counts as stale after** – If a sensor (e.g. lux, temperature) does not report for this long, the diagnostics list it as a finding. Switches, contacts and covers do not count. 0 = never. Default: 24.

### Tab “Backup”

#### Backup and restore

![Backup and restore](bilder/en/seiten/einstellungen-sichern-1.png)

The backup contains the settings for all roller shutters and all roller shutters with their modes. The running state (pauses, slumber mode, logs) is not included. Unsaved changes on this page are not included.

Buttons:

- **Download backup** – Downloads all settings as a file.

<!-- -->

- **Restore from a backup** – After choosing you first see a preview; nothing is changed yet.

**What should be restored?**

- **Settings for all roller shutters will be overwritten** (tick box) – will be overwritten
- **Office will be created** (tick box) – will be created
- **Bathroom not selected** (tick box) – not selected

> Roller shutters that are not in the backup remain untouched. All restored roller shutters start in trial mode.

**Assign entities**

> The backup comes from another system. Check every assignment: same name does not mean same device.

- **cover.altes_buero** (choice) – Office: roller shutter Choices: – please choose – · omit · Office roller shutter (cover.buero_rollladen).
- **sensor.aussentemperatur** (choice) – Central: outdoor temperature Choices: – please choose – · omit · Outdoor temperature (sensor.aussentemperatur).

> One entity still to assign or omit.

Buttons:

- **Restore** – Restores the chosen backup.
- **Cancel** – Cancels without changing anything.
- **Undo last restore** – Brings back the state before the last restore.


# SteadyClick

A small, safe desktop **autoclicker** for Windows, macOS, and Linux (X11).
SteadyClick clicks at your current mouse position on a steady interval,
stops the instant you say so, and never starts by itself.

- **Emergency stop everywhere:** the `Stop now` button, the `F12` hotkey,
  and the tray menu all stop clicking and release any pressed button.
- **Global hotkeys:** start/stop, run/stop macro, emergency stop, speed up/down, reset, quit.
- **Hard safety limits:** 50 ms–5000 ms intervals, optional click/time limits,
  optional target-window guard. These limits cannot be bypassed through the
  GUI, hotkeys, CLI, or a hand-edited settings file.
- **Polished GUI:** clear status, speed slider with clicks/sec readout,
  presets, tray icon, light/dark/system themes, keyboard-accessible controls.
- **Private by design:** no account, no telemetry, no network. Settings live
  in your per-user config folder; a corrupt settings file recovers to safe
  defaults instead of crashing.
- **Tested core:** the click scheduler is covered by unit tests with a fake
  mouse (no real clicks in tests).

## Screenshots

<p align="center">
  <img src="docs/images/main-window.png" alt="SteadyClick main window" width="620">
</p>

*Autoclicker tab: interval with clicks-per-second readout, mouse
button, click/time limits, stats — with Start / emergency-stop sticky
below.*

<p align="center">
  <img src="docs/images/macros-tab.png" alt="Macros tab with saved macro cards" width="620">
</p>

*Macros tab: step summary, profiles, saved-macro cards with one-click
Load/Delete, and Run / Dry-run controls.*

<p align="center">
  <img src="docs/images/macro-builder.png" alt="Macro Builder popup with the find-color inspector" width="760">
</p>

*Macro Builder popup: step list with clear descriptions, find-color inspector with
thumbnail canvas (object box teal, scan box orange, match ✕), palette
swatches, named scan boxes, and a Test scan result (nothing clicked).*

<p align="center">
  <img src="docs/images/region-picker.png" alt="Region picker overlay" width="760">
</p>

*Pick object colors / Pick scan box drag a rectangle on screen
(synthetic background shown for docs).*

<p align="center">
  <img src="docs/images/settings.png" alt="Settings dialog with hotkey capture" width="520">
</p>

*Settings: remappable hotkeys with conflict checking, appearance, tray behavior.*

## Use it responsibly

Only use SteadyClick in apps and services where automation is allowed, and
check those apps' rules first (many games and online services prohibit
autoclickers). Test in a scratch window (e.g. a blank text field) before
pointing it at anything important. You are responsible for what gets
clicked. SteadyClick does not hide itself, bypass anti-cheat or security
features, or automate other people's computers.

## Running it

### Option A — Standalone download (no Python needed)

1. Open the [latest release](https://github.com/fadiuniv1/steadyclick/releases/latest).
2. Download `SteadyClick-<version>-windows-x64.zip` from the release assets.
3. Unzip it anywhere (e.g. Desktop) — you'll get a `SteadyClick` folder.
4. Run `SteadyClick\SteadyClick.exe`. The exe is unsigned, so Windows
   SmartScreen may warn on first run — choose **More info → Run anyway**
   only if you trust this source build.
5. It opens **stopped**. Move the mouse where you want clicks, press
   **Start clicking** (or `F6`), and `F12` / **Stop now** stops instantly.

### Option B — Run from source

Requires Python 3.11 or newer.

## Quick start

```powershell
# from this folder
pip install -e .            # or: uv sync
steadyclick                 # launches the GUI, stopped
```

Then:

1. Move your mouse where you want the clicks to land.
2. Press **Start clicking** or the `F6` hotkey (works while another app
   is focused).
3. Press `F12` or **Stop now** to stop immediately.

For macros, press `F10` to run the current macro and `F11` to stop the
running macro (`F12` still halts both clicking and macros).

Tip: from source, `pythonw -m steadyclick` launches without a console
window; the `steadyclick` command keeps one (useful for CLI mode).

### Build your own standalone zip

```powershell
pip install pyinstaller
pyinstaller steadyclick.spec        # -> dist\SteadyClick\SteadyClick.exe
Compress-Archive -Path dist\SteadyClick -DestinationPath SteadyClick.zip
```

See **Packaging (Windows .exe)** below for installer/signing notes.

### Hotkeys (default, remappable in Settings)

| Hotkey           | Action                        |
|------------------|-------------------------------|
| `F6`             | Start / stop clicking         |
| `F10`            | Run current macro             |
| `F11`            | Stop running macro            |
| `F12`            | Emergency stop (clicks + macros) |
| `F7`             | Slower (+10 ms)               |
| `F8`             | Faster (−10 ms)               |
| `F9`             | Reset speed (100 ms)          |
| `Ctrl+Shift+Q`   | Quit SteadyClick              |

`F11` only stops the macro runner; `F12` / **Stop now** always halts
both clicking and any running macro and releases pressed inputs.

If a hotkey is already used by another app, SteadyClick tells you and
stays stopped — open **Settings → Capture** to pick a different key. The
emergency-stop button in the window and tray always works.

### Options

- **Interval:** 50–5000 ms (slider, spin box, +/− buttons, presets, hotkeys).
- **Click mode:** Toggle (F6), **Burst** (exactly N clicks, then stops),
  **Timed** (runs for the set duration), or **Hold** (clicks only while
  the toggle hotkey is held down; releasing stops instantly). **Pattern:** Steady,
  Ramp-up/down between the interval and a pattern-end value, or Pulse
  (10 clicks, short pause, repeat). CLI mirrors this with `--mode`,
  `--pattern`, and `--pattern-end`.
- **Button:** left, right, or middle.
- **Safety limits:** stop after N seconds/minutes and/or N clicks (on by
  default: 60 s / 1,000 clicks). Duration fields accept `ms`, `s`/`sec`,
  `min`, and `h` units, compound input such as `1 min 30 s`, or `1:30`
  (minutes:seconds). Bare numbers keep each field's unit (milliseconds
  for macro delays/holds, seconds for Stop after); hard caps are still
  enforced.
- **Stop when the target window loses focus:** start clicking from the
  target app with the hotkey; clicking stops when that window is no longer
  in front. Best started with `F6` while the target app is focused.
- **Jitter:** randomly vary each interval by up to ±N ms (default 0).
- **Feedback & trials:** an optional pulse ring shows where clicks land
  (disable or reduce motion in Settings → Appearance). In Advanced,
  **Test: 5 clicks** / **Test: 10 s** run a bounded trial and restore
  your previous limits afterwards; the click sandbox counts the run.
- **Tray:** optionally keep running in the tray when the window closes.

### Layout: Basic vs Advanced

The window opens small (560×600, minimum 480×420) and is organized into
three tabs — **Autoclicker**, **Macros**, **Advanced** — so each page
stays short and focused. The header (status) and the Start / Stop now
bar are sticky: always visible on every tab. The Autoclicker tab holds
just interval/mode/pattern, mouse button, limits, and stats; the
Macros tab holds the step summary, profiles, a saved-macros card grid,
and Run/Dry-run controls (full editing in the Macro Builder popup);
Advanced holds jitter, the target-window focus guard, the hotkey
summary, and safety notes.

**Fonts & sizes:** Settings → Appearance offers text size (85–150%),
density (Comfortable/Compact), the bundled Atkinson Hyperlegible font
or your system default, and a high-contrast theme. All controls are
screen-reader named and keyboard operable.

### Macros

On the **Macros** tab you'll find the step summary, profiles, a grid of
saved-macro cards (one-click Load/Delete), and Run/Dry-run controls.
Press **Edit macro…** to open the
**Macro Builder** popup: a step list on the left (drag to reorder,
duplicate, delete) and a contextual editor on the right that changes
with the selected step type. Add steps from the gallery at the bottom
left. Nothing runs until you press **Run macro** (or the `F10` hotkey);
`F11` stops a running macro.

Step types:

- **Click** — clicks the selected mouse button where the mouse is.
- **Fixed click** — clicks at explicit X/Y (type them or **From cursor**);
  the mouse moves there first, every run. Coordinates are clamped to
  0–100000; profiles from earlier versions still load.
- **Find color (pixel finder)** — **Pick object colors** captures a
  palette (up to 64 colors) from a rectangle you drag over an object;
  click a swatch to remove a color (e.g. background), or click anywhere
  on the thumbnail to add that exact pixel's color. **Pick scan box**
  (or X/Y/W/H fields) chooses where to search — the scan box is drawn
  on the thumbnail in orange. When the step runs, the first pixel in
  the box matching any palette color (within the tolerance, 0 = exact)
  is clicked. No match means no click: skip the step or stop the macro.
  **Test scan** marks the match on the thumbnail without clicking.
  Save the scan box under a name (**Named box**) and reuse it in other
  steps. Screenshots are never saved or logged — only RGB palettes and
  box coordinates are kept, locally in your profile file. Note this
  matches *any* palette color.
- **Image template (image picker)** — switch the find step's *Match by*
  to **Image template**, press **Pick image** over an object, and the
  step searches its scan box for that image (similarity threshold,
  default 90%; match rectangle and score shown by Test scan). It clicks
  the match center (or top-left / a custom offset); below threshold it
  skips or stops and never clicks. Optional **multi-scale** search tries
  the template at 75%/100%/150% (Test scan reports the winning scale),
  and **grayscale** matching ignores hue. Templates are stored as small
  PNGs in a local per-user `templates/` folder — never synced or logged.
- **Delay** — waits the chosen duration (interruptible). Accepts ms, s,
  or min input like `1.5 s`, `1 min 30 s`, or `1:30`; bare numbers are
  milliseconds, clamped to 0–60,000 ms.
- **Key** — presses a key or combination (e.g. `Ctrl+Shift+Q`).
- **Chord** — presses a combination and can hold it for a set duration
  before releasing (same ms/s/min duration input; releases always happen
  on stop/panic too).
- **Move** — moves the mouse without clicking.
- **Section** — a named chapter header (adds via a name prompt). It
  never executes; collapse/expand it in the Builder to hide its steps,
  and jump between chapters with the outline dropdown — handy for
  long macros.

The Builder also has a **step search** field, **multi-select** batch
operations (duplicate/delete/move a whole block), **copy/paste**
of steps between macros, one-click **templates** (Click ×3,
Wait → find + click, Repeat fixed ×10), cumulative **duration
estimates** on each row, and keyboard shortcuts (Ctrl+Z/Y undo/redo,
Ctrl+D duplicate, Delete — see the `?` button).

Novice notes: with no steps yet, the Builder shows a "No steps yet"
hint; chord and find image steps are in the Add step group with
plain-language accessible names; advanced Find options are collapsed
behind a disclosure with a guided capture hint; the selected step
shows a summary, and the Move/Fixed pages explain the X/Y fields; the
Settings dialog's Behavior tab holds click feedback and reduce
motion; the MainWindow macro library shows a "No macros yet" hint
when empty.

- **Record** — in the Builder, **Record** captures your mouse clicks,
  drags, and special keys behind a visible recording pill; **Stop &
  review** converts them to editable steps, Discard (or F12) throws
  them away. Typed characters are never recorded, and excluded apps
  pause capture while in front (the pill notes the exclusion). Recording
  stops automatically after 60 s (hard max 5 min) or 10,000 raw events;
  the review status reports the total estimated duration and that typed
  text was not captured.
- **Repeat** — runs the whole sequence 1–1000 times (hard cap).
- **Run macro / Dry run / Stop macro** — explicit start only, also
  reachable with the `F10` (run) and `F11` (stop) hotkeys. Dry run
  rehearses everything (including color scans) without clicking,
  pressing keys, or moving the mouse. The running step is highlighted
  in the panel list. Errors, panic, and app shutdown always halt the
  macro and release pressed inputs.

**Saved profiles:** give your steps a name and **Save profile**; they are
stored locally in `macros.json` next to your settings (never synced,
never logged) and can be reloaded or deleted from the profile row or
the saved-macros grid. Organize them with **folders** (card Folder…
button), **favorites** (the Favorite button on each card), and
**Recent** ordering — loading or running a named macro updates its
recency. Loading a profile fills the editor — nothing runs until you
press **Run macro**.
Corrupt profile entries are skipped with a message.

Planned next (see the plans in `docs/superpowers/plans/` and the roadmap
in `docs/automation/runbook.md`): template masking refinements and
multi-monitor recording polish. (Recording Phase A shipped in 1.20.0.)

## Command line

The same core engine, without the window:

```powershell
steadyclick --cli --interval 100 --max-clicks 1000 --duration 60
steadyclick --cli --button right --interval 250 --no-hotkeys
steadyclick --version
```

`--duration 0` / `--max-clicks 0` removes that limit in CLI mode. Press
`F6` to start/stop, `F12` to stop now, `Ctrl+C` to exit.

## Settings file

Per-user config (TOML), written atomically:

- Windows: `%APPDATA%\SteadyClick\config.toml`
- macOS: `~/Library/Application Support/SteadyClick/config.toml`
- Linux: `~/.config/SteadyClick/config.toml`

A limit of `0` in the file means "no limit". Invalid values are clamped
to safe ranges; an unreadable file is backed up as `.toml.bak` and safe
defaults are loaded.

## Development

```powershell
pip install pytest pytest-qt ruff
python -m pytest            # full suite (uses a fake mouse; no real clicks)
python -m ruff check .
python -m ruff format --check .
```

With `uv`: `uv sync`, then `uv run pytest`, `uv run steadyclick`.

### Project layout

```text
src/steadyclick/
  core/       config, safety limits, click scheduler, macro runner, hotkeys,
              mouse/keyboard adapters
  platform/   OS helpers (Windows foreground window)
  ui/         main window, settings dialog, hotkey recorder, tray, theme
  app.py      wiring: single instance, theme, persistence, safe shutdown
  main.py     GUI entry point + --cli mode
tests/        core, config, hotkey, GUI, and end-to-end tests (fake mouse)
```

## Packaging (Windows .exe)

```powershell
pip install pyinstaller
pyinstaller steadyclick.spec
```

This produces `dist\SteadyClick\SteadyClick.exe` (~110 MB folder, ~45 MB
as a zip; the spec excludes unused Qt modules to keep it lean). For a per-user installer,
wrap that folder with [Inno Setup](https://jrsoftware.org/isinfo.php)
(point it at `dist\SteadyClick`). Sign the executable/installer for a
smooth first-run experience on other machines; unsigned builds trigger
Windows SmartScreen warnings. See `CHANGELOG.md` before releasing.

Platform notes:

- **Windows:** clicking elevated (admin) windows requires SteadyClick to
  run at the same integrity level. It never tries to bypass this.
- **macOS:** grant Accessibility/input permissions when prompted.
- **Linux:** global hotkeys and synthetic clicks generally work on X11;
  Wayland restricts both by design.

## License

MIT — see `LICENSE`. PySide6 (LGPL) and pynput (MIT) are used as
libraries; review their licenses before closed-source redistribution.

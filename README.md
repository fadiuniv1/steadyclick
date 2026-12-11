# SteadyClick

A small, safe desktop **autoclicker** for Windows, macOS, and Linux (X11).
SteadyClick clicks at your current mouse position on a steady interval,
stops the instant you say so, and never starts by itself.

- **Emergency stop everywhere:** the `Stop now` button, the `F12` hotkey,
  and the tray menu all stop clicking and release any pressed button.
- **Global hotkeys:** start/stop, emergency stop, speed up/down, reset, quit.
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

*Basic controls always visible: start / emergency stop, interval with
clicks-per-second readout, mouse button, click/time limits, run stats.*

<p align="center">
  <img src="docs/images/find-color.png" alt="Find-color pixel finder in the macro panel" width="620">
</p>

*Advanced → Macro steps with the pixel finder: captured palette swatches,
scan box, tolerance, and a Test scan result (nothing was clicked).*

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

## Quick start

Requires Python 3.11+.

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

### Hotkeys (default, remappable in Settings)

| Hotkey           | Action                        |
|------------------|-------------------------------|
| `F6`             | Start / stop clicking         |
| `F12`            | Emergency stop                |
| `F7`             | Slower (+10 ms)               |
| `F8`             | Faster (−10 ms)               |
| `F9`             | Reset speed (100 ms)          |
| `Ctrl+Shift+Q`   | Quit SteadyClick              |

If a hotkey is already used by another app, SteadyClick tells you and
stays stopped — open **Settings → Capture** to pick a different key. The
emergency-stop button in the window and tray always works.

### Options

- **Interval:** 50–5000 ms (slider, spin box, +/− buttons, presets, hotkeys).
- **Button:** left, right, or middle.
- **Safety limits:** stop after N seconds and/or N clicks (on by default:
  60 s / 1,000 clicks).
- **Stop when the target window loses focus:** start clicking from the
  target app with the hotkey; clicking stops when that window is no longer
  in front. Best started with `F6` while the target app is focused.
- **Jitter:** randomly vary each interval by up to ±N ms (default 0).
- **Tray:** optionally keep running in the tray when the window closes.

### Layout: Basic vs Advanced

The window opens small (600×660, minimum 520×480) and scrolls if you make
it smaller — controls are never clipped. Everyday controls (start/stop,
interval, mouse button, click/time limits, stats) are always visible.
Less-used options live under the collapsed **Advanced** section: jitter,
the target-window focus guard, the hotkey summary, safety notes, and
the macro panel.

### Macros

Under **Advanced → Macro steps** you can build a short sequence:

- **Add click step** — clicks the currently selected mouse button when
  that step runs.
- **Add fixed click** — clicks at explicit X/Y coordinates: type them, or
  move the mouse where you want it and press **From cursor**. The step
  moves the mouse there first, every run. Coordinates are clamped to
  0–100000; profiles saved by earlier versions (no coordinates) still
  load as current-position clicks.
- **Add delay step** — waits the chosen number of milliseconds
  (interruptible by Stop now / F12).
- **Move up / Move down** — reorder the selected step. You can also drag
  steps in the list to reorder them.
- **Apply edit** — edit the selected step in place: set a delay step's
  milliseconds with the edit spin box, or change a click step's button
  with the mouse-button radios above.
- **Find-color click (pixel finder)** — **Pick object colors** captures
  a palette (up to 64 colors) from a rectangle you drag over an object;
  click a palette swatch to remove a color (e.g. background). **Pick
  scan box** (or the X/Y/W/H fields) chooses where to search. When the
  step runs, the first pixel in the box matching any palette color
  (within the tolerance, 0 = exact) is clicked with the selected button.
  No match means no click: either skip the step or stop the macro.
  **Test scan** reports the match location without clicking anything.
  Screenshots are never saved or logged — only the RGB palette is kept,
  locally in your profile file. Note this matches *any* palette color,
  so remove background colors you don't want to trigger on; whole-object
  template matching is roadmap work.
- **Repeat** — runs the whole sequence 1–1000 times (hard cap).
- **Run macro / Stop macro** — explicit start only; errors, panic, and
  app shutdown always halt it and release pressed inputs.

**Saved profiles:** give your steps a name and **Save profile**; they are
stored locally in `macros.json` next to your settings (never synced,
never logged) and can be reloaded or deleted from the profile row.
Loading a profile fills the editor — nothing runs until you press
**Run macro**. Corrupt profile entries are skipped with a message.

Planned next (see the plans in `docs/superpowers/plans/`): recording steps
from live input (with its own privacy safeguards), whole-object template
matching, and key chords/hold steps.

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

This produces `dist\SteadyClick\SteadyClick.exe`. For a per-user installer,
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

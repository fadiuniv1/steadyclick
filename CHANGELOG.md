# Changelog

## 1.0.0

First release.

- GUI autoclicker: start/stop, always-visible emergency stop, status and
  run statistics.
- Adjustable interval (50 ms–5000 ms) via slider, spin box, presets, and
  hotkeys, with clicks-per-second readout.
- Left/right/middle button selection, applied live.
- Safety limits: optional time limit, click limit, timing jitter, and
  stop-when-target-loses-focus. Hard caps enforced in the core.
- Global hotkeys (remappable, conflict-checked): F6 toggle, F12 emergency
  stop, F7/F8 speed, F9 reset, Ctrl+Shift+Q quit.
- Settings dialog with hotkey capture, themes (system/light/dark),
  close-to-tray, and reset to defaults.
- System tray with start/stop, stop now, settings, quit.
- Per-user TOML settings with atomic saves and corrupt-file recovery.
- Single-instance guard; safe shutdown from every path.
- CLI mode sharing the same core (`steadyclick --cli ...`).
- PyInstaller spec for a Windows build. No telemetry, no network.

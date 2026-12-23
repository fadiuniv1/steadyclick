# Macro Hotkeys, Duration Units, and UI Polish Plan (2026-12-23)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add global hotkeys to run and stop macros, let every duration field accept minutes, seconds, and milliseconds (including compound input), and polish the macro and duration UI for accessibility, theme parity, clarity, and reduced redundant repaint work. This is an explicit user-requested enhancement on top of the exhausted recurring queue.

**Architecture:** Keep parsing/formatting in Qt-free `core/durations.py`; wrap it in a reusable `ui/duration_spin.py` `DurationSpinBox`. Extend `HotkeyBindings` with `macro_run` (default `F10`) and `macro_stop` (default `F11`), persisted additively in `config.toml` and validated for duplicates like existing keys. Marshal macro hotkey actions onto the GUI thread through `SnapshotBridge` signals instead of touching widgets from the listener thread; keep core stop operations synchronous and thread-safe. Expose theme tokens through a pure helper so the running-row highlight and new state styles follow light/dark/contrast themes instead of hardcoded hex values.

**Tech Stack:** Python 3.11+, PySide6 Widgets, pynput, pytest/pytest-qt (offscreen fakes only), ruff. No new runtime dependencies.

## Global Constraints (non-negotiable)

- Preserve all hard caps: interval 50–5000 ms, delay/chord hold 0–60,000 ms, loops ≤ 1000, stop duration ≤ 3,600,000 ms, coords clamped. No cap may be weakened.
- Preserve one-item-per-run/clean-tree discipline; this plan covers only the user's requested feature bundle.
- Old `config.toml` and `macros.json` files must load unchanged; new fields are additive with safe defaults. Duplicate/invalid hotkeys still reset/reject safely.
- Panic (`F12`/Stop now/tray) always halts clicker and macro and releases inputs; macro stop hotkey only stops the macro runner.
- Headless verification only: pytest with offscreen Qt and fakes; no real input, GUI launches, or installer runs.
- Never commit secrets, PII, absolute paths, user data, or generated artifacts; never weaken the audit gate.

## Review Focus

1. **Thread safety:** hotkey callbacks arrive on the listener thread; macro run/stop and panic UI updates must never mutate Qt widgets off the GUI thread. Core stops remain immediate and idempotent.
2. **Safety & compatibility:** macro stop while idle is a no-op; run while running never restarts; existing configs without macro hotkey fields get defaults; settings rebind rollback keeps previous hotkeys (including hold hotkey) consistent.
3. **Duration semantics:** bare numbers keep each field's historical default unit (`ms` for macro delays/holds, `s` for Stop after); explicit units and compound/colon input work; invalid input reverts; over-range values clamp to existing caps.
4. **UI polish/accessibility:** semantic theme tokens in light/dark/contrast, no emoji structural icons, visible disabled/pressed/focus states, accessible status label and dynamic hotkey hints, theme-aware running highlight without color-only meaning.
5. **Performance:** avoid needless status-label repaints on the 250 ms poll timer by caching the rendered macro snapshot key.

---

## Tasks

### Task 1: Core duration parsing and formatting

**Files:** create `src/steadyclick/core/durations.py`; create `tests/test_durations.py`; update `core/macro.py` descriptions.

- [x] Write failing tests: parse ms/s/min/hour units, compound `1m 30s` / `1 min 30 s`, decimals, colon `1:30`, bare-number default units, reject garbage/negative/trailing junk/seconds ≥ 60 in colon form; format `0 ms`, `250 ms`, `1.5 s`, `1 min`, `1 min 30 s`; macro `DelayStep`/`ChordStep` descriptions use human units.
- [x] Implement `parse_duration_ms`, `format_duration_ms`, `is_duration_prefix`, and update step descriptions without changing clamping.
- [x] Run `python -m pytest tests/test_durations.py tests/test_macro.py -q` and ruff on changed files.

### Task 2: Reusable duration spin box and UI adoption

**Files:** create `src/steadyclick/ui/duration_spin.py`; update `ui/macro_builder.py`, `ui/main_window.py`; update/add tests.

- [x] Write failing widget tests: formatted display, typing `2 s`, `1 min`, `1:30`, `1 min 30 s`, invalid text reverts, bare-number default units per field, over-range clamps, validator prefix states; macro delay/hold and Stop-after round-trip in ms; update existing duration tests to ms semantics.
- [x] Implement `DurationSpinBox` (keyboard tracking off, textFromValue/valueFromText/validate); use it for macro delay/chord hold (0–60,000 ms, default unit ms) and Stop after (1,000–3,600,000 ms, default unit s) with accessible names, tooltips, and concise visible hints.
- [x] Update `_item_text` cumulative estimates to shared formatter; update test expectation `+1 s`.
- [x] Run targeted widget/core tests + ruff.

### Task 3: Macro run/stop hotkeys: core, config, settings, hold sync

**Files:** `core/hotkeys.py`, `core/config.py`, `ui/settings_dialog.py`, `app.py`; tests `test_hotkeys.py`, `test_config.py`, `test_settings_dialog.py`.

- [x] Write failing tests: defaults `macro_run=F10`, `macro_stop=F11`; registration includes `<f10>`/`<f11>`; duplicate validation catches macro collisions; legacy config dicts without macro keys load defaults and saved config round-trips; `SettingsDialog.ACTIONS`/reset/validation include macro rows; `HoldHotkey.rebind` success and rollback to old spec on failure.
- [x] Implement new `HotkeyBindings` fields in `__post_init__`/`as_dict`/`to_pynput_spec`/`AppConfig.to_dict`; extend settings rows and reset; implement `HoldHotkey.rebind(spec)` with previous binding restoration; wire app `open_settings` to rebind hold hotkey when toggle changes and roll back consistently on failure.
- [x] Run targeted tests + ruff.

### Task 4: Macro hotkey callbacks and thread-safe bridge

**Files:** `app.py`, `ui/main_window.py`; tests `test_app.py`, `test_main_window.py`.

- [x] Write failing tests: app hotkey callback map includes macro actions and listener spec set includes new keys; `F10` starts macro with steps, `F11` stops running macro, stop while idle is a no-op, run while running does not restart; empty macro run shows status; panic still stops macro; main-window request methods behave like buttons; GUI-thread marshaling path via bridge signal.
- [x] Add `macro_run_requested`/`macro_stop_requested` and `panic_ui_requested` signals to `SnapshotBridge`; connect to window request slots; keep core stops synchronous in `_panic_stop_all`; add window `request_macro_run`/`request_macro_stop` and idempotent stop guard; update dynamic footer/summary/tooltips for macro keys and panic safety note.
- [x] Run `tests/test_app.py tests/test_main_window.py tests/test_hotkeys.py` + ruff.

### Task 5: Theme parity, status accessibility, and UI polish

**Files:** `ui/theme.py`, `ui/main_window.py`, `ui/macro_builder.py`, `ui/duration_spin.py`; tests `test_theme.py`, `test_main_window.py`, `test_macro_builder.py`, `test_accessibility.py`.

- [x] Write failing tests: theme token helper matches stylesheet; disabled/pressed/checked and macro status state rules exist in light/dark/contrast; running-row highlight uses theme token for light and dark; macro status label has accessible name and state property transitions running/dry-run/error/idle; run/stop buttons enablement and tooltips; folder/favorite/card text avoids emoji glyphs and favorite button is checkable with accessible state; builder buttons/record text avoid emoji; status text caching avoids redundant updates.
- [x] Implement `theme_tokens`/`resolve_dark` in theme.py and shared stylesheet rules; replace hardcoded highlight; style macro status label with state property and re-polish only on change; remove emoji glyphs from buttons/cards/folder combo/record labels/step rows; make favorite button a checkable text button; add accessible names/tooltips; cache macro status render key; update main window and builder tests.
- [x] Run GUI test suites + ruff.

### Task 6: Docs, version, verification, audit, ship

**Files:** `pyproject.toml`, `src/steadyclick/__init__.py`, `CHANGELOG.md`, `README.md`, `docs/automation/learnings.md`.

- [x] Bump minor version to `1.23.0` in both version files; add 1.23.0 changelog entry; update README hotkey table/options/macros/limits docs for macro hotkeys and minute/second duration input.
- [x] Run full `python -m pytest -q`, `python -m ruff check src tests`, `python -m ruff format --check src tests`.
- [x] Audit gate: grep src/tests/docs for secrets, private key headers, `api_key=`/`password=`/`secret=`, personal absolute paths, emails; inventory `logging.*`/`print`; `git ls-files` hygiene check for user data/logs/dist/caches/artifacts.
- [x] Check off plan boxes; commit with conventional message; push `origin main`; verify remote HEAD matches local and tree clean; append dated learnings entry.

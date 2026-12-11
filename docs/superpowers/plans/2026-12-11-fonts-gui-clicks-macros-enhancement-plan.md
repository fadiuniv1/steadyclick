# Fonts, GUI, Clicks & Macro Management Enhancement Plan

**Decisions locked (2026-12-11):** two releases — **1.6.0** fonts/GUI/clicks, **1.7.0** macro organization. Profiles organized by **folders + pinned favorites** (+ recents/search).

**Goal:** Make SteadyClick readable at any scale, make clicking effortless and safe to experiment with, and make both 3-step and 300-step macros easy to find, edit, reorganize, and reuse — without weakening any existing safety cap or panic behavior.

**Architecture:** Theme generation becomes parameterized (`build_stylesheet(dark, scale, density, contrast)` in `ui/theme.py`) with a bundled Atkinson Hyperlegible font registered at app start. The main window gains a sticky action bar outside the scroll area and persisted geometry. Click modes/patterns live in the core (`ClickerConfig.mode/pattern`, pure interval function in `core/safety.py` or `clicker.py`) so GUI, hotkeys, and CLI share them. Macro organization adds a non-executing `SectionStep` to the existing step union (runner skips it), builder multi-select/undo/copy-paste over the step list, single-item refresh for long lists, and a folders+favorites metadata map stored additively in `macros.json`.

**Tech Stack:** Python 3.11+, PySide6, pynput, pytest/pytest-qt, ruff, PyInstaller, `gh release` (draft→upload→publish flow).

## Global Constraints

- All existing hard caps stay: interval 50–5000 ms, max 100k clicks/run, max 1 h duration, macro loops ≤1000, delays ≤60 s, coords clamped. Panic (`Stop now`/`F12`/tray) halts clicker **and** macro in every mode.
- Backward compatibility: old `config.toml` and `macros.json` load unchanged; new fields are additive with safe defaults; unknown enum values fall back to defaults (config) or skip the offending profile (macros), per existing recovery discipline.
- No data leaves the machine: fonts are bundled locally (OFL license file shipped), no downloads at runtime, screenshots/palettes never logged or committed.
- TDD per task; full suite + `ruff check` + `ruff format --check` green per release; sensitive-info audit gate before every push (same greps as prior cycles).
- Each release: plan checked off → version bump in `pyproject.toml` + `src/steadyclick/__init__.py` together → README/CHANGELOG → PyInstaller zip → GitHub Release with SHA-256 in notes.

## Review Focus

1. **Scaled typography:** at 150% text scale in a 520×480 window, nothing overlaps or clips (scroll/stacking absorbs it); Builder stacks inspector below list under ~720px.
2. **Click-mode safety:** Burst/Timed/Hold/Ramp/Pulse can never exceed caps, and panic mid-pattern leaves no pressed button and no scheduled click.
3. **SectionStep compatibility:** pre-1.7 profiles load and run identically; a `SectionStep` is skipped by the runner in every position (first/middle/last, empty macro of only sections refuses to start).
4. **Library migration:** v1 `macros.json` (macros + boxes) gains folders/favorites metadata losslessly; corrupt metadata degrades to a flat list, never loses macros.
5. **Long-macro performance:** 500-step macro opens, searches, and live-edits without per-keystroke full-list rebuilds (single-item refresh; perf smoke test).

---

## Release 1.6.0 — Readable & effortless clicks

### Task 1.6-1: Bundled font + text scale / density / contrast settings

**Files:**
- Create: `assets/fonts/AtkinsonHyperlegible-*.ttf` (Regular/Bold/Italic/BoldItalic from the official OFL release) + `assets/fonts/OFL.txt`
- Modify: `src/steadyclick/core/config.py`, `src/steadyclick/ui/theme.py`, `src/steadyclick/app.py`, `steadyclick.spec`
- Test: `tests/test_config.py`, `tests/test_theme.py` (new)

**Interfaces:**
- Produces: `AppConfig.text_scale_percent: int = 100` (clamp 85–150), `density: str = "comfortable"`, `font_family: str = "atkinson"` (`"atkinson" | "system"`), `theme` gains `"contrast"`; `build_stylesheet(dark: bool, scale: float = 1.0, density: str = "comfortable", contrast: bool = False) -> str` with token sizes multiplied by `scale` and paddings/spacings keyed by density; `register_bundled_fonts() -> bool` in app startup (QFontDatabase.addApplicationFont, graceful fallback)

- [x] Tests first: config round-trip + clamps for the four new fields; stylesheet at scale 1.5 has base 21px and title 33px; compact density reduces paddings; contrast variant differs from dark; font files exist and registration returns True offscreen.
- [x] Implement config fields + sanitization, parameterized stylesheet, font registration, PyInstaller datas for `assets/fonts`.
- [x] Settings UI: Appearance group gains Text size combo (85–150%), Density combo, Font combo, High contrast checkbox with a live preview label; changes apply immediately and persist via existing debounce.

### Task 1.6-2: Sticky action bar + persisted window state + tabbed Settings

**Files:**
- Modify: `src/steadyclick/ui/main_window.py`, `src/steadyclick/ui/settings_dialog.py` (or split into `settings_dialog.py` tabs), `src/steadyclick/core/config.py`
- Test: `tests/test_main_window.py`, `tests/test_settings_dialog.py` (extend)

**Interfaces:**
- Produces: sticky footer outside `QScrollArea` containing status pill + Start/Stop + Stop now (moved out of scroll content); `AppConfig.window_width/window_height/window_x/window_y` (clamped ≥ minimums, restored only if on a current screen); Settings as tabs: Appearance / Clicks / Macros & hotkeys / Safety, preserving existing controls and validation

- [x] Tests first: Start/Stop-now/status are not descendants of the scroll viewport; small-window resize keeps them visible; geometry values clamp; settings tabs expose the same hotkey editors and validation as today.
- [x] Implement layout split (header/scroll/sticky footer), geometry save on close + restore on launch, tabbed settings with existing dialogs' controls migrated verbatim.

### Task 1.6-3: Click modes and interval patterns (core)

**Files:**
- Modify: `src/steadyclick/core/clicker.py`, `src/steadyclick/core/safety.py`, `src/steadyclick/core/state.py`, `src/steadyclick/core/config.py` (persist mode/pattern), `src/steadyclick/core/hotkeys.py` (hold support), `src/steadyclick/main.py` (CLI flags)
- Test: `tests/test_clicker.py`, `tests/test_config.py`, `tests/test_hotkeys.py` (extend)

**Interfaces:**
- Produces: `ClickMode` (`toggle | burst | timed | hold`) and `ClickPattern` (`steady | ramp_up | ramp_down | pulse`) enums in `core/state.py`; `ClickerConfig.mode`, `ClickerConfig.pattern`, `ClickerConfig.pattern_end_ms`; pure `pattern_interval_ms(base_ms, end_ms, pattern, clicks_done) -> int` (steady=base; ramp=start→end linear over first 100 clicks then holds end; pulse=base for 10 clicks then 5×base for 5 clicks, repeating; all clamped 50–5000); burst mode = toggle semantics with `max_clicks` required (default 10 if unset); timed mode = `max_duration_ms` required (default 10 s); hold mode driven by press/release callbacks (new `HoldHotkeyListener` adapter in `core/hotkeys.py` with injected fake for tests; pynput `Listener` in production) calling existing `start/stop`

- [x] Tests first: pattern table (steady/ramp endpoints + midpoints/pulse phase boundaries, clamping); burst stops exactly at N; timed stops at duration; hold start-on-press/stop-on-release + panic during hold releases button; legacy configs without mode/pattern default to toggle/steady; CLI flags parse (`--mode burst --count 25 --pattern ramp_up --pattern-end 50`).
- [x] Implement core fields + scheduling (interval computed per click from clicks_done), hold adapter, config persistence, CLI flags, GUI segmented Mode control + Pattern combo in Basic section (mode presets set the existing limit fields so caps remain the single source of truth).

### Task 1.6-4: Click feedback, trial runs, test pad, onboarding/glossary polish

**Files:**
- Create: `src/steadyclick/ui/click_feedback.py` (pulse-ring overlay widget)
- Modify: `src/steadyclick/ui/main_window.py`, `src/steadyclick/core/config.py` (`click_feedback: bool`, `reduce_motion: bool` — default follows system where detectable)
- Test: `tests/test_main_window.py`, `tests/test_click_feedback.py` (new)

**Interfaces:**
- Produces: `ClickPulse(QWidget)` frameless translucent overlay drawing an expanding/fading ring at a global point (no-op when feedback disabled or reduced motion); window shows it on each clicker snapshot increment while running; trial buttons `trial_5_clicks` / `trial_10_seconds` that snapshot current limit fields, run a bounded trial, and restore fields on stop; sandbox pad frame in Advanced that displays live click count while aiming at it; `?` glossary buttons next to Tolerance/Dry-run/Jitter showing one-line explanations; dismissible first-run checklist label (persisted `seen_onboarding: bool`)

- [x] Tests first: pulse widget hidden when disabled/reduced-motion, positions at click point when shown; trial buttons set/restore limits and never exceed 5 clicks/10 s; checklist hides after dismiss and stays hidden via config.
- [x] Implement overlay, trial wiring, pad readout (reuses stats), glossary popups, onboarding label.

### Task 1.6-5: Docs, audit, release 1.6.0

- [x] README: Fonts & sizes, click modes/patterns, sticky actions; CHANGELOG 1.6.0; version bump both places; screenshots at 100% and 150% scale.
- [x] Audit gate + full pytest/ruff; commit `feat(gui): add text scaling, click modes and sticky actions`; push; PyInstaller zip; GitHub Release v1.6.0 (draft→upload→publish, SHA-256 in notes); verify assets; relaunch installed app.

---

## Release 1.7.0 — Macro organization (folders + favorites)

### Task 1.7-1: SectionStep core + serialization compatibility

**Files:**
- Modify: `src/steadyclick/core/macro.py`
- Test: `tests/test_macro.py`, `tests/test_macro_profiles.py` (extend)

**Interfaces:**
- Produces: `SectionStep(name: str)` frozen dataclass (`describe()` → `📁 name`, serialization `{"type":"section","name":...}`); added to `MacroStep` union; `MacroRunner` skips sections (not counted in `steps_done`); a macro containing only sections refuses to start (same empty-macros rule on executable steps); `step_icon` gains `📁`

- [x] Tests first: section round-trip; runner skips sections mid-macro and still clicks neighbors; sections-only macro refuses; legacy profiles unaffected.
- [x] Implement step + serialization + runner skip + describe/icon.

### Task 1.7-2: Builder long-macro tools (search, collapse, multi-select, undo, perf)

**Files:**
- Modify: `src/steadyclick/ui/macro_builder.py`
- Test: `tests/test_macro_builder.py` (extend)

**Interfaces:**
- Produces: step search field (filters list by describe text/type, highlights matches); section collapse/expand (chevron on section rows hides following steps until next section, persisted per dialog session); outline combo listing sections → click jumps/selects; multi-select via extended selection mode with batch Duplicate/Delete/Move-to-top; internal clipboard copy/paste of steps (dialog-lifetime); undo/redo stacks (snapshot list on every mutation, cap 50, Ctrl+Z/Ctrl+Y + buttons); step numbering in list text (`1.` prefix); single-item refresh on inspector live-apply (no full rebuild); shortcuts: Ctrl+D duplicate, Delete, Alt+↑/↓ move, F2 rename section (prompt)

- [x] Tests first: search filters and clears; collapse hides/shows followers and sections don't execute; multi-select batch delete/duplicate affects exactly the selection; copy/paste across two builder instances via shared clipboard object passed in; undo/redo restores order/content across add/edit/delete/move; numbering present; 500-step fixture: inspector edit does not rebuild list (assert item object identity preserved for untouched rows).
- [x] Implement all of the above behind the existing dialog APIs; keep `result_steps()` semantics unchanged for the panel.

### Task 1.7-3: Library — folders, favorites, recents, search

**Files:**
- Modify: `src/steadyclick/core/profiles.py`, `src/steadyclick/ui/main_window.py` (panel profile row → library controls)
- Test: `tests/test_macro_profiles.py`, `tests/test_main_window.py` (extend)

**Interfaces:**
- Produces: `MacroStore` metadata: `set_folder(macro_name, folder)`, `set_favorite(name, bool)`, `touch(name)` (last_used ISO timestamp, updated on load and on run), `list_folders()`, `metadata(name) -> MacroMeta(folder, favorite, last_used)`; file format gains additive `"meta": {}` and `"folders": []` keys (v1 files load with empty meta); panel: folder tree/combo (All / Favorites / Recent / folder names), profile search field, rename + duplicate-profile buttons, favorite star toggle; profile combo replaced by filtered list honoring the current folder filter

- [x] Tests first: metadata round-trip + legacy file migration; folder/favorite filters; touch updates recency order; rename moves metadata with the macro; corrupt meta degrades to flat list without losing macros; loading a profile touches recency and never runs it.
- [x] Implement store metadata + panel library UI (keep Save/Load/Delete semantics; add Rename/Duplicate next to them).

### Task 1.7-4: Templates, responsive builder, keyboard-first polish

**Files:**
- Modify: `src/steadyclick/ui/macro_builder.py`, `src/steadyclick/ui/main_window.py`
- Test: `tests/test_macro_builder.py`, `tests/test_main_window.py` (extend)

**Interfaces:**
- Produces: template gallery in builder (“Click ×3”, “Wait → find color → click”, “Repeat fixed click ×10 loop”, “Find color, stop if absent”) inserting ready step sequences (find-color template uses current palette/scan controls if set, else documented defaults the user then adjusts); builder responsive breakpoint (<720px wide: inspector stacks below list); shortcuts help dialog (`?` button lists all builder/panel shortcuts); cumulative estimated duration per step shown in list when all preceding steps are Delay/Click (others shown as `…`)

- [x] Tests first: each template inserts the expected step sequence; narrow builder keeps inspector reachable (stack order asserted); shortcuts dialog lists existing shortcuts; duration estimates correct for mixed steps.
- [x] Implement templates, responsive stacking, shortcuts dialog, duration labels.

### Task 1.7-5: Docs, audit, release 1.7.0

- [x] README: sections, library organization, undo/multi-select, templates; CHANGELOG 1.7.0; version bump; learnings entry; updated screenshots (builder with sections collapsed, library filtered).
- [x] Audit gate + full pytest/ruff; commit `feat(macro): add sections, library folders and builder power tools`; push; PyInstaller zip; GitHub Release v1.7.0; verify; relaunch installed app.

---

## Acceptance criteria (both releases)

- At 150% text scale and 520×480 window: no overlapping/clipped controls in main window or Builder (scroll/stacking verified by rendered screenshots).
- Panic stops every click mode and pattern with no held button and no post-stop click (existing fake-mouse tests plus new mode tests).
- A 500-step macro with sections can be searched, collapsed, multi-selected, undone, and saved/loaded correctly.
- Pre-1.6 config and pre-1.7 `macros.json` load with identical behavior; folders/favorites survive restart.
- Full test suite + ruff green; audit clean; both GitHub releases carry zip assets with matching SHA-256 in notes.

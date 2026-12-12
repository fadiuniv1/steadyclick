# Overnight Enhancement Plan (2026-12-12)

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Work through this queue overnight from the main session — one task per automation run — enhancing GUI/UX, clicks, macro management, and the automation itself, committing and pushing after every task until the queue is exhausted or the automation expires (2026-12-12 10:00 +02:00).

**Architecture:** Same discipline as every prior cycle: core logic stays Qt-free and testable with fakes, GUI changes ship with pytest-qt tests and rendered screenshots, every push passes the sensitive-data audit gate. The automation (`SteadyClick overnight auto-enhance`, every 45 minutes) reads this plan + `docs/automation/runbook.md` + `docs/automation/learnings.md` at the start of each run, implements the first unchecked task, and appends learnings — including refinements to itself (see Self-Enhancement).

**Tech Stack:** Python 3.11+, PySide6, pynput, pytest/pytest-qt, ruff, PyInstaller, `gh`.

## Global Constraints (non-negotiable, every run)

- All existing hard caps stay (interval 50–5000 ms, loops ≤1000, delays ≤60 s, coords clamped, palette ≤64, tolerance 0–64, template threshold 0–1). Panic (`Stop now`/`F12`/tray/`Ctrl+Shift+Q`) halts clicker **and** macro in every mode.
- Backward compatibility: old `config.toml`/`macros.json` load unchanged; new fields additive with safe defaults.
- **Audit gate before every push:** secret/PII greps over `src/`+`tests/`, logging inventory, `git ls-files` hygiene (no screenshots, templates, logs, `dist/`, `release/`, caches). Any finding → stop the run, commit nothing, record in learnings.
- Headless only during unattended runs: no GUI launches, installers, permission prompts, or real mouse/keyboard input. Offscreen tests + fake adapters only. (Synthetic-window native smokes are allowed only if they restore the cursor/environment afterwards — prefer fakes.)
- One plan task per run. If a task cannot finish safely in one run, shrink it to a clean partial commit (tests green) and note the remainder in learnings; never leave the tree dirty or red.
- No new runtime dependencies without a written justification in the task's learnings entry. No live-input recording shipped without its dedicated privacy plan (Task 8 is spike-only).
- Preflight per run: clean tree on `main`, `python -m pytest -q` and ruff pass, **no SteadyClick instance running** (if one is, stop the instance only when it is provably idle/stopped state — otherwise skip the run and log `skipped: app running`). Never kill a possibly-clicking instance blindly.
- Version bumps: patch for fixes, minor per completed feature task. Update `pyproject.toml` + `src/steadyclick/__init__.py` + `CHANGELOG.md` + README with each feature commit.

## Review Focus

1. **Overnight safety:** every run leaves `main` green, pushed, and runnable; a failed run must never strand the repo mid-task (stash nothing; commit only complete tasks).
2. **Self-modification bounds:** the automation may refine its own prompt/runbook text to fix observed friction, but may never weaken the audit gate, hard caps, panic paths, or headless-only rule.
3. **Coordinate correctness:** anything touching mouse/screen coordinates adds a scaling-aware test (logical vs physical) — the 1.8.1 bug class.
4. **Long-list performance:** Builder stays single-item-refresh; any new list feature is tested at 500 steps.
5. **Token discipline:** each run ends after its one task (target ≤45 min/run); write terse learnings entries, reuse existing patterns over new abstractions.

---

## Queue (first unchecked task wins)

### Task 1: Hold-to-repeat click mode

**Files:** `core/hotkeys.py` (hold adapter), `core/clicker.py` (mode exists), `ui/main_window.py` (mode combo gains Hold), `app.py` (wire hold callbacks), tests in `tests/test_hotkeys.py`/`test_clicker.py`/`test_main_window.py`

**Interfaces:** `HoldKeyListener` protocol (`on_press(spec)`, `on_release(spec)` callbacks) + pynput `Listener` production impl behind `HotkeyManager`-style injection; mode combo gains `Hold` (data `hold`); GUI start/stop button uses press-and-hold insensitive default (hotkey-driven); panic still wins mid-hold.

- [x] Tests first: fake hold listener — press starts, release stops, panic during hold stops + releases button, release-without-press no-op, shutdown unregisters.
- [x] Implement adapter + wiring; mode combo + config persistence (`mode=hold` already schema-valid).
- [x] Verify: targeted + full suite, ruff; commit `feat(clicks): add hold-to-repeat mode`; push.

### Task 2: Click feedback ring + trial buttons + test pad

**Files:** create `ui/click_feedback.py`; modify `ui/main_window.py`, `core/config.py` (`click_feedback`, `reduce_motion` bools)
**Interfaces:** `ClickPulse` frameless translucent overlay (ring at global point, timer fade, no-op when disabled/reduced-motion); `Test: 5 clicks` and `Test: 10 s` buttons that snapshot limit fields, run a bounded trial, and restore fields on stop; sandbox pad in Advanced showing live run clicks.

- [x] Tests: pulse hidden when disabled/reduced; trial buttons bound counts and restore prior fields; pad reflects snapshot counts.
- [x] Implement; commit `feat(gui): add click feedback pulse and trial runs`; push.

### Task 3: Tabbed Settings + persisted window geometry

**Files:** `ui/settings_dialog.py` (tabs: Appearance/Clicks/Macros & hotkeys/Safety), `core/config.py` (`window_x/y/w/h`), `app.py` (save geometry on close, restore clamped to current screens)
**Interfaces:** existing settings controls migrated into tabs verbatim (hotkey capture/validation, appearance controls from 1.6); geometry clamped to ≥480×420 and intersected with available screens on restore.

- [x] Tests: tabs exist with expected controls; geometry round-trips and clamps off-screen values; corrupted geometry falls back to defaults.
- [x] Implement; commit `feat(gui): tabbed settings and persisted window geometry`; push.

### Task 4: SectionStep chapters for long macros

**Files:** `core/macro.py` (`SectionStep`), `ui/macro_builder.py` (collapse/expand, outline jump, numbering), `ui/main_window.py` (panel list icons)
**Interfaces:** `SectionStep(name)` non-executing, serialize `{"type":"section"}`; builder: sections render as headers, collapse hides followers until next section (session state), outline combo lists sections and selects on jump; sections-only macro still refuses to run.

- [x] Tests: round-trip, runner skips sections everywhere, collapse state in builder, outline jump selects the section row, undo covers section add/remove.
- [x] Implement; commit `feat(macro): add section chapters for long macros`; push.

### Task 5: Builder search/filter + multi-select batch ops + copy/paste

**Files:** `ui/macro_builder.py`, tests `tests/test_macro_builder.py`
**Interfaces:** search field filters rows by describe text/type (clearing restores all); extended multi-select with batch Duplicate/Delete/Move-to-top; internal clipboard (copy selected steps, paste after selection in same or another builder instance via a shared clipboard object passed from the main window); undo covers batch ops as single steps.

- [x] Tests: filter/restore, batch ops affect exactly the selection, clipboard round-trip across dialogs, undo of a batch delete.
- [x] Implement; commit `feat(builder): add step search, batch ops, and copy/paste`; push.

### Task 6: Library folders + favorites + recents

**Files:** `core/profiles.py` (metadata: folder per macro, favorite flag, last_used ISO; additive `"meta"`/`"folders"` keys), `ui/main_window.py` (library grid gains folder filter row, star toggles, recency sort option, profile search field)
**Interfaces:** `MacroStore.set_folder/set_favorite/touch/list_folders/metadata()`; load and run both touch recency; corrupt meta degrades to flat list; v1 files migrate losslessly.

- [x] Tests: metadata round-trip + legacy migration, folder/favorite filters, recency ordering, rename carries metadata, corrupt meta recovery.
- [x] Implement; commit `feat(library): add folders, favorites, and recents`; push.

### Task 7: Image picker phase 2 — multi-scale + grayscale toggle

**Files:** `core/imaging.py` (scale candidates 0.75×/1×/1.5× template resample, grayscale scoring flag), `core/macro.py` (`ImageMatchStep.scale_mode`, `grayscale`), `ui/macro_builder.py` (controls + test-scan score)
**Interfaces:** backward-compatible serialization (missing keys = single-scale color); best match across scales reports the winning scale in Test scan.

- [x] Tests: finds template at 1.5× and 0.75× synthetic scales; grayscale matches luminance twins; threshold/skip/stop semantics unchanged; profiles without new keys load.
- [ ] Implement; commit `feat(image): add multi-scale and grayscale template matching`; push.

### Task 8: Recording feasibility spike (plan only, no shipped code)

**Files:** create `docs/superpowers/plans/YYYY-MM-DD-macro-recording-design.md` (design doc only)
**Interfaces:** none shipped. Design must cover: explicit record mode + visible indicator, stop hotkey, what is captured (mouse clicks/moves quantized, key *names* only), automatic discard/clear, per-app exclusion list, DPI/coordinate handling, and why typed content is never stored. Prototype code, if any, stays in a clearly-labeled throwaway temp script outside the repo.

- [ ] Write the design doc with approaches/tradeoffs and a recommendation; link it from the runbook queue; commit `docs: design macro recording with privacy safeguards`; push. **Do not ship recording in this overnight run.**

### Task 9: Key chords + hold steps

**Files:** `core/macro.py` (`KeyStep` gains `hold_ms` or new `ChordStep`/`HoldKeyStep`), `core/keyboard.py` (press/hold/release via adapter), `ui/macro_builder.py` (inspector fields)
**Interfaces:** chord spec reuses `normalize_hotkey`; hold releases on stop/panic/error without exception (release-all already exists); serialization backward compatible.

- [ ] Tests: chord tap order (press modifiers → key → release reverse), hold interrupted by panic releases, dry-run suppresses, round-trip.
- [ ] Implement; commit `feat(macro): add key chords and hold steps`; push.

### Task 10: Templates gallery + duration estimates + shortcuts help

**Files:** `ui/macro_builder.py` (template buttons inserting preset sequences; cumulative estimate labels; `?` shortcuts dialog listing builder shortcuts)
**Interfaces:** templates: “Click ×3”, “Wait → find color → click”, “Repeat fixed click ×10 (loops)”; estimates sum DelaySteps and show `…` after unknown steps.

- [ ] Tests: each template inserts the expected sequence; estimates correct on mixed steps; shortcuts dialog lists Ctrl+Z/Y/D etc.
- [ ] Implement; commit `feat(builder): add templates, duration estimates, and shortcuts help`; push.

### Task 11: Accessibility & scaling sweep

**Files:** `ui/theme.py`, `ui/main_window.py`, `ui/macro_builder.py`, `ui/settings_dialog.py`; tests across GUI suites
**Interfaces:** every interactive widget has an accessible name (automated audit test walking the widget tree); tab order follows visual order in all dialogs; rendered screenshots at 150% text scale and 200% display scale reviewed for clipping; reduced-motion honored by pulse/animations (additions must check it).

- [ ] Tests: accessible-name audit passes; keyboard-only open-builder/add/run/stop flow via QTest keys; scale screenshots inspected.
- [ ] Fix gaps found; commit `feat(a11y): complete keyboard and screen-reader audit`; push.

### Task 12: Performance & packaging sweep

**Files:** `ui/macro_builder.py` (500-step edit/scroll smoke), `steadyclick.spec` (exclude unused Qt modules if safe), `README.md`
**Interfaces:** startup-to-window measurement noted in learnings; exe size before/after recorded; no behavior changes.

- [ ] Tests: 500-step builder open + inspector edit completes within the suite's normal budget; packaged exe smoke-launches.
- [ ] Implement trims found safe; commit `perf: trim startup and package size`; push.

---

## Self-Enhancement protocol (every run)

1. Append a dated entry to `docs/automation/learnings.md`: task shipped/blocked, commit hash, test counts, surprises, and one concrete improvement to the automation itself.
2. If the lesson generalizes, amend this plan or `docs/automation/runbook.md` in the same commit (e.g. queue reorder with a one-line justification, a new preflight check, a refined prompt fragment).
3. The automation may replace its own prompt by deleting and recreating itself with an improved prompt **only** when the improvement is written into the runbook/learnings first and all guardrails above are preserved verbatim. Schedule changes require a written justification in learnings.
4. Never weaken: audit gate, hard caps, panic paths, headless-only rule, one-task-per-run, clean-tree preflight.

## Finish conditions

- **Queue exhausted:** write a final learnings entry, delete automation `SteadyClick overnight auto-enhance` (id in the run prompt), recreate the weekly Sunday 02:00 automation (`SteadyClick auto-enhance`, cron `0 2 * * 0`), and leave a concise summary of shipped commits in the session.
- **08:30 local approaching:** stop starting new tasks; finish/commit only the current one if already green, otherwise revert nothing — leave the last green commit as HEAD and note the partial state in learnings.
- **Hard stop:** the automation expires 2026-12-12 10:00 (+02:00) regardless; a run in progress at expiry finishes its current commit or abandons cleanly.
- **Release:** after the queue finishes (or at expiry), build the final zip from HEAD, create the GitHub release (draft → upload → publish), and verify assets before the final report. Intermediate feature commits do not need releases.

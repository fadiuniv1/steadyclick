# Fixed-Position Click Steps + Drag Reorder + 1.3.0 Release Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Enhance macros with fixed-position click steps and drag-and-drop reordering (runbook queue items 2 and 4; recording deferred per the runbook's "when in doubt, pick item 2" clause), then publish GitHub Release v1.3.0 with a downloadable zip.

**Architecture:** `ClickStep` gains optional `x`/`y` (both or neither) clamped to screen-plausible ranges; the runner moves the mouse before a fixed click using the existing `Mouse.move` adapter. The panel adds X/Y spins, a From-cursor helper (new `Mouse.position()` + `MacroRunner.mouse_position()`), and an Add-fixed-click button. Drag reorder uses `QListWidget` InternalMove with the step object stored in item data, synced back on `rowsMoved`. Serialization stays backward compatible: old profiles without `x`/`y` load as current-position clicks.

**Tech Stack:** Python 3.11+, PySide6, pynput, pytest/pytest-qt, ruff, PyInstaller, GitHub CLI (`gh release`).

**Spec:** `docs/automation/runbook.md` queue items 2 and 4 + this release request.

## Global Constraints

- Backward compatible profiles: `{"type":"click","button":"left"}` (no coords) must still load.
- Fixed coords clamp to 0–100000; exactly one of x/y set is a `ValueError` at construction (programmer error, not user data — profile load skips that profile via existing per-profile recovery).
- Dragging/reordering/editing/adding steps never starts a run; panic semantics unchanged.
- No new dependencies. TDD per task; full suite + ruff green before release.
- Release gate: same sensitive-info audit as prior runs; zip built from a fresh PyInstaller build of the exact pushed commit; release notes contain no personal paths/emails.
- The scheduled automation itself is unchanged (Sundays 02:00); this cycle is a manual run of the same runbook, recorded in `docs/automation/learnings.md`.

## Review Focus

1. **Old profiles still load** and behave as current-position clicks.
2. **Move-before-click ordering:** a fixed step must move first, then click, every loop iteration.
3. **Drag sync:** after a drop, the runner's step list equals the visible list order; refresh must not lose the step objects.
4. **Cursor helper:** From-cursor only reads position into the spins; it cannot click or start anything.
5. **Release integrity:** tag `v1.3.0` points at the pushed enhancement commit; the zip asset is attached and downloadable; SHA-256 in notes matches the uploaded file.

---

### Task 1: Fixed-position core (step, serialization, runner, mouse.position)

**Files:**
- Modify: `src/steadyclick/core/macro.py`, `src/steadyclick/core/mouse.py`
- Test: `tests/test_macro.py` (extend), `tests/fakes.py` (event log + position)

**Interfaces:**
- Consumes: existing `Mouse.move`, step clamps
- Produces: `ClickStep(button=LEFT, x=None, y=None)`; `Mouse.position() -> tuple[int, int]` on protocol + Pynput/Windows adapters; `MacroRunner.mouse_position()`; fixed steps serialize `x`/`y` only when set

- [x] **Step 1: Write failing tests** — fixed step describe/round-trip; old-format dict loads with x/y None; half-set coords raise `ValueError`; out-of-range coords clamp; runner events order is move-then-click; current-position step does not move.
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** step fields + validation + (de)serialization, runner pre-click move, `position()` adapters (pynput `controller.position`; Win32 `GetCursorPos`).
- [x] **Step 4: Run tests** — macro + full suite pass.

### Task 2: Panel — fixed-click row, From-cursor, drag-and-drop reorder

**Files:**
- Modify: `src/steadyclick/ui/main_window.py`
- Test: `tests/test_main_window.py` (extend)

**Interfaces:**
- Consumes: Task 1 APIs; existing button-radio selection
- Produces: widgets `macro_x_spin`, `macro_y_spin`, `macro_add_fixed_click`, `macro_cursor_button`; list in InternalMove drag mode with step objects in `Qt.UserRole`; `_macro_sync_from_list()`; `_selected_button()` helper reused by add/apply paths

- [x] **Step 1: Write failing tests** — Add fixed click uses spins + selected radio; From-cursor fills spins from the fake mouse position and clicks nothing; list drag mode is InternalMove; simulating a list reorder + sync makes `macro_steps()` match the visible order.
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** fixed-click row, cursor helper, item-data steps, rowsMoved sync.
- [x] **Step 4: Run tests** — window + full suite pass; visual render of expanded Advanced (scrolled) shows rows without overlap.

### Task 3: Docs, version 1.3.0, audit, commit, push

**Files:**
- Modify: `README.md`, `CHANGELOG.md`, `pyproject.toml`, `src/steadyclick/__init__.py`, `docs/automation/learnings.md`

- [x] Bump 1.3.0 in both version spots; CHANGELOG + README describe fixed steps and drag reorder (recording still future work).
- [x] Append learnings entry: manual run of the runbook on 2026-12-11 (automation scheduled Sundays 02:00, first due 2026-12-13; this cycle executed manually at user request), queue item 1 deferred per runbook doubt clause, items 2+4 shipped.
- [x] Audit gate: secret/path greps, logging inventory, `git ls-files` hygiene; stop if dirty.
- [x] Full pytest + ruff green; commit `feat(macro): add fixed-position click steps and drag reorder`; push; verify remote HEAD.

### Task 4: Build zip and publish GitHub Release v1.3.0

**Files:**
- Create (untracked): `release/SteadyClick-1.3.0-windows-x64.zip` from a fresh PyInstaller build
- External: GitHub Release `v1.3.0` on `fadiuniv1/steadyclick`

- [x] Rebuild with `steadyclick.spec`; smoke-launch exe (title SteadyClick, responding), then close it.
- [x] Zip `dist/SteadyClick/` as `SteadyClick-1.3.0-windows-x64.zip` (top folder `SteadyClick/`); compute SHA-256.
- [x] `gh release create v1.3.0 <zip> --title "SteadyClick 1.3.0" --notes-file <notes>` with highlights, install steps (unzip, run `SteadyClick\SteadyClick.exe`, SmartScreen note), and the SHA-256.
- [x] Verify: `gh release view v1.3.0 --json tagName,assets,url` shows the zip asset; tree remains clean; relaunch installed source app (1.3.0) for the user.

## Out of scope

Live recording (queue item 1, needs its own privacy plan), key chords/holds (queue item 3), code-signing the exe (SmartScreen note covers it), changing the automation schedule.

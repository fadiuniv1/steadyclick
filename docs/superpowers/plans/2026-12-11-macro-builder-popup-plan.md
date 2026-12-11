# Macro Builder Popup + GUI Enhancement Plan (1.5.0)

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Replace the cramped inline macro rows with a Macro Builder popup (step list + contextual inspector + visual find-color canvas), add named reusable scan boxes and a dry-run mode, and highlight the running step — making macros substantially easier to build.

**Architecture:** `ui/macro_builder.py` hosts a non-modal `MacroBuilderDialog` editing a working copy of the step list (icons, drag reorder, duplicate/delete, gallery-add, per-type inspector pages that apply live). The Advanced panel becomes a summary: step list, **Edit macro…** button, profile row, Run/Dry-run/Stop. Find-color editing gets a thumbnail canvas drawing the object box, scan box, and last match, plus click-to-add eyedropper colors. Named scan boxes persist in `MacroStore` (`boxes` map in the same `macros.json`, backward compatible). `MacroRunner` gains `dry_run` (no clicks/keys/moves; capture still allowed for find steps) and the panel highlights the executing step.

**Tech Stack:** Python 3.11+, PySide6, pytest/pytest-qt, ruff.

**Spec:** User-approved direction (builder popup) from the macro-page brainstorm, including per-step custom scan boxes.

## Global Constraints

- Builder edits a copy; only Accept applies to the panel. Cancel changes nothing. Opening/adding/editing/loading never starts a run.
- Find-color semantics unchanged (first match in region, skip/stop on miss, palette ≤64, tolerance 0–64, no screenshot persistence).
- Dry-run must never click, tap keys, or move the physical mouse; find-color capture in dry-run is read-only.
- Named boxes are plain `(x,y,w,h)` ints clamped like step regions; old `macros.json` files without `boxes` load with an empty box map.
- Emergency stop still halts clicker + macro. Existing profiles/steps remain compatible.
- TDD per task; full suite + ruff green; audit gate before push.

## Review Focus

1. **Builder copy semantics:** cancel discards; accept applies exactly the visible list order/content.
2. **Inspector live-apply:** changing a control updates only the selected step; switching selection reloads that step's values without clobbering the previous step.
3. **Thumbnail mapping:** object box = captured frame extent; scan box drawn from global spins relative to frame origin/scale; eyedropper click maps display→frame pixels correctly.
4. **Dry-run safety:** no `mouse.click/move` or `keyboard.tap` calls reach adapters in dry-run, including find-color matches.
5. **Live highlight:** polling must not fight user selection when idle; highlight only while running.

---

### Task 1: Runner dry-run + named boxes in MacroStore

**Files:**
- Modify: `src/steadyclick/core/macro.py`, `src/steadyclick/core/profiles.py`
- Test: `tests/test_macro.py`, `tests/test_macro_profiles.py` (extend)

**Interfaces:**
- Produces: `MacroRunner.start(macro, dry_run=False)`, `MacroSnapshot.dry_run: bool`; dry-run executes delays/captures but suppresses click/key/move adapter calls; `MacroStore.list_box_names()`, `get_box(name)`, `save_box(name, region)`, `delete_box(name)` with region clamping `(x,y>=0, w,h>=1, <=100000)`

- [x] **Step 1: Write failing tests** — dry-run click/key/move steps make zero adapter calls but complete; find step in dry-run captures but does not click even on match; snapshot reports `dry_run`; boxes round-trip, clamp, delete, and coexist with macros in one file; legacy macros-only file loads with empty boxes.
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** dry-run plumbling through `_execute`; box persistence reusing `_write` payload (`{"version":1,"macros":[...],"boxes":{...}}`).
- [x] **Step 4: Run tests** — targeted + full suite pass.

### Task 2: MacroBuilderDialog shell + non-find inspectors

**Files:**
- Create: `src/steadyclick/ui/macro_builder.py`
- Test: `tests/test_macro_builder.py`

**Interfaces:**
- Consumes: step dataclasses, `MouseButton`, `normalize_hotkey` (key inspector validation)
- Produces: `MacroBuilderDialog(parent, steps, runner, pick_region)` with `result_steps()`, signals via `accepted`/`finished`; list with icons (`step_icon(step)` helper exported), InternalMove drag + rowsMoved sync, gallery buttons (`add_click_button`, `add_fixed_button`, `add_find_button`, `add_delay_button`, `add_key_button`, `add_move_button`), Duplicate/Delete buttons, `QStackedWidget` inspector pages with live apply: click (button combo), fixed (button + X/Y + From cursor), delay (ms), key (spec line edit), move (X/Y); invalid key spec shows status and does not apply

- [x] **Step 1: Write failing tests** — construction lists steps with icons; gallery adds each type and selects it; changing inspector controls updates only the selected step live; switching selection reloads controls; duplicate copies selected; delete removes; drag-sync via simulated reorder; cancel leaves caller's list untouched (working copy semantics via `result_steps` only on accept path in Task 4).
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** dialog (non-modal `show()` friendly; `exec()` also works), gallery, inspector pages, live apply with sync guard.
- [x] **Step 4: Run tests** — builder + full suite pass.

### Task 3: Find-color inspector: canvas, palette eyedropper, named boxes, test scan

**Files:**
- Modify: `src/steadyclick/ui/macro_builder.py`
- Test: `tests/test_macro_builder.py` (extend)

**Interfaces:**
- Consumes: `extract_palette`, `ScreenFrame`, runner `capture_region`/`find_color_match`, `RegionPickerDialog` via injected `pick_region` callable, `MacroStore` box API (passed in as `store`)
- Produces: `ThumbnailCanvas` widget (frame pixmap scaled, object-box + scan-box overlays, match marker, `pixel_clicked` signal mapping display→frame coords); find inspector page: palette swatches (click removes; canvas click adds color), Pick object / Pick scan box buttons, X/Y/W/H spins, tolerance, on-not-found combo, named-box combo + Save box button, Test scan button + result label; canvas refresh draws current region spins against the last captured frame

- [x] **Step 1: Write failing tests** — pick object (stubbed picker + FakeScreen) fills palette and canvas frame; clicking canvas adds that pixel's color; scan-box spins reflect Pick scan result; named box save/list/apply round-trips through dialog controls with a tmp store (name via injected prompt callable); Test scan draws match marker state and never clicks (fake mouse stays 0); selecting a FindColorStep loads its palette/region/tolerance into controls.
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** canvas widget + find inspector wiring + box combo.
- [x] **Step 4: Run tests** — builder + full suite pass; visual render of builder with a find step (synthetic frame) shows boxes/marker without overlap.

### Task 4: Panel becomes summary + Edit macro… + Dry run + live highlight

**Files:**
- Modify: `src/steadyclick/ui/main_window.py`
- Test: `tests/test_main_window.py` (rewrite macro-panel tests to builder flow)

**Interfaces:**
- Consumes: `MacroBuilderDialog`, runner dry-run
- Produces: panel widgets `macro_edit_button` (“Edit macro…”), `macro_dry_run_button`; `_open_macro_builder()` (non-modal; applies on Accepted via finished/result check), `_set_macro_steps(steps)`; panel run row: Run / Dry run / Stop + Repeat spin; `_update_macro_status` highlights executing row while running; profile row unchanged; old inline add/edit/find rows removed (builder owns them now)

- [x] **Step 1: Rewrite failing tests** — open builder, add click+delay, accept → panel steps match; cancel → panel unchanged; add fixed via builder inspector X/Y; find-color add via builder (stubbed picker); run executes; dry-run completes with zero adapter clicks/keys/moves; running macro highlights current row (delay step); profile save/load still works via panel row (steps seeded through builder).
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** panel slimming + builder open/apply + dry-run wiring + highlight.
- [x] **Step 4: Run tests** — full suite pass; screenshots: panel summary + builder dialog (find step) rendered clean.

### Task 5: Docs, 1.5.0, audit, commit, push, release handling

**Files:**
- Modify: `README.md`, `CHANGELOG.md`, `pyproject.toml`, `src/steadyclick/__init__.py`, `docs/automation/learnings.md`, `docs/images/*` (refresh find-color screenshot)

- [x] Bump 1.5.0; README macro section describes builder popup, named boxes, dry-run; CHANGELOG entry; learnings entry (manual runbook cycle 3).
- [x] Audit gate (secrets/paths/logging/`git ls-files`); full pytest + ruff.
- [x] Commit `feat(gui): add macro builder popup with visual find-color editor`; push.
- [x] Release: if v1.4.0 draft published by the earlier upload, create v1.5.0 release with fresh zip; if still draft/uploading, kill the upload, delete the v1.4.0 draft, build 1.5.0 zip, create+upload v1.5.0 (publish via draft→upload→undraft). Verify assets + tag target; relaunch installed 1.5.0.

## Out of scope

Live recording (queue item 1), template matching, drag-from-canvas box handles with mouse-drag resize (numeric spins + pickers cover v1; canvas draws current values), undo history.

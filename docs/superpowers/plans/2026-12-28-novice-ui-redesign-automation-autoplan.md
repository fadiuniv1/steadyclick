# Novice UI Redesign and Automation Auto-Pick Plan (2026-12-28)

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the Builder, MainWindow, and Settings novice-friendly (empty states, discoverable step kinds, a simplified Find page, clearer editing, consistent settings tabs) and make the automation pick the first unfinished task box across plan docs.

**Architecture:** UI changes are additive Qt hints, labels, and a collapsible disclosure in existing widgets; no new runtime dependencies; the automation change is docs-only (runbook + prompt-v3). Templates are out of scope (user excluded).

**Tech Stack:** Python 3.11+, PySide6 Widgets, pytest/pytest-qt (offscreen fakes only), ruff. No new runtime dependencies.

**Spec:** this plan.

## Global Constraints (non-negotiable)

- Preserve all hard caps; no cap may be weakened.
- Preserve one-item-per-run/clean-tree discipline; this plan covers only the requested redesign bundle (automation auto-pick + novice UI tasks).
- Headless verification only: pytest with offscreen Qt and fakes; no real input, GUI launches, or installer runs.
- Never commit secrets, PII, absolute paths, user data, or generated artifacts; never weaken the audit gate.
- Templates stay as they are (user excluded template work).
- No new runtime dependencies.

## Review Focus

1. **Empty state:** a novice with no steps/macro sees a hint, not a blank list.
2. **Discoverability:** chord and find image steps are reachable from the Add step group with plain-language names.
3. **Find page:** advanced options are collapsed behind a disclosure but still reachable; a guided capture hint is shown.
4. **Settings:** behavior-related checkboxes live on the Behavior tab; per-tab guidance.
5. **Automation:** the queue rule picks the first unchecked task box across plan docs in filename order.

---

## Tasks

### Task 1: Automation auto-pick

**Files:**
- Modify: `docs/automation/runbook.md`
- Modify: `docs/automation/prompt-v3.txt`

**Interfaces:**
- Produces: the runbook queue rule now reads: "Pick the first unfinished item: scan `docs/superpowers/plans/*.md` in filename order and pick the first task box with `- [ ]`; if none exists, the queue is empty."

- [x] **Step 1: Update the runbook queue rule**

Replace the static "Roadmap queue (pick the first unfinished item)" section text in `docs/automation/runbook.md` with the scan rule above.

- [x] **Step 2: Update prompt-v3**

Update the line "Pick the FIRST unfinished item in the v3 plan queue (next: image masking refinements; then remaining runbook queue items)." in `docs/automation/prompt-v3.txt` to the same scan rule.

- [x] **Step 3: Verify**

Run: `rg -n "first unfinished item" docs/automation/runbook.md docs/automation/prompt-v3.txt`
Expected: both files contain the scan rule.

- [x] **Step 4: Commit**

```bash
git add docs/automation/runbook.md docs/automation/prompt-v3.txt
git commit -m "docs(automation): auto-detect unfinished plan tasks"
```

### Task 2: Builder empty state + no-selection hint

**Files:**
- Modify: `src/steadyclick/ui/macro_builder.py`
- Test: `tests/test_macro_builder.py`

**Interfaces:**
- Produces: `MacroBuilderDialog.builderEmptyHint` (QLabel, objectName `builderEmptyHint`) with text "No steps yet - use the Add step buttons to create your first step."; shown when the macro has no steps.

- [x] **Step 1: Write the failing test**

Add `test_builder_empty_steps_shows_guidance_hint`: create `MacroBuilderDialog` with no steps; assert a QLabel with objectName `builderEmptyHint` exists and its text contains "No steps yet".

- [x] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_macro_builder.py::test_builder_empty_steps_shows_guidance_hint -q`
Expected: FAIL (no such label).

- [x] **Step 3: Implement the hint**

In `_build_left`, add a QLabel with objectName `builderEmptyHint` (text: "No steps yet - use the Add step buttons to create your first step."); show/hide it in `_refresh_list` based on `self._steps`.

- [x] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_macro_builder.py::test_builder_empty_steps_shows_guidance_hint -q`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/macro_builder.py tests/test_macro_builder.py
git commit -m "feat(ui): Builder shows guidance when no steps"
```

### Task 3: Promote Chord and Find image into the "Add step" group; relabel template buttons

**Files:**
- Modify: `src/steadyclick/ui/macro_builder.py`
- Test: `tests/test_macro_builder.py`

**Interfaces:**
- Produces: `add_chord_button` (accessibleName "Add chord step") and `add_image_button` (accessibleName "Add find image step") moved into the "Add step" gallery rows; each template button gets a tooltip/accessible name with its plain-language effect.

- [x] **Step 1: Write the failing tests**

Add:
- `test_builder_add_step_group_promotes_chord_and_find_image`: assert `dialog.add_chord_button.accessibleName() == "Add chord step"` and `dialog.add_image_button.accessibleName() == "Add find image step"`.
- `test_builder_template_buttons_have_plain_language_names`: for each template button (`template_click3_button`, `template_wait_find_button`, `template_repeat_fixed_button`, `template_find_image_button`), assert a tooltip/accessible name describing its effect (e.g., "Click x3 = insert 3 click steps").

- [x] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_macro_builder.py -q -k "promotes_chord or plain_language"`
Expected: FAIL (accessible names missing / buttons still in Templates row).

- [x] **Step 3: Implement**

Move `add_chord_button` and `add_image_button` into the "Add step" gallery rows; set accessible names and tooltips per the plan.

- [x] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_macro_builder.py -q -k "promotes_chord or plain_language"`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/macro_builder.py tests/test_macro_builder.py
git commit -m "feat(ui): promote chord and find image into Add step group"
```

### Task 4: Find page simplification

**Files:**
- Modify: `src/steadyclick/ui/macro_builder.py`
- Test: `tests/test_macro_builder.py`

**Interfaces:**
- Produces: a `CollapsibleSection` (objectName `collapsibleSection`, title "Advanced find options") containing the advanced find widgets (threshold, click point/offset, scales, grayscale, named box, tolerance, no-match combo); a guided hint label (objectName `findGuidedHint`) with text containing "Guided capture: pick object colors, then pick scan box, then Test scan."

- [x] **Step 1: Write the failing tests**

Add:
- `test_find_advanced_options_in_collapsible_section`: assert a widget with objectName `collapsibleSection` exists and `dialog.find_threshold_spin` is a descendant of it.
- `test_find_page_shows_guided_capture_hint`: assert a QLabel with objectName `findGuidedHint` exists and its text contains "Guided capture".

- [x] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_macro_builder.py -q -k "collapsible_section or guided_capture"`
Expected: FAIL (no collapsible section / no hint).

- [x] **Step 3: Implement**

Wrap the advanced find widgets in a `CollapsibleSection` (reuse `ui/collapsible.py`); add the guided hint label.

- [x] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_macro_builder.py -q -k "collapsible_section or guided_capture"`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/macro_builder.py tests/test_macro_builder.py
git commit -m "feat(ui): collapse advanced find options behind disclosure"
```

### Task 5: Selected-step summary + field labels for Move/fixed

**Files:**
- Modify: `src/steadyclick/ui/macro_builder.py`
- Test: `tests/test_macro_builder.py`

**Interfaces:**
- Produces: a summary label (objectName `builderStepSummary`) showing the selected step's description; hint labels for the Move and Fixed pages (objectName `moveFieldHint` / `fixedFieldHint`) explaining X and Y.

- [x] **Step 1: Write the failing tests**

Add:
- `test_selected_step_summary_updates`: with a fixed-click step selected, assert the label with objectName `builderStepSummary` shows a text containing "fixed position".
- `test_move_and_fixed_field_labels`: assert labels with objectName `moveFieldHint` and `fixedFieldHint` exist, mentioning X and Y.

- [x] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_macro_builder.py -q -k "step_summary or field_labels"`
Expected: FAIL (labels missing).

- [x] **Step 3: Implement**

Add the summary label (updated in `_load_current_inspector`) and the two hint labels on the Move and Fixed pages.

- [x] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_macro_builder.py -q -k "step_summary or field_labels"`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/macro_builder.py tests/test_macro_builder.py
git commit -m "feat(ui): show selected step summary and field hints"
```

### Task 6: Settings dialog tab reorganization

**Files:**
- Modify: `src/steadyclick/ui/settings_dialog.py`
- Test: `tests/test_settings_dialog.py`

**Interfaces:**
- Produces: `click_feedback_check` and `reduce_motion_check` moved from the Appearance page to the Behavior page; each tab gains a guidance label (objectName `<tab>PageGuidance`).

- [x] **Step 1: Write the failing tests**

Add:
- `test_behavior_tab_contains_visibility_and_motion_controls`: assert `dialog.behavior_page.findChild(QCheckBox, "clickFeedbackCheck")` and `findChild(QCheckBox, "reduceMotionCheck")` are not None, and the same lookups on `appearance_page` return None.
- `test_settings_tabs_have_guidance`: assert each tab page has a QLabel with objectName `<tab>PageGuidance`.

- [x] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_settings_dialog.py -q -k "behavior_tab_contains or tabs_have_guidance"`
Expected: FAIL (checkboxes still on Appearance).

- [x] **Step 3: Implement**

Move the two checkboxes into `behavior_layout`; add one guidance label per tab.

- [x] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_settings_dialog.py -q -k "behavior_tab_contains or tabs_have_guidance"`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/settings_dialog.py tests/test_settings_dialog.py
git commit -m "feat(ui): move behavior checkboxes to Behavior tab with guidance"
```

### Task 7: Main window Macros tab empty state

**Files:**
- Modify: `src/steadyclick/ui/main_window.py`
- Test: `tests/test_main_window.py`

**Interfaces:**
- Produces: a hint label (objectName `macroEmptyHint`) with text "No macros yet - 'Edit macro...' opens the Macro Builder."; shown when the macro list is empty.

- [x] **Step 1: Write the failing test**

Add `test_main_window_macros_tab_empty_hint`: build the main window rig with no macros; assert a QLabel with objectName `macroEmptyHint` exists and its text contains "No macros yet".

- [x] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_main_window.py::test_main_window_macros_tab_empty_hint -q`
Expected: FAIL (no such label).

- [x] **Step 3: Implement the hint**

In the macro library refresh path in `src/steadyclick/ui/main_window.py`, add the hint label when there are no macros.

- [x] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_main_window.py::test_main_window_macros_tab_empty_hint -q`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py tests/test_main_window.py
git commit -m "feat(ui): Macro tab shows hint when no macros exist"
```

### Task 8: Docs, version, verification, audit, ship

**Files:**
- Modify: `README.md`, `CHANGELOG.md`, `pyproject.toml`, `src/steadyclick/__init__.py`
- Modify: this plan (check off task boxes)

**Interfaces:**
- Produces: version `1.25.0` in both version files; CHANGELOG entry; README novice notes; all plan task boxes checked.

- [x] **Step 1: Bump version to 1.25.0**

Change `version = "1.24.0"` in `pyproject.toml` and `__version__ = "1.24.0"` in `src/steadyclick/__init__.py` to `1.25.0` in both.

- [x] **Step 2: Update CHANGELOG.md**

Add a `## 1.25.0` entry describing the novice UI redesign (builder empty-state hint, chord/find image discoverability, find-page collapse, selected-step summary, settings tab reorganization) and the automation auto-pick rule.

- [x] **Step 3: Update README.md**

Add novice notes: Builder shows a "No steps yet" hint; chord and find image are in the Add step group; advanced find options are collapsed; Behavior tab groups click feedback and reduce motion.

- [x] **Step 4: Check off plan boxes**

Change every `- [ ]` in this plan to `- [x]`.

- [x] **Step 5: Run full pytest, ruff check, and ruff format --check**

Run: `python -m pytest -q`, `python -m ruff check src tests`, `python -m ruff format --check src tests`
Expected: all green.

- [x] **Step 6: Audit gate (hard stop)**

Grep `src/tests/docs` for secret patterns (`ghp_`, `github_pat_`, `sk-`, `AKIA`, `BEGIN ... PRIVATE KEY`, `api_key=`, `password=`, `secret=`), personal absolute paths, and emails; inventory `logging.*`/`print`; confirm `git ls-files` contains no `macros.json`, `*.log`, `.env*`, `dist/`, caches, or generated artifacts. Any finding: commit nothing, push nothing, log it in learnings, and stop.

- [x] **Step 7: Append a dated learnings entry**

Append to `docs/automation/learnings.md`: what shipped, the tests count, and a lesson/automation improvement.

- [x] **Step 8: Commit and push**

```bash
git add README.md CHANGELOG.md pyproject.toml src/steadyclick/__init__.py docs/superpowers/plans/2026-12-28-novice-ui-redesign-automation-autoplan.md docs/automation/learnings.md
git commit -m "docs: version 1.25.0 and novice UI notes"
git push origin main
```

Verify `git ls-remote origin refs/heads/main` matches local HEAD and the tree is clean.

---

## Audit gate (hard stop)

Grep `src/tests/docs` for secret patterns (`ghp_`, `github_pat_`, `sk-`, `AKIA`, `BEGIN ... PRIVATE KEY`, `api_key=`, `password=`, `secret=`), personal absolute paths, and emails. Inventory `logging.*`/`print` call sites. Confirm `git ls-files` contains no `macros.json`, `*.log`, `.env*`, `dist/`, screenshots, or caches. Any finding → stop, commit nothing, push nothing, log it in learnings, and end.

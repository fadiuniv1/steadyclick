# Novice UI Papercuts Round 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the top novice papercuts found by post-1.25.0 UI review: remove duplicate Settings hotkeys copy and make Capture buttons accessible, add a Macros step-list empty-state hint, and clarify the Advanced tab's inner "Advanced" section / image-find controls.

**Architecture:** Small, test-first UI-only changes in `src/steadyclick/ui/main_window.py` and `src/steadyclick/ui/settings_dialog.py` with pytest-qt tests. No new deps, no behavior changes to clicking/macro execution, no GUI launches (tests headless).

**Tech Stack:** Python 3.11+, PySide6, pytest, pytest-qt, ruff.

---

## File Structure

- Modify: `src/steadyclick/ui/settings_dialog.py` (dedupe hotkeys guidance, accessible names for Capture buttons)
- Modify: `tests/test_settings_dialog.py`
- Modify: `src/steadyclick/ui/main_window.py` (step-list empty hint, rename inner Advanced section, image-find button a11y names/tooltips)
- Modify: `tests/test_main_window.py`
- Modify: `README.md`, `CHANGELOG.md`, `pyproject.toml`, `src/steadyclick/__init__.py` (version/docs)

## Task 1: Settings hotkeys — remove duplicate guidance + accessible Capture buttons

- [x] **Step 1: Write failing tests**

```python
def test_settings_hotkeys_has_single_guidance_label(dialog):
    from PySide6.QtWidgets import QLabel

    labels = [
        w for w in dialog.findChildren(QLabel)
        if "key combination" in (w.text() or "").lower()
    ]
    assert len(labels) == 1


def test_settings_capture_buttons_have_action_names(dialog):
    # each hotkey row's capture button should expose which action it captures
    assert dialog._record_buttons["toggle"].accessibleName() == "Capture Start/Stop hotkey"
```

- [x] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_settings_dialog.py -q -k "single_guidance or action_names"`
Expected: FAIL.

- [x] **Step 3: Implement**

In `src/steadyclick/ui/settings_dialog.py`: keep the short `hotkeysPageGuidance` label; remove the duplicate `intro` QLabel block ("Choose a key combination..." long form). When creating each Capture button, set `capture.setAccessibleName(f"Capture {label} hotkey")` and a tooltip like `f"Capture a new hotkey for {label}"`.

- [x] **Step 4: Run tests**

Run: `python -m pytest tests/test_settings_dialog.py -q`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/settings_dialog.py tests/test_settings_dialog.py
git commit -m "fix(ui): dedupe settings hotkeys guidance and name capture buttons"
```

## Task 2: Main Macros step list empty-state hint

- [x] **Step 1: Write failing test**

```python
def test_macro_step_list_shows_empty_hint(rig):
    mouse, clicker, window = rig
    # rig starts with no macro steps
    from PySide6.QtWidgets import QLabel
    hints = [w for w in window.findChildren(QLabel) if w.objectName() == "macroStepsEmptyHint"]
    assert hints
    assert "No steps yet" in hints[0].text()
    assert hints[0].isVisible() is True
```

- [x] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_main_window.py -q -k macro_step_list_shows_empty_hint`
Expected: FAIL.

- [x] **Step 3: Implement**

In `src/steadyclick/ui/main_window.py`, in the macro steps section (near `macroStepList` creation): add a `QLabel("No steps yet - use 'Edit macro…' to add steps.", self, objectName="macroStepsEmptyHint")` (word-wrapped, sectionHint style). In the macro list refresh/sync method that reflects `self.macro_steps` (find the method that repopulates `macroStepList` / updates macro step count), set the hint visible when there are no steps and hidden otherwise. Keep existing behavior unchanged.

- [x] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py -q -k "macro_step_list_shows_empty_hint or macro"`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py tests/test_main_window.py
git commit -m "fix(ui): show empty-state hint for macro steps list"
```

## Task 3: Advanced tab clarity — rename inner section + image-find control a11y

- [x] **Step 1: Write failing tests**

```python
def test_advanced_inner_section_not_double_labeled(rig):
    _, _, window = rig
    # the inner collapsible inside Advanced tab should not be titled "Advanced"
    assert window.advanced_section.title() != "Advanced"


def test_find_image_buttons_have_accessible_names(rig):
    _, _, window = rig
    assert window.find_image_pick_button.accessibleName()
    assert window.find_image_test_button.accessibleName()
    assert window.find_image_pick_button.toolTip()
```

- [x] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_main_window.py -q -k "double_labeled or find_image_buttons_have_accessible"`
Expected: FAIL.

- [x] **Step 3: Implement**

In `src/steadyclick/ui/main_window.py`:
- Rename inner collapsible from `"Advanced"` to `"Safety & tools"` (or similar plain label) so the Advanced tab doesn't contain a second "Advanced" header. Keep it collapsed by default to preserve layout density.
- Set accessible names/tooltips on find-image controls: pick button name "Pick template image", tooltip explaining it chooses the image to search for; test button name "Test find image", tooltip explaining it searches the selected region.

- [x] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py -q`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py tests/test_main_window.py
git commit -m "fix(ui): clarify Advanced section labels and image-find controls"
```

## Task 4: Version, docs, audit, ship

- [x] **Step 1: Bump version**

Set version to `1.25.1` in `pyproject.toml` and `src/steadyclick/__init__.py` (patch: UI papercut fixes).

- [x] **Step 2: Docs**

Add `## 1.25.1` to `CHANGELOG.md` (settings dedupe + capture names, macro-steps empty hint, Advanced section rename, image-find a11y names/tooltips). Add a short README note if helpful.

- [x] **Step 3: Verification**

Run: `python -m pytest -q` (all pass). Run: `python -m ruff check src tests` and `python -m ruff format --check src tests`.

- [x] **Step 4: Audit gate**

Grep `src/tests/docs` for secrets (`ghp_`, `github_pat_`, `sk-`, `AKIA`, `BEGIN ... PRIVATE KEY`, `api_key=`, `password=`, `secret=`), personal absolute paths, emails. Inventory logging/print. Confirm `git ls-files` has no junk. Any finding => stop.

- [x] **Step 5: Learnings + commit + push**

Append a dated entry to `docs/automation/learnings.md`. Commit (`chore(release): bump to 1.25.1 and document novice UI papercuts`), push `origin main`, verify remote HEAD == local and tree clean.

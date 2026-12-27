# Macro Recorder Simple Main Screen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Make SteadyClick feel like Macro Recorder: a simple main macro screen focused on Record / Edit / Play / Stop + a big action list, with Pixel search / Image search easy to add.

**Architecture:** Test-first PySide6 UI refactor in `src/steadyclick/ui/main_window.py` (and minimal builder hook only if needed). No new deps, no macro-engine/serialization changes, no GUI launches. Keep existing objectNames (`macroRunButton`, `macroStopButton`, `macroRecordButton`, `macroEditButton`, `macroStepList`, etc.) stable.

**Tech Stack:** Python 3.11+, PySide6, pytest, pytest-qt, ruff.

---

## File Structure

- Modify: `src/steadyclick/ui/main_window.py`
- Modify: `tests/test_main_window.py`
- Modify (only if needed): `src/steadyclick/ui/macro_builder.py`
- Modify: `CHANGELOG.md`, `pyproject.toml`, `src/steadyclick/__init__.py`, `docs/automation/learnings.md`

## Task 1: Macros tab is the default/focused screen

- [x] **Step 1: Write failing test**

```python
def test_macros_tab_is_default(rig):
    _, _, window = rig
    assert window.tabs.tabText(window.tabs.currentIndex()) == "Macros"
```

- [x] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_main_window.py -q -k macros_tab_is_default`
Expected: FAIL.

- [x] **Step 3: Implement**

In `_build_ui`, make Macros the default current tab (`self.tabs.setCurrentWidget(self.macros_page)`) while keeping Autoclicker/Advanced tabs intact.

- [x] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py -q`
Expected: PASS (update any test that assumed Autoclicker index 0 is current).

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py tests/test_main_window.py
git commit -m "feat(ui): make Macros the default screen"
```

## Task 2: Declutter macro panel (action list is the focus)

- [x] **Step 1: Write failing test**

```python
def test_macro_panel_hides_management_controls_by_default(rig):
    _, _, window = rig
    # simple main screen: list + recorder toolbar visible; profile/library controls not shown by default
    assert window.macro_step_list.isVisible() is True
    assert window.macro_manage_section.is_expanded() is False
```

- [x] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_main_window.py -q -k hides_management_controls_by_default`
Expected: FAIL.

- [x] **Step 3: Implement**

Move Repeat/Remove/Clear/profile save-load-delete/saved-macros library+filter+search into a `CollapsibleSection("Manage macros", expanded=False)` named `macro_manage_section`. Keep the main view as: hint + recorder toolbar + step list + status. Make step list taller (remove 140 max height / use expanding).

- [x] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py -q`
Expected: PASS (adjust tests that click/manage controls to expand manage section first).

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py tests/test_main_window.py
git commit -m "feat(ui): simplify macro screen and move management into section"
```

## Task 3: Quick-add Pixel search / Image search actions

- [x] **Step 1: Write failing test**

```python
def test_macro_panel_has_pixel_and_image_search_quick_add(rig):
    _, _, window = rig
    assert window.macro_add_pixel_search_button.text() == "Pixel search"
    assert window.macro_add_image_search_button.text() == "Image search"
```

- [x] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_main_window.py -q -k pixel_and_image_search_quick_add`
Expected: FAIL.

- [x] **Step 3: Implement**

Add two small secondary buttons under/near toolbar: "Pixel search" and "Image search". They open the Macro Builder and add the corresponding step (reuse builder add methods / or open builder then call its add button). No macro-engine changes.

- [x] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py -q`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py src/steadyclick/ui/macro_builder.py tests/test_main_window.py
git commit -m "feat(ui): add quick Pixel search and Image search actions"
```

## Task 4: Version, docs, audit, ship

- [x] **Step 1: Bump version**

Set version to `1.25.6` in `pyproject.toml` and `src/steadyclick/__init__.py`.

- [x] **Step 2: Docs**

Add `## 1.25.6` to `CHANGELOG.md` (Macros default screen, simplified macro panel, quick Pixel/Image search actions). 

- [x] **Step 3: Verification**

Run: `python -m pytest -q`. Run: `python -m ruff check src tests` and `python -m ruff format --check src tests`.

- [x] **Step 4: Audit gate**

Grep src/tests/docs for secrets/tokens/private keys/`api_key=`/`password=`/`secret=`, personal absolute paths, emails. Inventory logging/print. Confirm `git ls-files` has no junk. Any finding => stop.

- [x] **Step 5: Learnings + commit + push**

Append a dated entry to `docs/automation/learnings.md`. Commit (`chore(release): bump to 1.25.6 and document simple main screen`), push `origin main`, verify remote HEAD == local and tree clean.

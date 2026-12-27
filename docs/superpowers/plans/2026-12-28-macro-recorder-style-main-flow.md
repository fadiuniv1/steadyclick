# Macro Recorder-Style Main Flow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make SteadyClick's main Macros flow match Macro Recorder's simple model: **Record → Edit → Play** as the primary actions, with clear status and no confusing secondary clutter.

**Architecture:** Small test-first PySide6 UI changes in `src/steadyclick/ui/main_window.py` and `tests/test_main_window.py`. No new deps, no behavior changes to macro execution, no GUI launches. Keep existing objectNames (`macroRunButton`, `macroDryRunButton`, `macroStopButton`, `macroEditButton`) stable for tests.

**Tech Stack:** Python 3.11+, PySide6, pytest, pytest-qt, ruff.

---

## File Structure

- Modify: `src/steadyclick/ui/main_window.py`
- Modify: `tests/test_main_window.py`
- Modify: `CHANGELOG.md`, `pyproject.toml`, `src/steadyclick/__init__.py`, `docs/automation/learnings.md`

## Task 1: Primary Record/Edit/Play action row on Macros tab

- [x] **Step 1: Write failing test**

```python
def test_macros_tab_has_record_edit_play_primary_actions(rig):
    _, _, window = rig
    assert window.macro_record_button.text() == "Record"
    assert window.macro_edit_button.text() in ("Edit macro…", "Edit")
    assert window.macro_run_button.text() == "Play"
    assert window.macro_stop_button.text() == "Stop"
    # primary row exists
    assert window.macro_record_button.toolTip()
    assert window.macro_run_button.toolTip()
```

- [x] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_main_window.py -q -k record_edit_play_primary_actions`
Expected: FAIL.

- [x] **Step 3: Implement**

In `_build_macro_panel`:
- Add `self.macro_record_button` (objectName `macroRecordButton`, text `Record`) that opens the Builder and starts recording (call `_open_macro_builder()` then trigger record on the dialog if possible; or open builder and programmatically click record button).
- Rename visible labels: Run macro -> `Play`, keep objectName `macroRunButton`; Dry run remains secondary. Keep Stop.
- Arrange a primary action row in order: Record, Edit, Play, Stop (Dry run can remain but secondary/after Play or below).
- Keep all existing objectNames.

- [x] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py -q`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py tests/test_main_window.py
git commit -m "feat(ui): make Record/Edit/Play the primary macro actions"
```

## Task 2: Friendly macro status/empty copy (no coordinate-dump feel)

- [x] **Step 1: Write failing test**

```python
def test_macro_empty_hint_mentions_record(rig):
    _, _, window = rig
    labels = [w for w in window.findChildren(QLabel) if w.objectName() == "macroStepsEmptyHint"]
    assert labels
    text = labels[0].text().lower()
    assert "record" in text or "edit" in text
```

- [x] **Step 2: Run to confirm RED (if needed)**

Run: `python -m pytest tests/test_main_window.py -q -k empty_hint_mentions_record`
Expected: FAIL or PASS depending; adjust.

- [x] **Step 3: Implement**

Update `macroStepsEmptyHint` text to be action-oriented: "No steps yet. Press Record, or Edit to add steps manually." Keep the how-it-works hint. Ensure no duplicate/conflicting guidance.

- [x] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py -q`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py tests/test_main_window.py
git commit -m "fix(ui): make macro empty state action-oriented"
```

## Task 3: Version, docs, audit, ship

- [ ] **Step 1: Bump version**

Set version to `1.25.4` in `pyproject.toml` and `src/steadyclick/__init__.py`.

- [ ] **Step 2: Docs**

Add `## 1.25.4` to `CHANGELOG.md` (Record/Edit/Play primary actions, action-oriented empty hint). 

- [ ] **Step 3: Verification**

Run: `python -m pytest -q`. Run: `python -m ruff check src tests` and `python -m ruff format --check src tests`.

- [ ] **Step 4: Audit gate**

Grep src/tests/docs for secrets/tokens/private keys/`api_key=`/`password=`/`secret=`, personal absolute paths, emails. Inventory logging/print. Confirm `git ls-files` has no junk. Any finding => stop.

- [ ] **Step 5: Learnings + commit + push**

Append a dated entry to `docs/automation/learnings.md`. Commit (`chore(release): bump to 1.25.4 and document macro recorder style flow`), push `origin main`, verify remote HEAD == local and tree clean.

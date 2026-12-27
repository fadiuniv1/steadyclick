# Simple & Friendly Main Flow (Round 3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make SteadyClick's main flow feel simple and friendly (Record → Edit → Play), reduce destructive surprises, and keep feedback inline/non-blocking where possible.

**Architecture:** Small test-first PySide6 UI changes in `src/steadyclick/ui/main_window.py` (+ tests). No behavior changes to click/macro execution, no new deps, no GUI launches (pytest-qt headless). Confirmations use `QMessageBox.question` (patchable in tests); image-find feedback stays in the existing status label.

**Tech Stack:** Python 3.11+, PySide6, pytest, pytest-qt, ruff.

---

## File Structure

- Modify: `src/steadyclick/ui/main_window.py`
- Modify: `tests/test_main_window.py`
- Modify: `README.md`, `CHANGELOG.md`, `pyproject.toml`, `src/steadyclick/__init__.py`

## Task 1: Macros tab "How it works" / Record-Edit-Play cues

- [ ] **Step 1: Write failing test**

```python
def test_macros_tab_shows_record_edit_play_hint(rig):
    _, _, window = rig
    from PySide6.QtWidgets import QLabel
    labels = [w for w in window.findChildren(QLabel) if w.objectName() == "macroHowItWorksHint"]
    assert labels
    text = labels[0].text().lower()
    assert "record" in text and "edit" in text and "play" in text
```

- [ ] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_main_window.py -q -k record_edit_play_hint`
Expected: FAIL.

- [ ] **Step 3: Implement**

Add a short word-wrapped hint near the top of the Macros panel (objectName `macroHowItWorksHint`, uses `sectionHint` style): e.g. "How it works: Record or Edit steps, then Play. Use Dry run to test safely." Keep existing buttons/behavior; do not rename wired objectNames used by tests.

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py tests/test_main_window.py
git commit -m "feat(ui): add Record/Edit/Play how-it-works hint"
```

## Task 2: Confirm destructive macro actions (Clear / Delete profile)

- [ ] **Step 1: Write failing tests**

```python
def test_clear_steps_asks_for_confirmation(rig, monkeypatch):
    _, _, window = rig
    window._macro_steps = [ClickStep(MouseButton.LEFT)]
    window._macro_refresh_list()
    called = {}
    def fake_question(*a, **k):
        called["asked"] = True
        return QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "question", fake_question)
    window._macro_clear_steps()
    assert called.get("asked") is True
    assert len(window._macro_steps) == 1  # cancelled


def test_delete_profile_asks_for_confirmation(rig, monkeypatch):
    _, _, window = rig
    # seed a profile through the store/UI as the existing tests do; then cancel delete
    # (confirm No keeps the profile)
```

- [ ] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_main_window.py -q -k "clear_steps_asks or delete_profile_asks"`
Expected: FAIL.

- [ ] **Step 3: Implement**

Before clearing steps / deleting a profile, show `QMessageBox.question` with a clear consequence ("This removes ..."). Only proceed on Yes. Keep default safe (No). Do not add confirmation for "Remove selected" (single-step undo-like removal is less destructive) unless trivial.

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py -q`
Expected: PASS (update any existing tests that call clear/delete to accept/patch confirmation).

- [ ] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py tests/test_main_window.py
git commit -m "fix(ui): confirm destructive macro clear/delete actions"
```

## Task 3: Find-image test uses inline status (no blocking success/no-match modals)

- [ ] **Step 1: Write failing test**

```python
def test_find_image_no_match_does_not_show_modal(rig, monkeypatch):
    _, _, window = rig
    # arrange a no-match result via monkeypatching capture/locate
    called = {}
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: called.setdefault("info", True))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: called.setdefault("warn", True))
    # invoke _on_find_image with a fake template/match=None
    # assert called == {} and status label contains "No match"
```

- [ ] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_main_window.py -q -k find_image_no_match_does_not_show_modal`
Expected: FAIL.

- [ ] **Step 3: Implement**

In `_on_find_image`: keep status-label updates. For no-match/success, do NOT show `QMessageBox.information`; rely on `find_image_status`. Keep warning modal only for real errors (exception) OR convert to status — prefer status label for consistency, but keep the message clear. Ensure the "pick a template first" case is also friendly (status label or a single non-spam hint).

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py tests/test_main_window.py
git commit -m "fix(ui): show find-image results inline without blocking modals"
```

## Task 4: Version, docs, audit, ship

- [ ] **Step 1: Bump version**

Set version to `1.25.2` in `pyproject.toml` and `src/steadyclick/__init__.py`.

- [ ] **Step 2: Docs**

Add `## 1.25.2` to `CHANGELOG.md` (Record/Edit/Play hint, destructive confirmations, inline find-image status). Update README if needed.

- [ ] **Step 3: Verification**

Run: `python -m pytest -q` (all pass). Run: `python -m ruff check src tests` and `python -m ruff format --check src tests`.

- [ ] **Step 4: Audit gate**

Grep src/tests/docs for secrets/tokens/private keys/`api_key=`/`password=`/`secret=`, personal absolute paths, emails. Inventory logging/print. Confirm `git ls-files` has no junk. Any finding => stop.

- [ ] **Step 5: Learnings + commit + push**

Append a dated entry to `docs/automation/learnings.md`. Commit (`chore(release): bump to 1.25.2 and document simple friendly flow`), push `origin main`, verify remote HEAD == local and tree clean.

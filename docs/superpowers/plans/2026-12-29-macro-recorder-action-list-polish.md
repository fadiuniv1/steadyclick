# Macro Recorder Action List Polish Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Make the Macros screen read like Macro Recorder: a dominant action list with simple labels and compact controls.

**Architecture:** Test-first PySide6 UI changes. Add a small display-label helper for list rows (keep `describe()` for details/tooltips/serialization semantics) unless tests show describe() can be changed safely. No macro-engine behavior changes.

**Tech Stack:** Python 3.11+, PySide6, pytest, pytest-qt, ruff.

---

## Task 1: Compact macro screen chrome

- [x] **Step 1: Write failing test**

```python
def test_macro_screen_is_compact_and_action_focused(rig):
    _, _, window = rig
    # main screen should keep action list dominant; no redundant how-it-works banner
    assert not hasattr(window, "macro_how_it_works_hint") or window.macro_how_it_works_hint.isHidden()
```

- [x] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_main_window.py -q -k compact_and_action_focused`
Expected: FAIL.

- [x] **Step 3: Implement**

Remove/hide redundant "How it works" banner (toolbar already communicates). Keep quick-add row compact (small buttons). Keep step list as main expanding widget.

- [x] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py -q`
Expected: PASS (update any test that expects the how-it-works label).

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/ui/main_window.py tests/test_main_window.py
git commit -m "feat(ui): make macro action list more prominent"
```

## Task 2: Human-friendly step labels (no coordinate dumps)

- [x] **Step 1: Write failing test**

Add/adjust tests so list row text is human-friendly (e.g. "Click", "Click at position", "Wait 250 ms", "Pixel search", "Image search") and does not dump raw `(x, y)` coordinates; coordinates remain available via tooltip/detail/describe.

- [x] **Step 2: Run to confirm RED**

Run: `python -m pytest tests/test_main_window.py tests/test_macro_builder.py tests/test_macro.py -q`
Expected: FAIL on targeted assertions.

- [x] **Step 3: Implement**

Add a display-label helper (e.g. `step_display_label(step)` in UI or `step.short_label()` in core) used by main window and builder list rendering. Keep `describe()` stable unless tests are intentionally updated. Show coordinates in tooltip/status detail, not the main list label.

- [x] **Step 4: Run tests**

Run: `python -m pytest tests/test_main_window.py tests/test_macro_builder.py tests/test_macro.py -q`
Expected: PASS.

- [x] **Step 5: Commit**

```bash
git add src/steadyclick/core/macro.py src/steadyclick/ui/main_window.py src/steadyclick/ui/macro_builder.py tests/
git commit -m "feat(ui): show human-friendly macro step labels"
```

## Task 3: Version, docs, audit, ship

- [x] **Step 1: Bump version**

Set version to `1.25.7` in `pyproject.toml` and `src/steadyclick/__init__.py`.

- [x] **Step 2: Docs**

Add `## 1.25.7` to `CHANGELOG.md`. Update README only if user-facing wording changed.

- [x] **Step 3: Verification**

Run: `python -m pytest -q`. Run: `python -m ruff check src tests` and `python -m ruff format --check src tests`.

- [x] **Step 4: Audit gate**

Grep src/tests/docs for secrets/tokens/private keys/`api_key=`/`password=`/`secret=`, personal absolute paths, emails. Inventory logging/print. Confirm `git ls-files` has no junk. Any finding => stop.

- [x] **Step 5: Learnings + commit + push**

Append a dated entry to `docs/automation/learnings.md`. Commit (`chore(release): bump to 1.25.7 and polish action list UI`), push `origin main`, verify remote HEAD == local and tree clean.

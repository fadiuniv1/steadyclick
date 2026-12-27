# Recording Phase A Completion Plan (2026-12-27)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the approved recording design’s remaining hard-cap, event-cap, per-app exclusion indication, and review-summary gaps while preserving privacy and headless testing.

**Architecture:** Extend the existing `Recorder` and `RecordingPill` with injected fakes; keep the pure conversion core in `core/recording.py` unchanged. No new runtime dependencies.

**Tech Stack:** Python 3.11+, pytest, pytest-qt (offscreen fakes only), ruff. No new runtime dependencies.

## Global Constraints (non-negotiable)

- Preserve privacy Phase A: printable character keystrokes are never captured; they are counted and reported.
- Preserve hard caps: recording duration default 60 s, hard max 5 min; event cap 10,000 raw events.
- Panic (`F12`/Stop now) stops capture and the pill disappears; no recording without the pill visible.
- Excluded apps pause capture and the pill says so.
- Headless verification only: pytest with offscreen Qt and fakes; no real input, GUI launches, or installer runs.
- Never commit secrets, PII, absolute paths, user data, or generated artifacts; never weaken the audit gate.

## Review Focus

1. **Caps:** default duration 60 s, hard max 5 min, event cap 10,000 with auto-stop at the cap.
2. **Exclusion indication:** the pill reports when an excluded app is foreground.
3. **Review summary:** the builder status reports the total estimated duration and the typed-text limitation.

---

## Tasks

### Task 1: Recorder defaults and hard caps

**Files:** `src/steadyclick/core/recording.py`; tests in `tests/test_recording.py` / `tests/test_recording_listener.py`.

- [x] Write failing tests: default `max_duration_s == 60.0`, `max_events == 10000`, hard max duration 300 s, event cap auto-stops the recorder as soon as the event cap is reached.
- [x] Implement defaults and cap enforcement: auto-stop when `len(self._events) >= max_events`, and clamp `max_duration_s` to at most 300 s.

### Task 2: Duration cap auto-stop

**Files:** `src/steadyclick/core/recording.py`; tests in `tests/test_recording.py`.

- [x] Write failing tests: with an injected clock/timer, the recorder stops by itself once the duration cap is reached, without needing another input event.
- [x] Implement a duration-cap monitor using injected fakes (no real sleeping in tests).

### Task 3: Per-app exclusion pill indication

**Files:** `src/steadyclick/ui/recording_pill.py`; tests in `tests/test_recording_listener.py`.

- [x] Write failing tests: while an excluded app is foreground, the pill label shows an exclusion note (for example, “Excluded app foreground”).
- [x] Implement pill status from the recorder’s exclusion state.

### Task 4: Review summary with total duration and typing warning

**Files:** `src/steadyclick/ui/main_window.py`; tests in `tests/test_main_window.py`.

- [x] Write failing tests: after Stop & review, the builder status includes the total estimated duration of the converted steps and a plain warning that typed text was not captured.
- [x] Implement the summary using the existing step estimates.

### Task 5: Docs, version, verification, audit, ship

**Files:** `README.md`, `CHANGELOG.md`, `pyproject.toml`, `src/steadyclick/__init__.py`, plan boxes.

- [x] Update docs for the completed recording Phase A behavior and typing limitation.
- [x] Bump minor version to `1.24.0` in both version files; add a `1.24.0` changelog entry.
- [x] Run full `python -m pytest -q`, `python -m ruff check src tests`, `python -m ruff format --check src tests`.
- [x] Audit gate: secret/PII greps, logging inventory, `git ls-files` hygiene.
- [x] Check off plan boxes; commit with a conventional message; push `origin main`; verify remote HEAD and clean tree; append a dated learnings entry.

---

## Audit gate (hard stop)

Grep `src/tests/docs` for secret patterns, private key headers, `api_key=`/`password=`/`secret=`, personal absolute paths, and emails. Inventory `logging.*`/`print`. Confirm `git ls-files` contains no `macros.json`, `*.log`, `.env*`, `dist/`, caches, or generated artifacts. Any finding → stop, commit nothing, push nothing, log it, end.

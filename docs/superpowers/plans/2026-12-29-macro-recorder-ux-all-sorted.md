# Macro Recorder UX Improvements (Sorted) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make SteadyClick feel like Macro Recorder: simple, guided, reviewable, and uncluttered.

**Architecture:** Small test-first PySide6 slices. Keep macro core/serialization stable. Headless tests only.

**Tech Stack:** Python 3.11+, PySide6, pytest, pytest-qt, ruff.

---

## Task 1: Post-record review

- [x] Add failing tests for post-record summary/actions (Recorded N steps, Review/Play/Undo).
- [x] Implement post-record state in main window/builder handoff (non-modal summary label/buttons).
- [x] Run targeted tests, then full gates.

## Task 2: One-click guided Pixel/Image search

- [x] Add failing tests for quick-add launching guided next action (safe/mocked picker hooks).
- [x] Implement guided flow: Pixel search -> pick colors then scan box; Image search -> pick image (focuses next setup action safely; auto-picker launch deferred as risky/blocking).
- [x] Run targeted tests, then full gates.

## Task 3: Simplify Macros screen further

- [x] Add failing tests for compact macro toolbar/layout (Record/Edit/Play/Stop primary).
- [x] Move Dry run/Add-step secondary; keep action list dominant.
- [x] Run targeted tests, then full gates.

## Task 4: Builder simplification

- [x] Add failing tests for simple default inspector (advanced hidden by default).
- [x] Hide advanced find/image tuning behind explicit Advanced toggle; plain labels. (Templates collapsed by default; find advanced already collapsed.)
- [x] Run targeted tests, then full gates.

## Task 5: Clearer step editing

- [x] Add failing tests for selected-step details (step N of M + detail text) and edit controls visibility.
- [x] Implement selected-step details panel/labels; keep coords in details not list.
- [x] Run targeted tests, then full gates.

## Task 6: Autoclicker tab declutter

- [x] Add failing tests for essential-first layout (interval/start primary; options collapsed).
- [x] Group burst/limits/pattern/position into collapsed Options (mode/pattern + limits; position control not present in Autoclicker tab).
- [x] Run targeted tests, then full gates.

## Task 7: Trust/safety polish

- [x] Add failing tests for non-blocking status messaging where practical.
- [x] Replace remaining avoidable modal info/warn flows with inline status where safe (update check/failure/restart-required now inline; confirmations/help/about kept modal).
- [x] Run targeted tests, then full gates.

## Task 8: Version/docs/audit/ship

- [x] Bump version (minor/patch as appropriate), update CHANGELOG/README if needed.
- [x] Full pytest + ruff + audit gate.
- [x] Learnings entry, commit(s), push, build/copy local.

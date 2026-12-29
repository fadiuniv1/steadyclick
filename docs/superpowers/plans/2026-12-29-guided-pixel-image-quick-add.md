# Guided Pixel/Image Quick Add Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Make Pixel search / Image search quick-add buttons guide the user to the next setup step.

**Architecture:** Small PySide6 UI change in main window quick-add handlers; tests in test_main_window.py.

**Tech Stack:** Python 3.11+, PySide6, pytest, pytest-qt, ruff.

---

## Task 1: Quick-add shows next-step guidance

- [x] **Step 1: Write failing test** (quick-add selects new step and sets guidance status)
- [x] **Step 2: Run to confirm RED**
- [x] **Step 3: Implement** (set builder status label after quick-add)
- [x] **Step 4: Run tests**
- [x] **Step 5: Commit**

## Task 2: Version, docs, audit, ship

- [x] **Step 1: Bump version** to 1.25.8
- [x] **Step 2: Update CHANGELOG**
- [x] **Step 3: Full pytest + ruff**
- [x] **Step 4: Audit gate**
- [x] **Step 5: Learnings + commit + push + build/copy**

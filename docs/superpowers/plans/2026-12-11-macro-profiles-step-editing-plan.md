# Macro Profiles + Step Editing Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Let users reorder and edit macro steps in place, and save/load named macros as local profiles — the next increment on the road from simple GUI to fuller macroing, without live-input recording yet.

**Architecture:** Steps are pure data (`core/macro.py` dataclasses), so editing and persistence stay in the core/testable layer: add `to_dict`/`from_dict` round-tripping per step and for `Macro`, plus a small `MacroStore` (`core/profiles.py`) persisting named macros to a per-user JSON file with the same atomic-write/corrupt-recovery discipline as `config.py`. The GUI panel gains move up/down, in-place editing of the selected step (delay ms, click button), and a profile row (name field, save, load list, delete). `MacroRunner`/`Clicker` and all safety caps are unchanged.

**Tech Stack:** Python 3.11+, PySide6, stdlib `json`, pytest/pytest-qt, ruff.

**Spec:** `docs/superpowers/plans/2026-12-11-compact-gui-macro-expansion-plan.md` (macro roadmap: saved profiles + step editing before recording).

## Global Constraints

- Profiles are stored per-user next to `config.toml` (`macros.json`); never in the repo. Add `macros.json` to `.gitignore` as defence in depth. A profile may contain user-typed key specs, so it is local-only data — never logged.
- Corrupt/partial profile files recover like config: back up `.bak`, start empty, surface a recoverable message, never crash, never auto-run anything.
- Serialization round-trips exactly for valid steps; numeric fields reuse existing clamps (loops 1–1000, delay 0–60000 ms, coords 0–100000); unknown step types and invalid key specs are rejected loudly at load of that profile (profile skipped, others kept).
- Editing/reordering/saving/loading never starts a macro or clicking. Panic (`Stop now`/`F12`) semantics unchanged.
- No new runtime dependencies. TDD: failing tests first, full suite + ruff green per task.

## Review Focus

1. **Profile corruption:** truncated JSON, wrong types, unknown step type in one profile must not lose the others or crash the window.
2. **Edit applies to the right step:** after reorder/remove, editing the selected row edits that step only; selection doesn't silently jump to a different step.
3. **Overwrite safety:** saving with an existing name updates that profile only; deleting a missing name is a harmless no-op.
4. **No accidental run:** loading a profile fills the editor; it must not start the macro.
5. **Scheduling:** a loaded profile's loops/steps respect all hard caps (saved values are re-clamped on load, since the file is user-editable).

---

### Task 1: Macro serialization round-trip

**Files:**
- Modify: `src/steadyclick/core/macro.py`
- Test: `tests/test_macro.py` (extend)

**Interfaces:**
- Consumes: step dataclasses + `Macro` (existing)
- Produces: `step_to_dict(step) -> dict`, `step_from_dict(data) -> MacroStep`, `Macro.to_dict()`, `Macro.from_dict(data)`; formats: click `{"type":"click","button":"left"}`, key `{"type":"key","spec":"A"}`, delay `{"type":"delay","ms":250}`, move `{"type":"move","x":1,"y":2}`; macro `{"name":...,"loops":...,"steps":[...]}`

- [x] **Step 1: Write failing tests** — each step type round-trips; macro round-trips (name/loops/steps); out-of-range numbers clamp on load; unknown type and invalid key spec raise `ValueError`; non-dict input raises `ValueError`.
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** the five functions; reuse constructor clamps/normalization.
- [x] **Step 4: Run tests** — macro tests + full suite pass.

### Task 2: Macro profile store

**Files:**
- Create: `src/steadyclick/core/profiles.py`
- Modify: `.gitignore` (`macros.json`)
- Test: `tests/test_macro_profiles.py`

**Interfaces:**
- Consumes: `Macro.to_dict/from_dict`, `default_config_path` (same directory)
- Produces: `default_macros_path() -> Path`; `MacroStore(path=None)` with `list_names() -> list[str]`, `get(name) -> Macro | None`, `save(macro) -> None` (upsert by name, atomic), `delete(name) -> bool`, `load_errors: list[str]`; file format `{"version":1,"macros":[...]}`

- [x] **Step 1: Write failing tests** — save/load round-trip via tmp path; upsert replaces same-name; delete returns True/False correctly; load after restart (new store instance) sees saved profiles; corrupt file → empty store + error recorded + `.bak` backup kept; one bad profile among good ones → good ones load, bad one reported; failed atomic replace preserves previous valid file; store file is never auto-run (no side effects on construction).
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** store mirroring `config.py` atomic save; per-profile try/except on load collecting errors.
- [x] **Step 4: Run tests** — profiles + full suite pass.

### Task 3: Step reordering + in-place editing in the panel

**Files:**
- Modify: `src/steadyclick/ui/main_window.py`
- Test: `tests/test_main_window.py` (extend; rig gains a tmp `MacroStore`)

**Interfaces:**
- Consumes: step dataclasses (frozen → edits use `dataclasses.replace`)
- Produces: widgets `macro_move_up`, `macro_move_down`, `macro_edit_delay_spin`, `macro_apply_edit`; methods `_macro_move_step(delta)`, `_macro_apply_edit()`; selection-aware editing: selected `DelayStep` → delay spin enabled with its value; selected `ClickStep` → apply uses current button radios; other/no selection → apply disabled

- [x] **Step 1: Write failing tests** — move up/down swap adjacent steps and keep selection on the moved step; move at boundaries is a no-op; selecting a delay step loads its ms into the edit spin and Apply updates only that step; selecting a click step and Apply after changing radios updates its button; Apply with no selection does nothing; editing never starts macro/clicker.
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** buttons + selection-change wiring + apply logic with `replace()`.
- [x] **Step 4: Run tests** — window + full suite pass.

### Task 4: Profile save/load/delete in the panel + app wiring

**Files:**
- Modify: `src/steadyclick/ui/main_window.py`, `src/steadyclick/app.py`
- Test: `tests/test_main_window.py`, `tests/test_app.py`

**Interfaces:**
- Consumes: `MacroStore` (Task 2); `MainWindow(config, clicker, macro_runner=None, macro_store=None)` — default store at `default_macros_path()` only when constructed by the real app
- Produces: widgets `macro_name_edit`, `macro_save_button`, `macro_profile_combo`, `macro_load_button`, `macro_delete_button`; methods `_macro_save_profile()`, `_macro_load_profile()`, `_macro_refresh_profiles()`; empty name → status message, no save; loading fills name/steps/loops and refreshes the list without running; store load errors shown in `macro_status_label` on startup; app passes a `MacroStore` (injectable for tests) and shuts nothing extra down (store is stateless files)

- [x] **Step 1: Write failing tests** — save current steps under a name → listed in combo and persisted in tmp store; load a saved profile into a fresh panel → steps/loops/name match and nothing ran (fake mouse count 0, runner stopped); overwrite same name updates; delete removes it; empty-name save shows status and writes nothing; corrupt store file at startup → window still opens, status shows the problem, empty list.
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** profile row UI + wiring; `SteadyClickApp(..., macro_store=None)` param forwarded to the window.
- [x] **Step 4: Run tests** — full suite pass; render screenshot with Advanced expanded showing new controls, no overlap.

### Task 5: Docs, version, audit, push

**Files:**
- Modify: `README.md`, `CHANGELOG.md`, `src/steadyclick/__init__.py` + `pyproject.toml` (→ 1.2.0)

- [x] README: document step editing + profiles (local `macros.json`, never synced/logged); update roadmap (next: recording with privacy safeguards, fixed-position steps, chords).
- [x] Bump 1.2.0 both places; CHANGELOG entry.
- [x] Sensitive audit (same gate as before): secret/path greps over src/tests/docs, logging inventory, `git ls-files` shows no `macros.json`/logs/dist; stop if dirty.
- [x] Full verification: pytest, ruff check/format, PyInstaller rebuild + exe smoke launch.
- [x] Commit `feat(macro): add step editing and saved macro profiles`, push to `origin/main`, verify remote HEAD, relaunch installed app.

## Out of scope (next roadmap tasks)

Live-input recording (needs its own privacy plan: explicit record mode, visible recording indicator, stop hotkey, exclusion of password fields is out of scope of OS APIs — document the risk), fixed-position click steps with a picker, key chords/hold steps, drag-and-drop reordering.

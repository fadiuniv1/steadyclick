# Compact Responsive GUI + Macro Expansion Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make SteadyClick's GUI small and responsive with a clear Basic vs Advanced split, add a tested macro-sequencing core with a minimal usable panel (the foundation for fuller macroing later), audit for sensitive information/logs, and push a clean repo to GitHub.

**Architecture:** Keep the tested core untouched in spirit: `Clicker` stays the single owner of click cadence and panic semantics. The window gets a scrollable, collapsible layout (Basic always visible, Advanced collapsed by default). Macros get their own `MacroRunner` in `core/macro.py` reusing the same stop/panic/generation pattern with injected mouse/keyboard adapters, so the GUI panel is a thin shell over a testable engine. GitHub publishing happens last, gated on a sensitive-data audit.

**Tech Stack:** Python 3.11+, PySide6, pynput, pytest, pytest-qt, ruff, PyInstaller (existing spec), git + GitHub CLI (`gh`, logged in as `fadiuniv1`).

**Spec:** Conversation requirements (compact responsive GUI, Basic/Advanced split, macro expansion path, sensitive-info audit, GitHub push if clean) + current code state verified 2026-12-11.

## Global Constraints

- Window must fit small screens: minimum size ≤ 520×480, default ≈ 600×660; shrinking the window must never overlap or clip controls (scroll area absorbs overflow).
- Basic section (start/stop now, interval, mouse button, duration/click limits, stats) is always visible; jitter, focus guard, hotkey summary, and macros live under Advanced, collapsed by default.
- Emergency stop (`Stop now` button, `F12`, tray) must stop **both** the clicker and any running macro.
- All existing hard safety caps stay (interval 50–5000 ms, max 100k clicks, max 1 h macro duration, macro loops ≤ 1000). Macros never auto-start; a macro run requires an explicit Run click.
- No new runtime dependencies. Keyboard tapping uses pynput (already a dependency) behind an adapter.
- TDD for new behaviour: failing test first, minimal code, full suite + `ruff check` + `ruff format --check` green before moving on.
- Nothing sensitive may be committed: no secrets, tokens, `.env` files, logs, personal absolute paths, `dist/`, `build/`, caches, or screenshots. The audit in Task 6 gates Task 7 — if the audit finds anything, STOP and report instead of pushing.
- Stop the currently running SteadyClick instance before editing source (editable install); relaunch only at the end.

## Review Focus

1. **Small-window overlap:** at 520×480 the scroll area must show every control reachable; Advanced collapsed must fit without scrolling on a 600×660 window.
2. **Panic during macro:** `F12`/Stop now mid-macro (mid-delay, mid-key-tap) must halt before the next step, release inputs, and leave no runner thread alive.
3. **Macro runaway:** loop counts, huge delays, and empty step lists are clamped/rejected; a macro cannot exceed hard caps or restart itself.
4. **Accidental activation:** expanding Advanced, adding steps, or changing loop count must never start clicking or a macro.
5. **Publish hygiene:** staged diff contains no secrets/logs/personal paths; `dist/` and caches stay untracked.

---

### Task 1: Baseline commit (pre-enhancement state)

**Files:**
- Create: git repo in project root, `.gitignore` additions (`*.log`, `*.lock`, `screenshot*.png` already present)

**Interfaces:**
- Consumes: existing verified v1.0.0 code (61 tests green at plan time)
- Produces: `main` branch with baseline commit; all later tasks diff against it

- [ ] Stop the running SteadyClick process (it is stopped/idle; use Quit via process termination only after confirming not clicking).
- [ ] `git init -b main`, add `.gitignore` entries for logs/locks/caches.
- [ ] Stage everything, inspect `git diff --cached --stat`, run the Task 6 secret greps on the staged set.
- [ ] Commit: `chore: import SteadyClick 1.0.0 baseline`.
- [ ] Verify `git status` clean except ignored artifacts (`dist/`, caches).

### Task 2: Compact responsive window shell

**Files:**
- Create: `src/steadyclick/ui/collapsible.py`
- Modify: `src/steadyclick/ui/main_window.py` (layout, sizes), `src/steadyclick/ui/theme.py` (density)
- Test: `tests/test_main_window.py` (new cases), `tests/test_collapsible.py`

**Interfaces:**
- Consumes: `AppConfig`, `Clicker` (unchanged API)
- Produces: `CollapsibleSection(title, expanded=False)` with `set_expanded(bool)`, `is_expanded()`, `content` widget; `MainWindow` with `MINIMUM_SIZE = (520, 480)`, scrollable central widget, `advanced_section` attribute, `macro_panel` (Task 4 adds children)

- [ ] **Step 1: Write failing tests** — window minimum ≤ 520×480; default size ≤ 620×680; `advanced_section` starts collapsed and its content (jitter spin) is hidden; expanding shows it; at minimum size every main control is still reachable (inside scroll area viewport-or-scrollable: assert widgets exist and scroll area `verticalScrollBar().maximum() >= 0` and content width ≤ viewport handling); basic controls visible without expanding.
- [ ] **Step 2: Run tests, verify failure** (`python -m pytest tests/test_main_window.py tests/test_collapsible.py -q` → FAIL: current minimum is 560×800).
- [ ] **Step 3: Implement** — wrap central content in `QScrollArea` (widget resizable); restructure root layout into Basic group(s) + `CollapsibleSection("Advanced")`; move jitter/focus/hotkey-summary/safety-note into Advanced; trim paddings/spacings in QSS; set min/default sizes; remove forced large minimum heights where the scroll area now absorbs overflow (keep sensible control heights).
- [ ] **Step 4: Run tests** — new + existing window tests pass (update existing tests that assumed widget placement only where the move is intentional, e.g. jitter/focus accessors unchanged).
- [ ] **Step 5: Visual check** — render window at 600×660 and 520×480 via offscreen/native render, confirm no overlap/clipping and Advanced collapsed fits.

### Task 3: Macro core engine

**Files:**
- Create: `src/steadyclick/core/macro.py`, `src/steadyclick/core/keyboard.py`
- Test: `tests/test_macro.py`, extend `tests/fakes.py` (`FakeKeyboard`)

**Interfaces:**
- Consumes: `Mouse` protocol (`core/mouse.py`), `MouseButton`, `StopReason` patterns from `core/clicker.py`
- Produces:
  - Steps: `ClickStep(button=LEFT)`, `KeyStep(spec="a")`, `DelayStep(ms=100)`, `MoveStep(x, y)` — frozen dataclasses with `describe()` labels
  - `Macro(name, steps: tuple, loops: int = 1)` — sanitized: loops clamped 1..1000, delays clamped 0..60_000 ms, coords clamped to ≥0 ints, empty steps rejected at run time
  - `MacroRunner(mouse, keyboard, on_snapshot=None, clock=monotonic)` with `start(macro) -> bool`, `stop()`, `panic_stop()`, `shutdown()`, `snapshot() -> MacroSnapshot(state, step_index, loops_done, steps_done, last_error)`
  - `Keyboard` protocol `tap(spec: str)`, `release_all()`; `PynputKeyboard` implementation; `create_keyboard()` factory

- [ ] **Step 1: Write failing tests** — empty macro refuses to start; steps execute in order (click/delay honoured via fake clock or short real delays ≤ 60 ms); loops repeat exactly `loops` times then stop with reason recorded; panic mid-delay halts before next step and calls `release_all` on mouse+keyboard; step exception → ERROR state, no further steps; start while running is a no-op (single thread); shutdown is final and idempotent; clamping of loops/delays/coords; `KeyStep` spec normalized via existing hotkey-spec parser where applicable.
- [ ] **Step 2: Run tests, verify failure.**
- [ ] **Step 3: Implement** `core/macro.py` mirroring `Clicker`'s generation/stop-event/thread discipline; `core/keyboard.py` with lazy pynput import and a safe `release_all`.
- [ ] **Step 4: Run tests** — macro tests + full suite pass.

### Task 4: Macro panel in Advanced + panic wiring

**Files:**
- Modify: `src/steadyclick/ui/main_window.py` (macro panel), `src/steadyclick/app.py` (construct runner, panic stops both, poll/bridge snapshots)
- Test: `tests/test_main_window.py` (macro panel), `tests/test_app.py` (panic stops macro)

**Interfaces:**
- Consumes: `MacroRunner`, `Macro/ClickStep/DelayStep` from Task 3; `MainWindow(config, clicker, macro_runner=None)`
- Produces: panel widgets `macro_step_list`, `macro_add_click`, `macro_add_delay`, `macro_delay_spin`, `macro_remove_step`, `macro_clear`, `macro_loops_spin`, `macro_run_button`, `macro_stop_button`, `macro_status_label`; methods `macro_steps() -> tuple[MacroStep, ...]`, `_on_macro_run()`, `_on_macro_stop()`; app `_hotkey_callbacks()["panic"]` stops clicker **and** macro; window panic button likewise.

- [ ] **Step 1: Write failing tests** — panel exists inside Advanced (collapsed by default); Add click appends a step row; Add delay uses spin value; Remove/Clear work; Run with no steps shows an error and does not start; Run executes steps against fake mouse; Stop now during macro halts it; app-level: simulated F12 callback stops macro runner.
- [ ] **Step 2: Run tests, verify failure.**
- [ ] **Step 3: Implement** minimal panel (list + add/remove/clear + loops + run/stop + status line); wire runner with the same mouse adapter instance as the clicker; snapshot polling via existing 250 ms timer; panic paths updated in window and app.
- [ ] **Step 4: Run tests** — full suite green; render screenshot at small size with Advanced expanded to confirm panel fits via scroll.

### Task 5: Docs + version bump

**Files:**
- Modify: `README.md` (compact GUI, Basic/Advanced, macros section, roadmap), `CHANGELOG.md`, `src/steadyclick/__init__.py` (version → 1.1.0), `pyproject.toml` (version)

- [ ] Document: responsive layout, what lives in Advanced, macro steps/loops/safety, updated hotkeys (unchanged), and the macro roadmap (recording, fixed-position steps, key chords, per-step editing) as future work — not shipped features.
- [ ] Bump version to 1.1.0 in both places; keep them in sync.

### Task 6: Sensitive-information and log audit (gate)

**Files:** read-only audit; fix-ups only in `.gitignore` if needed

- [ ] Grep source+tests+docs for: API keys/secrets/passwords/tokens patterns (`ghp_`, `github_pat_`, `sk-`, `AKIA`, `BEGIN ... PRIVATE KEY`, `api_key`, `secret`, `password=`), personal absolute paths (`C:\Users\`, usernames), home-directory strings.
- [ ] Inventory logging: list every `logging.*` / `print` call site; confirm only counts/errors are logged, never typed content, coordinates of user activity beyond macro MoveSteps the user created, or secrets.
- [ ] Confirm no `*.log`, `.env*`, `*.lock`, screenshots, `dist/`, `build/`, caches are tracked (`git ls-files`); extend `.gitignore` if any gap.
- [ ] Inspect full `git diff` of uncommitted work; **stop and report if anything sensitive is found — do not push.**

### Task 7: Commit enhancements and push to GitHub

**Files:** repository state only

- [ ] Run full verification: `python -m pytest -q`, `python -m ruff check .`, `python -m ruff format --check .`, rebuilt PyInstaller smoke test optional if time permits (exe launch check).
- [ ] Commit enhancements: `feat(gui): add compact responsive layout and macro runner` (conventional, no PII/secrets in message).
- [ ] `gh repo view fadiuniv1/steadyclick` — if absent, `gh repo create fadiuniv1/steadyclick --private --source=. --push` (private by default; user can flip visibility). If present, add remote and push `main`.
- [ ] Verify: `git status` clean, `gh repo view` shows the repo, `git ls-remote origin` matches local HEAD.
- [ ] Relaunch installed SteadyClick so the user sees the new GUI; report repo URL + commit hashes.

## Execution order

Task 1 → 2 → 3 → 4 → 5 → 6 (gate) → 7. Each task ends with the full test suite and ruff green. If Task 6 finds sensitive data, stop before Task 7 and report.

## Out of scope (future macro roadmap)

Macro recording from live input, fixed-position click steps with a picker, key chords/hold steps, step reordering/editing UI, macro profiles saved to config, conditional steps. The Task 3/4 interfaces are shaped so these slot in without changing `Clicker`.

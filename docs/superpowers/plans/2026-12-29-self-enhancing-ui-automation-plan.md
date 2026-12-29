# Self-Enhancing SteadyClick UI Automation Plan

> **For the automation agent:** Follow this plan every run. Use skills, tools, and subagents. One safe improvement per run. Never weaken guardrails.

**Goal:** Continuously improve SteadyClick (especially simple Macro Recorder-like UI/UX) while making each run prepare the next run.

**Guardrails (never weaken):** audit gate, hard caps, panic paths, headless-only, one-item-per-run, clean-tree preflight, night window, recording Phase A privacy (typed text never recorded), no force-push.

---

## How each run works (loop)

1. **Preflight (tools)**
  - Read: `docs/automation/runbook.md`, `docs/automation/learnings.md` (latest entries), this plan, and `docs/superpowers/plans/2026-12-29-macro-recorder-ux-all-sorted.md`.
  - Check local time: outside 22:00-08:00 local => end silently (no commit).
  - Verify clean `main`, `python -m pytest -q` green, `ruff check/format` green, HEAD pushed. If SteadyClick is running: do not kill it; log skip learnings entry (commit+push only that) and end.
  - Two-strike rule: second consecutive preflight failure => log, pause automation named "SteadyClick auto-enhance", report, end.

2. **Pick next step (subagent + tools)**
  - Use `subagent` (explore) to map the current code/tests for the selected task and return exact anchors + smallest safe change.
  - Pick the first unchecked `- [ ]` from `docs/superpowers/plans/2026-12-29-macro-recorder-ux-all-sorted.md`. If none, run a UX audit (subagent) and append 1-3 new checkbox tasks to that plan (small, testable), then pick the first.

3. **Plan + implement (skills + TDD)**
  - Load relevant skills before work: `test-driven-development`, `verification-before-completion`; also `frontend-ui-engineering` for UI, `debugging-and-error-recovery` for failures, `code-review-and-quality` before commit.
  - Write/update a small plan note if needed. Write failing test (RED), implement minimal fix (GREEN), refactor.
  - No GUI launches, no real input, no new deps unless essential.

4. **Verify + audit (tools)**
  - Run full `pytest -q`, `ruff check src tests`, `ruff format --check src tests`.
  - Audit gate: grep src/tests/docs for secrets/tokens/private keys/`api_key=`/`password=`/`secret=`, personal absolute paths, emails; inventory logging/print; confirm `git ls-files` has no junk. Any finding => stop, commit nothing, push nothing, log it.

5. **Ship + self-enhance (prepare next run)**
  - Bump version in `pyproject.toml` and `src/steadyclick/__init__.py`; update `CHANGELOG.md` (and README only when needed).
  - Commit conventionally, push `origin main` (never force-push), verify clean tree and remote HEAD == local.
  - Append dated learnings entry with metrics line: `run: task=<slug> commit=<short> tests=<n> failures=<none|tags> next=<slug>` plus one lesson and one concrete automation improvement.
  - **Prepare next step for the one after:** mark completed task `[x]` in the sorted UX plan; if next task is unclear, use a subagent to audit UI gaps and append the next 1-3 concrete checkbox tasks (with file anchors) to the sorted UX plan. Commit+push that plan update.
  - Update this plan/prompt only when lessons generalize; never weaken guardrails.

## Current next-step queue (maintained by automation)

- Use `docs/superpowers/plans/2026-12-29-macro-recorder-ux-all-sorted.md` as the active queue.
- Rule: each run completes exactly 1 checkbox and leaves behind at least 1 clear next checkbox.

## Skills/tools/subagents to use

- Skills: `using-superpowers`, `test-driven-development`, `verification-before-completion`, `frontend-ui-engineering`, `debugging-and-error-recovery`, `code-review-and-quality`.
- Subagents: `explore` for code/UX mapping; `general` only for isolated parallel work when safe.
- Tools: `rg`/read/edit/write/shell for code+tests; `git` for commits/push; `gh` only for release checks when needed.

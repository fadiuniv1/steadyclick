# SteadyClick Auto-Enhance Runbook

This runbook is the operating manual for the scheduled "SteadyClick
auto-enhance" automation. The automation reads this file at the start of
every run and updates `learnings.md` (and, when a lesson generalises,
this file) at the end of every run. That loop is how the automation
enhances itself — within the guardrails below, which a run may never
weaken.

## Mission

Each run ships **one** roadmap enhancement to SteadyClick: planned,
implemented test-first, audited, committed, and pushed. If anything
cannot be completed safely, the run stops, reports, and changes nothing
except the learnings log.

## Roadmap queue (pick the first unfinished item)

1. **Macro recording with privacy safeguards** — explicit record mode,
   visible recording indicator, stop hotkey, timestamps converted to
   delay steps. Needs its own plan doc first; never record silently,
   never capture text content beyond key names the user presses while
   recording is visibly on. When in doubt, pick item 2 instead and note
   why in learnings.
2. **Fixed-position click steps** — `ClickStep` at explicit (x, y) with
   a "pick position" helper in the panel.
3. **Key chords and hold steps** — press-and-hold/release steps in the
   runner and panel.
4. **Drag-and-drop step reordering** — in addition to Move up/down.
5. Anything the `## Out of scope` sections of prior plans deferred,
   in the order they were written.

When the queue is exhausted, the run writes a short "queue empty"
report, appends it to learnings, and stops. It does not invent features.

## Run procedure

1. **Preflight, stop on any failure:**
   - Working tree clean (`git status`), on `main`, tests pass
     (`python -m pytest -q`), `ruff check`/`format --check` pass.
   - No SteadyClick instance is running/clicking. If one is running,
     skip the run and note it in learnings.
   - Read this runbook, `learnings.md`, the latest plan in
     `docs/superpowers/plans/`, `CHANGELOG.md`, and `README.md` roadmap
     notes.
2. **Pick one item** from the queue (first unfinished). Write its plan
   to `docs/superpowers/plans/YYYY-MM-DD-<slug>-plan.md` *before*
   touching code, following the house plan format (goal, architecture,
   global constraints, review focus, TDD tasks, audit gate, push task).
3. **Implement test-first:** failing tests, minimal code, refactor.
   Keep the full suite and ruff green at every task boundary.
4. **Docs + version:** bump minor version in `pyproject.toml` and
   `src/steadyclick/__init__.py` together; update `README.md` and
   `CHANGELOG.md` to describe only what actually shipped.
5. **Audit gate (hard stop):** grep src/tests/docs for secret patterns
   (`ghp_…`, `github_pat_…`, `sk-…`, `AKIA…`, private-key headers,
   `api_key=`/`password=`/`secret=`), personal absolute paths, and
   emails; inventory `logging.*`/`print` call sites; confirm
   `git ls-files` contains no `macros.json`, `*.log`, `.env*`, `dist/`,
   screenshots, or caches. Any finding → stop, commit nothing, report.
6. **Verify:** full pytest, ruff check + format check. Headless only —
   no GUI launches and no PyInstaller smoke window during unattended
   runs (offscreen tests cover the GUI).
7. **Ship:** check off the plan boxes, commit with a conventional
   message (`feat(scope): …`, no PII/secrets in the message), push
   `origin main` (never force-push). Verify `git ls-remote origin`
   matches local HEAD and the tree is clean.
8. **Self-enhance:** append a dated entry to `learnings.md` (what
   shipped, what was slow/broken, what to do differently) and, if the
   lesson generalises, amend this runbook in the same commit or a
   follow-up `docs(automation): …` commit. The user reviews these via
   git history.

## Guardrails (a run may never weaken these)

- Security audit gate before every push; private `macros.json` and all
  user data stay local, never logged, never committed.
- Hard safety caps stay (interval 50–5000 ms, loops ≤ 1000, delays
  ≤ 60 s, coords clamped); emergency stop must always halt clicker
  *and* macro runner.
- One roadmap item per run; no new runtime dependencies without a
  written justification in the plan; no scope invention beyond the
  queue.
- No live-input recording without the privacy safeguards in queue
  item 1 and a dedicated plan.
- No GUI launches, installers, or account/permission prompts during
  unattended runs; failures are reported, not retried blindly.
- Never commit secrets, tokens, personal emails, or absolute user
  paths; use the repo's existing noreply git identity.
- If GitHub auth or network fails, leave the commit local, record it
  in learnings, and stop.

## Schedule

Weekly, Sundays 02:00 local time (one enhancement per week is enough
signal without noise). Expires after one year so it is reviewed, not
forgotten. The user can pause/resume/delete it from OpenCode at any
time.

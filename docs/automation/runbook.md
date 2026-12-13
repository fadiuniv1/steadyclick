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

> **Active overnight queue (2026-12-12):**
> `docs/superpowers/plans/2026-12-12-overnight-enhancement-plan.md`
> supersedes the ordering below until it completes or expires
> (2026-12-12 10:00 +02:00). Its guardrails add to these; on conflict,
> the stricter rule wins.

1. **Macro recording with privacy safeguards** — explicit record mode,
   visible recording indicator, stop hotkey, timestamps converted to
   delay steps. Design (mouse + special keys only; typed text never
   recorded in phase A):
   `docs/superpowers/plans/2026-12-12-macro-recording-design.md`.
   Never record silently. When in doubt, pick the next item instead
   and note why in learnings.
2. **Key chords and hold steps** — press-and-hold/release steps in the
   runner and panel.
3. **Macro organization** — sections, step search/multi-select,
   folders+favorites library, templates (see
   `docs/superpowers/plans/2026-12-11-fonts-gui-clicks-macros-enhancement-plan.md`).
   (Builder undo/redo shipped in 1.7.1.)
4. Anything the `## Out of scope` sections of prior plans deferred,
   in the order they were written.

(Shipped: fixed-position clicks, drag-and-drop reorder, find-color
pixel finder, image picker/template matching, Macro Builder popup,
named scan boxes, dry-run.)

### Image picker (template matching) — implementation sketch

Goal: like find-color, but match the object's *shape* instead of any
single palette color, then click the match.

- **Capture:** "Pick image" button reuses `RegionPickerDialog`; the
  crop is kept only in memory for preview. For saved profiles the crop
  is written as a small PNG into a per-user `templates/` folder next to
  `macros.json` (gitignored; never logged, never synced) and the step
  stores only the template file name + search box + threshold.
- **Step:** `ImageMatchStep(button, region, template, threshold=0.90,
  click_offset="center", on_not_found="skip"|"stop")`, serialized like
  `FindColorStep` but referencing the template name instead of a palette.
- **Matching (v1, no new dependencies):** pure-Python normalized
  similarity over the captured frame — downscale both search region and
  template to a capped working size (e.g. ≤200×200) with a stride sample,
  score candidate positions by mean absolute RGB difference, best score
  >= threshold wins. Exact pixel loops in Python are too slow at full
  resolution, hence the cap; revisit with numpy/OpenCV only if a plan
  justifies the dependency.
- **Click point:** center of the best match by default; optional
  custom offset (dx, dy in template pixels). Panic/stop re-checked
  after capture and before move+click, same as find-color.
- **UI:** a match-mode toggle in the find inspector (Colors | Image);
  template thumbnail preview, threshold slider with live Test-scan
  score + best-match rectangle drawn on the canvas, click-offset
  choice (Center / Top-left / Custom point).
- **Later phases:** multi-scale search (0.75×/1×/1.5× template),
  grayscale mode, transparent/background masking, click nearest-to-
  cursor when several matches pass.
- **Risks to design around:** DPI scaling (template captured at
  device pixels; scale candidates by `pixel_scale`), window moves
  (scan box is absolute — same caveat as find-color), dynamic/animated
  content and DRM/black captures (threshold + Test scan make failures
  visible before running), false positives (show the best score in
  Test scan so users see margin).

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

**Automation v3 (active since 2026-12-13)** supersedes the weekly
cadence while it runs: every 6 hours, night window 22:00–08:00 only,
expires 2027-01-13. Its canonical prompt lives in
`docs/automation/prompt-v3.txt` (prompt-as-code: edit that file, then
recreate the automation from it). The weekly automation stays paused
until v3's finish protocol resumes it. See
`docs/superpowers/plans/2026-12-13-automation-v3-plan.md`.

### Overnight windows and the cutoff protocol

For time-boxed overnight windows (frequent cadence + hard expiry), the
last start cutoff (08:30 local in the 2026-12-12 window) must not idle:
the first run at or after the cutoff performs the finish protocol —
final learnings summary, final zip from HEAD, GitHub release
(draft → upload → publish) if HEAD carries an unreleased version bump,
delete the overnight automation, recreate this weekly schedule — then
ends. Runs must never start new tasks past the cutoff, and the expiry
is the backstop, not the plan. (Added 2026-12-12 run 9 after observing
dead skip-runs between cutoff and expiry.)

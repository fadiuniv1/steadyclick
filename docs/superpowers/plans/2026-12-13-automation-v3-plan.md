# Automation v3 Plan — frequent, prompt-as-code, self-tuning loop

**Goal:** Replace the v2 overnight loop with a sustainable frequent loop that keeps enhancing SteadyClick for a month, improves itself from recorded metrics, and hands back to the weekly schedule cleanly when its queue empties or it expires.

**Successor to:** `2026-12-13-automation-v2-plan.md` (overnight queue Tasks 1–12, all shipped) and the recording Phase A kickoff (1.19.0 core, 1.20.0 listener UI).

## What v2 taught us (keep / change)

| v2 experience | v3 change |
|---|---|
| 45-min cadence with a hard 10:00 expiry produced dead skip-runs after the 08:30 cutoff | Night-window check happens *before* any work and ends silently (no commit); cadence is 6-hourly so most firings land in-window or skip costlessly |
| Cutoff wrap-up had to be invented mid-window (run 9) | Finish protocol is now part of the prompt from day one, triggered by queue-empty **or** the first run on/after 2027-01-10 |
| Prompt lived only inside the automation tool — invisible in git history | **Prompt-as-code:** the canonical prompt is `docs/automation/prompt-v3.txt`, reviewed and versioned like code; self-enhancement edits that file and recreates the automation from it |
| Learnings entries were prose; trends (durations, failure kinds) were hard to spot | Structured metrics line per entry (below) so cadence/queue tuning is evidence-based |
| Single app-open skip could stall a whole night silently | Two-strike rule pauses the loop and reports in-session instead of burning runs |
| Uploads take ~30 min at local speeds | Release train stays background-chained, never blocking a run |

## Cadence & bounds

- **Trigger:** every 6 hours. **Night window 22:00–08:00 local:** outside it, end silently with no commit.
- **Expiry:** 2027-01-13 (one month, then reviewed). One task per working run.
- **Token discipline:** read only the v3 plan's queue section, the runbook, and the last ~5 learnings entries — not whole histories.
- **Weekly automation** stays paused while v3 runs; v3's finish protocol resumes it.

## Queue (first unfinished wins)

1. [x] **Image masking refinements** — background-masked template scoring
   (ignore transparent/bg pixels) and nearest-of-many match choice. (shipped 1.21.0)
2. [x] **Recording Phase A polish** — per-app exclusion defaults (browsers,
   password managers), drag-path replay fidelity review.
3. **Runbook queue remainder** — anything else unfinished in
   `docs/automation/runbook.md`'s roadmap queue, in order.
4. Queue empty → finish protocol.

## Per-run protocol (delta from the runbook)

Everything in `docs/automation/runbook.md` still applies. v3 adds:

- Night-window gate and two-strike self-pause (above).
- **Structured learnings metrics line** per entry:
  `run: task=<slug> commit=<short> tests=<n> failures=<none|tags> next=<slug>`
  plus one prose lesson.
- **Release train:** count shipped-task commits since the last release
  tag (from learnings entries); on every 4th, launch the release
  build+zip as a background chain and record the draft id.
- **Prompt-as-code self-enhancement:** improvements are made by editing
  `docs/automation/prompt-v3.txt`, committing that change with the
  learnings justification, then deleting + recreating the automation
  from the file's contents. Guardrail text (below) must survive verbatim.

## Guardrails carried over verbatim

Audit gate before every push; private user data (templates, profiles,
recordings) local-only and never logged; hard caps unchanged
(interval 50–5000 ms, loops ≤1000, delays ≤60 s, coords clamped,
palette ≤64, tolerance 0–64, threshold 0–1, recording caps);
emergency stop halts clicker + macro and discards recordings;
headless-only unattended runs; clean-tree preflight; one task per run;
recording Phase A privacy rules (typed text never recorded).

## Finish protocol

Queue empty **or** first run on/after 2027-01-10:
final learnings summary → final zip from HEAD → GitHub release
(draft → upload → publish, SHA-256 in notes) → verify assets →
delete this automation → resume the paused weekly automation (or
recreate it Sunday 02:00 weekly if missing). No new tasks past 08:00.

## Rollout (this cycle)

1. This plan + `prompt-v3.txt` + runbook schedule update + README
   running tutorial (docs cycle, no version bump).
2. Pause-check: weekly automation is already paused; delete the old
   v2 automation and create v3 from `prompt-v3.txt`.
3. First working v3 run: queue item 1 (image masking refinements).

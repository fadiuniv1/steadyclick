# Automation v2 Plan — frequent, bounded, self-tuning enhancement loop

**Goal:** Replace the weekly Sunday automation with a frequent (every 6 hours), time-boxed, self-tuning loop that works the remaining roadmap queue until it empties or expires, then hands back to the weekly schedule.

**Why v2 (lessons from the 2026-12-12 overnight window):**
- The 45-minute overnight cadence worked, but token burn per run was the limiting resource and the 08:30 cutoff left dead skip-runs until expiry.
- Weekly cadence is too slow for a queue with several independent tasks; 6-hour cadence at night hours only balances progress vs. cost.
- Uploads to GitHub releases take ~30 min at local speeds — releases must be launched as background chains, never blocking the run.
- Preflight failures (dirty tree, app running) repeated silently; two consecutive failures should pause the loop instead of burning runs.

## Cadence & bounds

- **Trigger:** every 6 hours, **night window only** (22:00–08:00 local): a run landing outside the window logs one line to learnings and ends immediately.
- **Expiry:** 2027-01-13 (one month), then reviewed. At expiry the automation simply ends; the weekly automation (paused meanwhile) resumes via the finish protocol below.
- **One task per run**, target ≤45 min of work; the loop stops starting tasks at 08:00 (finish protocol instead).
- **Token discipline:** terse learnings entries, reuse existing patterns, no re-reading whole files already summarised in learnings' latest entries.

## Queue (first unfinished wins)

1. **Recording Phase A core** — pure event→steps conversion in
   `core/recording.py` (this kickoff cycle). Typed/character events are
   dropped by construction; synthetic-event tests only.
2. **Recording listener + pill UI** — pynput listener lifecycle,
   visible recording pill with caps/discard, Builder integration
   (Record button → convert → review list). Follows
   `2026-12-12-macro-recording-design.md` exactly. **Shipped 1.20.0
   (2026-12-13 immediate restart).**
3. **Image matching refinements** — background masking for templates
   and nearest-of-many match choice.
4. **Release train:** every 4 shipped tasks (or at finish), build the
   zip and publish a GitHub release (draft → upload → publish) in a
   background chain so runs never block on the ~30 min upload.
5. Queue empty → finish protocol: final learnings summary, final
   release if HEAD has an unreleased bump, delete this automation,
   resume the weekly Sunday automation.

## Per-run protocol (delta from v1 runbook)

Everything in `docs/automation/runbook.md` still applies (preflight,
audit gate, headless-only, hard caps, panic paths). v2 adds:

- **Night-window check:** outside 22:00–08:00 local, log-and-end.
- **Two-strike rule:** if preflight fails twice in a row, the second
  run appends the failure, **pauses this automation**, and reports in
  the session instead of burning further runs.
- **Self-tuning:** each run's learnings entry ends with one concrete
  improvement to this loop (cadence, prompt fragment, queue order) —
  applied only when written into the runbook/plan first and when no
  guardrail is weakened. Prompt replacement follows the v1 protocol.
- **Release train:** after every 4th shipped task, launch the release
  build/upload as a background shell chain and record its draft id in
  learnings; never idle-wait for uploads.

## Guardrails carried over verbatim

Audit gate before every push; private user data (templates, profiles,
recordings) local-only and never logged; hard caps unchanged;
emergency stop halts clicker + macro (+ clears any recording buffer);
headless-only unattended runs; clean-tree preflight; one task per run.

## Rollout (this cycle)

1. Ship queue item 1 (recording core) as the kickoff task — manual run.
2. Pause the weekly automation; create this v2 automation (6-hourly,
   expires 2027-01-13, night-window + finish protocol in its prompt).
3. Finish protocol (queue empty or 08:00 cutoff run): final release,
   delete v2, resume weekly.

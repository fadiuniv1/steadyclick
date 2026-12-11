# Auto-Enhance Learnings

One dated entry per automation run: what shipped, what broke or was
slow, and what to do differently next time. The automation reads this
file before every run and updates `runbook.md` when a lesson
generalises.

## 2026-12-11 — Automation created (manual runs before this)

- Shipped so far by hand, same procedure the automation now follows:
  1.0.0 baseline GUI autoclicker, 1.1.0 compact responsive GUI + macro
  runner, 1.2.0 step editing + saved macro profiles.
- Lessons already baked into the runbook:
  - Window minimums are a common cause of "unresponsive" GUIs — check
    `minimumSize` and content height before blaming widgets.
  - `grab()` screenshots can tear on Windows; render widgets to
    pixmaps for reliable visual checks.
  - Keep the sensitive-info audit as a hard gate before every push,
    and use the GitHub noreply identity for commits.
  - One roadmap item per run keeps diffs reviewable.
- Next queue item: macro recording with privacy safeguards (see
  runbook), or fixed-position click steps if recording needs more
  design discussion.

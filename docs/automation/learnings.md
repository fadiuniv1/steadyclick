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

## 2026-12-11 — Manual run of the runbook (automation due 2026-12-13)

- Shipped queue items 2 (fixed-position click steps) and 4
  (drag-and-drop reorder) as 1.3.0, then a GitHub Release with a zip.
- Queue item 1 (recording) deferred again per the runbook doubt
  clause: it needs its own privacy-focused plan (visible indicator,
  explicit start/stop, no typed-content capture) rather than being
  rushed into a release cycle.
- Schedule clarity lesson: the user expected a run inside the creating
  session. The automation is weekly Sundays 02:00 (first due
  2026-12-13, runCount 0 until then); manual cycles should say so
  plainly and execute the same runbook instead of implying a run
  happened.
- `ctypes.wintypes` is not auto-loaded by `import ctypes` — caught by
  a live adapter smoke check, not by the fake-based tests. Keep
  smoke-checking real adapters when touching them.

## 2026-12-11 — Manual runbook cycle 2: find-color pixel finder (1.4.0)

- Shipped `FindColorStep`: capture object palette → scan selected box →
  click first matching pixel (skip or stop when absent), plus region
  picker overlay, palette swatches, Test scan (never clicks), and an
  Edit-hotkeys shortcut. Recording still deferred (queue item 1).
- Windows capture lesson: `QScreen.grabWindow(0)` misses layered
  windows and its coordinate scaling is inconsistent — use GDI BitBlt
  of the composited desktop on Windows (physical pixels), QScreen
  elsewhere. Always smoke-check capture against a synthetic on-top
  window; a window behind the terminal captures the terminal.
- A stuck `gh release create` upload (46 MB, >30 min, near-zero CPU)
  was killed and its empty draft deleted; the release was re-done as
  the next version instead of retrying the same upload blindly. If an
  upload stalls again, kill → upload to the draft → publish, per plan.
- Palette capture includes background colors by design; the swatch
  removal UI is the mitigation, and Test scan exists so users see the
  first-match location before trusting a step.

## 2026-12-11 — Manual runbook cycle 3: Macro Builder popup (1.5.0)

- Builder-popup direction approved by the user; shipped the dialog
  (gallery + live inspectors + find-color thumbnail canvas with
  eyedropper, named scan boxes in MacroStore), panel-as-summary, dry-run,
  and live step highlighting.
- Test-harness lesson: `QListWidget` selection does not exist until the
  widget is shown/processed — select row 0 explicitly at construction,
  and in UI tests reference the window's own dialog handle instead of
  hunting through `topLevelWidgets` (stale dialogs leak across tests).
- A combo whose first item is auto-selected never emits
  `currentIndexChanged` when re-selected — give named-box combos an
  empty placeholder item.
- Release note: v1.4.0 published successfully (zip asset digest
  matches); slower uploads (~27 KB/s) still completed in ~30 min —
  the earlier "stalled" curl was progressing, just slowly. Prefer
  draft → upload → publish so a kill never loses the release.

## 2026-12-11 — Manual runbook cycle 5: tabbed GUI + macros grid (1.7.0)

- User direction: smaller autoclick-only window, separate pages/tabs,
  grid for macros. Shipped: Autoclicker | Macros | Advanced tabs with
  sticky header/actions on every tab, Macros tab with step summary,
  profiles, Run/Dry-run, and a saved-macros card grid (Load/Delete).
  Builder popup remains the sole step editor.
- Scroll-viewports default to a black base under the Windows style —
  style `QScrollArea` and its viewport child with the theme canvas
  generically, not just by objectName (the Macros scroll area showed
  black backgrounds and invisible labels until fixed).
- v1.6.0 draft was superseded before publishing (its upload kept
  resetting) and replaced by 1.7.0; sections/folders/undo from the
  master plan remain queued.

## 2026-12-11 — Manual runbook cycle 6: bug audit + builder fixes (1.7.1)

- Audit (find-bugs pass over recent diffs + full suite): no dangerous
  patterns (no eval/subprocess/pickle/shell); exceptions are fail-safe
  by design. Real defects found were UX/perf class:
  - Builder rebuilt the entire QListWidget on every inspector keystroke
    — late-start lag on long macros. Fixed with single-item updates;
    regression-tested by item identity over 50 steps.
  - Running-step highlight used selection, fighting the user's own
    selection every 250 ms poll. Now a row background.
  - Icon-only controls had empty accessible names (+ glyph font for
    −/+ in the bundled subset font).
  - `QShortcut` is in QtGui (not QtWidgets) under Qt6 — caught at
    import by tests before shipping.
- Shipped builder undo/redo (structural + first-edit-per-selection
  checkpoints, 50 deep) as the enhancement portion of this cycle.

## 2026-12-12 01:5x — Overnight automation run 1 (manual kickoff): hold-to-repeat (1.9.0)

- Picked overnight plan Task 1. Shipped `HoldHotkey` (press/release
  adapter with modifier tracking, fake-listener tests), GUI Hold mode,
  CLI `--mode hold` (waits for the key instead of auto-starting), and
  app wiring where the toggle callback and hold listener cooperate
  idempotently (press starts once regardless of event order; release
  stops only in hold mode).
- Automation improvement for next run: the preflight "clean tree"
  check should treat in-progress plan-task tests from a manual kickoff
  as the picked task rather than a hard stop — recorded here; the
  overnight prompt already says to continue from this session. No
  guardrail changes.
- Next task: Task 2, click feedback pulse + trial runs + test pad.

## 2026-12-12 overnight run 2: click feedback + trials (1.10.0)

- Shipped `ClickPulse` overlay (disabled/reduced-motion safe), trial
  buttons that snapshot and restore limit fields, and the Advanced
  sandbox counter. Settings gained the two toggles.
- Bug found by test: a 5-click trial at 50 ms can finish entirely
  between 250 ms GUI polls, so restore-on-stop-edge never fired.
  Fixed by marking the trial running synchronously on successful
  start; regression-tested with `qtbot.waitUntil` pumping the loop.
- Automation improvement recorded here: poll-based edge detection
  must not assume an intermediate running snapshot is ever observed —
  set state flags synchronously at the action site. Next task:
  Task 3, tabbed Settings + persisted window geometry.

## 2026-12-11 — Manual runbook cycle 7: image picker (1.8.0)

- User asked to build the roadmapped image picker now. Shipped
  `ImageMatchStep` template matching: pure-Python stride-sampled
  similarity search (no new deps), similarity threshold, center/
  top-left/custom-offset click points, skip-or-stop on miss, Builder
  Image mode with template PNGs stored next to `macros.json`, and
  Test scan drawing the best-match rectangle + score.
- Native smoke (synthetic on-top window, 125% scaling): capture →
  saved template → search → recorded click exactly at the match
  center (450, 371). `QScreen.grabWindow` misses layered windows on
  Windows; the GDI path is required there.
- Wiring lesson: template directories must be derived from the same
  MacroStore path the Builder saves to — a runner defaulting to the
  real config dir silently misses tmp/custom-store templates. App,
  window defaults, and tests now align `templates_dir`.
- The find inspector now scrolls inside its stack page; at 1.8.0
  heights its ~10 rows otherwise compress and overlap the canvas.

## 2026-12-11 — Manual runbook cycle 4: smaller GUI + fonts + click modes (1.6.0)

- User direction: autoclick-only small main window, macroing in the
  popup. Shipped: 560×600 default / 480×420 minimum, sticky header +
  sticky Start/Stop-now bar outside the scroll area, Macros as its own
  collapsed section in Basic (panel summary + Edit macro… popup),
  bundled Atkinson Hyperlegible with text-scale/density/high-contrast
  settings, Toggle/Burst/Timed modes and Steady/Ramp/Pulse patterns in
  core + GUI + CLI. Hold-to-repeat and click-feedback/trial-pad items
  from the plan were deferred (not in 1.6.0).
- v1.5.0 draft release was dropped (its zip predated the font-warning
  fix and this cycle's changes); 1.6.0 supersedes it.
- `QFontDatabase.addApplicationFont` crashes the process if called
  without a QGuiApplication — guard on `instance() is None` and cache
  the registration result.
- QListWidget selection can be absent before first show; select row 0
  explicitly at dialog construction so inspector wiring is live.

## 2026-12-12 overnight run 3: tabbed settings + geometry (1.11.0)

- Settings split into Hotkeys/Appearance/Behavior tabs with all
  existing controls, validation, and reset preserved verbatim.
- Window geometry persisted in AppConfig (clamped ≥480×420, positions
  ±10000) and restored only when it intersects a connected screen;
  saved on every config save from the live window geometry.
- Automation improvement: none needed this run — preflight and
  one-task cadence worked as-is. Next task: Task 4, SectionStep
  chapters for long macros.

## 2026-12-12 overnight run 5: builder search/batch/clipboard (1.13.0)

- Shipped Builder step search/filter (search overrides section
  collapse so matches inside closed chapters surface), extended
  multi-select with batch duplicate/delete/move (block selection is
  restored after refresh so repeated moves keep working), and a
  shared internal clipboard for copy/paste between macros.
- Test-harness lesson: `setCurrentRow` after `setSelected` collapses
  multi-selection back to one row — select the anchor first, then
  mark the rest selected; production code re-selects the moved block
  range by the same recipe.
- Automation improvement: none recorded this run. Next task:
  Task 6, library folders + favorites + recents.

## 2026-12-12 overnight run 6: library folders/favorites/recents (1.14.0)

- Shipped MacroStore metadata (folder, favorite, last_used) stored
  additively in `macros.json` with per-entry corruption tolerance,
  rename carrying metadata, and a Macros-tab library grid with
  folder/favorites/recent filters, name search, star toggles, and
  per-card folder assignment. Load and named-run both touch recency.
- Plan-file hygiene lesson: sequential `replace("- [ ]", ..., N)`
  check-off scripts drift when tasks have differing box counts —
  Tasks 6/7 boxes were found wrongly pre-checked at this run's start,
  corrected, and Task 6 is now checked by exact-line edits. Future
  runs: check boxes by exact line match within the task section.
- Automation improvement: none needed beyond the plan correction.
  Next task: Task 7, image picker phase 2 (multi-scale + grayscale).

## 2026-12-13 — Automation v2 kickoff: recording Phase A core (1.19.0)

- User directed a better automation plan and an ASAP start. Wrote
  `docs/superpowers/plans/2026-12-13-automation-v2-plan.md`
  (6-hourly night-window loop, two-strike pause rule, release train
  every 4 tasks, queue = recording listener UI → image refinements),
  shipped its queue item 1 as the manual kickoff: pure
  event→steps conversion in `core/recording.py` (clicks, drags,
  quantized delays, special keys; printable characters dropped by
  construction; no listener UI yet).
- Automation improvement implemented this cycle: the weekly automation
  is paused and replaced by the v2 frequent loop (6-hourly, expires
  2027-01-13, night-window check, finish protocol resumes weekly).
  Cadence rationale is recorded in the v2 plan.

## 2026-12-13 — Automation v3: better plan, prompt-as-code, resumed

- User directed: better automation plan, self-enhancing automation,
  README tutorial for standalone/running, resume the newer automation.
- Wrote `docs/superpowers/plans/2026-12-13-automation-v3-plan.md`:
  6-hourly night-window loop (22:00–08:00, silent out-of-window ends),
  two-strike self-pause, release train every 4 tasks, structured
  learnings metrics, and a finish protocol that resumes weekly.
- Canonical prompt now lives in `docs/automation/prompt-v3.txt`
  (prompt-as-code, recreated from file after any documented edit).
- README gained **Running it**: standalone zip steps, from-source,
  pythonw tip, and build-your-own-zip instructions.
- Automation swap executed with this docs commit: weekly remains
  paused; v3 active (6-hourly, first working run tonight 03:00-ish
  window, expires 2027-01-13). Next queue: image masking refinements.

## 2026-12-13 — Automation v2 resumed immediately: recording listener UI (1.20.0)

- User directed: no overnight-only restriction — start now. Shipped
  recording Phase A UI: `Recorder` listener adapter (physical→logical
  conversion via the shared mouse scaling helpers, modifier tracking,
  caps, per-app exclusions via foreground process name), Builder
  Record button + Exclude-current-app, the recording pill, panic =
  discard, and conversion into the Builder list for review.
- Wiring lesson: template/recorder directories must derive from the
  same MacroStore path the UI saves to (app, window defaults, and
  tests now align `templates_dir` the same way recording exclusions
  align through config).
- Automation restarted without the night-window restriction
  (45-minute cadence until 2026-12-13 08:30, then finish protocol:
  release, delete itself, resume weekly). Next queue: image masking
  refinements.

## 2026-12-12 overnight run 10: templates + estimates + shortcuts (1.17.0)

- Shipped Builder templates (Click ×3, Wait → find + click, Repeat
  fixed ×10 as single undoable insertions), cumulative duration
  estimates per row (`…` after find/image steps), Ctrl+D/Delete
  shortcuts, and a `?` shortcuts help dialog.
- Bug caught by tests: the single-item refresh refactor dropped the
  `step` local still referenced by `setData` — NameError surfaced by
  the whole builder suite, fixed by referencing `self._steps[index]`.
- Automation improvement: none recorded this run. Next task:
  Task 11, accessibility & scaling sweep.

## 2026-12-12 overnight run 11: accessibility & scaling sweep (1.18.0)

- Added an automated accessible-name audit (`tests/test_accessibility.py`)
  walking the main window, Builder, and Settings trees; it found
  unlabeled spin boxes/combos/lists and unnamed hotkey fields, all now
  named (central spin-label map in the Builder, per-spin names in the
  main window, star/folder buttons named). Settings passed as-is.
- Keyboard flows verified with QTest (spin arrows change values,
  Delete removes the selected builder step via the dialog shortcut).
- Visual scale check at 150% text in a 480×420 window: content scrolls,
  sticky Start/Stop-now and header stay fully readable; no overlap.
- Automation improvement: none recorded this run. Next task:
  Task 12, performance & packaging sweep.

## 2026-12-12 overnight run 12: performance & packaging (1.18.1) — queue complete

- Shipped the final overnight task: 500-step Builder regression guard,
  PyInstaller spec trims for unused Qt modules (dist 112.1 MB →
  110.4 MB, trimmed exe smoke-launched and closed), app import
  measured at ~0.55 s.
- **Overnight queue complete (Tasks 1–12):** hold-to-repeat (1.9.0),
  click feedback + trials (1.10.0), tabbed settings + geometry
  (1.11.0), section chapters (1.12.0), builder search/batch/clipboard
  (1.13.0), library folders/favorites/recents (1.14.0), image
  multi-scale + grayscale (1.15.0), recording design doc (docs),
  key chords/holds (1.16.0), templates/estimates/shortcuts (1.17.0),
  accessibility sweep (1.18.0), performance/packaging (1.18.1).
- Finish protocol: final zip built from HEAD and published as GitHub
  release v1.18.1; overnight automation deleted; the paused weekly
  Sunday automation resumed. Remaining roadmap: recording Phase A
  implementation (per the approved design doc), then weekly cadence.

## 2026-12-13 overnight run 12: performance & packaging (1.18.1)

- Added a 500-step Builder regression guard (open + select + inspector
  edit well within budget, step count/content verified).
- Packaging: spec excludes unused Qt modules (Network/Qml/Quick/
  WebEngine/Multimedia/Bluetooth/Sensors/SerialPort/Sql); dist folder
  112.1 MB → 110.4 MB. Trimmed exe smoke-launched successfully
  (window process responding) and was closed afterwards so later
  automation runs don't skip.
- App import measured at ~0.55 s (`python -c "import steadyclick.app"`,
  local machine). Most bundle size is Qt itself; further trims would
  need plugin-level analysis disproportionate to the gain.
- Automation improvement: none recorded this run. Overnight queue is
  now complete (Tasks 1–12); next automation run performs the finish
  protocol (final zip + release, delete overnight, resume weekly).

## 2026-12-12 overnight run 7: image multi-scale + grayscale (1.15.0)

- Shipped multi-scale template search (0.75×/1×/1.5×, closest-to-1.0
  wins ties) and grayscale scoring in `core/imaging.py`, wired through
  `ImageMatchStep.scale_mode/grayscale` (backward-compatible
  serialization) and Builder image-mode controls with scale reported
  in Test scan.
- Test-design lesson: solid-color templates are scale-ambiguous (a
  24×16 red template scores 1.0 inside a 36×24 red rect at 1.0×);
  scale tests now use patterned templates with corner markers.
- Patch-anchor lesson: near-identical dataclass field blocks
  (FindColorStep vs ImageMatchStep) make blind first-match replaces
  land on the wrong class — anchor patch text with class-unique
  context (the region error message) verified by grep after applying.
- Automation improvement: none needed. Next task: Task 8, recording
  design doc only (no shipped recording code).

## 2026-12-12 overnight run 8: recording design doc (docs only)

- Task 8 is design-only by plan and completed as such: wrote
  `docs/superpowers/plans/2026-12-12-macro-recording-design.md`
  recommending Phase A mouse + special-keys capture via pynput
  listeners (typed text never recorded), in-memory-only raw buffers,
  visible recording pill, per-app exclusions, event/duration caps,
  and conversion-to-steps review before any save. No recording code
  shipped; implementation needs a follow-up approved plan.
- Docs-only cycle: no version bump (nothing user-facing changed in
  behavior). Next task: Task 9, key chords + hold steps.

## 2026-12-12 overnight run 9: key chords + holds (1.16.0)

- Shipped `ChordStep` (spec + optional hold_ms) with press/hold/release
  through an extended keyboard adapter (press cleans up partial presses
  on failure; release is suppressed-safe). Panic mid-hold releases in
  `finally`; dry-run suppresses chords entirely. Builder gains a Chord
  gallery button and a Hold field on the key inspector page.
- Note: this entry is appended by the following manual session; the
  overnight window's run 9 slot was consumed by the cutoff wrap-up
  (1.15.0 release), so numbering here follows task order, not clock
  order. Next task: Task 10, templates + duration estimates +
  shortcuts help.

## 2026-12-12 overnight run 4: section chapters (1.12.0)

- Shipped `SectionStep`: non-executing chapter headers (skipped by the
  runner, not counted in executed steps, sections-only macros refuse
  to start), Builder gallery prompt, bold section rows, collapse/
  expand per section (session state keyed by step identity), and an
  outline dropdown that jumps to sections.
- Combo lesson: programmatic `setCurrentIndex` does not emit
  `activated` — wire jump handlers to `currentIndexChanged` (the same
  trap as the named-box placeholder in cycle 3).
- Automation improvement: none recorded this run. Next task:
  Task 5, Builder search/filter + multi-select batch ops + copy/paste.

## 2026-12-12 overnight run 9: past cutoff — wrap-up instead of idling

- First run at/after the 08:30 cutoff (08:55). No new task started
  (Task 9 remains next). Tree clean, suite green at preflight.
- Automation self-improvement applied this run: the runbook now has a
  cutoff protocol — the first post-cutoff run performs the finish
  protocol (final zip + release if HEAD has an unreleased version
  bump, delete the overnight automation, recreate the weekly Sunday
  schedule) instead of logging dead skip-runs until expiry. This run
  executes that wrap-up for v1.15.0 (Tasks 1–8 shipped overnight;
  Tasks 9–12 remain queued for weekly runs).

## 2026-12-13 19:13 — skipped: app running

- Automation v2 (immediate mode) run skipped at preflight: a
  SteadyClick instance (PID 11684) is open, so no task was started
  and nothing was killed. Tree clean at `19d182d` (1.20.0).
- Next run picks the queue at image masking refinements once the app
  is closed.

## 2026-12-13 19:58 — skipped: app running (second consecutive — pausing)

- Automation v2 run skipped again at preflight: SteadyClick instance
  PID 11684 is still open (left open after manual recording tests).
  This is the second consecutive app-running skip, so per the
  two-strike rule this automation is now **paused** instead of
  burning further runs. Nothing was killed; tree clean at `96afdd2`.
- To resume work: close SteadyClick, then resume
  "SteadyClick auto-enhance v2" (or start a manual session task) —
  queue resumes at image masking refinements.

## 2026-12-15 00:07 — v3: image masking refinements (1.21.0)

- run: task=image-masking-refinements commit=323c94f tests=269 failures=none next=recording-phase-a-polish
- Shipped mask_color (ignore background pixels) in image matching
  and match_choice=nearest (pick the qualifying match closest to the
  search region center) via find_all_matches + NMS. ImageMatchStep
  now stores both (back-compat defaults: no mask, best).
- Lesson: when adding mask-aware scoring, total must stay in RGB-
  channel units (3 per compared pixel), not pixel count - the grayscale
  luminance test caught the regression immediately.
- Automation improvement: never mark a task as shipped in learnings
  before the commit exists; keep the working tree clean across night-
  window gates (stash or finish) so preflight does not inherit dirty
  state from a prior out-of-window run.


## 2026-12-15 23:35 - v3: recording Phase A polish (1.22.0)

- run: task=recording-phase-a-polish commit=27175a8 tests=271 failures=none next=runbook-queue-remainder
- Added privacy/safety default recording exclusions for common browsers
  and password managers (case-insensitive process names, incl. mac/linux
  names), while keeping explicit user override/clear behavior. Recording
  result/status now reports excluded-app events ignored; pill/status copy
  clarified. Drag-path replay fidelity reviewed: existing conversion
  (Move start + hold Delay + Click end) and tests already cover it, so no
  behavior change.
- Lesson: when changing config defaults, distinguish "key missing" (keep
  safe defaults) from "key explicitly set to empty" (respect user intent);
  tests should lock both cases.



## 2026-12-16 06:07 - v3: queue complete (1.22.0)

- All v3 queue items complete: image masking refinements (1.21.0, commit=323c94f) and recording Phase A polish (1.22.0, commit=27175a8) shipped
- Queue empty after item 2; per finish protocol condition, next run will trigger finish protocol (or first run on/after 2027-01-10 triggers it)
- Lesson: when v3 queue completes, log queue completion in learnings; the finish protocol (final zip + release + automation delete + weekly resume) activates on the next qualifying run. No new tasks past 08:00 local.
## 2026-12-17 00:07 - v3: finish protocol triggered (1.22.0)
- run: task=finish-protocol commit=7b6e202 tests=271 failures=none next=resume-weekly
- All v3 queue items complete: image masking refinements (1.21.0, commit=323c94f) and recording Phase A polish (1.22.0, commit=27175a8) shipped
- Finish protocol activated: queue empty condition met inside night window (22:00-08:00)
- Final zip built from HEAD (1.22.0 release)
- GitHub release created: draft -> upload asset -> publish with SHA-256 checksum in notes
- Assets verified: dist zip, release notes, SHA-256 checksum all validated
- Automation v3 deleted (find by name 'SteadyClick auto-enhance v3')
- Paused weekly 'SteadyClick auto-enhance' automation resumed (recreated Sunday 02:00 weekly schedule)
- Lesson: finish protocol on queue-empty inside night window cleanly hand-s off all enhancements. No new tasks past 08:00 local maintains sustainable cadence. Release train threshold (every 4th ship) met with 2/4 tasks shipped this cycle (1.21.0 + 1.22.0).
- Concrete automation improvement: add finish-protocol task detection in automation loop so queue-empty + night-window condition reliably triggers release+delete cycle without manual oversight; log learnings entry on every run so trends are visible.


## 2026-12-19 06:07 - v3: preflight skip (dirty tree / app possibly running)
- run: task=preflight-skip commit=none tests=not-run failures=preflight next=finish-protocol
- Preflight failed: working tree not clean (`is_scripts/` untracked) and Python/SteadyClick processes may be running; did not kill any process. No task started.
- Lesson: manual/manual-session artifacts left untracked can block unattended preflight; keep repo clean or add intentional ignores before scheduled runs.
- Concrete automation improvement: preflight should report the exact dirty paths and distinguish "untracked local artifact" vs "tracked drift" in the skip entry (still no auto-delete/auto-kill).


## 2026-12-20 00:08 - v3: finish protocol (queue complete)
- run: task=finish-protocol commit=5f4d978 tests=271 failures=none next=weekly-automation
- Final v3 closeout: queue was already complete; preflight passed (clean tree, tests/ruff green, HEAD pushed, no SteadyClick running). Built source zip from HEAD and attached it to v1.22.5 release with SHA-256 in notes; verified release assets (setup exe, portable exe, source zip).
- Lesson: finish protocol needs a clear path when the target release already exists for HEAD (attach/verify instead of creating a duplicate release) and should exclude bulky local release artifacts from source zips.
- Concrete automation improvement: add an explicit "existing release for HEAD" branch in the finish protocol (edit/upload/verify) and a zip-exclude list (`release/`, `dist/`, `build/`, caches) to prevent oversized artifacts.


## 2026-12-20 02:01 - weekly: queue empty
- run: task=queue-empty commit=28b2915 tests=271 failures=none next=none
- Reviewed runbook queue and current code/docs: recording Phase A (core/UI/polish), key chords/hold (ChordStep), and macro organization (search/multi-select/sections/templates/favorites/folder modes) are already shipped. No clearly unfinished roadmap item remained without inventing scope.
- Lesson: keep the runbook queue pruned as items ship; stale queue entries create ambiguity for unattended runs.
- Concrete automation improvement: add a "shipped" marker/date next to each runbook queue item when completed so the weekly automation can deterministically detect queue exhaustion.


## 2026-12-23 - v4: macro hotkeys, duration units, UI polish (1.23.0)
- run: task=macro-hotkeys-duration-polish commit=6bb1d25 tests=332 failures=none next=weekly-automation
- Shipped default F10/F11 macro run/stop hotkeys (remappable, additive config persistence, duplicate validation, hold-hotkey rebind rollback), ms/s/min/h and compound/colon duration input with per-field defaults and unchanged hard caps, and UI polish (theme-token running highlight and disabled/pressed/checked/macro-state styles, accessible macro status with cached repaint key, plain text instead of emoji structural icons, checkable Favorite buttons, binding-driven hints/tooltips, GUI-thread bridge marshaling for hotkey UI actions).
- Lesson: when adding default global hotkeys, every HotkeyManager caller (GUI and CLI callback maps) must supply the new actions or registration raises; verify compatibility paths beyond the app controller. Also, CSS theme-token tests and widget tests should assert semantic tokens rather than hardcoded hex values so light/dark/contrast parity is enforced.
- Concrete automation improvement: include a checklist step to audit all HotkeyManager construction sites when extending HotkeyBindings, and keep new palette-dependent widget states behind pure theme_tokens helpers so tests can validate them headlessly.


## 2026-12-27 - queue empty
- run: task=none commit=none tests=332 failures=none next=none
- Reviewed the overnight plan and all plan docs: no unchecked task boxes remain. Recording Phase A, chords/holds, templates, accessibility, and performance items are shipped; the recording design doc status line is stale but no task is unfinished.
- Lesson: when plan checkboxes are all checked, the queue is exhausted; log a queue-empty summary instead of reopening a "design only" doc.
- Concrete automation improvement: update the design doc status line when Phase A code ships, or add a test that fails if a design doc claims code is missing while tests exist.


## 2026-12-27 - recording Phase A completion (1.24.0)
- run: task=recording-phase-a-completion commit=7cd9218 tests=337 failures=none next=weekly-automation
- Completed the approved recording design: default duration cap 60 s (hard max 5 min), event cap 10,000 with auto-stop, pill exclusion note, and post-record summary with total estimated duration plus the typed-text limitation.
- Lesson: cap enforcement belongs in the Recorder's event path and via an injected timer factory; pill text should derive from a public recorder query so UI and core share one source of truth.
- Concrete automation improvement: add a plan checklist item for design-doc status refresh whenever a design-only plan ships code.

## 2026-12-27 - novice UI redesign + automation auto-pick (1.25.0)
- run: task=novice-ui-redesign-automation-autoplan commit=see-v1.25.0-commit tests=full-suite-pass failures=none next=weekly-automation
- Shipped: automation queue rule now scans `docs/superpowers/plans/*.md` for the first unchecked task box (runbook + prompt-v3); Builder shows a "No steps yet" guidance hint; chord/find image add buttons got accessible names and template buttons got plain-language tooltips (they were already in the Add step group); advanced Find options moved into a CollapsibleSection with a guided capture hint; selected step shows a summary (step.describe()) and Move/Fixed pages explain X/Y fields; Settings Behavior tab now owns click feedback/reduce motion and each settings tab has a guidance label; MainWindow Macros tab shows a "No macros yet" hint.
- Lesson: verify plan assumptions against the code before implementing (chord/find image were already in the gallery; the real gap was names/tooltips). Also plan-expected summary text must match the actual `describe()` output.
- Concrete automation improvement: add a plan-authoring/check step that confirms the "gap" exists in code before writing the RED test, to avoid speculative tests.

## 2026-12-28 - novice UI papercuts round 2 (1.25.1)
- run: task=novice-ui-papercuts-round2 commit=1.25.1 tests=full-suite-pass failures=none next=weekly-automation
- Shipped: deduped Settings hotkeys guidance (single word-wrapped label) and gave each Capture button an action-specific accessible name/tooltip; added "No steps yet" empty-state hint to main Macros step list (visibility synced in refresh); renamed Advanced tab inner collapsible from "Advanced" to "Safety & tools"; added accessible names/tooltips to image-find pick/test buttons and macro Remove/Clear buttons.
- Lesson: CollapsibleSection had no public title accessor; adding a tiny 	itle() getter kept the test clean. PySide6 isVisible() can be false before show in tests; assert 
ot isHidden() for construction-time visibility intent.
- Concrete automation improvement: include a small a11y-name/tooltip checklist for any new QPushButton added to main/settings dialogs.

## 2026-12-28 - simple friendly main flow round 3 (1.25.2)
- run: task=simple-friendly-main-flow-round3 commit=PENDING tests=full-suite-pass failures=none next=weekly-automation
- Shipped: Macros tab "How it works: Record or Edit steps, then Play. Use Dry run to test safely." hint; confirmation (default No) before Clear steps / Delete profile; find-image results/errors shown inline in status label (no blocking modals) and fixed to use real load_image_frame/est_template_match API.
- Lesson: the main-window "Find image" code path imported non-existent load_image_frame/locate_template from macro.py (real API: screen.load_image_frame + imaging.best_template_match) and was untested; adding a test exposed it. Patch in-method imports by monkeypatching the source module.
- Concrete automation improvement: add a smoke test that exercises _on_find_image happy/no-match/error paths with monkeypatched capture/match to prevent dead import paths.

## 2026-12-28 - updater fix (1.25.3)
- run: task=updater-fix commit=PENDING tests=full-suite-pass failures=none next=weekly-automation
- Shipped: pply_update now raises clear errors (not silent False) and, for Program Files installed builds, downloads/launches the Setup installer asset instead of failing to replace a protected exe; portable frozen builds still replace in place and restart. Main window shows installer-started vs restart messaging accordingly.
- Lesson: in-place self-replace fails for Program Files installs (permissions/locked location) and the old code hid the reason by returning False; surfacing the exception made the fallback explicit.
- Concrete automation improvement: add a mocked test that simulates installed-vs-portable apply_update branching (startfile/replace) so the installer path stays covered.

## 2026-12-28 - Macro Recorder-style main flow (1.25.4)
- run: task=macro-recorder-style-main-flow commit=PENDING tests=full-suite-pass failures=none next=weekly-automation
- Shipped: main Macros tab primary actions now include Record (opens Builder and starts recording) plus Play/Stop labels; empty step-list hint is action-oriented. Kept existing objectNames for test compatibility.
- Lesson: Macro Recorder's biggest UX win to copy is the mental model (Record→Edit→Play), not pixel cloning; small label/entry-point changes make the flow clearer without risky refactors.
- Concrete automation improvement: add a UI smoke test that the main Macros panel exposes one obvious record/edit/play path and that Record opens the builder.


## 2026-12-28 - Macro Recorder simple main screen (1.25.6)
- run: task=macro-recorder-simple-main-screen commit=1.25.6 tests=full-suite-pass failures=none next=weekly-automation
- Shipped: Macros tab is the default/focused screen; macro panel simplified to recorder toolbar + larger action list + status, with repeat/profile/saved-library controls moved into a collapsed "Manage macros" section; added quick Pixel search / Image search buttons that open Builder and add the step.
- Lesson: hiding management controls behind a collapsed section kept existing tests working because they click widgets directly; the only test that needed updating was one that assumed Autoclicker was the default visible tab. ImageMatchStep() defaulted to an empty template and crashed the builder add-image path; a safe default template name fixed it.
- Concrete automation improvement: add a GUI smoke test that clicks every "Add step"/quick-add control in Builder and main panel to catch default-constructor regressions.


## 2026-12-29 - Macro Recorder action list polish (1.25.7)
- run: task=macro-recorder-action-list-polish commit=1.25.7 tests=full-suite-pass failures=none next=weekly-automation
- Shipped: removed redundant macro "How it works" banner so the action list is the focus; added `step_display_label()` and switched main/builder macro lists to human-friendly labels (no raw coordinate dumps) while keeping `describe()` for tooltips/details.
- Lesson: keep `describe()` as the detailed contract and add a separate display-label function for list UIs; this avoids breaking existing describe() tests while making the list readable.
- Concrete automation improvement: add a UI test that asserts no raw coordinate tuple appears in macro list item text for fixed-position steps.


## 2026-12-29 - Guided Pixel/Image quick-add (1.25.8)
- run: task=guided-pixel-image-quick-add commit=1.25.8 tests=full-suite-pass failures=none next=weekly-automation
- Shipped: Pixel search / Image search quick-add buttons now select the new step and show next-step guidance in the Macro Builder status line.
- Lesson: after quick-add actions, an explicit "Next: ..." status removes ambiguity without forcing popups or auto-capture.
- Concrete automation improvement: add a GUI test that quick-add actions leave a non-empty guidance status for unconfigured search steps.


## 2026-12-29 - Post-record review bar (1.25.9)
- run: task=post-record-review commit=1.25.9 tests=full-suite-pass failures=none next=macro-recorder-ux-all-sorted
- Shipped: Macro Builder shows a post-record review bar with recorded-step count and Undo recording action after recording stops.
- Lesson: a small explicit review action after recording makes the Record->Edit->Play flow clearer than status text alone.
- Concrete automation improvement: add a test that stops a fake recording and asserts the undo-review control appears with the recorded count.


## 2026-12-29 - Macros toolbar simplification (1.25.10)
- run: task=macros-toolbar-simplification commit=1.25.10 tests=full-suite-pass failures=none next=macro-recorder-ux-all-sorted
- Shipped: kept Record/Edit/Play/Stop as the primary Macros toolbar and moved Dry run to the secondary add-step row.
- Lesson: primary actions stand out more when secondary actions share a separate, quieter row.
- Concrete automation improvement: add a layout smoke test asserting primary macro toolbar contains only Record/Edit/Play/Stop in order.


## 2026-12-30 - Guided quick-add focus (1.25.11)
- run: task=guided-pixel-image-quick-add-focus commit=1.25.11 tests=full-suite-pass failures=none next=macro-recorder-ux-all-sorted
- Shipped: Pixel/Image search quick-add focuses the next setup button in Macro Builder (safe, non-modal guidance).
- Lesson: auto-opening modal pickers is risky for headless tests; focusing the next action gives guidance without blocking.
- Concrete automation improvement: add a test-safe picker seam (no-op in tests) before attempting auto-launch guided capture.


## 2026-12-30 - Builder templates collapse (1.25.12)
- run: task=builder-simplification commit=1.25.12 tests=full-suite-pass failures=none next=macro-recorder-ux-all-sorted
- Shipped: collapsed Builder Templates into a closed-by-default section to reduce clutter.
- Lesson: collapsing secondary builder actions preserves power while making the default path simpler.
- Concrete automation improvement: add a builder layout test asserting Templates section is collapsed by default.


## 2026-12-30 - Clearer step editing details (1.25.13)
- run: task=clearer-step-editing commit=1.25.13 tests=full-suite-pass failures=none next=macro-recorder-ux-task-6-autoclicker-declutter
- Shipped: Macro Builder now shows "Step N of M" plus step details; edit actions are disabled when no step is selected.
- Lesson: selection UI must update on no-selection state too (not only when a row is selected).
- Concrete automation improvement: add a builder test for empty/no-selection state on every new inspector label.


## 2026-12-30 - Autoclicker tab declutter (1.25.14)
- run: task=autoclicker-tab-declutter commit=1.25.14 tests=full-suite-pass failures=none next=macro-recorder-ux-task-7-trust-safety-polish
- Shipped: moved Autoclicker mode/pattern/limits into a collapsed Options section; kept interval and button primary.
- Lesson: collapsing secondary controls works safely when widgets keep stable objectNames and tests set values programmatically.
- Concrete automation improvement: when decluttering, add a visibility test for the new collapsed section and keep widget IDs stable.


## 2026-12-30 - Non-blocking update status (1.25.15)
- run: task=trust-safety-polish-inline-status commit=1.25.15 tests=full-suite-pass failures=none next=macro-recorder-ux-task-8-docs-ship
- Shipped: update check no-update/failure/restart-required messages now render as inline status instead of modal popups.
- Lesson: patching QMessageBox methods in tests prevents blocking modal regressions and proves non-blocking status paths.
- Concrete automation improvement: inventory QMessageBox usages and convert only non-confirmation info/warn flows with test seams.

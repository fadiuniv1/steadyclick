# Changelog

## 1.25.15

- **Non-blocking update status:** update check results/errors show as
  inline status text instead of modal info/warning popups where safe.

## 1.25.14

- **Decluttered Autoclicker tab:** interval/button stay primary while
  mode, pattern, and limits are grouped in a collapsed Options section.

## 1.25.13

- **Clearer step editing:** Macro Builder shows selected step position
  (Step N of M) and step details, with edit actions disabled when no
  step is selected.

## 1.25.12

- **Simpler Builder:** templates moved into a collapsed section to
  reduce clutter while keeping actions available.

## 1.25.11

- **Guided quick-add focus:** Pixel/Image search quick-add now focuses
  the next setup action in the Macro Builder.

## 1.25.10

- **Simpler Macros toolbar:** Record/Edit/Play/Stop stay primary; Dry run
  and quick-add actions sit on a secondary row.

## 1.25.9

- **Post-record review:** after recording stops, Macro Builder shows a
  review bar with recorded-step count and an Undo recording action.

## 1.25.8

- **Guided Pixel/Image search quick-add:** quick-add buttons now select
  the new step and show clear next-step guidance in the Macro Builder.

## 1.25.7

- **Cleaner macro action list:** removed redundant banner, kept the
  step list as the main focus.
- **Human-friendly step labels:** macro lists show simple action labels
  (no raw coordinate dumps); full details remain in tooltips/describe.

## 1.25.6

- **Simpler Macro Recorder-style main screen:** Macros is now the default
  screen, focused on Record/Edit/Play/Stop and a larger action list.
- **Decluttered macro panel:** repeat/profile/save/load and saved-macro
  library moved into a collapsed "Manage macros" section.
- **Quick Pixel/Image search:** main macro screen has Pixel search and
  Image search quick-add buttons; image-search step creation now has a
  safe default template name.

## 1.25.5

- **Macro Recorder-style UI pass:** Macros tab uses a single recorder
  toolbar (**Record / Edit / Play / Stop**, with Dry run secondary),
  shorter labels, and action-oriented empty states.

## 1.25.4

- **Macro Recorder-style main flow:** Macros tab now exposes primary
  **Record / Edit / Play / Stop** actions (Record opens the Builder and
  starts recording). The step list empty hint is action-oriented ("Press
  Record, or Edit to add steps manually.").

## 1.25.3

- **Update fix:** in-place auto-update now surfaces real errors and, for
  Program Files (installed) builds, downloads/launches the Setup
  installer instead of failing to replace a protected exe (then asks you
  to finish the installer and reopen). Portable frozen builds still
  update in place and restart.

## 1.25.2

- **Simple & friendly main flow (round 3):** Macros tab shows a "How it
  works: Record or Edit steps, then Play" hint; clearing steps or
  deleting a saved profile now asks for confirmation (default No);
  "Find image on screen" reports no-match/success/errors inline in the
  status label (no blocking modals) and uses the correct template-match
  API.

## 1.25.1

- **Novice UI papercuts (round 2):** removed duplicate hotkeys guidance
  in Settings and gave each Capture button an action-specific accessible
  name/tooltip; the main Macros step list now shows a "No steps yet"
  hint when empty; the Advanced tab's inner section is renamed to
  "Safety & tools" (no double "Advanced" label) and the image-find
  buttons now have accessible names/tooltips; macro step Remove/Clear
  buttons also have accessible names/tooltips.

## 1.25.0

- **Novice UI redesign:** the Builder shows a "No steps yet" guidance
  hint when a macro has no steps; chord and find image buttons carry
  plain-language accessible names, and template buttons describe
  their effect in tooltips; advanced Find options are collapsed
  behind a disclosure with a guided capture hint; the selected step
  shows a summary, and the Move/Fixed pages explain the X/Y fields;
  the Settings Behavior tab now groups click feedback and reduce
  motion, and each settings tab has a guidance label; the MainWindow
  macro library shows a "No macros yet" hint. The automation queue
  rule now scans plan docs for the first unchecked task box.

## 1.24.0

- **Recording Phase A completion:** recording now uses the design’s hard
  caps (default 60 s, hard max 5 min) and auto-stops at the event cap
  (10,000 raw events). The pill notes when an excluded app is in the
  foreground, and the post-record status reports the total estimated
  duration plus the plain typing limitation (typed text is not
  captured). The design doc status is updated to reflect the shipped
  behavior.

## 1.23.0

- **Macro run/stop hotkeys:** global `F10` runs the current macro and
  `F11` stops it. Both are remappable in Settings, persisted in
  `config.toml` (legacy configs default safely), collision-checked, and
  the hold hotkey rolls back if a toggle rebind fails. Stopping an idle
  macro is a no-op, running while running never restarts, and the `F12`
  emergency stop still halts clicking and macros. Hotkey callbacks
  marshal UI work onto the GUI thread through `SnapshotBridge`.
- **Human duration input:** duration fields accept minutes, seconds, and
  milliseconds via explicit units, compound values like `1 min 30 s`,
  colon `1:30`, and decimals. Bare numbers keep each field's unit
  (milliseconds for macro delays/holds, seconds for Stop after) and all
  hard caps are unchanged. Step descriptions and cumulative estimates
  format durations readably.
- **UI polish:** running-row highlight and disabled/pressed/checked and
  macro-status styles use semantic theme tokens across light, dark, and
  contrast themes. The macro status label exposes an accessible state
  property, buttons/cards/folder filters use plain text without emoji
  icons, Favorites is a checkable button, hotkey hints/tooltips follow
  bindings, and the 250 ms poll skips redundant status repaints.

## 1.22.0

- **Recording polish (Phase A):** recording now excludes common browsers
  and password managers by default (privacy/safety), while still letting
  you add or clear exclusions. The recording pill/status messaging is
  clearer, and recording results report how many events were ignored
  because an excluded app was in front. Drag recording fidelity reviewed
  (press point move + hold delay + release-point click) with no behavior
  change.
- Automation v3 queue item 2.


- **Image masking refinements:** image-template matching can ignore a
  chosen background/mask color (so transparent-style backgrounds don't
  block a match), and a new "nearest of many" choice picks the match
  closest to the search region center when several qualify. The
  `ImageMatchStep` stores `mask_color`/`match_choice` (backward compatible).
- Automation v3 queue item 1.

## 1.20.0

- **Macro recording (Phase A):** the Builder's Record button captures
  mouse clicks/drags and special keys behind a visible recording pill
  (Stop & review / Discard, F12 panics discard). Converted steps land
  in the editor for review — typed characters are never recorded.
  Per-app exclusions pause capture while an excluded app is in front.
- Automation v2 queue item 2.

## 1.19.0

- **Recording core (internal, no UI yet):** pure event→steps conversion
  in `core/recording.py` — clicks become fixed clicks, drags become
  move + delayed click, gaps become quantized delays, special keys
  become key steps. Printable character events are dropped by
  construction (typed text is never stored). The listener/recording
  UI follows in a later release.
- Automation v2 plan: `docs/superpowers/plans/2026-12-13-automation-v2-plan.md`.

## 1.18.1

- **Performance & packaging sweep:** 500-step Builder open/edit is now
  regression-tested; the PyInstaller spec excludes unused Qt modules
  (Network/Qml/Quick/WebEngine/Multimedia/Bluetooth/Sensors/SerialPort/
  Sql), trimming the dist folder from 112.1 MB to 110.4 MB. App import
  measured at ~0.55 s.
- Overnight plan Task 12 of 12.

## 1.18.0

- **Accessibility sweep:** every interactive control in the main
  window, Macro Builder, and Settings now has an accessible name
  (enforced by an automated widget-tree audit test); keyboard-only
  flows verified (spin-box arrows, Delete in the step list); layout
  reviewed at 150% text scale in the minimum window — content scrolls,
  sticky actions stay fully readable.
- Overnight plan Task 11 of 12.

## 1.17.0

- **Builder templates:** one-click preset sequences (Click ×3,
  Wait → find + click, Repeat fixed ×10) inserted as a single
  undoable edit.
- **Duration estimates:** each step row shows cumulative estimated
  time (`+250 ms`, `+1.0 s`, or `…` once a find/image step makes the
  remainder unknown).
- **Shortcuts:** Ctrl+D duplicate, Delete, Ctrl+Z/Y — documented via
  the Builder's `?` button.
- Overnight plan Task 10 of 12.

## 1.16.0

- **Key chords + hold steps:** new Chord step presses a combination
  (e.g. Ctrl+Shift+Q) and can hold it for a set duration before
  releasing. Releases always happen on stop/panic/error; dry-run
  suppresses chords entirely. Builder gallery and key inspector gain
  the chord controls.
- Overnight plan Task 9 of 12.

## 1.15.0

- **Image matching phase 2:** multi-scale search (75% / 100% / 150%
  template sizes) and an optional grayscale mode for image steps.
  Test scan reports the winning scale. Existing profiles without the
  new keys load as single-scale color matching.
- Solid-color templates score identically at every scale; use
  patterned templates (the picker captures real crops) when scale
  discrimination matters.
- Overnight plan Task 7 of 12.

## 1.14.0

- **Library organization:** saved macros gain folders, favorites
  (★ on each card), and recency — filter the Macros-tab grid by
  folder, favorites, or most-recent, and search by name. Loading or
  running a named macro updates its recency. Metadata lives additively
  in `macros.json`; older files migrate losslessly.
- Overnight plan Task 6 of 12.

## 1.13.0

- **Builder search/filter:** find steps by text or type; search results
  override section collapsing so matches inside closed chapters show.
- **Multi-select batch ops:** Ctrl/Shift-select steps to duplicate,
  delete, or move them as a block (selection follows the block).
- **Copy/paste steps** between macros via a shared internal clipboard.
- Overnight plan Task 5 of 12.

## 1.12.0

- **Macro sections:** add 📁 Section headers to organize long macros
  into chapters. Sections never execute (and don't count as steps),
  can be collapsed/expanded in the Builder, and are jumpable via the
  outline dropdown. Adding/removing sections is undoable like any
  other edit.
- Overnight plan Task 4 of 12.

## 1.11.0

- **Tabbed Settings:** Hotkeys / Appearance / Behavior tabs keep the
  dialog short; validation and reset work across tabs unchanged.
- **Persisted window geometry:** size and position are saved with your
  settings and restored on launch, clamped to the window minimums and
  to screens that are actually connected (off-screen restores fall
  back to defaults).
- Overnight plan Task 3 of 12.

## 1.10.0

- **Click feedback pulse:** an optional ring drawn where clicks land
  (Settings → Appearance; honors Reduce motion).
- **Trial runs:** "Test: 5 clicks" and "Test: 10 s" in Advanced run a
  bounded trial and restore your previous limit fields afterwards,
  with a sandbox pad counting clicks from the current run.
- Overnight plan Task 2 of 12.

## 1.9.0

- **Hold-to-repeat click mode:** hold the toggle hotkey (default F6) to
  click only while held; releasing stops instantly. Available in the
  Mode combo and CLI (`--mode hold`). Panic still wins mid-hold, and
  existing limits still apply.
- Overnight plan Task 1 of 12
  (`docs/superpowers/plans/2026-12-12-overnight-enhancement-plan.md`).

## 1.8.1

- **Critical coordinate fix:** on scaled displays (e.g. 125%), moves
  from fixed clicks, find-color, and image matching landed scaled
  toward the origin (e.g. −90/−74 px error at 125%) because logical
  Qt coordinates were passed to Windows as physical pixels. Mouse
  adapters now convert logical↔physical per-screen (DPI-aware), so
  `mouse.move`/`position` consistently use logical coordinates
  everywhere (picker, capture, spins, clicks).

## 1.8.0

- **Image picker (template matching):** in the Builder, switch a
  find step to *Image template* mode, Pick image over an object, and
  the macro clicks that image wherever it appears in its scan box.
  Similarity threshold, click-point choice (center / top-left / custom
  offset), and skip-or-stop on miss. Test scan draws the best-match
  rectangle and score without clicking. Templates are stored as small
  PNGs in a local per-user `templates/` folder (never synced/logged);
  the screenshot itself is never saved.
- The find inspector now scrolls instead of compressing, so color and
  image controls never overlap in the Builder.
- Plan: `docs/superpowers/plans/2026-12-11-macro-builder-popup-plan.md`
  (image-picker sketch) and the runbook roadmap.

## 1.7.1

- Builder edits are now incremental: inspector changes update only the
  edited row instead of rebuilding the whole step list, so long macros
  stay responsive while editing.
- Builder undo/redo (buttons + Ctrl+Z/Y) for structural edits and
  inspector changes, with a 50-step history.
- The running macro step is highlighted by row background instead of
  selection, so live highlighting never fights what the user selected.
- Accessibility: names for the interval −/+ buttons, palette swatches,
  and the find-color canvas; symbol buttons use a font with guaranteed
  glyphs.
- Audit fixes: guard font registration when no GUI app exists (was able
  to crash headless callers), and correct `QShortcut` import (QtGui).

## 1.7.0

- **Tabbed interface:** Autoclicker | Macros | Advanced. The main window
  stays small and autoclick-focused (sticky Start/Stop-now bar on every
  tab); macro editing lives in the Macro Builder popup.
- **Saved-macros grid:** saved profiles appear as cards (name, step
  count, loops) with one-click Load/Delete on the Macros tab.
- Scroll-area surfaces now follow the theme canvas in all tabs.
- Plan: `docs/superpowers/plans/2026-12-11-fonts-gui-clicks-macros-enhancement-plan.md`
  (Release 1.7.0 portion; sections/folders/undo remain planned).

## 1.6.0

- **Smaller, autoclick-first window:** opens at 560×600 (minimum
  480×420) with a sticky header and sticky Start / Stop now bar that stay
  visible while scrolling. Macros live in their own collapsible section;
  full editing stays in the Macro Builder popup.
- **Readable typography:** Atkinson Hyperlegible is now bundled (OFL),
  with text-size (85–150%), density (Comfortable/Compact), font choice,
  and a high-contrast theme in Settings → Appearance.
- **Click modes & patterns:** Toggle, Burst N, and Timed modes, plus
  Steady / Ramp-up / Ramp-down / Pulse interval patterns (CLI:
  `--mode`, `--pattern`, `--pattern-end`). All hard caps unchanged.
- Plan: `docs/superpowers/plans/2026-12-11-fonts-gui-clicks-macros-enhancement-plan.md`
  (Release 1.6.0 portion; macro organization follows in 1.7.0).

## 1.5.0

- **Macro Builder popup:** the cramped inline macro rows are replaced by
  an "Edit macro…" dialog — icon step list (drag, duplicate, delete),
  add-step gallery, and a contextual inspector per step type that applies
  edits live. The Advanced panel is now a compact summary (steps,
  profiles, Run/Dry-run/Stop).
- **Visual find-color editing:** screenshot thumbnail canvas with the
  object box and scan box drawn on it, click-to-add eyedropper colors,
  match marker from Test scan.
- **Named scan boxes:** save a scan region under a name in your local
  profile file and reuse it across find-color steps.
- **Dry run:** rehearses a macro (timers and color scans included)
  without clicking, pressing keys, or moving the mouse. The currently
  executing step is highlighted in the panel.
- Plan: `docs/superpowers/plans/2026-12-11-macro-builder-popup-plan.md`.

## 1.4.0

- **Find-color pixel finder:** capture an object's colors with Pick
  object, choose a scan box with Pick scan box (or the X/Y/W/H fields),
  set a tolerance, and the macro clicks the first matching pixel. No
  match means no click (skip the step, or stop the macro — your choice).
  Test scan reports the match location without clicking anything.
- Region picker overlay (drag a rectangle on screen; Esc cancels) and
  clickable palette swatches for removing unwanted colors.
- Edit-hotkeys shortcut next to the hotkey summary in Advanced.
- Screenshots are never saved, logged, or stored in profiles — only the
  extracted RGB palette is kept, locally in `macros.json`.
- Plan: `docs/superpowers/plans/2026-12-11-find-color-gui-enhancement-plan.md`.

## 1.3.0

- Fixed-position click steps: click at explicit X/Y coordinates (type
  them or use **From cursor**), with the currently selected mouse button.
  Profiles saved before this release still load as current-position clicks.
- Drag-and-drop reordering of macro steps (in addition to Move up/down).
- Enhancement + release plan recorded in
  `docs/superpowers/plans/2026-12-11-fixed-position-dnd-release-plan.md`.
  This cycle ran manually following `docs/automation/runbook.md`; the
  scheduled automation's first run is Sunday 2026-12-13 02:00.

## 1.2.0

- Macro step editing: move steps up/down, and edit the selected step in
  place (delay milliseconds, or click button from the mouse-button radios).
- Saved macro profiles: name and save a step list with its repeat count to
  a local per-user `macros.json`, then load or delete it later. Profiles
  are re-clamped on load, corrupt entries are skipped with a message, and
  loading never runs anything.
- Enhancement plan recorded in
  `docs/superpowers/plans/2026-12-11-macro-profiles-step-editing-plan.md`.

## 1.1.0

- Compact, responsive GUI: the window now opens at 600×660, shrinks to
  520×480, and scrolls instead of clipping controls at small sizes.
- Basic vs Advanced layout: everyday controls stay visible; jitter,
  target-focus guard, hotkey summary, safety notes, and macros live under
  an **Advanced** section that starts collapsed.
- Macro foundation: build a step list (click steps using the chosen mouse
  button, timed delay steps), set a repeat count (1–1000, hard-capped),
  and run/stop it. The emergency stop (button, F12, tray) halts macros too.
  Macros never auto-start and stop on errors, limits, or panic.
- Enhancement plan recorded in
  `docs/superpowers/plans/2026-12-11-compact-gui-macro-expansion-plan.md`.

## 1.0.0

First release.

- GUI autoclicker: start/stop, always-visible emergency stop, status and
  run statistics.
- Adjustable interval (50 ms–5000 ms) via slider, spin box, presets, and
  hotkeys, with clicks-per-second readout.
- Left/right/middle button selection, applied live.
- Safety limits: optional time limit, click limit, timing jitter, and
  stop-when-target-loses-focus. Hard caps enforced in the core.
- Global hotkeys (remappable, conflict-checked): F6 toggle, F12 emergency
  stop, F7/F8 speed, F9 reset, Ctrl+Shift+Q quit.
- Settings dialog with hotkey capture, themes (system/light/dark),
  close-to-tray, and reset to defaults.
- System tray with start/stop, stop now, settings, quit.
- Per-user TOML settings with atomic saves and corrupt-file recovery.
- Single-instance guard; safe shutdown from every path.
- CLI mode sharing the same core (`steadyclick --cli ...`).
- PyInstaller spec for a Windows build. No telemetry, no network.


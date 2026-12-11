# Find-Color Pixel Finder + GUI Enhancement Plan (1.4.0)

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Add a pixel finder to macros — capture an object's colors into a palette, scan a user-selected screen box, and click the first matching pixel — while broadly polishing the macro GUI. Then publish GitHub Release v1.4.0 with a zip (superseding the deleted stuck v1.3.0 draft).

**Architecture:** Pure matching lives in `core/pixels.py` (frame data + first-match search + palette extraction) with injected fakes in tests. Screen capture sits behind a `ScreenCapture` protocol in `core/screen.py` (PySide6 `QScreen` production adapter, row-stride-correct RGB conversion, frame origin preserved for clipped/DPI regions). `FindColorStep` joins the existing macro step union; `MacroRunner` gains an injected screen (core stays Qt-free; app/window wire the Qt adapter). The panel gains pickers (drag-rectangle overlay), palette swatches, scan-region fields, tolerance, a Test-scan action that never clicks, and an Edit-hotkeys shortcut. Profiles serialize palette+region (no screenshots, ever).

**Tech Stack:** Python 3.11+, PySide6 (existing dependency; no new deps), pytest/pytest-qt, ruff, PyInstaller, `gh release`.

**Spec:** Approved design from the pixel-finder discussion (V1 color-palette matching; whole-object template matching is roadmap, not this release).

## Global Constraints

- A match clicks only inside the selected scan region; no match = no move, no click (`Skip` continues, `Stop` halts the macro with reason `pixel_not_found`).
- Panic/stop is re-checked after capture and immediately before move+click; a stale match can never click.
- Palette capped at 64 colors, de-duplicated with near-duplicate suppression; tolerance clamped 0–64; region w/h ≥ 1 and coords clamped 0–100000; empty palette/region rejected.
- Screenshots/palettes are never logged, never committed, never in profiles (palette RGB values only). `release/` added to `.gitignore`.
- Backward compatible profiles: all pre-1.4.0 step formats load unchanged.
- Existing hard caps (loops/duration), single worker thread, generation checks, and input release on every exit path remain.
- TDD per task; full suite + ruff green; synthetic frames in tests (no real screenshots except a controlled native smoke check against a synthetic colored window).

## Review Focus

1. **Wrong-pixel clicks:** first-match-in-reading-order is the documented V1 semantic; tolerance and palette editing must be visible so shared-color false positives are obvious to the user.
2. **Coordinate conversion:** frame origin + match offset, screen intersection, devicePixelRatio, and row stride must all be correct — a match must land on the pixel that was found.
3. **Stale-match race:** panic during capture must prevent the click even if a match was computed.
4. **Picker safety:** opening/cancelling a picker clicks nothing; Esc cancels; the overlay screenshot is discarded after selection.
5. **Release integrity:** deleted stuck v1.3.0 draft stays deleted; v1.4.0 tag points at the enhancement commit; zip asset attached and SHA-256 verified.

---

### Task 1: Pure pixel core (`core/pixels.py`)

**Files:**
- Create: `src/steadyclick/core/pixels.py`
- Test: `tests/test_pixels.py`

**Interfaces:**
- Produces: `RGB = tuple[int,int,int]`; `ScreenFrame(width, height, pixels, origin_x=0, origin_y=0)` (row-major, validated length); `find_matching_pixel(frame, palette, tolerance=0) -> tuple[int,int] | None` (first in reading order, per-channel tolerance); `extract_palette(frame, max_colors=64) -> tuple[RGB,...]` (frequency-ordered, near-duplicates suppressed); `clamp_tolerance(value)`, `clamp_rgb(value) -> RGB`

- [x] **Step 1: Write failing tests** — empty/blank frames, single + multi-color matches, tolerance boundaries (0, exact, over), invalid tolerance/RGB clamping, first-in-reading-order, palette cap + dedupe + frequency order, frame length validation.
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** the module (pure, stdlib only).
- [x] **Step 4: Run tests** — pixels + full suite pass.

### Task 2: Screen capture adapter (`core/screen.py`)

**Files:**
- Create: `src/steadyclick/core/screen.py`
- Modify: `src/steadyclick/core/mouse.py` (none expected)
- Test: `tests/test_screen.py` (fakes + conversion math)

**Interfaces:**
- Consumes: `ScreenFrame`, region tuples `(x, y, w, h)` in global logical coordinates
- Produces: `ScreenCapture` protocol `capture(region) -> ScreenFrame`; `QtScreenCapture` (QScreen grab, `Format_RGB888` conversion honoring `bytesPerLine`, intersection with screen geometry, `origin_x/y` set to the intersected rect, devicePixelRatio applied to grab rect); `clamp_region_to_screen(region, screen_rect) -> tuple | None` pure helper

- [x] **Step 1: Write failing tests** — protocol shape with `FakeScreen` (in `tests/fakes.py`); `clamp_region_to_screen` inside/partial/outside/empty cases; conversion helper `qimage_rows_to_pixels` against a synthetic QImage built in-test (known colors, padded stride) — no display screenshot needed.
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** adapter; lazy Qt imports inside the adapter class so core import stays light. Manual native smoke: synthetic colored window → capture its rect via `QtScreenCapture` → assert dominant color (scripted check, not a committed test).
- [x] **Step 4: Run tests** — screen + full suite pass.

### Task 3: `FindColorStep` + runner integration + serialization

**Files:**
- Modify: `src/steadyclick/core/macro.py`, `src/steadyclick/core/state.py` (`StopReason.PIXEL_NOT_FOUND` + label)
- Test: `tests/test_macro.py` (extend)

**Interfaces:**
- Consumes: `pixels.find_matching_pixel`, injected `screen` (new `MacroRunner` ctor param, default `None`)
- Produces: `FindColorStep(button=LEFT, region=(x,y,w,h), palette=((r,g,b),...), tolerance=0, on_not_found="skip")` with validation/clamps; serialization `{"type":"find_color","button":...,"region":{"x","y","width","height"},"palette":[[r,g,b],...],"tolerance":n,"on_not_found":"skip"|"stop"}`; runner: capture → stop-check → match → stop-check → move(origin+match) → click; `MacroRunner.capture_region(region)` + `find_color_match(...)` helpers for the panel's Test-scan (never clicks)

- [x] **Step 1: Write failing tests** — serialization round-trip + legacy profiles unaffected; empty palette / bad region / bad tolerance clamp-or-reject per spec; runner with `FakeScreen`: match clicks at origin+offset with selected button; no-match Skip continues to next step and clicks nothing; no-match Stop halts with `pixel_not_found`; capture exception → ERROR, no click, inputs released; panic during capture (fake screen that triggers panic mid-capture) → no click; missing screen adapter → ERROR not crash.
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** step + (de)serialization + runner execution + pending-stop-reason plumbing mirroring `LIMIT_DURATION`.
- [x] **Step 4: Run tests** — macro + profiles + full suite pass.

### Task 4: GUI — find-color controls, region picker, test scan, overall polish

**Files:**
- Create: `src/steadyclick/ui/region_picker.py`
- Modify: `src/steadyclick/ui/main_window.py`, `src/steadyclick/app.py` (wire `QtScreenCapture` into runner + window), `src/steadyclick/ui/theme.py` (swatch/list polish if needed)
- Test: `tests/test_main_window.py` (extend), `tests/test_region_picker.py`

**Interfaces:**
- Consumes: Tasks 1–3; `MacroRunner.capture_region/find_color_match`
- Produces: `RegionPickerDialog` (frameless overlay on the cursor's screen, Esc cancels, `result_region() -> tuple[int,int,int,int] | None`, pure `normalize_rect(a, b)` helper); panel widgets `macro_pick_object`, `macro_pick_scan`, `macro_find_x_spin`, `macro_find_y_spin`, `macro_find_w_spin`, `macro_find_h_spin`, `macro_tolerance_spin`, `macro_palette_row` (swatches; click removes), `macro_not_found_combo`, `macro_add_find_click`, `macro_test_scan`; selection loads a `FindColorStep`'s fields into the controls and Apply edit writes them back (palette from swatches when changed); `Edit hotkeys` button in Advanced emitting the existing `settings_requested` signal

- [x] **Step 1: Write failing tests** — normalize_rect quadrants/degenerate; picker defaults to no selection; Pick-object flow with a stubbed picker result fills palette + swatches and clicks nothing; Add find-color uses spins/tolerance/combo/radio; Test-scan reports match/no-match and clicks nothing; selecting a FindColorStep loads its fields and Apply updates region/tolerance only (palette preserved unless swatches changed); Edit hotkeys emits `settings_requested`.
- [x] **Step 2: Run tests, verify failure.**
- [x] **Step 3: Implement** picker + panel row + swatch widget + test-scan + selection/apply wiring; app passes `QtScreenCapture()` to the runner, window default runner creation likewise.
- [x] **Step 4: Run tests** — full suite pass; visual render (Advanced expanded, scrolled) confirms new row fits without overlap.

### Task 5: Docs, version 1.4.0, audit, commit, push

**Files:**
- Modify: `README.md`, `CHANGELOG.md`, `pyproject.toml`, `src/steadyclick/__init__.py`, `.gitignore` (`release/`), `docs/automation/learnings.md`

- [x] Bump 1.4.0 both places; README find-color section (palette semantics, first-match, tolerance, no-match behavior, privacy: screenshots never saved/logged); CHANGELOG entry.
- [x] Learnings entry: manual runbook cycle 2026-12-11 continued — queue item 2's remaining half (find-color) shipped as the pixel-finder V1; recording remains queue item 1.
- [x] Audit gate: secret/path greps, logging inventory (palette/screenshot data must not appear), `git ls-files` hygiene (no screenshots/zips/macros.json); stop if dirty.
- [x] Full pytest + ruff; commit `feat(macro): add find-color pixel finder and polish macro panel`; push; verify remote HEAD.

### Task 6: Release v1.4.0 zip on GitHub

**Files:**
- Create (untracked, gitignored): `release/SteadyClick-1.4.0-windows-x64.zip`

- [x] Fresh PyInstaller build; smoke-launch exe (title/responding), close it.
- [x] Zip `dist/SteadyClick/` with top folder `SteadyClick/`; compute SHA-256.
- [x] Confirm the stuck v1.3.0 draft is gone (`gh release view v1.3.0` errors / list empty).
- [x] `gh release create v1.4.0 <zip> --title "SteadyClick 1.4.0" --notes-file <notes>` (highlights, install steps, SmartScreen note, SHA-256). If the upload stalls >5 min with no asset appearing, stop the process, then `gh release upload v1.4.0 <zip>` against the draft and publish with `gh release edit v1.4.0 --draft=false`.
- [x] Verify `gh release view v1.4.0 --json tagName,isDraft,assets,url`; clean tree; relaunch installed 1.4.0 app.

## Out of scope

Whole-object template matching, wait-for-color steps, cluster-center clicking, live recording (queue item 1), multi-monitor picker compositing (picker covers the cursor's screen), code signing.

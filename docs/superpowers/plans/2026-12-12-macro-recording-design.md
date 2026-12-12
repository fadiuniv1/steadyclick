# Macro Recording — Design (not yet implemented)

**Status:** design only (overnight plan Task 8, 2026-12-12). No recording
code ships until a follow-up plan approves this design or a narrower one.

## Intent

Let a user demonstrate a short macro once — clicks, drags, waits, and a
few special keys — and keep it as ordinary macro steps they can inspect,
edit, and delete. Recording must never become a silent keylogger: what
is captured is visible, bounded, discardable, and stored only as the
step list the user reviews before saving.

## Approaches considered

| Approach | How | Tradeoffs |
|---|---|---|
| **A. pynput Listener capture (recommended)** | `pynput.mouse.Listener` + `keyboard.Listener` in a dedicated recorder thread, same library already used for clicks/hotkeys | Cross-platform, no new deps; event coordinates are physical pixels (must convert to logical via the 1.8.1 scaling helpers); global capture sees everything while recording — needs the safeguards below |
| B. Capture only inside SteadyClick's window | Record clicks on app surfaces only | Safest, but useless for macros that act on other apps — the main use case |
| C. OS accessibility/event-tap APIs | macOS CGEventTap, Windows WH_KEYBOARD_LL/MOUSE_LL hooks, Linux XInput2 | Most "native", but three platform implementations, higher permission/friction cost, antivirus heuristic risk — disproportionate for v1 |

## Recommended design (Approach A, phased)

### Phase A — mouse + special keys only (this design)

- **Explicit start:** a Record button in the Macro Builder. Starting
  shows a persistent recording pill (red dot, elapsed time, event count,
  **Discard** and **Stop & review** buttons) on top of other windows
  until recording ends. No recording without the pill visible.
- **Stop conditions:** Stop button, the panic hotkey (`F12`), pill
  Discard, a hard duration cap (default 60 s, hard max 5 min), or a
  hard event cap (10,000 raw events → auto-stop and offer review).
- **Captured:** mouse button presses/releases with positions, drag
  paths (simplified, see below), wheel events (converted to a delay +
  note step, not replayed verbatim), and **special keys only**:
  Escape, Tab, Enter, Backspace, Delete, arrows/Home/End/PageUp/PageDown,
  F1–F12, and modifier combinations *without* printable characters.
- **Never captured in Phase A:** printable character keystrokes. They
  are the text content of whatever the user types — passwords included.
  Users add `KeyStep`s manually afterwards. This is a deliberate product
  limit, stated in the recording UI ("Keyboard typing is not recorded").
- **Conversion to steps:** raw events exist only in memory. On Stop &
  review they convert to existing step types:
  - click → `ClickStep` at a fixed position (logical coords)
  - drag → `MoveStep` to drag start + `DelayStep` + fixed click at end
    (v1 does not replay paths; press/hold/release arrives with chords)
  - pauses ≥ 50 ms → `DelayStep` (quantized to 10 ms, capped 60 s)
  - special key/chord → `KeyStep`
  The converted list opens in the Builder for inspection/editing;
  nothing is saved or run until the user saves a profile explicitly.
  Discard destroys the raw buffer immediately.
- **Coordinates:** pynput events report physical pixels in a DPI-aware
  process. Convert with the same `physical_to_logical` helpers as the
  mouse adapters (per-screen scale at the event point) so recorded
  fixed clicks match what the picker/Test scan show on scaled displays.
- **Per-app exclusion:** before recording, the user can exclude the
  current foreground app (process name stored locally in config, never
  logged). While an excluded app is foreground, capture pauses and the
  pill says so. Exclusion is by process name only — no window content
  is ever read.
- **Review screen:** converted steps list with per-step delete, total
  estimated duration, and a plain warning listing what was *not*
  captured (typing). Save-as-profile or Discard — no third option.

### Phase B — printable keys (only with a separate approval)

If ever pursued: per-app allowlist (recording only works while an
allowlisted app is foreground), a per-session warning that typed text
*will* be stored in the profile, and conversion of character runs to
`KeyStep`s grouped as words. Default remains off; this design does not
approve building it.

## Safety & privacy rules (binding for any implementation)

1. Visible recording indicator for the entire capture; no background or
   autostart recording, ever.
2. Typed text is never stored in Phase A; raw event buffers are
   memory-only, capped, and destroyed on Discard/cancel/shutdown.
3. Nothing recorded is logged (no event dumps in logs), synced, or
   transmitted. Profiles store only converted steps (as today).
4. Panic (`F12`/Stop now) stops capture *and* offers Discard as the
   default action.
5. Excluded apps pause capture; password-manager/browser-process
   exclusions ship as sensible defaults users can extend.
6. Recording obeys all existing caps: converted macros still run under
   loop/duration/coordinate clamps; recording itself is duration- and
   event-capped.
7. Antivirus transparency: a README/About section explains recording
   uses the same input libraries as playback, captures only while the
   user explicitly records, and how to discard everything.

## What this design does not decide

- Exact drag simplification thresholds (test with real drags later).
- Whether wheel events become steps in Phase A or are dropped with a
  note in the review list (recommend dropped-with-note for v1).
- Multi-monitor event→logical mapping reuse of `_screen_scale_at`.

## Suggested implementation slice (when approved)

1. `core/recording.py`: pure conversion from raw event tuples to steps
   (quantization, drag simplification, special-key allowlist) — fully
   unit-tested with synthetic event streams, no OS listeners in tests.
2. `ui/recording.py`: listener lifecycle + pill widget, injected
   listener factory (fakes in tests, pynput in production).
3. Builder integration: Record button → review list → existing steps.
4. Docs + audit gate as usual; release notes must state the Phase A
   typing limitation plainly.

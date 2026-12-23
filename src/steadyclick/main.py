"""Entry point: GUI by default, a small CLI mode sharing the same core."""

from __future__ import annotations

import argparse
import signal
import sys
import time

from steadyclick import __version__
from steadyclick.update_check import handle_update_marker


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="steadyclick", description="SteadyClick — a safe desktop autoclicker."
    )
    parser.add_argument("--version", action="version", version=f"SteadyClick {__version__}")
    parser.add_argument(
        "--cli", action="store_true", help="Run in the terminal instead of opening the window."
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=100,
        help="Click interval in milliseconds (50–5000, default 100).",
    )
    parser.add_argument(
        "--button",
        choices=("left", "right", "middle"),
        default="left",
        help="Mouse button to click (default: left).",
    )
    parser.add_argument(
        "--max-clicks",
        type=int,
        default=1000,
        help="Stop after this many clicks (default: 1000, 0 = no limit).",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=60.0,
        help="Stop after this many seconds (default: 60, 0 = no limit).",
    )
    parser.add_argument(
        "--mode",
        choices=("toggle", "burst", "timed", "hold"),
        default="toggle",
        help="Click mode: toggle with F6, burst of --max-clicks, timed for "
        "--duration, or hold F6 to click only while held.",
    )
    parser.add_argument(
        "--pattern",
        choices=("steady", "ramp_up", "ramp_down", "pulse"),
        default="steady",
        help="Interval pattern over the run.",
    )
    parser.add_argument(
        "--pattern-end",
        type=int,
        default=None,
        help="Ending interval in ms for ramp patterns (defaults to --interval).",
    )
    parser.add_argument(
        "--no-hotkeys", action="store_true", help="CLI mode only: do not register global hotkeys."
    )
    return parser


def run_cli(args: argparse.Namespace) -> int:
    from steadyclick.core.clicker import Clicker, ClickerConfig
    from steadyclick.core.mouse import create_mouse
    from steadyclick.core.state import MouseButton

    config = ClickerConfig(
        interval_ms=args.interval,
        button=MouseButton.from_value(args.button),
        max_clicks=args.max_clicks or None,
        max_duration_ms=int(args.duration * 1000) if args.duration else None,
        mode=args.mode,
        pattern=args.pattern,
        pattern_end_ms=args.pattern_end,
    ).sanitized()

    clicker = Clicker(create_mouse())
    hotkeys = None
    hold_hotkey = None
    if not args.no_hotkeys:
        from steadyclick.core.hotkeys import HoldHotkey, HotkeyBindings, HotkeyManager

        hotkeys = HotkeyManager(
            HotkeyBindings(),
            {
                "toggle": lambda: clicker.toggle(config),
                "panic": clicker.panic_stop,
                "slower": lambda: clicker.adjust_interval(10),
                "faster": lambda: clicker.adjust_interval(-10),
                "reset": clicker.reset_interval,
                "quit": clicker.panic_stop,
                "macro_run": lambda: None,
                "macro_stop": lambda: None,
            },
        )
        errors = hotkeys.register()
        if errors:
            print("Warning: " + " ".join(errors), file=sys.stderr)
        if args.mode == "hold":
            hold_hotkey = HoldHotkey(
                HotkeyBindings().toggle,
                on_press=lambda: (
                    clicker.start(config) if not clicker.snapshot().is_running else None
                ),
                on_release=lambda: clicker.stop() if clicker.snapshot().is_running else None,
            )
            hold_errors = hold_hotkey.register()
            if hold_errors:
                print("Warning: " + " ".join(hold_errors), file=sys.stderr)

    def _signal_handler(_signum, _frame):
        clicker.panic_stop()

    signal.signal(signal.SIGINT, _signal_handler)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _signal_handler)

    if config.mode == "hold":
        print(
            f"SteadyClick CLI (hold): hold F6 to click every {config.interval_ms} ms "
            f"({config.button.value}); release to stop. F12 stops now, Ctrl+C exits.",
            flush=True,
        )
        try:
            while True:
                time.sleep(0.1)
        except KeyboardInterrupt:
            clicker.panic_stop()
    else:
        print(
            f"SteadyClick CLI: clicking every {config.interval_ms} ms "
            f"({config.button.value}). Press F6 to start/stop, F12 to stop now, "
            "Ctrl+C to exit.",
            flush=True,
        )
        clicker.start(config)
        try:
            while clicker.snapshot().is_running or clicker.snapshot().state.value == "error":
                time.sleep(0.1)
                if (
                    clicker.snapshot().state.value == "stopped"
                    and clicker.snapshot().clicks_this_run
                ):
                    break
                if clicker.snapshot().state.value == "error":
                    break
        except KeyboardInterrupt:
            clicker.panic_stop()
    try:
        pass
    finally:
        snap = clicker.snapshot()
        print(
            f"Stopped after {snap.clicks_this_run} clicks ({snap.last_stop_reason.value}).",
            flush=True,
        )
        if hold_hotkey is not None:
            hold_hotkey.unregister_all()
        if hotkeys is not None:
            hotkeys.unregister_all()
        clicker.shutdown()
    return 0


def main(argv: list[str] | None = None) -> int:
    # Handle update marker from a previous self-update (safe no-op in source runs).
    handle_update_marker()
    args = build_parser().parse_args(argv)
    if args.cli:
        return run_cli(args)
    from steadyclick.app import run_app

    return run_app(sys.argv[:1] if argv is None else [sys.argv[0], *argv])


if __name__ == "__main__":
    raise SystemExit(main())

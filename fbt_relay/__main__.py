"""Command line entry point: python -m fbt_relay <command>."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .bridge import DEFAULT_DRIVER_RATE, Bridge
from .calibrate import capture, solve_symmetry
from .config import config_path, load_config, save_config
from .openvr_source import OpenVrSource


def cmd_probe(args: argparse.Namespace) -> int:
    source = OpenVrSource()
    try:
        source.connect()
    except Exception as exc:  # noqa: BLE001 - report to the user
        print(f"SteamVR/OpenVR unavailable: {exc}")
        return 1
    try:
        devices = source.refresh_devices(force=True)
        if not devices:
            print("No devices with a known role found.")
            return 1
        print(f"{'idx':>3}  {'role':<12} {'controller_type':<28} serial")
        for d in devices:
            print(f"{d.index:>3}  {d.role:<12} {d.controller_type:<28} {d.serial}")
        poses = source.update_poses()
        print(f"\nvalid poses: {', '.join(sorted(poses)) or '-'}")
        for role, d in poses.items():
            print(f"  {role:<12} pos=({d.position[0]:+.3f}, {d.position[1]:+.3f}, {d.position[2]:+.3f})")
        return 0
    finally:
        source.disconnect()


def cmd_bridge(args: argparse.Namespace) -> int:
    rate = args.rate
    if rate is None:
        rate = 72.0 if args.source == "osc" else DEFAULT_DRIVER_RATE
    if args.source == "osc":
        from .osc_bridge import OscBridge

        OscBridge(listen_port=args.listen_port, host=args.host, rate=rate, sink=args.sink).run()
        return 0
    bridge = Bridge(rate=rate, host=args.host, sink=args.sink, takeover=args.takeover)
    bridge.run()
    return 0


def cmd_calibrate(args: argparse.Namespace) -> int:
    source = OpenVrSource()
    try:
        source.connect()
    except Exception as exc:  # noqa: BLE001
        print(f"SteamVR/OpenVR unavailable: {exc}")
        return 1
    try:
        print(f"Hold the T-pose for {args.seconds:.1f}s...")
        captured = capture(source, duration=args.seconds)
        if not captured:
            print("No trackers captured (are SlimeVR trackers visible in SteamVR?).")
            return 1
        profile = solve_symmetry(captured, name=args.profile)
        profile["avatar_id"] = args.avatar or ""
        profile["name"] = args.profile

        cfg = load_config()
        key = args.key or "default"
        cfg["profiles"][key] = profile
        if args.activate or key == "default":
            cfg["active"] = key
        save_config(cfg)

        print(f"Saved profile '{key}' -> {config_path()}")
        for role, off in profile["offsets"].items():
            pos = ", ".join(f"{v:+.3f}" for v in off["pos"])
            rot = ", ".join(f"{v:+.1f}" for v in off["rot"])
            print(f"  {role:<12} pos=({pos}) rot=({rot})")
        return 0
    finally:
        source.disconnect()


def cmd_test_index(args: argparse.Namespace) -> int:
    """Send a single static tracker to identify VRChat's OSC index mapping."""
    import time

    from .osc import OscSender, encode_message

    sender = OscSender(args.host, 9000)
    index = args.index
    pos = (args.x, args.y, args.z)
    print(f"Sending tracker {index} to {pos} for {args.seconds:.0f}s (Ctrl+C to stop)")
    end = time.monotonic() + args.seconds
    try:
        while time.monotonic() < end:
            sender.send(
                encode_message(f"/tracking/trackers/{index}/position", *pos),
                encode_message(f"/tracking/trackers/{index}/rotation", 0.0, 0.0, 0.0),
            )
            time.sleep(1.0 / 60.0)
    except KeyboardInterrupt:
        pass
    return 0


def cmd_app(args: argparse.Namespace) -> int:
    from .app import App

    App(listen_port=args.listen_port, rate=args.rate).run()
    return 0


def cmd_gui(args: argparse.Namespace) -> int:
    from .gui import Gui

    Gui(listen_port=args.listen_port, rate=args.rate).run()
    return 0


def cmd_config(args: argparse.Namespace) -> int:
    cfg = load_config()
    print(json.dumps(cfg, indent=2, ensure_ascii=False))
    print(f"\nfile: {config_path()}")
    return 0


def cmd_setup_autostart(args: argparse.Namespace) -> int:
    from .steamvr_setup import register_for_current_install

    register_for_current_install()
    return 0


def cmd_install_integration(args: argparse.Namespace) -> int:
    from .steamvr_setup import install_integration

    try:
        install_integration(quiet=args.quiet)
    except Exception as exc:  # noqa: BLE001 - report expected integration failures
        print(f"FBT Relay integration failed: {exc}")
        return 0 if args.best_effort else 1
    return 0


def cmd_remove_integration(args: argparse.Namespace) -> int:
    from .steamvr_setup import remove_integration

    try:
        remove_integration(quiet=args.quiet)
    except Exception as exc:  # noqa: BLE001 - report expected integration failures
        print(f"FBT Relay integration removal failed: {exc}")
        return 0 if args.best_effort else 1
    return 0


def cmd_uninstall(args: argparse.Namespace) -> int:
    from .uninstall import launch_uninstaller

    return launch_uninstaller()


def cmd_uninstall_worker(args: argparse.Namespace) -> int:
    from .uninstall import run_worker

    return run_worker(args.install_dir, args.cleanup)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="FBT Relay", description="VRChat full-body calibration helper")
    parser.add_argument("--version", action="version", version=f"FBT Relay v{__version__}")
    sub = parser.add_subparsers(dest="command")

    probe = sub.add_parser("probe", help="list SteamVR devices and their detected roles")
    probe.set_defaults(func=cmd_probe)

    bridge = sub.add_parser("bridge", help="run the tracker bridge")
    bridge.add_argument("--source", choices=["openvr", "osc"], default="openvr",
                        help="pose source: openvr (SteamVR devices) or osc (SlimeVR VRChat-OSC output)")
    bridge.add_argument("--sink", choices=["osc", "driver"], default="osc",
                        help="where to send poses: osc (VRChat) or driver (FBT Relay OpenVR driver pipe)")
    bridge.add_argument("--listen-port", type=int, default=9100, help="OSC source port for --source osc")
    bridge.add_argument(
        "--rate",
        type=float,
        default=None,
        help=f"send rate, Hz (default: {DEFAULT_DRIVER_RATE:.0f} for openvr, 72 for osc)",
    )
    bridge.add_argument("--host", default="127.0.0.1", help="OSC host (default 127.0.0.1)")
    bridge.add_argument(
        "--takeover",
        action="store_true",
        help="offsets are applied by the forked SlimeVR driver; keep proxies only for calibration",
    )
    bridge.set_defaults(func=cmd_bridge)

    cal = sub.add_parser("calibrate", help="capture a T-pose and compute symmetry offsets")
    cal.add_argument("--seconds", type=float, default=2.0, help="capture duration (default 2s)")
    cal.add_argument("--profile", default="Auto T-pose", help="profile name")
    cal.add_argument("--key", default="default", help="profile key in profiles.json")
    cal.add_argument("--avatar", default="", help="VRChat avatar id (avtr_...) to bind this profile to")
    cal.add_argument("--activate", action="store_true", help="make this profile active")
    cal.set_defaults(func=cmd_calibrate)

    cfg = sub.add_parser("config", help="show the current profiles file")
    cfg.set_defaults(func=cmd_config)

    app = sub.add_parser("app", help="run OSC bridge + SteamVR dashboard overlay")
    app.add_argument("--listen-port", type=int, default=9100)
    app.add_argument("--rate", type=float, default=72.0)
    app.set_defaults(func=cmd_app)

    gui = sub.add_parser("gui", help="desktop window: bridge + offset table + T-pose capture")
    gui.add_argument("--listen-port", type=int, default=9100)
    gui.add_argument("--rate", type=float, default=72.0)
    gui.set_defaults(func=cmd_gui)

    test = sub.add_parser("test-index", help="send one static tracker to identify VRChat's index mapping")
    test.add_argument("--index", type=int, default=3, help="OSC tracker index 1..8")
    test.add_argument("--seconds", type=float, default=30.0)
    test.add_argument("--x", type=float, default=0.0)
    test.add_argument("--y", type=float, default=1.6)
    test.add_argument("--z", type=float, default=-0.5)
    test.add_argument("--host", default="127.0.0.1")
    test.set_defaults(func=cmd_test_index)

    autostart = sub.add_parser(
        "setup-autostart",
        help="register FBT Relay as an auto-launched SteamVR startup application",
    )
    autostart.set_defaults(func=cmd_setup_autostart)

    integration = sub.add_parser(
        "install-integration",
        help="register this FBT Relay copy with the SteamVR driver and autostart",
    )
    integration.add_argument("--quiet", action="store_true", help=argparse.SUPPRESS)
    integration.add_argument("--best-effort", action="store_true", help=argparse.SUPPRESS)
    integration.set_defaults(func=cmd_install_integration)

    remove = sub.add_parser(
        "remove-integration",
        help="remove this FBT Relay copy's SteamVR driver and autostart registration",
    )
    remove.add_argument("--quiet", action="store_true", help=argparse.SUPPRESS)
    remove.add_argument("--best-effort", action="store_true", help=argparse.SUPPRESS)
    remove.set_defaults(func=cmd_remove_integration)

    uninstall = sub.add_parser("uninstall", help="uninstall FBT Relay")
    uninstall.add_argument("--quiet", action="store_true", help=argparse.SUPPRESS)
    uninstall.set_defaults(func=cmd_uninstall)

    uninstall_worker = sub.add_parser("uninstall-worker", help=argparse.SUPPRESS)
    uninstall_worker.add_argument("--install-dir", required=True, help=argparse.SUPPRESS)
    uninstall_worker.add_argument("--cleanup", default="", help=argparse.SUPPRESS)
    uninstall_worker.add_argument("--quiet", action="store_true", help=argparse.SUPPRESS)
    uninstall_worker.set_defaults(func=cmd_uninstall_worker)

    return parser


def main(argv=None) -> int:
    # Redirected stdout/stderr (the SteamVR supervisor writes child logs to
    # files) should receive each diagnostic line immediately, not at exit.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(line_buffering=True)
        except (AttributeError, OSError, ValueError):
            pass

    arguments = list(sys.argv[1:] if argv is None else argv)
    if not arguments:
        if getattr(sys, "frozen", False):
            try:
                from .steamvr_setup import integrate_portable_on_launch

                integrate_portable_on_launch()
            except Exception:  # noqa: BLE001 - portable GUI must still open
                pass
        # Double-clicking FBT_Relay.exe (or running ``python -m fbt_relay``
        # without arguments) opens the desktop application.
        arguments = ["gui"]
    if arguments[0].lower() == "autostart":
        # Hidden supervisor entry point used by the SteamVR startup manifest.
        from .autostart import main as run_supervisor

        run_supervisor()
        return 0
    parser = build_parser()
    args = parser.parse_args(arguments)
    if args.func is None:
        parser.print_help()
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

"""Hidden supervisor started by SteamVR for FBT Relay.

SteamVR launches this process as a startup overlay app.  It starts the
desktop window (if it is not already open), starts the bridge and keeps
the bridge alive while SteamVR is running.
"""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

import psutil


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


ROOT = (
    Path(sys.executable).resolve().parent
    if _is_frozen()
    else Path(__file__).resolve().parent.parent
)
LOG_DIR = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "vrcal"
BRIDGE_LOG = LOG_DIR / "bridge.log"
GUI_LOG = LOG_DIR / "gui.log"
AUTOSTART_LOG = LOG_DIR / "autostart.log"
BRIDGE_STATUS = LOG_DIR / "bridge_status.json"
BRIDGE_ARGS = ["bridge", "--source", "openvr", "--sink", "driver", "--listen-port", "9100", "--takeover"]
GUI_ARGS = ["gui"]
ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = "Local\\FBT_RELAY_AUTOSTART"
_MUTEX = None


def _logger() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("fbtrelay.autostart")
    if not logger.handlers:
        handler = logging.FileHandler(AUTOSTART_LOG, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def _pythonw() -> str:
    executable = Path(sys.executable)
    windowed = executable.with_name("pythonw.exe")
    return str(windowed if windowed.is_file() else executable)


def _app_command(*arguments: str) -> list[str]:
    """Build a command that starts this installation in the right interpreter."""
    if _is_frozen():
        return [str(Path(sys.executable).resolve()), *arguments]
    return [_pythonw(), "-u", "-m", "fbt_relay", *arguments]


def _acquire_single_instance() -> bool:
    global _MUTEX
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle:
        return False
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return False
    _MUTEX = handle
    return True


def _processes():
    for process in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            name = (process.info.get("name") or "").lower()
            argv = [str(part) for part in (process.info.get("cmdline") or [])]
            command = " ".join(argv).lower()
        except (psutil.Error, OSError):
            continue
        yield process, name, command, [part.lower() for part in argv]


def _is_own_exe(name: str) -> bool:
    return _is_frozen() and name == Path(sys.executable).name.lower()


def _find_bridge() -> list[psutil.Process]:
    found = []
    for process, name, command, argv in _processes():
        exe_bridge = _is_own_exe(name) and len(argv) > 1 and argv[1] == "bridge"
        legacy_bridge = name.startswith("python") and "fbt_relay bridge" in command
        if exe_bridge or legacy_bridge:
            found.append(process)
    return found


def _find_gui() -> list[psutil.Process]:
    found = []
    for process, name, command, argv in _processes():
        exe_gui = _is_own_exe(name) and (
            len(argv) <= 1 or (len(argv) > 1 and argv[1] == "gui")
        )
        legacy_gui = name.startswith("python") and "fbt_relay gui" in command
        if exe_gui or legacy_gui:
            found.append(process)
    return found


def _steamvr_running() -> bool:
    return any(name == "vrserver.exe" for _process, name, _command, _argv in _processes())


def _stop_bridge(logger: logging.Logger) -> None:
    processes = _find_bridge()
    if not processes:
        return
    logger.info("stopping bridge pid=%s", ", ".join(str(p.pid) for p in processes))
    for process in processes:
        try:
            process.terminate()
        except (psutil.Error, OSError):
            pass
    _gone, alive = psutil.wait_procs(processes, timeout=5)
    for process in alive:
        try:
            process.kill()
        except (psutil.Error, OSError):
            pass


def _start_bridge(logger: logging.Logger) -> subprocess.Popen:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment["VRCAL_AUTO_CONFIRM"] = "1"
    environment["VRCAL_TPOSE_MODE"] = "canonical"
    environment["PYTHONUNBUFFERED"] = "1"
    with open(BRIDGE_LOG, "a", encoding="utf-8", buffering=1) as log:
        log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} bridge starting ===\n")
        process = subprocess.Popen(
            _app_command(*BRIDGE_ARGS),
            cwd=str(ROOT),
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    logger.info("bridge started pid=%s", process.pid)
    return process


def _start_gui_if_needed(logger: logging.Logger) -> None:
    if _find_gui():
        return
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with open(GUI_LOG, "a", encoding="utf-8", buffering=1) as log:
        log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} gui starting ===\n")
        process = subprocess.Popen(
            _app_command(*GUI_ARGS),
            cwd=str(ROOT),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    logger.info("gui started pid=%s", process.pid)


def _status_age() -> float | None:
    try:
        return time.time() - BRIDGE_STATUS.stat().st_mtime
    except OSError:
        return None


def main() -> None:
    logger = _logger()
    if not _acquire_single_instance():
        logger.info("another FBT Relay supervisor is already running")
        return
    logger.info("supervisor starting")

    while not _steamvr_running():
        time.sleep(1.0)

    logger.info("SteamVR detected")
    _start_gui_if_needed(logger)
    _stop_bridge(logger)
    time.sleep(0.5)
    bridge_process = _start_bridge(logger)
    bridge_started = time.time()
    bridge_restart_at = 0.0
    vr_missing_since = None

    while True:
        vr_running = _steamvr_running()
        if vr_running:
            vr_missing_since = None
        else:
            if vr_missing_since is None:
                vr_missing_since = time.time()
            elif time.time() - vr_missing_since >= 6.0:
                logger.info("SteamVR exited; supervisor stopping")
                _stop_bridge(logger)
                return

        now = time.time()
        if not vr_running:
            time.sleep(2.0)
            continue

        if bridge_process.poll() is not None:
            if now >= bridge_restart_at:
                logger.warning("bridge is not running; starting it again")
                _stop_bridge(logger)
                bridge_process = _start_bridge(logger)
                bridge_started = now
                bridge_restart_at = now + 3.0
        else:
            age = _status_age()
            if now - bridge_started > 20.0 and (age is None or age > 20.0):
                if now >= bridge_restart_at:
                    logger.warning("bridge status is stale (age=%s); restarting", age)
                    _stop_bridge(logger)
                    bridge_process = _start_bridge(logger)
                    bridge_started = now
                    bridge_restart_at = now + 3.0

        time.sleep(2.0)

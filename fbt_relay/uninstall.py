"""Silent uninstaller for the installed FBT Relay build.

The uninstaller runs from a temporary copy of the executable so it can remove
the original installation directory.  It shows no windows of its own: uninstall
confirmation and progress are handled by Windows before this code is started.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil

APP_TITLE = "FBT Relay"
UNINSTALL_KEY = (
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    r"\{895C4370-68F7-4630-8914-609ACE54D38A}_is1"
)


def _log_path() -> Path:
    base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    return base / "vrcal" / "uninstall.log"


def _log(message: str) -> None:
    try:
        path = _log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as log:
            log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except OSError:
        pass


def launch_uninstaller() -> int:
    """Start a detached temporary worker that removes the installed app."""
    if not getattr(sys, "frozen", False):
        print("Uninstall is only available in the installed build.", file=sys.stderr)
        return 1

    install_dir = Path(sys.executable).resolve().parent
    worker = Path(tempfile.gettempdir()) / f"FBT_Relay-Uninstall-{os.getpid()}-{int(time.time())}.exe"
    try:
        shutil.copy2(sys.executable, worker)
        creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
        subprocess.Popen(
            [
                str(worker),
                "uninstall-worker",
                "--install-dir",
                str(install_dir),
                "--cleanup",
                str(worker),
                "--quiet",
            ],
            cwd=str(Path(tempfile.gettempdir())),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
            close_fds=True,
        )
    except Exception as exc:  # noqa: BLE001 - never show a dialog during uninstall
        try:
            worker.unlink()
        except OSError:
            pass
        _log(f"could not start uninstaller: {exc}")
        return 1
    return 0


def _known_folder(csidl: int, fallback: Path | None) -> Path | None:
    try:
        buffer = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buffer) == 0 and buffer.value:
            return Path(buffer.value)
    except Exception:  # noqa: BLE001 - fall back to the environment path
        pass
    return fallback


def _shortcut_paths() -> list[Path]:
    paths: list[Path] = []
    programs = _known_folder(
        0x0002,
        Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        if os.environ.get("APPDATA")
        else None,
    )
    if programs is not None:
        paths.append(programs / f"{APP_TITLE}.lnk")
    desktop = _known_folder(
        0x0010,
        Path(os.environ["USERPROFILE"]) / "Desktop" if os.environ.get("USERPROFILE") else None,
    )
    if desktop is not None:
        paths.append(desktop / f"{APP_TITLE}.lnk")
    return paths


def _terminate_install_processes(install_dir: Path) -> None:
    target = os.path.normcase(os.path.normpath(str(install_dir)))
    processes: list[psutil.Process] = []
    for process in psutil.process_iter(["pid", "exe"]):
        if process.pid == os.getpid():
            continue
        try:
            executable = process.info.get("exe")
        except (psutil.Error, OSError):
            continue
        if not executable:
            continue
        normalized = os.path.normcase(os.path.normpath(executable))
        if normalized == target or normalized.startswith(target + os.sep):
            processes.append(process)

    for process in processes:
        try:
            process.terminate()
        except (psutil.Error, OSError):
            pass
    if processes:
        _gone, alive = psutil.wait_procs(processes, timeout=5)
        for process in alive:
            try:
                process.kill()
            except (psutil.Error, OSError):
                pass
        psutil.wait_procs(alive, timeout=3)
    _log(f"stopped {len(processes)} installed process(es)")


def _remove_install_dir(install_dir: Path) -> bool:
    last_error: OSError | None = None
    for _attempt in range(6):
        if not install_dir.exists():
            return True
        try:
            shutil.rmtree(install_dir)
            return True
        except OSError as exc:
            last_error = exc
            time.sleep(0.5)
    _log(f"could not remove install directory {install_dir}: {last_error}")
    return False


def _delete_registry_tree(path: str, view: int) -> None:
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            path,
            0,
            winreg.KEY_READ | view,
        ) as key:
            subkeys: list[str] = []
            index = 0
            while True:
                try:
                    subkeys.append(winreg.EnumKey(key, index))
                except OSError:
                    break
                index += 1
    except FileNotFoundError:
        return
    for subkey in subkeys:
        _delete_registry_tree(f"{path}\\{subkey}", view)
    try:
        winreg.DeleteKeyEx(winreg.HKEY_CURRENT_USER, path, view, 0)
    except FileNotFoundError:
        pass


def _remove_uninstall_registry_key() -> bool:
    import winreg

    removed = False
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            _delete_registry_tree(UNINSTALL_KEY, view)
            removed = True
        except OSError as exc:
            _log(f"could not remove uninstall registry key (view={view}): {exc}")
            return False
    return removed


def _perform_uninstall(install_dir: Path) -> tuple[bool, list[str]]:
    """Remove the app while keeping %APPDATA%\\vrcal intact."""
    errors: list[str] = []
    install_dir = install_dir.resolve()
    _log(f"uninstall started: {install_dir}")

    _terminate_install_processes(install_dir)
    executable = install_dir / "FBT_Relay.exe"
    if executable.is_file():
        try:
            completed = subprocess.run(
                [str(executable), "remove-integration", "--quiet"],
                cwd=str(install_dir),
                capture_output=True,
                text=True,
                errors="replace",
                timeout=90,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception as exc:  # noqa: BLE001 - keep the app if integration fails
            _log(f"remove-integration failed to start: {exc}")
            errors.append(f"SteamVR integration: {exc}")
            return False, errors
        if completed.returncode != 0:
            details = (completed.stderr or completed.stdout or "").strip()
            _log(f"remove-integration failed ({completed.returncode}): {details}")
            errors.append(f"SteamVR integration: {details or completed.returncode}")
            return False, errors
        _log("SteamVR integration removed")
    else:
        _log("FBT_Relay.exe was not found; skipping integration removal")

    if not _remove_install_dir(install_dir):
        errors.append(f"Could not remove the installation folder: {install_dir}")
        return False, errors
    _log("installation directory removed")

    for shortcut in _shortcut_paths():
        try:
            shortcut.unlink()
            _log(f"removed shortcut: {shortcut}")
        except FileNotFoundError:
            pass
        except OSError as exc:
            _log(f"could not remove shortcut {shortcut}: {exc}")
            errors.append(f"Shortcut: {shortcut}")

    if not _remove_uninstall_registry_key():
        errors.append("Could not remove the uninstall entry from Windows settings")
    else:
        _log("uninstall registry entry removed")

    _log(f"uninstall finished: success={not errors}")
    return not errors, errors


def _schedule_self_delete(worker: str) -> None:
    if not worker:
        return
    try:
        command_file = Path(tempfile.gettempdir()) / f"FBT_Relay-Uninstall-cleanup-{os.getpid()}.cmd"
        command_file.write_text(
            "\r\n".join(
                [
                    "@echo off",
                    "ping -n 3 127.0.0.1 >nul",
                    f'del /f /q "{worker}" >nul 2>&1',
                    'del /f /q "%~f0" >nul 2>&1',
                ]
            )
            + "\r\n",
            encoding="mbcs",
        )
        subprocess.Popen(
            ["cmd.exe", "/d", "/c", str(command_file)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            close_fds=True,
        )
    except OSError as exc:
        _log(f"could not schedule uninstaller cleanup: {exc}")


def run_worker(install_dir: str, cleanup: str = "") -> int:
    """Entry point for the temporary copy of the app. Runs without any UI."""
    ok = False
    try:
        ok, _errors = _perform_uninstall(Path(install_dir))
    finally:
        _schedule_self_delete(cleanup)
    return 0 if ok else 1

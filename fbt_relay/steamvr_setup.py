"""SteamVR driver and startup integration for FBT Relay.

The installed build is registered once by the installer.  The portable build
carries a ``portable.flag`` file next to the executable and refreshes the
registration for its current directory on launch, so moving the portable
folder does not leave SteamVR pointing at the old path.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import filecmp
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

APP_KEY = "fbtrelay.overlay"
DATA_DIR = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "vrcal"
MANIFEST_PATH = DATA_DIR / "fbtrelay.vrmanifest"
INTEGRATION_LOG = DATA_DIR / "integration.log"
PORTABLE_FLAG_NAME = "portable.flag"
TAKEOVER_STATE_PATH = DATA_DIR / "takeover_backup" / "state.json"
TAKEOVER_DRIVER_BACKUP = DATA_DIR / "takeover_backup" / "driver_slimevr.dll"
TAKEOVER_EXE_BACKUP = DATA_DIR / "takeover_backup" / "FBT_Relay.exe"


def _log(message: str) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(INTEGRATION_LOG, "a", encoding="utf-8") as log:
            log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except OSError:
        pass


def _project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _openvr_paths_file() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "openvr" / "openvrpaths.vrpath"


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _read_openvr_paths() -> Dict[str, Any]:
    return _read_json(_openvr_paths_file())


def _norm_path(path: str | Path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def _steam_config_dir() -> Path:
    candidates: list[Path] = []
    override = os.environ.get("FBT_RELAY_STEAM_CONFIG_DIR")
    if override:
        candidates.append(Path(override))
    program_files = os.environ.get("ProgramFiles(x86)") or os.environ.get("ProgramFiles")
    if program_files:
        candidates.append(Path(program_files) / "Steam" / "config")
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam_path, _kind = winreg.QueryValueEx(key, "SteamPath")
        if steam_path:
            candidates.append(Path(steam_path) / "config")
    except (OSError, ImportError):
        pass
    candidates.append(Path(r"C:\Program Files (x86)\Steam\config"))
    for candidate in candidates:
        if (candidate / "appconfig.json").is_file():
            return candidate
    raise FileNotFoundError("Steam config directory with appconfig.json was not found")


def _vrpathreg_candidates() -> list[Path]:
    candidates: list[Path] = []
    openvr_data = _read_openvr_paths()
    for runtime in openvr_data.get("runtime", []) or []:
        candidates.append(Path(str(runtime)) / "bin" / "win64" / "vrpathreg.exe")

    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam_path, _kind = winreg.QueryValueEx(key, "SteamPath")
        if steam_path:
            candidates.append(
                Path(steam_path) / "steamapps" / "common" / "SteamVR" / "bin" / "win64" / "vrpathreg.exe"
            )
    except (OSError, ImportError):
        pass

    for env_name in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(env_name)
        if base:
            candidates.append(
                Path(base) / "Steam" / "steamapps" / "common" / "SteamVR" / "bin" / "win64" / "vrpathreg.exe"
            )
    on_path = shutil.which("vrpathreg")
    if on_path:
        candidates.append(Path(on_path))

    unique: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = _norm_path(candidate)
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def _find_vrpathreg() -> Path:
    for candidate in _vrpathreg_candidates():
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("SteamVR vrpathreg.exe was not found (install and run SteamVR once)")


def _run_vrpathreg(vrpathreg: Path, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(vrpathreg), *arguments],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=60,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _looks_like_fbtrelay_driver(path: Path) -> bool:
    lower = str(path).lower()
    if any(token in lower for token in ("fbt_relay", "fbt-relay", "fbt relay", "fbtrelay")):
        return True
    manifest = path / "driver.vrdrivermanifest"
    try:
        with open(manifest, encoding="utf-8") as fh:
            data = json.load(fh)
        return str(data.get("name", "")).lower() == "fbtrelay"
    except (OSError, ValueError, TypeError):
        return False


def _driver_dir(driver_dir: Optional[str | Path] = None) -> Path:
    if driver_dir is not None:
        return Path(driver_dir).resolve()
    return (_project_root() / "driver").resolve()


def _takeover_driver_source() -> Path:
    return _project_root() / "driver" / "slimevr_takeover" / "bin" / "win64" / "driver_slimevr.dll"


def _takeover_render_model_source() -> Path:
    return (
        _project_root()
        / "driver"
        / "slimevr_takeover"
        / "resources"
        / "rendermodels"
        / "slimevr_tracker"
    )


def _find_slimevr_driver_path() -> Optional[Path]:
    """Find SlimeVR's SteamVR driver DLL from SteamVR's registered drivers."""
    candidates: list[Path] = []
    for entry in _read_openvr_paths().get("external_drivers") or []:
        root = Path(str(entry))
        candidates.append(root / "bin" / "win64" / "driver_slimevr.dll")
        candidates.append(root / "driver_slimevr.dll")
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam_path, _kind = winreg.QueryValueEx(key, "SteamPath")
        if steam_path:
            candidates.append(
                Path(steam_path) / "steamapps" / "common" / "SlimeVR" / "bin" / "win64" / "driver_slimevr.dll"
            )
    except (OSError, ImportError):
        pass
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _files_equal(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_size == b.stat().st_size and filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _replace_file(source: Path, target: Path) -> bool:
    """Copy source to target, also when SteamVR currently has the old DLL loaded."""
    if _files_equal(source, target):
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".fbtrelay-new")
    shutil.copy2(source, temp)
    try:
        os.replace(temp, target)
    except PermissionError:
        # Windows allows renaming a loaded DLL even when it cannot be
        # overwritten.  The running SteamVR keeps the old mapping until its
        # next restart; the new DLL is at the real path for that launch.
        old = target.with_name(target.name + ".fbtrelay-old")
        if old.exists():
            old.unlink()
        os.replace(target, old)
        os.replace(temp, target)
    return True


def install_takeover_driver() -> Dict[str, Any]:
    """Install FBT Relay's SlimeVR-based driver and tracker render model."""
    source_driver = _takeover_driver_source()
    if not source_driver.is_file():
        return {"installed": False, "reason": "takeover driver is not bundled with this install"}
    driver_path = _find_slimevr_driver_path()
    if driver_path is None:
        raise FileNotFoundError("SlimeVR's SteamVR driver was not found; start SlimeVR once and retry")
    slime_root = driver_path.parents[2]
    render_model_destination = slime_root / "resources" / "rendermodels" / "slimevr_tracker"

    TAKEOVER_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    previous_state = _read_json(TAKEOVER_STATE_PATH) if TAKEOVER_STATE_PATH.is_file() else {}
    source_hash = _sha256_file(source_driver)
    current_hash = _sha256_file(driver_path)
    previous_fork_hash = str(previous_state.get("driver_fork_sha256") or "")
    current_is_fork = current_hash == source_hash or (
        bool(previous_fork_hash) and current_hash == previous_fork_hash
    )
    if not current_is_fork:
        # SlimeVR updates may put a fresh original driver back.  Refresh the
        # backup in that case, but never overwrite the pristine copy with our
        # own fork on a normal reinstall.
        shutil.copy2(driver_path, TAKEOVER_DRIVER_BACKUP)
    elif not TAKEOVER_DRIVER_BACKUP.is_file():
        _log("takeover: current driver is already the FBT Relay fork and no original backup exists")
    binary, _arguments, _working_directory = _launch_spec()
    if binary.is_file() and not TAKEOVER_EXE_BACKUP.is_file():
        shutil.copy2(binary, TAKEOVER_EXE_BACKUP)

    driver_changed = _replace_file(source_driver, driver_path)
    source_model = _takeover_render_model_source()
    if source_model.is_dir():
        render_model_destination.mkdir(parents=True, exist_ok=True)
        for item in source_model.iterdir():
            if item.is_file():
                shutil.copy2(item, render_model_destination / item.name)

    state = {
        "driver_path": str(driver_path),
        "driver_fork_sha256": source_hash,
        "fbt_exe": str(binary),
        "fbt_driver_dir": str(_driver_dir()),
        "render_model_dir": str(render_model_destination),
        "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    TAKEOVER_STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")
    _log(f"takeover driver installed: {driver_path} (changed={driver_changed})")
    # FBT Relay uses the original SlimeVR device serials; any registered
    # fbtrelay proxy driver (including a stale portable path) must not compete.
    try:
        remove_fbtrelay_driver_registrations()
    except Exception as exc:  # noqa: BLE001
        _log(f"takeover: could not unregister fbtrelay driver: {exc}")
    return {
        "installed": True,
        "driver": str(driver_path),
        "render_model": str(render_model_destination),
        "changed": driver_changed,
    }


def restore_takeover_driver() -> Dict[str, Any]:
    """Put SlimeVR's original driver back and remove FBT Relay's render model."""
    if not TAKEOVER_STATE_PATH.is_file():
        return {"restored": False, "reason": "no takeover state"}
    state = _read_json(TAKEOVER_STATE_PATH)
    driver_path = Path(str(state.get("driver_path") or ""))
    restored = False
    if TAKEOVER_DRIVER_BACKUP.is_file() and str(driver_path) not in ("", "."):
        restored = _replace_file(TAKEOVER_DRIVER_BACKUP, driver_path)
    render_model_dir = Path(str(state.get("render_model_dir") or ""))
    if render_model_dir.name == "slimevr_tracker" and render_model_dir.is_dir():
        shutil.rmtree(render_model_dir, ignore_errors=True)
    _log(f"takeover driver restored: {driver_path} (changed={restored})")
    return {"restored": True, "driver": str(driver_path), "changed": restored}


def register_driver(driver_dir: Optional[str | Path] = None) -> Dict[str, Any]:
    driver = _driver_dir(driver_dir)
    if not (driver / "driver.vrdrivermanifest").is_file():
        raise FileNotFoundError(f"FBT Relay SteamVR driver manifest not found in {driver}")

    vrpathreg = _find_vrpathreg()
    data = _read_openvr_paths()
    entries = [str(entry) for entry in (data.get("external_drivers") or [])]
    already_registered = any(_norm_path(entry) == _norm_path(driver) for entry in entries)
    if not already_registered:
        result = _run_vrpathreg(vrpathreg, "adddriver", str(driver))
        if result.returncode != 0:
            details = (result.stderr or result.stdout or "").strip()
            raise RuntimeError(f"vrpathreg adddriver failed ({result.returncode}): {details}")

    # A moved portable copy leaves the old path behind.  Remove only dead
    # entries that clearly belong to FBT Relay; other drivers are untouched.
    removed_stale: list[str] = []
    entries = [str(entry) for entry in (_read_openvr_paths().get("external_drivers") or [])]
    for entry in entries:
        candidate = Path(entry)
        if _norm_path(candidate) == _norm_path(driver):
            continue
        if not candidate.exists() and _looks_like_fbtrelay_driver(candidate):
            result = _run_vrpathreg(vrpathreg, "removedriver", entry)
            if result.returncode == 0:
                removed_stale.append(entry)

    entries = [str(entry) for entry in (_read_openvr_paths().get("external_drivers") or [])]
    if not any(_norm_path(entry) == _norm_path(driver) for entry in entries):
        raise RuntimeError(f"SteamVR driver registration was not written for {driver}")

    return {
        "driver": str(driver),
        "vrpathreg": str(vrpathreg),
        "already_registered": already_registered,
        "removed_stale": removed_stale,
    }


def unregister_driver(driver_dir: Optional[str | Path] = None) -> Dict[str, Any]:
    driver = _driver_dir(driver_dir)
    entries = [str(entry) for entry in (_read_openvr_paths().get("external_drivers") or [])]
    matched = next((entry for entry in entries if _norm_path(entry) == _norm_path(driver)), None)
    if matched is None:
        return {"driver": str(driver), "removed": False}
    vrpathreg = _find_vrpathreg()
    result = _run_vrpathreg(vrpathreg, "removedriver", matched)
    remaining = [str(entry) for entry in (_read_openvr_paths().get("external_drivers") or [])]
    if result.returncode != 0 and any(_norm_path(entry) == _norm_path(driver) for entry in remaining):
        details = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"vrpathreg removedriver failed ({result.returncode}): {details}")
    return {"driver": str(driver), "removed": True}


def remove_fbtrelay_driver_registrations() -> list[str]:
    """Remove all registered fbtrelay proxy drivers, including stale paths."""
    entries = [str(entry) for entry in (_read_openvr_paths().get("external_drivers") or [])]
    if not entries:
        return []
    vrpathreg = _find_vrpathreg()
    removed: list[str] = []
    for entry in entries:
        if not _looks_like_fbtrelay_driver(Path(entry)):
            continue
        result = _run_vrpathreg(vrpathreg, "removedriver", entry)
        if result.returncode == 0:
            removed.append(entry)
    return removed


def _launch_spec() -> tuple[Path, str, Path]:
    """Return (executable, arguments, working directory) for autostart."""
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable).resolve()
        return executable, "autostart", executable.parent

    root = _project_root()
    packaged = root / "FBT_Relay.exe"
    if packaged.is_file():
        return packaged.resolve(), "autostart", root

    pythonw = Path(sys.executable).with_name("pythonw.exe")
    autostart_script = root / "fbtrelay_autostart.pyw"
    if not pythonw.is_file():
        raise FileNotFoundError(f"pythonw.exe not found next to {sys.executable}")
    if not autostart_script.is_file():
        raise FileNotFoundError(f"autostart script not found: {autostart_script}")
    return pythonw, f'"{autostart_script}"', root


def _backup_path(path: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"{path.name}.bak-fbtrelay-{stamp}")
    suffix = 2
    while backup.exists():
        backup = path.with_name(f"{path.name}.bak-fbtrelay-{stamp}-{suffix}")
        suffix += 1
    return backup


def _configured_autostart() -> bool:
    """Return the saved autostart preference, defaulting to enabled."""
    try:
        from .config import load_settings

        return bool(load_settings().get("autostart", True))
    except Exception:  # noqa: BLE001 - a broken settings file keeps autostart on
        return True


def _write_autolaunch(steam_config: Path, enabled: bool) -> bool:
    """Update SteamVR's autolaunch flag while keeping the app registration."""
    vrappconfig_dir = steam_config / "vrappconfig"
    vrappconfig_dir.mkdir(parents=True, exist_ok=True)
    vrappconfig = vrappconfig_dir / f"{APP_KEY}.vrappconfig"
    data: Dict[str, Any] = {}
    if vrappconfig.is_file():
        existing = _read_json(vrappconfig)
        if existing:
            data.update(existing)
    data["autolaunch"] = bool(enabled)
    data.setdefault("last_launch_time", "0")
    vrappconfig_text = json.dumps(data, indent=3) + "\n"
    existing_vrappconfig = vrappconfig.read_text(encoding="utf-8") if vrappconfig.is_file() else ""
    if existing_vrappconfig != vrappconfig_text:
        vrappconfig.write_text(vrappconfig_text, encoding="utf-8")
        return True
    return False


def register_for_current_install(
    quiet: bool = False, autostart: bool = True
) -> Dict[str, Any]:
    """Register the app with SteamVR and set its autolaunch preference."""
    binary, arguments, working_directory = _launch_spec()
    if not binary.is_file():
        raise FileNotFoundError(f"FBT Relay executable not found: {binary}")

    steam_config = _steam_config_dir()
    appconfig_path = steam_config / "appconfig.json"
    appconfig = _read_json(appconfig_path)
    if not appconfig:
        raise ValueError(f"Could not read Steam appconfig: {appconfig_path}")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source": "builtin",
        "applications": [
            {
                "app_key": APP_KEY,
                "launch_type": "binary",
                "binary_path_windows": str(binary),
                "arguments": arguments,
                "working_directory": str(working_directory),
                "is_dashboard_overlay": True,
                "strings": {
                    "en_us": {
                        "name": "FBT Relay",
                        "description": "Starts the FBT Relay tracker bridge and settings window with SteamVR.",
                    }
                },
            }
        ],
    }
    manifest_text = json.dumps(manifest, indent=2) + "\n"
    existing_manifest = MANIFEST_PATH.read_text(encoding="utf-8") if MANIFEST_PATH.is_file() else ""
    manifest_changed = existing_manifest != manifest_text
    if manifest_changed:
        MANIFEST_PATH.write_text(manifest_text, encoding="utf-8")

    paths = list(appconfig.get("manifest_paths") or [])
    manifest_path_text = str(MANIFEST_PATH)
    appconfig_changed = not any(_norm_path(path) == _norm_path(manifest_path_text) for path in paths)
    backup_text = ""
    if appconfig_changed:
        backup = _backup_path(appconfig_path)
        shutil.copy2(appconfig_path, backup)
        backup_text = str(backup)
        paths.append(manifest_path_text)
        appconfig["manifest_paths"] = paths
        appconfig_path.write_text(json.dumps(appconfig, indent=3) + "\n", encoding="utf-8")

    autolaunch_changed = _write_autolaunch(steam_config, autostart)
    vrappconfig = steam_config / "vrappconfig" / f"{APP_KEY}.vrappconfig"

    result = {
        "binary": str(binary),
        "arguments": arguments,
        "manifest": str(MANIFEST_PATH),
        "appconfig": str(appconfig_path),
        "backup": backup_text,
        "vrappconfig": str(vrappconfig),
        "autolaunch": bool(autostart),
        "changed": bool(manifest_changed or appconfig_changed),
        "autolaunch_changed": autolaunch_changed,
    }
    if not quiet:
        for label, value in result.items():
            print(f"{label}: {value}")
    return result


def set_autostart_enabled(enabled: bool, quiet: bool = True) -> Dict[str, Any]:
    """Enable or disable FBT Relay starting together with SteamVR."""
    if enabled:
        return register_for_current_install(quiet=quiet, autostart=True)

    try:
        steam_config = _steam_config_dir()
        vrappconfig = steam_config / "vrappconfig" / f"{APP_KEY}.vrappconfig"
        if not vrappconfig.is_file() and not MANIFEST_PATH.is_file():
            result = {
                "enabled": False,
                "changed": False,
                "reason": "FBT Relay is not registered with SteamVR",
                "vrappconfig": str(vrappconfig),
            }
            if not quiet:
                for label, value in result.items():
                    print(f"{label}: {value}")
            return result
        changed = _write_autolaunch(steam_config, False)
    except FileNotFoundError:
        result = {
            "enabled": False,
            "changed": False,
            "reason": "Steam config directory was not found",
        }
        if not quiet:
            for label, value in result.items():
                print(f"{label}: {value}")
        return result

    result = {
        "enabled": False,
        "changed": changed,
        "vrappconfig": str(vrappconfig),
    }
    if not quiet:
        for label, value in result.items():
            print(f"{label}: {value}")
    return result


def _manifest_points_to_current(binary: Path) -> bool:
    data = _read_json(MANIFEST_PATH)
    for application in data.get("applications") or []:
        if _norm_path(application.get("binary_path_windows", "")) == _norm_path(binary):
            return True
    return False


def unregister_for_current_install(quiet: bool = False) -> Dict[str, Any]:
    binary, _arguments, _working_directory = _launch_spec()
    manifest_exists = MANIFEST_PATH.is_file()
    if manifest_exists and not _manifest_points_to_current(binary):
        result = {
            "removed": False,
            "reason": "autostart manifest belongs to another FBT Relay copy",
            "manifest": str(MANIFEST_PATH),
        }
        if not quiet:
            for label, value in result.items():
                print(f"{label}: {value}")
        return result

    if manifest_exists:
        MANIFEST_PATH.unlink()

    backup_text = ""
    try:
        steam_config = _steam_config_dir()
    except FileNotFoundError:
        steam_config = None
    if steam_config is not None:
        appconfig_path = steam_config / "appconfig.json"
        appconfig = _read_json(appconfig_path)
        if appconfig:
            paths = list(appconfig.get("manifest_paths") or [])
            kept = [path for path in paths if _norm_path(path) != _norm_path(MANIFEST_PATH)]
            if len(kept) != len(paths):
                backup = _backup_path(appconfig_path)
                shutil.copy2(appconfig_path, backup)
                backup_text = str(backup)
                appconfig["manifest_paths"] = kept
                appconfig_path.write_text(json.dumps(appconfig, indent=3) + "\n", encoding="utf-8")
        vrappconfig = steam_config / "vrappconfig" / f"{APP_KEY}.vrappconfig"
        try:
            vrappconfig.unlink()
        except FileNotFoundError:
            pass

    result = {
        "removed": bool(manifest_exists),
        "manifest": str(MANIFEST_PATH),
        "backup": backup_text,
    }
    if not quiet:
        for label, value in result.items():
            print(f"{label}: {value}")
    return result


def install_integration(quiet: bool = False) -> Dict[str, Any]:
    """Register both the SteamVR driver and the autostart manifest."""
    results: Dict[str, Any] = {}
    errors: list[str] = []
    if _takeover_driver_source().is_file():
        try:
            results["takeover"] = install_takeover_driver()
            results["driver"] = {"driver": "slimevr", "registered": True}
        except Exception as exc:  # noqa: BLE001
            errors.append(f"takeover: {exc}")
    elif TAKEOVER_STATE_PATH.is_file():
        # In takeover mode the forked SlimeVR driver publishes the original
        # trackers.  A second fbtrelay:// driver must not consume the pipe.
        results["driver"] = {"driver": "slimevr-takeover", "registered": False}
    else:
        try:
            results["driver"] = register_driver()
        except Exception as exc:  # noqa: BLE001 - report both integration parts
            errors.append(f"driver: {exc}")
    try:
        results["autostart"] = register_for_current_install(
            quiet=True, autostart=_configured_autostart()
        )
    except Exception as exc:  # noqa: BLE001
        errors.append(f"autostart: {exc}")
    if errors:
        message = "; ".join(errors)
        _log(f"install-integration FAILED: {message}")
        raise RuntimeError(message)
    _log(f"install-integration OK: {results['driver']['driver']} -> {results['autostart']['binary']}")
    if not quiet:
        print(f"driver: {results['driver']['driver']}")
        print(
            f"autostart: {results['autostart']['binary']} "
            f"{results['autostart']['arguments']} "
            f"enabled={results['autostart']['autolaunch']}"
        )
        print(f"manifest: {results['autostart']['manifest']}")
        print(f"backup: {results['autostart']['backup'] or '-'}")
    return results


def remove_integration(quiet: bool = False) -> Dict[str, Any]:
    """Remove this copy's driver and autostart registration (keep user data)."""
    results: Dict[str, Any] = {}
    errors: list[str] = []
    try:
        results["takeover"] = restore_takeover_driver()
    except Exception as exc:  # noqa: BLE001
        errors.append(f"takeover restore: {exc}")
    try:
        results["driver"] = unregister_driver()
    except Exception as exc:  # noqa: BLE001
        errors.append(f"driver: {exc}")
    try:
        results["autostart"] = unregister_for_current_install(quiet=True)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"autostart: {exc}")
    if errors:
        message = "; ".join(errors)
        _log(f"remove-integration FAILED: {message}")
        raise RuntimeError(message)
    _log(f"remove-integration OK: {results['driver']['driver']}")
    if not quiet:
        print(f"driver: {results['driver']['driver']} removed={results['driver']['removed']}")
        print(f"autostart: {results['autostart']['manifest']} removed={results['autostart']['removed']}")
    return results


def is_portable_install() -> bool:
    if not getattr(sys, "frozen", False):
        return False
    return (Path(sys.executable).resolve().parent / PORTABLE_FLAG_NAME).is_file()


def integrate_portable_on_launch() -> bool:
    """Refresh SteamVR integration when a portable copy is opened normally."""
    if not is_portable_install():
        return False
    _log(f"portable launch: checking integration for {Path(sys.executable).resolve()}")
    try:
        install_integration(quiet=True)
        return True
    except Exception as exc:  # noqa: BLE001 - GUI must still open without SteamVR
        _log(f"portable launch: integration unavailable: {exc}")
        return False

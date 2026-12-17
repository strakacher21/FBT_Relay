# **FBT Relay**

## A full-body tracking relay for [VRChat](https://hello.vrchat.com/): SlimeVR trackers in, SteamVR proxy trackers out.

___

<p align="center">
  <img src="fbt_relay/assets/fbt_relay.png" alt="FBT Relay" width="160">
</p>

___

<p align="center">
  <a href="README.md">🇬🇧 English</a>
  &nbsp;•&nbsp;
  <a href="README.ru.md">🇷🇺 Русский</a>
</p>

> **Vibecode project.** This repository and application are vibecoded: they were built with heavy AI assistance. Treat the project as experimental, review what it does, and keep backups of your working settings.

FBT Relay reads live SlimeVR tracker poses from SteamVR (OpenVR) and publishes its own proxy trackers through a custom SteamVR driver. VRChat sees them as ordinary FBT trackers.

The important part: **FBT calibration can be done in any pose** — sitting, lying down, or standing — without holding a T-pose. Calibration is confirmed through VRChat OSC `/input/UseLeft`, the same idea Standable uses.

```text
SlimeVR (SteamVR trackers)
        │  OpenVR
        ▼
   FBT Relay bridge ──\\.\pipe\fbtrelay──► driver_fbtrelay.dll ──► 8 fbtrelay:// trackers ──► VRChat
```

# Get

### [:arrow_forward: Download from Releases](https://github.com/strakacher21/FBT_Relay/releases)

### :arrow_forward: Clone the repository (the full project)

```text
https://github.com/strakacher21/FBT_Relay.git
```

# Requirements

- Windows 10/11 x64
- [SteamVR](https://store.steampowered.com/app/250820/SteamVR/)
- [SlimeVR](https://slimevr.dev/) with **SteamVR tracker sharing** enabled
- VRChat with FBT, OSC, One Handed Calibration, and IK Debug Logging enabled
- Imported SlimeVR body proportions for accurate tracking. Without an import, FBT Relay uses built-in proportions that may not match your body.

The installer and portable build do not need Python. Running from source needs Python 3.10+ and the packages from `requirements.txt`: `openvr`, `Pillow`, `customtkinter`, `psutil`.

For VRChat, these registry values should be enabled:

```text
HKCU\Software\VRChat\VRChat\VRC_IK_DEBUG_LOGGING = 1
HKCU\Software\VRChat\VRChat\VRC_IK_ONE_HANDED_CALIBRATION = 1
```

# Setup

## Installer

1. Run `FBT_Relay-Setup-<version>.exe`. It installs for the current user into `%LOCALAPPDATA%\Programs\FBT Relay` and does not require administrator rights. You can choose another folder and disable the desktop shortcut.
2. The installer copies `FBT_Relay.exe`, the SteamVR driver, and both README files, creates shortcuts, registers the driver with OpenVR and the SteamVR autostart entry, and installs an uninstaller.
3. If SteamVR is not installed yet, the files are still installed. After installing SteamVR, run `FBT_Relay.exe install-integration`.
4. Start SteamVR, SlimeVR, and VRChat. SteamVR will now start FBT Relay and its bridge automatically.

Uninstall through **Windows Settings → Apps** or `unins000.exe` in the install folder. The uninstaller removes this copy's driver and autostart registration, but keeps profiles, proportions, and offsets in `%APPDATA%\vrcal`.

The executables are not code-signed, so Windows SmartScreen may show a warning.

## Portable version

1. Extract the whole `FBT_Relay-Portable-<version>.zip` into a permanent writable folder. Do not run it from inside the archive. The archive already contains the exe, the driver, and `portable.flag`.
2. Run `FBT_Relay.exe`. On a normal launch without arguments, the portable copy registers its driver and the SteamVR autostart entry for its current location. Settings are stored in `%APPDATA%\vrcal`, so replacing the application files keeps them.
3. If you move the folder, run `FBT_Relay.exe` from the new location again. The registration is updated and the old missing driver path is removed.
4. If SteamVR was installed later, run `FBT_Relay.exe install-integration`.

To remove the portable copy's registration without deleting its files or settings:

```text
FBT_Relay.exe remove-integration
```

## From source

```text
python -m pip install -r requirements.txt
python -m fbt_relay install-integration
```

The integration command registers the bundled `driver` folder in SteamVR and creates the autostart manifest. You can also do it manually:

```text
"C:\Program Files (x86)\Steam\steamapps\common\SteamVR\bin\win64\vrpathreg.exe" adddriver "<path>\driver"
python tools\setup_steamvr_autostart.py
```

If you need to rebuild the SteamVR driver with MSVC x64:

```text
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
cl /nologo /LD /EHsc /std:c++17 /I driver\openvr driver\fbt_relay_driver.cpp /Fe:driver\bin\win64\driver_fbtrelay.dll
```

# First run and calibration

1. In SlimeVR, calibrate your body proportions (AutoBone or manual tuning).
2. In SlimeVR, open **Body Proportions → Export proportions**.
3. In FBT Relay, click **Import…** and choose that `body-proportions.json`. The file is stored by the application.
4. Select the tracker roles you use in FBT Relay.
5. Start SteamVR, SlimeVR, and VRChat.
6. In VRChat, press **Calibrate** in any pose — sitting, lying down, or standing. No T-pose is needed; the bridge confirms calibration for you.
7. If you start using elbows later, enable them in the GUI and check how the arms move.

After a reboot, start things in this order: SteamVR (FBT Relay and the bridge start automatically) → SlimeVR → VRChat.

You do not need to redo the reference setup. It is built from your body proportions and saved on disk. When your proportions change: export from SlimeVR → import in FBT Relay → restart SteamVR → Calibrate. The same applies when editing `body_offsets.json`.

# How it works

- Roles: `WAIST`, `CHEST`, `LEFT_FOOT`, `RIGHT_FOOT`, `LEFT_KNEE`, `RIGHT_KNEE`, `LEFT_ELBOW`, `RIGHT_ELBOW`.
- **The reference comes from SlimeVR body proportions.** These are the same segment lengths SlimeVR uses for its virtual trackers. The bridge reproduces SlimeVR's T-pose (torso and legs vertical, arms out) relative to the HMD. You do not need to stand in a T-pose for calibration, and a random live-tracking failure during calibration does not leak into the reference.
- Proportions are stored inside the app: an imported copy at `%APPDATA%\vrcal\body-proportions.json`, and the built-in fallback at `fbt_relay/default_body_proportions.json`.
- The same static **selection offsets** are added to the reference and to the live proxies. They are optional: `fbt_relay/body_offsets.json` for source runs, or `%APPDATA%\vrcal\body_offsets.json` for the packaged exe. They only help VRChat choose our proxies instead of `human://`; they do not change the body pose.
- During calibration, the bridge moves the proxies to the reference and VRChat calculates its own offsets. After calibration, the proxies follow the live trackers again.
- **Unused roles** (for example, elbows) are marked in the GUI. The bridge sends an invalid pose for them, the driver marks the device disconnected, and VRChat does not see it. The reference still contains all eight roles, so enabling a role later does not require redoing the setup. Elbows use the standard T-pose arm rotation; check them in practice.
- GUI offsets (`custom_offsets.json`) are applied to the live pose and do not change the reference. Right/up/forward directions come from the body yaw (WAIST, then CHEST), so head rotation and tilt do not move the proxies. Static `body_offsets.json` values use the same coordinate system.
- **OpenVR coordinates:** the bridge reads source trackers in `TrackingUniverseRawAndUncalibrated` and sends proxy poses to the driver in raw space as well. SteamVR then applies Standing/OVRAS Space Drag exactly once. Reading Standing poses and forwarding them to the driver would apply Space Drag twice: the proxies would drift relative to the HMD and VRChat could start choosing `human://` during calibration. That was the cause of the "Space Drag breaks the skeleton" bug.
- **Tracker rendering:** proxies use the `{htc}/rendermodels/vr_tracker_vive_1_0` render model (like SlimeVR trackers) and report battery status, so VRChat and OVRAS display them as normal trackers. While SteamVR is running, the driver replaces the render model of the source `human://` devices with an invalid one so VRChat does not draw a second set. This is a visual substitution only; tracking, roles, and SlimeVR settings are untouched. After a SteamVR restart the old models return and the substitution is applied again.

# Calibration reference and proportions

- The reference from SlimeVR proportions depends on the accuracy of your SlimeVR measurements. If the proportions or AutoBone result are wrong, the body may be systematically off; re-measure and import a fresh export. A live tracking glitch during calibration does not end up in the reference.
- For elbows, the standard T-pose arm rotation is used. When you enable elbows, verify that the arms move correctly.
- Hiding roles: an invalid pose gives `deviceIsConnected=false`, so VRChat selects only enabled roles. **Do not disable SlimeVR's shared SteamVR tracking** — the bridge uses it for the live poses. Our unused roles are hidden via `deviceIsConnected`, but other `human://` devices cannot be hidden that way: VRChat may occasionally choose `human://LEFT_ELBOW` (observed once). If the body behaves well, leave SlimeVR alone. Disable a role in SlimeVR's sharing only if that specific `human://` tracker actually gets in the way. When you start using elbows, re-enable sharing and select the roles in the GUI; the reference already contains them.
- Changing to an avatar with very different proportions does not require rebuilding the reference: it is tied to your real body. If calibration starts looking wrong, check your proportions/tracking and import an up-to-date export.
- The driver adds its devices after a 5 second delay so it does not steal the tracker indices from SlimeVR, and ties `deviceIsConnected` to pose validity.
- Poses are passed to the driver as raw matrices, without Euler conversion.
- Do not use SteamVR `TrackingOverrides` in the `fbtrelay → human` direction: it creates a loop.
- The bridge starts and restarts automatically with SteamVR. There is no need to launch it manually.

# GUI

- A single dark-themed window using the Manrope font. The interface is in English, with no sidebar and no separate PROPORTIONS panel.
- The bridge starts automatically with SteamVR; there is no Start Bridge/Reload button. A hidden supervisor restarts the bridge if it exits while SteamVR is still running.
- The top row is part of the same four-column grid as the cards. On the left: **Proportions** (**Import…**, **Reset**); on the right: **Trackers & Offsets** (`8/8`, **Reset All**, **Import Offsets…**, **Export Offsets…**, **Apply offsets**). A thin line separates the groups.
- All eight trackers are visible at once in a 4×2 grid without scrolling. Every role has its own toggle, a Reset button, and sliders for position (cm) and rotation (°). Each slider has `−` and `+` buttons with 1 cm (position) or 1° (rotation) steps within its range; drag sensitivity is unchanged. Offsets are saved in `custom_offsets.json` and applied live; the active roles are stored in `settings.json`.
- Tracker names use Manrope Bold, labels and values use Manrope SemiBold. Slider tracks are 3 px thick, with a lighter inactive part.
- The normal startup window is 1306×727, so the header and all cards are visible without scrolling. When maximized with the □ button, the whole container is scaled to fit the window (up to 2×); restoring returns to the normal 1× scale.
- The desktop shortcut is called **FBT Relay** and runs `FBT_Relay.exe`. The installer creates it by default; source runs use `pythonw -m fbt_relay gui`.

# Build and release

`FBT_Relay.exe` is a one-file PyInstaller build containing the icon, version metadata, fonts, built-in proportions, and the OpenVR DLL. Python is not needed on the user's machine, but the registered SteamVR driver and its DLL still have to exist on disk (the installer and portable build handle that).

Install build dependencies and build the executable:

```text
python -m pip install -r requirements-build.txt
pwsh -ExecutionPolicy Bypass -File .\build.ps1
```

This creates `FBT_Relay.exe` in the project root. With no arguments (double-click), the exe opens the settings window; `FBT_Relay.exe gui` does the same explicitly. The other commands (`--help`, `--version`, `config`, `bridge`, `probe`, and so on) are available from a terminal.

SteamVR launches the same exe with the internal `autostart` command: a hidden supervisor starts the window and bridge and stops the bridge when SteamVR exits.

To build the installer, install Inno Setup 6 (the `ISCC.exe` compiler):

```text
winget install JRSoftware.InnoSetup --scope user
```

Build the complete release with one command:

```text
pwsh -ExecutionPolicy Bypass -File .\release.ps1
```

The script reads the version from `__version__` in `fbt_relay/__init__.py`, rebuilds the exe, packs the portable ZIP, and compiles Setup. It produces:

- `dist/FBT_Relay-Setup-<version>.exe` — the installer;
- `dist/FBT_Relay-Portable-<version>.zip` — the portable build;
- `dist/SHA256SUMS.txt` — checksums for the GitHub Release assets.

To ship an update: bump `__version__`, rebuild the driver if needed, run `release.ps1`, and attach the new files from `dist` to a GitHub Release. `driver\bin\win64\driver_fbtrelay.dll` must exist for packaging; OpenVR SDK headers are not needed for a normal release rebuild. Pass `-Python <path>` to `build.ps1` or `release.ps1` to select a specific interpreter.

For automatic publishing there is a GitHub Actions workflow at `.github/workflows/release.yml`. Bump `__version__`, commit the changes, and push a tag with the same version:

```text
git tag v0.1.0
git push origin v0.1.0
```

The workflow builds Setup and the portable ZIP on `windows-latest`, verifies that the tag matches `fbt_relay.__version__`, creates a GitHub Release, and attaches both files plus `SHA256SUMS.txt`. A manual run via **Actions → Build release → Run workflow** builds the files as workflow artifacts without publishing a release. For this to work in GitHub Actions, `driver/bin/win64/driver_fbtrelay.dll` must be committed to the repository (it is excluded from the ignore rules in `.gitignore`). The exe and installer are currently unsigned; signed releases would require a code-signing certificate.

# Personal data

These files are not part of the repository and are listed in `.gitignore`:

- `%APPDATA%\vrcal\body-proportions.json` — proportions imported by the user;
- `fbt_relay\body_offsets.json` — optional static tracker-selection offsets for source runs (not embedded in the exe);
- `%APPDATA%\vrcal\body_offsets.json` — the same optional static offsets for the packaged exe;
- `%APPDATA%\vrcal\custom_offsets.json`, `settings.json` — user settings;
- `%APPDATA%\vrcal\integration.log`, `crash.log` — integration and startup-error logs;
- `captures/`, `diag/`, `saves/`.

`fbt_relay\default_body_proportions.json` is the built-in fallback copy of proportions. For another user, replace it with their own export through the Import button.

`body_offsets.json` is optional. Without it, the selection offsets are zero and the body still works; the file is only an extra adjustment for VRChat tracker selection.

# Thanks

- [SlimeVR](https://github.com/SlimeVR/SlimeVR) for the virtual tracker model and body-proportion export format.
- [OpenVR / SteamVR](https://github.com/ValveSoftware/openvr) and [pyopenvr](https://github.com/cmbruns/pyopenvr) for the driver and tracking API.
- [VRChat](https://hello.vrchat.com/) for FBT, OSC, and the calibration workflow.
- [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) and [Pillow](https://python-pillow.org/) for the GUI and overlay rendering.
- [Manrope](https://github.com/sharanda/manrope) for the interface font (SIL Open Font License 1.1; the font files and license are in `fbt_relay/assets/fonts/`).
- [PyInstaller](https://pyinstaller.org/) and [Inno Setup](https://jrsoftware.org/isinfo.php) for packaging.

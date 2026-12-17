# **FBT Relay**

## Full-body tracking relay for [VRChat](https://hello.vrchat.com/): SlimeVR in, SteamVR proxy trackers out.

___

<p align="center">
  <img src="fbt_relay_screenshot.png" alt="FBT Relay application window" width="100%">
</p>

___

<p align="center">
  <a href="README.md">🇬🇧 English</a>
  &nbsp;•&nbsp;
  <a href="README.ru.md">🇷🇺 Русский</a>
</p>

> **Vibecode project.** This repository and application were built with heavy AI assistance. Use at your own risk and keep backups of working settings.

FBT Relay reads live SlimeVR tracker poses from SteamVR (OpenVR) and publishes proxy FBT trackers through its own SteamVR driver. **Calibration works in any pose** — sitting, lying down, or standing — without holding a T-pose.

# Download

- [:arrow_forward: Releases](https://github.com/strakacher21/FBT_Relay/releases)
- Clone: `https://github.com/strakacher21/FBT_Relay.git`

# Requirements

- Windows 10/11 x64
- [SteamVR](https://store.steampowered.com/app/250820/SteamVR/)
- SlimeVR with SteamVR tracker sharing enabled
- VRChat with FBT, OSC, One Handed Calibration, and IK Debug Logging enabled
- A SlimeVR body-proportions export (strongly recommended)

# Install

**Installer** — run `FBT_Relay-Setup-<version>.exe`. It installs per-user into `%LOCALAPPDATA%\Programs\FBT Relay`, creates shortcuts, registers the bundled SteamVR driver and autostart, and adds an uninstaller. Uninstalling keeps user data in `%APPDATA%\vrcal`.

**Portable** — extract the entire `FBT_Relay-Portable-<version>.zip` and run `FBT_Relay.exe`. On the first normal launch it registers the bundled driver and SteamVR autostart for its current folder. If you move the folder, run the exe again. Remove the integration with `FBT_Relay.exe remove-integration`.

**From source** — `pip install -r requirements.txt`, then `python -m fbt_relay install-integration` and `python -m fbt_relay`.

If SteamVR is installed after FBT Relay, run `FBT_Relay.exe install-integration`.

# First run

1. In SlimeVR: **Body Proportions → Export proportions**.
2. In FBT Relay: click **Import…**, choose `body-proportions.json`, and enable the trackers you use.
3. Start SteamVR → SlimeVR → VRChat.
4. In VRChat, press **Calibrate** in any pose. No T-pose is needed. If you start using elbows later, enable them in the GUI and check the arms.

# How it works

- Roles: `WAIST`, `CHEST`, `LEFT_FOOT`, `RIGHT_FOOT`, `LEFT_KNEE`, `RIGHT_KNEE`, `LEFT_ELBOW`, `RIGHT_ELBOW`.
- The calibration reference is built from your SlimeVR body proportions relative to the HMD.
- The bridge reads poses in OpenVR raw space, writes them to `\\.\pipe\fbtrelay`, and the driver publishes eight `fbtrelay://` proxies. Unused roles are reported as disconnected.
- GUI offsets (`custom_offsets.json`) apply live. Optional `body_offsets.json` only helps VRChat select the right trackers. User data stays in `%APPDATA%\vrcal`.

# Build and release

- `pip install -r requirements-build.txt`, then `.\build.ps1` builds `FBT_Relay.exe`.
- With Inno Setup 6 installed, `.\release.ps1` creates `FBT_Relay-Setup-<version>.exe`, `FBT_Relay-Portable-<version>.zip`, and `SHA256SUMS.txt` in `dist`.
- Bump `__version__` in `fbt_relay/__init__.py`, commit, and push tag `v<version>`; `.github/workflows/release.yml` builds and publishes both artifacts to GitHub Releases.
- The exe and installer are not code-signed.

# Thanks

SlimeVR for its tracker model and proportions; OpenVR/pyopenvr for driver and tracking APIs; VRChat for FBT/OSC; CustomTkinter, Pillow, Manrope, PyInstaller, and Inno Setup for the UI and packaging.

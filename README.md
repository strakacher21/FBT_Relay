# **FBT Relay**

## Full-body tracking relay for [VRChat](https://hello.vrchat.com/).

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


FBT Relay applies per-tracker position and rotation offsets to SlimeVR trackers directly in their SteamVR driver. Offsets act on SlimeVR's `human://...` devices, without separate proxy trackers. **Calibration works in any pose** — sitting, lying down, or standing — without holding a T-pose.

# Download

- [:arrow_forward: Releases](https://github.com/strakacher21/FBT_Relay/releases)
- Clone: `https://github.com/strakacher21/FBT_Relay.git`


# Install

**Installer** — run `FBT_Relay-Setup-<version>.exe`. It installs per-user into `%LOCALAPPDATA%\Programs\FBT Relay`, creates shortcuts, registers the bundled SteamVR driver and autostart, and adds an uninstaller. Uninstalling keeps user data in `%APPDATA%\vrcal`.

**Portable** — extract the entire `FBT_Relay-Portable-<version>.zip` and run `FBT_Relay.exe`. On the first normal launch it registers the bundled driver and SteamVR autostart for its current folder. If you move the folder, run the exe again. Remove the integration with `FBT_Relay.exe remove-integration`.

**From source** — `pip install -r requirements.txt`, then `python -m fbt_relay install-integration` and `python -m fbt_relay`.

If SteamVR is installed after FBT Relay, run `FBT_Relay.exe install-integration`.

**SteamVR driver integration** — from a repository checkout, run `.\tools\install_slimevr_takeover.ps1` (add `-RestartSteamVR` if SteamVR is running). It installs the FBT Relay driver and tracker render model and backs up SlimeVR's original driver. Restore the stock setup with `.\tools\restore_slimevr_takeover.ps1 -RestartSteamVR`. Re-run the install script after a SlimeVR update replaces its driver.

# How it works

- Roles: `WAIST`, `CHEST`, `LEFT_FOOT`, `RIGHT_FOOT`, `LEFT_KNEE`, `RIGHT_KNEE`, `LEFT_ELBOW`, `RIGHT_ELBOW`.
- The **Trackers & Offsets** panel stores offsets in `%APPDATA%\vrcal\custom_offsets.json`. The driver reads this file and applies position and rotation offsets relative to the body's facing direction. `body_offsets.json` and profile offsets are not used.
- For VRChat calibration the bridge sends a synthetic T-pose built from the built-in body proportions to the driver.
- Trackers are drawn with SlimeVR's `tracker.gltf` model with baked studio shading. The original model, attribution, and licenses are in `third_party/slimevr/`.

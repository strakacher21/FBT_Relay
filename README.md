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


FBT Relay applies per-tracker position and rotation offsets to SlimeVR trackers inside a forked SlimeVR SteamVR driver. The original `human://...` trackers stay in place — there are no `fbtrelay://` proxy trackers on the live path. **Calibration works in any pose** — sitting, lying down, or standing — without holding a T-pose.

# Download

- [:arrow_forward: Releases](https://github.com/strakacher21/FBT_Relay/releases)
- Clone: `https://github.com/strakacher21/FBT_Relay.git`


# Install

**Installer** — run `FBT_Relay-Setup-<version>.exe`. It installs per-user into `%LOCALAPPDATA%\Programs\FBT Relay`, creates shortcuts, registers the bundled SteamVR driver and autostart, and adds an uninstaller. Uninstalling keeps user data in `%APPDATA%\vrcal`.

**Portable** — extract the entire `FBT_Relay-Portable-<version>.zip` and run `FBT_Relay.exe`. On the first normal launch it registers the bundled driver and SteamVR autostart for its current folder. If you move the folder, run the exe again. Remove the integration with `FBT_Relay.exe remove-integration`.

**From source** — `pip install -r requirements.txt`, then `python -m fbt_relay install-integration` and `python -m fbt_relay`.

If SteamVR is installed after FBT Relay, run `FBT_Relay.exe install-integration`.

**Takeover driver (current build)** — from the repository, run `.\tools\install_slimevr_takeover.ps1` (add `-RestartSteamVR` if SteamVR is running). The script backs up the original SlimeVR driver and switches FBT Relay to takeover mode. Roll back with `.\tools\restore_slimevr_takeover.ps1 -RestartSteamVR`. A SlimeVR update may replace its driver — rerun the install script afterwards.

# How it works

- Roles: `WAIST`, `CHEST`, `LEFT_FOOT`, `RIGHT_FOOT`, `LEFT_KNEE`, `RIGHT_KNEE`, `LEFT_ELBOW`, `RIGHT_ELBOW`.
- GUI offsets (`custom_offsets.json`) are read by the forked SlimeVR driver and applied live to the original trackers. The optional `body_offsets.json` and legacy profile offsets are not applied by the takeover driver yet.
- The synthetic VRChat calibration T-pose always uses the built-in body proportions; importing proportions from SlimeVR is not required.
- Trackers are drawn with SlimeVR's `tracker.gltf` model with baked studio shading. The original model, attribution, and licenses are in `third_party/slimevr/`.

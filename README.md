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

# Why I built this

I started FBT Relay because I was missing the freedom to position each tracker on my own. I used Standable for a long time and liked how it automatically aligns trackers during VRChat calibration, but over time I realized it was overkill for my task: what I mostly needed from it was that alignment. So I decided to vibe-code my own tool that combines automatic alignment with manual position and rotation tuning for each tracker.

# Download

- [:arrow_forward: Releases](https://github.com/strakacher21/FBT_Relay/releases)
- Clone: `https://github.com/strakacher21/FBT_Relay.git`


# Install

**Installer** — run `FBT_Relay-Setup-<version>.exe`. It installs per-user into `%LOCALAPPDATA%\Programs\FBT Relay`, creates shortcuts, installs the FBT Relay SteamVR driver and tracker render model (backing up SlimeVR's original driver), registers autostart, and adds an uninstaller. Uninstalling restores the original SlimeVR driver and keeps user data in `%APPDATA%\vrcal`.

**Portable** — extract the entire `FBT_Relay-Portable-<version>.zip` and run `FBT_Relay.exe`. On the first normal launch it installs the FBT Relay SteamVR driver and tracker render model, and registers SteamVR autostart for its current folder. If you move the folder, run the exe again. `FBT_Relay.exe remove-integration` restores the original SlimeVR driver and removes the integration.

**From source** — `pip install -r requirements.txt`, then `python -m fbt_relay install-integration` and `python -m fbt_relay`.

If SteamVR or SlimeVR is installed after FBT Relay, run `FBT_Relay.exe install-integration`; for the portable build, launch `FBT_Relay.exe` again. Restart SteamVR after installing the driver if it was already running. After a SlimeVR update, run `FBT_Relay.exe install-integration` (or launch the portable exe) to reinstall the FBT Relay driver.

# How it works

- Roles: `WAIST`, `CHEST`, `LEFT_FOOT`, `RIGHT_FOOT`, `LEFT_KNEE`, `RIGHT_KNEE`, `LEFT_ELBOW`, `RIGHT_ELBOW`.
- The **Trackers & Offsets** panel stores offsets in `%APPDATA%\vrcal\custom_offsets.json`. The driver reads this file and applies position and rotation offsets relative to the body's facing direction. `body_offsets.json` and profile offsets are not used.
- For VRChat calibration the bridge sends a synthetic T-pose built from the built-in body proportions to the driver.
- Trackers are drawn with SlimeVR's `tracker.gltf` model with baked studio shading. The original model, attribution, and licenses are in `third_party/slimevr/`.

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


FBT Relay applies per-tracker position and rotation offsets to SlimeVR trackers directly in their SteamVR driver. Offsets act on SlimeVR's `human://...` devices, without separate proxy trackers. **Calibration works in any pose** — sitting, lying down, or standing — without having to hold a T-pose yourself.

# Why I built this

I started FBT Relay because I was missing the freedom to position each tracker on my own. I used Standable for a long time and liked how it automatically aligns trackers during VRChat calibration, but over time I realized it was overkill for my task: what I mostly needed from it was that alignment. So I decided to vibe-code my own tool that combines automatic alignment with manual position and rotation tuning for each tracker.

# Download

- [:arrow_forward: Releases](https://github.com/strakacher21/FBT_Relay/releases)
- Clone: `https://github.com/strakacher21/FBT_Relay.git`


# Install

**Installer** — run `FBT_Relay-Setup-<version>.exe`. It installs per-user into `%LOCALAPPDATA%\Programs\FBT Relay`, creates shortcuts, replaces SlimeVR's SteamVR driver (`driver_slimevr.dll`) with FBT Relay's fork and adds the tracker render model (keeping a backup of the original driver), registers autostart, and adds an uninstaller. Uninstalling restores the original SlimeVR driver, removes FBT Relay's render model, and keeps user data in `%APPDATA%\vrcal`.

**Portable** — extract the entire `FBT_Relay-Portable-<version>.zip` and run `FBT_Relay.exe`. On the first normal launch it replaces SlimeVR's SteamVR driver with FBT Relay's fork, adds the tracker render model, and registers SteamVR autostart for its current folder. If you move the folder, run the exe again. `FBT_Relay.exe remove-integration` restores the original SlimeVR driver and removes the integration.

**From source** — `pip install -r requirements.txt`, then `python -m fbt_relay install-integration` and `python -m fbt_relay`.

Before installing the integration, SlimeVR must be installed and launched at least once so that its SteamVR driver is registered. If SteamVR or SlimeVR is installed after FBT Relay, run `FBT_Relay.exe install-integration`; for the portable build, launch `FBT_Relay.exe` again. Restart SteamVR after installing the driver if it was already running. After a SlimeVR update, run `FBT_Relay.exe install-integration` (or launch the portable exe) to replace the driver with the FBT Relay fork again.

# How it works

- FBT Relay replaces SlimeVR's SteamVR driver with its fork and applies offsets directly to the original `human://...` trackers; there are no separate proxy trackers on the live path.
- Roles: `WAIST`, `CHEST`, `LEFT_FOOT`, `RIGHT_FOOT`, `LEFT_KNEE`, `RIGHT_KNEE`, `LEFT_ELBOW`, `RIGHT_ELBOW`.
- The **Trackers & Offsets** panel saves offsets to `%APPDATA%\vrcal\custom_offsets.json`. The driver reloads the file when it changes and applies position and rotation offsets relative to the body's horizontal facing direction (WAIST/CHEST). The **Apply offsets** switch disables this. `body_offsets.json` and offsets from `profiles.json` are not applied to live trackers; the profiles themselves are still used for avatar binding and OSC indices.
- During VRChat calibration the app detects the calibration in VRChat's log, sends a synthetic T-pose over `\\.\pipe\fbtrelay` built from the fixed built-in proportions in `default_body_proportions.json` (not the user's proportions), and confirms the calibration via OSC. The driver overrides the original trackers' poses while T-pose frames keep arriving and for up to 300 ms after the last one, then returns to the live SlimeVR stream. That is why you do not have to hold a T-pose yourself.
- Trackers are drawn with a model converted from SlimeVR's `tracker.gltf` to OBJ/MTL/PNG; the studio lighting is baked into the PNG. The original model, attribution, and licenses are in `third_party/slimevr/`.
- The role switches in the window currently affect which trackers are included in the synthetic T-pose, but do not disable offset application in the driver: it applies offsets to every role present in `custom_offsets.json`.

# Limitations and feedback

FBT Relay is a very young project: it has only just been created, and I built it alone, together with an AI, testing it mainly on my own setup. So it may well misbehave — and there are reasons for that: there is no team of testers and no long OpenVR driver experience behind it, and a lot depends on the versions and behaviour of SteamVR, SlimeVR, and VRChat, your hardware, trackers, avatar, and even VRChat's log format. A SlimeVR update can overwrite the driver, and an unusual configuration or future VRChat changes may break calibration. The synthetic T-pose is built from fixed proportions, not from yours.

If something does not work, if I have done something silly, or if you have wishes or criticism, feel free to write in [Issues](https://github.com/strakacher21/FBT_Relay/issues). I will be interested to answer everything and figure out where I messed up — or realize that I have created some silly thing :D

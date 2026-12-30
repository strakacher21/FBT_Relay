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

FBT Relay is a young project and may still work imperfectly. A lot depends on the versions and behavior of SteamVR, SlimeVR, and VRChat, your hardware, trackers, and avatar — and updates can break compatibility as well.

*About all mistakes and wishes or criticism, write me safely in [Issues](https://github.com/strakacher21/FBT_Relay/issues). I will be interested to answer everything or realize that I have created some silly thing :D*

# Download

- [:arrow_forward: Releases](https://github.com/strakacher21/FBT_Relay/releases)
- Clone: `https://github.com/strakacher21/FBT_Relay.git`


# Install

**Installer** — run `FBT_Relay-Setup-<version>.exe`. It installs the app for the current user, replaces SlimeVR's SteamVR driver with FBT Relay's fork (keeping a backup of the original), adds the tracker render model, and creates shortcuts and autostart. Uninstalling restores the original driver and keeps user data in `%APPDATA%\vrcal`.

**Portable** — extract the whole archive and run `FBT_Relay.exe`. To remove the integration, run `FBT_Relay.exe remove-integration`; it restores the original SlimeVR driver.

**From source** — `pip install -r requirements.txt`, then `python -m fbt_relay install-integration` and `python -m fbt_relay`.

SlimeVR must be installed and launched at least once. Restart SteamVR after installing the driver, and run `FBT_Relay.exe install-integration` again after a SlimeVR update.

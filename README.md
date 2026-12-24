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


FBT Relay reads live SlimeVR tracker poses from SteamVR (OpenVR) and publishes proxy FBT trackers through its own SteamVR driver. **Calibration works in any pose** — sitting, lying down, or standing — without holding a T-pose.

# Download

- [:arrow_forward: Releases](https://github.com/strakacher21/FBT_Relay/releases)
- Clone: `https://github.com/strakacher21/FBT_Relay.git`


# Install

**Installer** — run `FBT_Relay-Setup-<version>.exe`. It installs per-user into `%LOCALAPPDATA%\Programs\FBT Relay`, creates shortcuts, registers the bundled SteamVR driver and autostart, and adds an uninstaller. Uninstalling keeps user data in `%APPDATA%\vrcal`.

**Portable** — extract the entire `FBT_Relay-Portable-<version>.zip` and run `FBT_Relay.exe`. On the first normal launch it registers the bundled driver and SteamVR autostart for its current folder. If you move the folder, run the exe again. Remove the integration with `FBT_Relay.exe remove-integration`.

**From source** — `pip install -r requirements.txt`, then `python -m fbt_relay install-integration` and `python -m fbt_relay`.

If SteamVR is installed after FBT Relay, run `FBT_Relay.exe install-integration`.

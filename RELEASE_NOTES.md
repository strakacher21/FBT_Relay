<p align="center">
  <img src="https://raw.githubusercontent.com/strakacher21/FBT_Relay/main/fbt_relay_screenshot.png" alt="FBT Relay application window" width="100%">
</p>

**FBT Relay 1.1.2** is a re-release of the 1.1.2 build with corrected release files, a refreshed icon, and the first proper licensing cleanup.

FBT Relay applies per-tracker position and rotation offsets directly to SlimeVR's original `human://...` trackers in their SteamVR driver. It keeps manual per-tracker tuning in a desktop app and lets VRChat calibration work without holding a T-pose.

### What's in 1.1.2

- **Tracker model included:** the release now ships `slimevr_tracker.obj` in both the portable ZIP and installer. Previously a fresh 1.1.2 install could show no custom tracker model.
- **New icon:** bold white `FBT` with a dark-teal gear, with size-specific `.ico` frames (16–256 px) and a native DPI-aware titlebar icon.
- **Safer driver backup:** when SlimeVR has replaced the driver after an update, reinstalling the integration refreshes the backup; uninstalling then restores the correct original driver.
- **Licensing:** FBT Relay is now MIT-licensed, with upstream SlimeVR and Manrope font license notices included.
- **Cleanup:** removed obsolete test/dev scripts and legacy `.bat` launchers; refreshed README and screenshot.

### Install

Download `FBT_Relay-Setup-1.1.2.exe` (recommended) or the portable ZIP. Requires Windows, SteamVR, SlimeVR (with SteamVR tracker sharing), and VRChat. SlimeVR must be installed and launched at least once. Uninstalling restores SlimeVR's original driver and keeps settings in `%APPDATA%\vrcal`.

**Already downloaded 1.1.2 earlier?** Please re-download — this is the updated build.

<details>
<summary>Русское описание</summary>

**FBT Relay 1.1.2** — переиздание сборки 1.1.2 с исправленными файлами релиза, новой иконкой и первым нормальным оформлением лицензий.

FBT Relay применяет позиционные и поворотные смещения к оригинальным трекерам SlimeVR `human://...` прямо в их SteamVR-драйвере. Ручная настройка каждого трекера доступна в окне приложения, а калибровка VRChat работает в любой позе.

В этой версии: в portable-архив и установщик теперь входит `slimevr_tracker.obj`; новая иконка `FBT` с шестерёнкой; исправлено обновление бэкапа драйвера SlimeVR; добавлены лицензии; удалены устаревшие скрипты и обновлён README.

Если вы уже скачивали 1.1.2 раньше — скачайте заново, это исправленная сборка.

</details>

Feedback, bugs, ideas: [open an issue](https://github.com/strakacher21/FBT_Relay/issues).

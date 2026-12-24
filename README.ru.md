# **FBT Relay**

## FBT-помощник для [VRChat](https://hello.vrchat.com/).

___

<p align="center">
  <img src="fbt_relay_screenshot.png" alt="Окно приложения FBT Relay" width="100%">
</p>

___

<p align="center">
  <a href="README.md">🇬🇧 English</a>
  &nbsp;•&nbsp;
  <a href="README.ru.md">🇷🇺 Русский</a>
</p>


FBT Relay читает живые позы трекеров SlimeVR из SteamVR (OpenVR) и публикует прокси-трекеры FBT через собственный драйвер SteamVR. **Калибровка работает в любой позе** — сидя, лёжа или стоя, без T-позы.

# Скачать

- [:arrow_forward: Releases](https://github.com/strakacher21/FBT_Relay/releases)
- Клонировать: `https://github.com/strakacher21/FBT_Relay.git`

# Установка

**Установщик** — запусти `FBT_Relay-Setup-<версия>.exe`. Он ставит приложение для текущего пользователя в `%LOCALAPPDATA%\Programs\FBT Relay`, создаёт ярлыки, регистрирует встроенный драйвер SteamVR и автозапуск, добавляет деинсталлятор. При удалении данные в `%APPDATA%\vrcal` сохраняются.

**Portable** — полностью распакуй `FBT_Relay-Portable-<версия>.zip` и запусти `FBT_Relay.exe`. При первом обычном запуске он регистрирует встроенный драйвер и автозапуск SteamVR для текущей папки. Если перенести папку, запусти exe ещё раз. Снять интеграцию: `FBT_Relay.exe remove-integration`.

**Из исходников** — `pip install -r requirements.txt`, затем `python -m fbt_relay install-integration` и `python -m fbt_relay`.

Если SteamVR установлен позже FBT Relay, выполни `FBT_Relay.exe install-integration`.

# Как это работает

- Роли: `WAIST`, `CHEST`, `LEFT_FOOT`, `RIGHT_FOOT`, `LEFT_KNEE`, `RIGHT_KNEE`, `LEFT_ELBOW`, `RIGHT_ELBOW`.
- Эталон калибровки строится из встроенных пропорций тела относительно HMD; импорт пользовательских пропорций убран.
- Мост читает позы в raw-пространстве OpenVR, передаёт их в `\\.\pipe\fbtrelay`, а драйвер публикует восемь прокси `fbtrelay://`. Неиспользуемые роли помечаются как disconnected.
- Смещения GUI (`custom_offsets.json`) применяются вживую прямо в форкнутом SteamVR-драйвере SlimeVR (`driver/slimevr_takeover`), без прокси-трекеров `fbtrelay://`. Установка/откат: `tools/install_slimevr_takeover.ps1` / `tools/restore_slimevr_takeover.ps1`. Текущий takeover-драйвер пока не применяет необязательный `body_offsets.json`. Пользовательские данные лежат в `%APPDATA%\vrcal`.
- Трекеры рисуются моделью SlimeVR `tracker.gltf` (оригинал с атрибуцией лежит в `third_party/slimevr/`), сконвертированной для SteamVR в `driver/slimevr_takeover/resources/rendermodels/slimevr_tracker/`.

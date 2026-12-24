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


FBT Relay применяет позиционные и поворотные смещения к трекерам SlimeVR прямо внутри форкнутого SteamVR-драйвера SlimeVR. Оригинальные трекеры `human://...` остаются на месте — прокси-трекеров `fbtrelay://` на живом пути нет. **Калибровка работает в любой позе** — сидя, лёжа или стоя, без T-позы.

# Скачать

- [:arrow_forward: Releases](https://github.com/strakacher21/FBT_Relay/releases)
- Клонировать: `https://github.com/strakacher21/FBT_Relay.git`

# Установка

**Установщик** — запусти `FBT_Relay-Setup-<версия>.exe`. Он ставит приложение для текущего пользователя в `%LOCALAPPDATA%\Programs\FBT Relay`, создаёт ярлыки, регистрирует встроенный драйвер SteamVR и автозапуск, добавляет деинсталлятор. При удалении данные в `%APPDATA%\vrcal` сохраняются.

**Portable** — полностью распакуй `FBT_Relay-Portable-<версия>.zip` и запусти `FBT_Relay.exe`. При первом обычном запуске он регистрирует встроенный драйвер и автозапуск SteamVR для текущей папки. Если перенести папку, запусти exe ещё раз. Снять интеграцию: `FBT_Relay.exe remove-integration`.

**Из исходников** — `pip install -r requirements.txt`, затем `python -m fbt_relay install-integration` и `python -m fbt_relay`.

Если SteamVR установлен позже FBT Relay, выполни `FBT_Relay.exe install-integration`.

**Takeover-драйвер (текущая сборка)** — из репозитория запусти `.\tools\install_slimevr_takeover.ps1` (добавь `-RestartSteamVR`, если SteamVR запущен). Скрипт сохранит бэкап оригинального драйвера SlimeVR и переключит FBT Relay в takeover-режим. Откат: `.\tools\restore_slimevr_takeover.ps1 -RestartSteamVR`. Обновление SlimeVR может заменить его драйвер — после него запусти install-скрипт снова.

# Как это работает

- Роли: `WAIST`, `CHEST`, `LEFT_FOOT`, `RIGHT_FOOT`, `LEFT_KNEE`, `RIGHT_KNEE`, `LEFT_ELBOW`, `RIGHT_ELBOW`.
- Смещения GUI (`custom_offsets.json`) читает форкнутый драйвер SlimeVR и вживую применяет их к оригинальным трекерам. Необязательный `body_offsets.json` и старые профильные смещения takeover-драйвер пока не применяет.
- Синтетическая T-поза для калибровки VRChat всегда строится по встроенным пропорциям тела; импортировать пропорции из SlimeVR не нужно.
- Трекеры рисуются моделью SlimeVR `tracker.gltf` с запечённым студийным освещением. Оригинал модели, атрибуция и лицензии лежат в `third_party/slimevr/`.

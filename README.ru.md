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


FBT Relay применяет позиционные и поворотные смещения к трекерам SlimeVR прямо в их SteamVR-драйвере. Смещения применяются к устройствам SlimeVR `human://...` без отдельных прокси-трекеров. **Калибровка работает в любой позе** — сидя, лёжа или стоя, без T-позы.

# Скачать

- [:arrow_forward: Releases](https://github.com/strakacher21/FBT_Relay/releases)
- Клонировать: `https://github.com/strakacher21/FBT_Relay.git`

# Установка

**Установщик** — запусти `FBT_Relay-Setup-<версия>.exe`. Он ставит приложение для текущего пользователя в `%LOCALAPPDATA%\Programs\FBT Relay`, создаёт ярлыки, устанавливает драйвер FBT Relay для SteamVR и модель отрисовки трекеров (сохраняя бэкап оригинального драйвера SlimeVR), регистрирует автозапуск и добавляет деинсталлятор. При удалении оригинальный драйвер SlimeVR восстанавливается, а данные в `%APPDATA%\vrcal` сохраняются.

**Portable** — полностью распакуй `FBT_Relay-Portable-<версия>.zip` и запусти `FBT_Relay.exe`. При первом обычном запуске он устанавливает драйвер FBT Relay для SteamVR и модель отрисовки трекеров, а также регистрирует автозапуск SteamVR для текущей папки. Если перенести папку, запусти exe ещё раз. `FBT_Relay.exe remove-integration` вернёт оригинальный драйвер SlimeVR и удалит интеграцию.

**Из исходников** — `pip install -r requirements.txt`, затем `python -m fbt_relay install-integration` и `python -m fbt_relay`.

Если SteamVR или SlimeVR установлены позже FBT Relay, выполни `FBT_Relay.exe install-integration`; для portable-сборки просто запусти `FBT_Relay.exe` снова. Перезапусти SteamVR после установки драйвера, если он уже был запущен. После обновления SlimeVR запусти `FBT_Relay.exe install-integration` (или открой portable exe), чтобы снова установить драйвер FBT Relay.

# Окно и трей

FBT Relay запускается в обычном окне. Закрытие окна (X) сворачивает приложение в область уведомлений, и программа продолжает работать. Двойной щелчок по значку в трее или пункт **Открыть FBT Relay** возвращает окно. Пункт **Выход** в меню трея полностью завершает программу; смещения сохраняются при сворачивании и выходе.

Переключатель **Язык** в верхней панели переключает окно, меню трея и SteamVR-оверлей между английским (по умолчанию) и русским. Выбор сохраняется в `%APPDATA%\vrcal\settings.json`.

# Как это работает

- Роли: `WAIST`, `CHEST`, `LEFT_FOOT`, `RIGHT_FOOT`, `LEFT_KNEE`, `RIGHT_KNEE`, `LEFT_ELBOW`, `RIGHT_ELBOW`.
- Панель **Trackers & Offsets** сохраняет смещения в `%APPDATA%\vrcal\custom_offsets.json`. Драйвер читает этот файл и применяет смещения позиции и поворота относительно направления корпуса. `body_offsets.json` и профильные смещения не используются.
- Для калибровки VRChat мост отправляет драйверу синтетическую T-позу, построенную по встроенным пропорциям тела.
- Трекеры рисуются моделью SlimeVR `tracker.gltf` с запечённым студийным освещением. Оригинал модели, атрибуция и лицензии лежат в `third_party/slimevr/`.

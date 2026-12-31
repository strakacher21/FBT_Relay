"""UI translations for FBT Relay. English is the default language."""
from __future__ import annotations

DEFAULT_LANGUAGE = "en"
LANGUAGES = {"en": "English", "ru": "Русский"}

_RU = {
    # Main window
    "Reset All": "Сбросить всё",
    "Import Offsets…": "Импорт смещений…",
    "Export Offsets…": "Экспорт смещений…",
    "Apply offsets": "Применять смещения",
    "Reset": "Сброс",
    "Position (cm)": "Позиция (см)",
    "Rotation (°)": "Поворот (°)",
    "Language": "Язык",
    "Autostart FBT Relay": "Автозапуск FBT Relay",
    "Minimize to tray": "Свернуть в трей",
    "Offsets": "Смещения",
    "Preset {n}": "Шаблон {n}",
    "No templates": "Нет шаблонов",
    "Rename": "Переименовать",
    "Delete": "Удалить",
    "Template name cannot be empty": "Название шаблона не может быть пустым",
    "A template with this name already exists": "Шаблон с таким именем уже существует",
    "Delete template “{name}”?": "Удалить шаблон «{name}»?",
    "Invalid templates file": "Некорректный файл шаблонов",
    "Template names must be unique": "Названия шаблонов должны быть уникальными",
    "Could not save templates: {error}": "Не удалось сохранить шаблоны: {error}",
    "Not connected": "Не подключен",
    "Connection lost": "Связь потеряна",
    "Connected · No offsets applied": "Подключён · Без смещений",
    "Connected · Offsets applied": "Подключён · Со смещениями",
    "Saved": "Сохранено",
    "Exported": "Экспортировано",
    "Imported": "Импортировано",
    "Save failed: {error}": "Ошибка сохранения: {error}",
    "Could not save tracker roles: {error}": "Не удалось сохранить роли трекеров: {error}",
    "Could not save language: {error}": "Не удалось сохранить язык: {error}",
    "Could not save autostart: {error}": "Не удалось сохранить автозапуск: {error}",
    "Could not update autostart: {error}": "Не удалось изменить автозапуск: {error}",
    "Could not save minimize to tray: {error}": "Не удалось сохранить сворачивание в трей: {error}",
    "Export offset settings": "Экспорт настроек смещений",
    "Import offset settings": "Импорт настроек смещений",
    "All files": "Все файлы",
    "Could not export offsets: {error}": "Не удалось экспортировать смещения: {error}",
    "Could not import offsets: {error}": "Не удалось импортировать смещения: {error}",
    "Could not open the folder: {error}": "Не удалось открыть папку: {error}",
    "{label} must contain three numbers": "{label}: должно быть три числа",
    "JSON object expected": "Ожидался JSON-объект",
    "Missing offsets object": "Отсутствует объект offsets",
    "{role} must be an object": "{role}: ожидался объект",
    "Reset all tracker offsets to zero?\n\nThis cannot be undone.": "Сбросить все смещения трекеров?\n\nЭто действие нельзя отменить.",
    # Tracker roles
    "Waist": "Талия",
    "Chest": "Грудь",
    "Left Foot": "Левая стопа",
    "Right Foot": "Правая стопа",
    "Left Knee": "Левое колено",
    "Right Knee": "Правое колено",
    "Left Elbow": "Левый локоть",
    "Right Elbow": "Правый локоть",
    # Axes
    "Right": "Вправо",
    "Up": "Вверх",
    "Forward": "Вперёд",
    "Pitch": "Тангаж",
    "Yaw": "Рыскание",
    "Roll": "Крен",
    # Tray menu
    "Open FBT Relay": "Открыть FBT Relay",
    "Exit": "Выход",
    # SteamVR overlay
    "starting...": "запуск...",
    "bridge failed: {error}": "мост упал: {error}",
    "capturing T-pose (2 s)...": "захват T-позы (2 с)...",
    "no data from SlimeVR": "нет данных от SlimeVR",
    "T-pose saved ({count} trackers)": "T-поза сохранена (трекеров: {count})",
    "offsets reset": "смещения сброшены",
    "T-pose (2 s)": "T-поза (2 с)",
    "Reset offsets": "Сбросить смещения",
    "Save": "Сохранить",
    "Profile: {name}": "Профиль: {name}",
    "Trackers in stream: {roles}/8": "Трекеров в потоке: {roles}/8",
    "Non-zero offsets: {non_zero}": "Поправок ненулевых: {non_zero}",
    "Press “T-pose” and hold it for 2 seconds": "Нажми «T-поза» и постой в T-позе 2 секунды",
}

TRANSLATIONS = {"ru": _RU}


def normalize_language(value: str | None) -> str:
    code = (value or "").strip().lower()
    return code if code in LANGUAGES else DEFAULT_LANGUAGE


def tr(language: str, text: str, **values) -> str:
    translated = TRANSLATIONS.get(normalize_language(language), {}).get(text, text)
    return translated.format(**values) if values else translated

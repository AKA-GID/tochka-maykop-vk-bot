import json
from pathlib import Path

CATEGORIES = {
    "other": ("другое", "прочее"),
    "roads": ("дорога", "дороги", "яма", "ямы", "тротуар"),
    "lighting": ("освещение", "фонарь", "фонари", "свет"),
    "trash": ("мусор", "свалка", "отходы"),
    "trees": ("деревья", "дерево", "ветки", "ветка", "зелень"),
}
ALIASES = {alias: k for k, names in CATEGORIES.items() for alias in (k, *names)}
LABELS = json.loads(Path(__file__).with_name("labels.json").read_text(encoding="utf-8"))
ICONS = {"roads": "🛣️", "lighting": "💡", "trash": "🗑️", "trees": "🌳", "other": "📍"}
CATEGORY_BUTTONS = {key: f"{ICONS[key]} {label}" for key, label in LABELS.items()}
PRESETS = {
    "other": ("Разбита скамейка", "Повреждена остановка", "Сломана ограда"),
    "roads": ("Яма на дороге", "Разбит тротуар", "Повреждён бордюр"),
    "lighting": ("Фонарь не горит", "Фонарь мигает", "Не освещена улица"),
    "trash": ("Баки переполнены", "Мусор на земле", "Образовалась свалка"),
    "trees": ("Упало дерево", "Сломалась ветка", "Засохло дерево"),
}

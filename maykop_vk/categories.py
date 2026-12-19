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

# Append to preserve the original VK button indices, including old drafts.
WINTER = json.loads(Path(__file__).with_name("winter.json").read_text(encoding="utf-8"))
WINTER_OPTIONS = tuple((key, title) for key, titles in WINTER.items() for title in titles)
for category, titles in WINTER.items():
    PRESETS[category] += tuple(titles)


def preset(category, index):
    options = PRESETS.get(category, ())
    if index.isascii() and index.isdigit() and len(index) == 1 and int(index) < len(options):
        return options[int(index)]
    return None

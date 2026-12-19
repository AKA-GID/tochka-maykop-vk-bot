import re

from .categories import CATEGORIES, CATEGORY_BUTTONS, PRESETS
from .prompts import button, keyboard, map_button
from .geography import in_city, place_label

OUTCOMES = {"approved": "Одобрено", "rejected": "Отклонено",
            "clarification": "Нужно уточнение. Заявка скрыта"}


def moderate(reports, actor, action):
    after, notice, editing = 0, "", None
    match = re.fullmatch(r"mod:([a-z]+[0-9]?):([1-9]\d{0,17}):([1-9]\d{0,17})", action)
    if match:
        command, number, version = match.groups()
        number, version = int(number), int(version)
        if command == "next":
            after = number
        elif command in ("edit", "title"):
            after, editing = number - 1, command
        elif command in CATEGORIES or command in OUTCOMES or command.startswith("title"):
            ok = reports.change(actor, number, version, command)
            if ok:
                notice = f"№{number} · " + OUTCOMES.get(command, "Карточка изменена")
            else:
                notice = "Нет изменений. Проверьте актуальную карточку."
            after = number - 1
    count, item = reports.queue(after)
    menu = [button("В меню", "mod:exit")]
    heading = (notice + "\n\n" if notice else "") + f"В очереди: {count}"
    if not item:
        return heading, keyboard([button("Обновить", "mod")], menu), None

    def key(label, cmd, color="default"):
        return button(label, f"mod:{cmd}:{item.id}:{item.version}", color=color)

    rows = [
        [key("Одобрить", "approved", "positive"), key("Отклонить", "rejected", "negative")],
        [key("Уточнить", "clarification"), key("Следующая", "next")],
        [key("Изменить категорию", "edit"), key("Название на карте", "title")],
    ]
    inside = in_city(item.lat, item.lon)
    if not inside:
        rows[0] = rows[0][1:]
    if editing == "title" and item.id == number and item.version == version:
        rows = [[key(title, "title" + str(i))] for i, title in enumerate(PRESETS[item.category])]
        rows.append([button("К очереди", "mod")])
    elif editing == "edit" and item.id == number and item.version == version:
        choices = [key(label, cat) for cat, label in CATEGORY_BUTTONS.items() if cat != item.category]
        rows = [choices[:2], choices[2:], [button("К очереди", "mod")]]
    point = place_label(item.lat, item.lon)
    if inside:
        rows.append([map_button(item.lat, item.lon)])
    text = (f"{heading} · №{item.id}\n{CATEGORY_BUTTONS[item.category]}\n"
            f"На карте после одобрения: {item.title}\n"
            f"📍 {point} · © OpenStreetMap\n"
            f"Фото: {'вложение' if item.attachment else 'нет'}\n"
            f"Текст жителя (приватно): «{item.description or '—'}»")
    return text, keyboard(*rows, menu), item.attachment

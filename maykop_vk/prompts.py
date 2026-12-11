import json

from .categories import CATEGORY_BUTTONS, PRESETS


WELCOME = ("👋 Это «Точка Майкоп». Здесь можно сообщить о проблеме в городе. "
           "Это независимый пилот, не официальный канал мэрии.\n\n"
           "Чтобы начать, нажмите «Новая заявка» или напишите «начать».")
CATEGORIES_TEXT = "1️⃣ К какой теме относится проблема? Выберите: дороги, освещение, мусор или деревья."
PRIVACY = "Не отправляйте телефоны, лица, номера машин и другие личные данные."


def button(label, action, revision="", color="default"):
    payload = json.dumps({"tm": action, "rev": revision}, separators=(",", ":"))
    return {"action": {"type": "text", "label": label, "payload": payload},
            "color": color}


def keyboard(*rows):
    return {"one_time": False, "inline": False, "buttons": list(rows)}


def report_notice(report_id, status):
    outcome = {
        "pending": "передана на проверку модератору",
        "approved": "одобрена модератором",
        "rejected": "отклонена",
        "unpublished": "снята с публикации",
    }[status]
    return f"Заявка №{report_id} {outcome}. Это не обращение в мэрию."


def render_prompt(stage, draft, photos_enabled):
    rev = draft.get("rev", "")
    cancel = [button("Отмена", "cancel", rev)]
    cancel_hint = "\n\nЧтобы удалить черновик, напишите «отмена»."
    if stage not in ("welcome", "category"):
        cancel.insert(0, button("Назад", "back", rev))
        cancel_hint += ' Для возврата напишите «назад».'
    if draft.get("editing"):
        cancel.insert(0, button("Продолжить", "resume", rev, "primary"))
        cancel_hint += ' Чтобы сохранить введённые данные и выйти из редактирования, напишите «продолжить».'
    if stage == "welcome":
        return WELCOME, keyboard([button("➕ Новая заявка", "start", color="primary")])
    if stage == "category":
        keys = [button(label, "cat:" + cat, rev, "primary") for cat, label in CATEGORY_BUTTONS.items()]
        return CATEGORIES_TEXT + cancel_hint, keyboard(keys[:2], keys[2:], cancel)
    if stage == "description":
        if draft.get("custom"):
            return "2️⃣ Напишите в одном сообщении, что случилось. " + PRIVACY + cancel_hint, keyboard(cancel)
        choices = PRESETS[draft["category"]]
        keys = [[button(label, "desc:" + str(i), rev, "primary")] for i, label in enumerate(choices)]
        return ("2️⃣ Что именно случилось? Выберите готовый вариант или напишите своими словами. "
                + PRIVACY + cancel_hint,
                keyboard(*keys, [button("✍️ Написать самому", "edit", rev)], cancel))
    if stage == "location":
        payload = json.dumps({"tm": "geo", "rev": rev}, separators=(",", ":"))
        locate = [{"action": {"type": "location", "payload": payload}}]
        return ("3️⃣ Отметьте на карте место проблемы, а не то, где вы сейчас. Нажмите кнопку с меткой внизу чата. "
                "Если кнопки нет: скрепка 📎 → «Место». Не отмечайте частное жильё." + cancel_hint,
                keyboard(locate, cancel))
    if stage == "photo":
        if photos_enabled:
            prompt = ("4️⃣ Фото не обязательно. Чтобы добавить снимок: скрепка 📎 → «Фото». "
                      "Если снимка нет, нажмите «Без фото» или напишите «без фото». " + PRIVACY)
        else:
            prompt = "4️⃣ Фото в этом чате сейчас отключены. Нажмите «Без фото» или напишите «без фото»."
        return prompt + cancel_hint, keyboard([button("➡️ Без фото", "photo_skip", rev, "primary")], cancel)
    cat = CATEGORY_BUTTONS[draft["category"]]
    photo = "приложено" if draft.get("photo") else "не приложено"
    prompt = (
        f"📋 Проверьте заявку\n\n{cat}\nОписание: {draft['description']}\n"
        f"📍 Место: по вашей отметке на карте\nФото: {photo}\n\n"
        "Заявку получит модератор пилота. Если всё верно, нажмите «Отправить на проверку» "
        "или напишите «отправить». Для другой отметки нажмите «Изменить место» или напишите «изменить место»."
    )
    return prompt + cancel_hint, keyboard(
        [button("✅ Отправить на проверку", "confirm", rev, "positive")],
        [button("📍 Изменить место", "geo_edit", rev)], cancel)

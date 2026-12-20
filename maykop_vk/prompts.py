import json
from datetime import datetime, timedelta, timezone

from .categories import CATEGORY_BUTTONS, PRESETS, WINTER_OPTIONS
from .geography import place_label


WELCOME = ("👋 Это «Точка Майкоп». Здесь можно сообщить о проблеме в городе. "
           "Это независимый пилот, не официальный канал мэрии.\n\n"
           "Чтобы начать, нажмите «Сообщить о проблеме» или напишите «начать».")
CATEGORIES_TEXT = "1️⃣ К какой теме относится проблема? Выберите: дороги, освещение, мусор, деревья или другое."
PRIVACY = "Не отправляйте телефоны, лица, номера машин и другие личные данные."


def winter_season():
    return datetime.now(timezone(timedelta(hours=3))).month in (11, 12, 1, 2, 3)


def button(label, action, revision="", color="default"):
    payload = json.dumps({"tm": action, "rev": revision}, separators=(",", ":"))
    return {"action": {"type": "text", "label": label, "payload": payload},
            "color": color}


def map_button(lat, lon):
    return {"action": {"type": "open_link", "label": "Показать на карте",
                       "link": f"https://yandex.ru/maps/?pt={lon},{lat}&z=18",
                       "payload": '{"tm":"map"}'}}


def keyboard(*rows):
    return {"one_time": False, "inline": False, "buttons": list(rows)}


def report_notice(report_id, status):
    outcome = {
        "pending": "передана на проверку модератору",
        "clarification": "нуждается в уточнении",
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
        return WELCOME, keyboard([button("Сообщить о проблеме", "start", color="primary")])
    if stage == "category":
        keys = [button(label, "cat:" + cat, rev, "primary") for cat, label in CATEGORY_BUTTONS.items()]
        if draft.get("winter"):
            options = [title for _, title in WINTER_OPTIONS]
            winter = [[button(title, "winter:" + str(i), rev)] for i, title in enumerate(options, 1)]
            hint = "Что случилось? Выберите вариант или пришлите его номер.\n" + "\n".join(
                f"{i}. {label}" for i, label in enumerate(options, 1))
            return hint, keyboard(*winter, [button("Назад", "back", rev)], cancel)
        rows = [keys[:2], keys[2:4], keys[4:]]
        hint = CATEGORIES_TEXT
        if not draft.get("editing") and winter_season():
            rows.insert(0, [button("❄️ Снег и лёд", "winter", rev)])
            hint += " Для снега и льда напишите «зима»."
        return hint + cancel_hint, keyboard(*rows, cancel)
    change = [button("Сменить категорию", "category_edit", rev)]
    if stage in ("description", "location"):
        payload = json.dumps({"tm": "geo", "rev": rev}, separators=(",", ":"))
        locate = [{"action": {"type": "location", "payload": payload}}]
        prompt = ("Пришлите фото и " if photos_enabled and not draft.get("photo") else "Укажите ")
        prompt += ("точку проблемы. В ВК: скрепка 📎 → «Место» или пришлите координаты "
                   "через запятую (широта, долгота). Проверьте, что это место проблемы. ")
        rows = [locate]
        if stage == "description":
            prompt += "Описание необязательно. Можно выбрать вариант или написать свой текст. "
            if not draft.get("custom"):
                choices = PRESETS[draft["category"]]
                rows.extend([button(label, "desc:" + str(i), rev)] for i, label in enumerate(choices))
                rows.append([button("Написать самому", "edit", rev)])
        return prompt + PRIVACY + cancel_hint, keyboard(*rows, change, cancel)
    if stage == "photo":
        prompt = "Пришлите фото через скрепку. " if photos_enabled else "Фото отключены. "
        return (prompt + "Можно продолжить без фото. " + PRIVACY + cancel_hint,
                keyboard([button("Без фото", "photo_skip", rev)], change, cancel))
    cat = CATEGORY_BUTTONS[draft["category"]]
    photo = "приложено" if draft.get("photo") else "не приложено"
    point = place_label(draft["lat"], draft["lon"])
    description = draft.get("description", "Без описания")
    if draft.get("preset") in PRESETS[draft["category"]] and draft["preset"] != description:
        description = draft["preset"] + "\n" + description
    prompt = (
        f"Проверьте заявку · {cat}\n{description}\nФото: {photo}\n"
        f"📍 {point} · © OpenStreetMap\n"
        "После одобрения место, категория и краткое название появятся на карте. Не отмечайте частное жильё. "
        "Нажимая «Отправить», вы подтверждаете, что проблема именно здесь. "
        "Можно написать «изменить место» или «отправить»."
    )
    return prompt, keyboard([map_button(draft["lat"], draft["lon"])],
                            [button("Отправить", "confirm", rev, "positive")],
                            [button("Изменить место", "geo_edit", rev)], change, cancel)

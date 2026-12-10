import json
import math

from .transport import InputRejected


CATEGORIES = {
    "roads": ("дорога", "дороги", "яма", "ямы", "тротуар"),
    "lighting": ("освещение", "фонарь", "фонари", "свет"),
    "trash": ("мусор", "свалка", "отходы"),
    "trees": ("деревья", "дерево", "ветки", "ветка", "зелень"),
}
ALIASES = {alias: k for k, names in CATEGORIES.items() for alias in (k, *names)}
CATEGORY_BUTTONS = {
    "roads": "🛣️ Дороги", "lighting": "💡 Освещение",
    "trash": "🗑️ Мусор", "trees": "🌳 Деревья",
}
PRESETS = {
    "roads": ("Яма на дороге", "Разбит тротуар", "Повреждён бордюр"),
    "lighting": ("Фонарь не горит", "Фонарь мигает", "Не освещена улица"),
    "trash": ("Баки переполнены", "Мусор на земле", "Образовалась свалка"),
    "trees": ("Упало дерево", "Сломалась ветка", "Засохло дерево"),
}
WELCOME = ("👋 Это «Точка Майкоп». Здесь можно сообщить о проблеме в городе. "
           "Это независимый пилот, не официальный канал мэрии.\n\n"
           "Чтобы начать, нажмите «Новая заявка» или напишите «начать».")
CATEGORIES_TEXT = "1️⃣ К какой теме относится проблема? Выберите: дороги, освещение, мусор или деревья."
PRIVACY = "Не отправляйте телефоны, лица, номера машин и другие личные данные."
TEXT_ACTIONS = {
    "начать": "start", "старт": "start", "/start": "start", "новая заявка": "start",
    "отмена": "cancel", "/cancel": "cancel", "без фото": "photo_skip",
    "удалить фото": "photo_skip", "пропустить фото": "photo_skip",
    "отправить": "confirm", "отправить на проверку": "confirm", "/send": "confirm",
    "написать самому": "edit", "изменить место": "geo_edit", "помощь": "help", "/help": "help",
}


def button(label, action, revision="", color="default"):
    payload = json.dumps({"tm": action, "rev": revision}, separators=(",", ":"))
    return {"action": {"type": "text", "label": label, "payload": payload},
            "color": color}


def keyboard(*rows):
    return {"one_time": False, "inline": False, "buttons": list(rows)}


def incoming_action(msg, text):
    # VK returns a JSON string under message.payload for ordinary text buttons.
    if "payload" in msg and msg["payload"] not in (None, ""):
        raw = msg["payload"]
        try:
            payload = json.loads(raw) if isinstance(raw, str) and len(raw) <= 255 else None
        except ValueError:
            payload = None
        if isinstance(payload, dict) and isinstance(payload.get("tm"), str):
            return payload["tm"], payload.get("rev"), True
        # Older VK community "Начать" buttons may send VK's standard start marker.
        if payload == {"command": "start"}:
            return "start", "", True
        return "", None, True
    cmd = text.casefold().strip(" !.")
    if cmd in ALIASES:
        return "cat:" + ALIASES[cmd], None, False
    return TEXT_ACTIONS.get(cmd), None, False

def geo_from(message):
    geo = message.get("geo")
    if not isinstance(geo, dict):
        return None
    point = geo.get("coordinates")
    if isinstance(point, str):
        point = point.split()
    elif isinstance(point, dict):
        point = (point.get("latitude"), point.get("longitude"))
    if not isinstance(point, (list, tuple)) or len(point) != 2 or any(type(v) is bool for v in point):
        return None
    try:
        a, b = map(float, point)
    except (TypeError, ValueError, OverflowError):
        return None
    if math.isfinite(a) and math.isfinite(b) and abs(a) <= 90 and abs(b) <= 180:
        return a, b
    return None

class Conversation:
    def __init__(self, backend, photos):
        self.backend = backend
        self.photos = photos

    def advance(self, draft, msg, digest):
        text = msg.get("text", "")
        text = text.strip() if isinstance(text, str) else ""
        action, rev, from_button = incoming_action(msg, text)
        if from_button and action != "start" and (not action or not isinstance(rev, str)
                                                   or not draft or rev != draft.get("rev")):
            return draft, "Эта кнопка уже не действует. Используйте кнопки под новым сообщением."
        if action == "cancel":
            return {}, "Черновик удалён." if draft else "Нет активного черновика."
        if action in ("start", "help"):
            notice = "Заявка будет видна модератору. " + PRIVACY if action == "help" else ""
            return draft or {"started": True}, notice
        if action == "geo_edit":
            if self.stage(draft) == "review":
                draft.pop("lat", None)
                draft.pop("lon", None)
            return draft, ""
        if action == "photo_skip":
            if self.ready(draft) and (not from_button or self.stage(draft) in ("photo", "review")):
                draft.pop("photo", None)
                draft.pop("bad_photo", None)
                draft["photo_skipped"] = True
                return draft, "Продолжаем без фото."
            return draft, ""
        if action == "confirm":
            if not self.ready(draft) or draft.get("bad_photo") or (from_button and self.stage(draft) != "review"):
                return draft, "Заявка ещё не отправлена." if draft else ""
            data = {field: draft[field] for field in ("category", "description", "lat", "lon", "photo") if field in draft}
            try:
                report_id = self.backend.report(digest, data)
            except InputRejected:
                if "photo" in draft:
                    draft.pop("photo", None)
                    draft["bad_photo"] = True
                    return draft, "Не получилось принять фото. Попробуйте другое или продолжите без фото."
                return {}, "Не получилось принять заявку. Начните заново и проверьте описание и место."
            return {}, f"✅ Заявка №{report_id} передана на проверку модератору. Это не обращение в мэрию."
        if action == "edit":
            if draft.get("category") and (not from_button or self.stage(draft) == "description"):
                draft["custom"] = True
            return draft, ""
        if not from_button and draft.get("custom") and action and action.startswith("cat:"):
            action = None
        if action and action.startswith("desc:"):
            choices = PRESETS.get(draft.get("category"), ())
            index = action[5:]
            if self.stage(draft) != "description" or index not in ("0", "1", "2") or not choices:
                return draft, ""
            draft["description"] = choices[int(index)]
            draft.pop("custom", None)
            return draft, ""
        if action and action.startswith("cat:"):
            cat = action[4:]
            if cat not in CATEGORIES or (from_button and self.stage(draft) != "category"):
                return draft, ""
            if draft.get("category") != cat:
                draft.pop("description", None)
                draft.pop("custom", None)
            draft["category"] = cat
        elif from_button and action != "geo":
            return draft, ""
        notices = []
        point = geo_from(msg)
        if point:
            draft["lat"], draft["lon"] = point
        elif "geo" in msg or action == "geo":
            notices.append("Место не получено. Отметьте проблему на карте и отправьте геометку.")
        attachments = msg.get("attachments")
        photo = next((a for a in attachments[:20] if isinstance(a, dict) and a.get("type") == "photo"), None) if isinstance(attachments, list) else None
        if photo is not None:
            data_url = self.photos.get(photo.get("photo"))
            draft.pop("photo_skipped", None)
            if data_url:
                draft["photo"] = data_url
                draft.pop("bad_photo", None)
            else:
                draft["bad_photo"] = True
                draft.pop("photo", None)
                notices.append("Фото не удалось принять." if self.photos.enabled else "Фото в этом чате сейчас отключены.")
        # Commands/buttons are never stored as descriptions. Typed text and attachment
        # captions remain available to reports already in progress before this version.
        if not action and not from_button and draft.get("category") and text:
            if len(text) > 600:
                notices.append("Описание длиннее 600 символов. Напишите короче, пожалуйста.")
            else:
                draft["description"] = text
                draft.pop("custom", None)
        return draft, " ".join(notices)

    @staticmethod
    def ready(draft):
        return all(k in draft for k in ("category", "description", "lat", "lon"))

    def stage(self, draft):
        if not draft:
            return "welcome"
        if not draft.get("category"):
            return "category"
        if not draft.get("description"):
            return "description"
        if "lat" not in draft or "lon" not in draft:
            return "location"
        if draft.get("bad_photo") or (self.photos.enabled and not (draft.get("photo") or draft.get("photo_skipped"))):
            return "photo"
        return "review"

    def prompt(self, draft):
        stage = self.stage(draft)
        rev = draft.get("rev", "")
        cancel = [button("Отмена", "cancel", rev)]
        cancel_hint = "\n\nЧтобы удалить черновик, напишите «отмена»."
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
            if self.photos.enabled:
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

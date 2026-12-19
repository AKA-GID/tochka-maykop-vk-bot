from .categories import CATEGORIES, PRESETS, WINTER_OPTIONS, preset
from .geography import in_city
from .incoming import geo_from, incoming_action
from .prompts import PRIVACY, render_prompt, report_notice
from .reports import Reports
from .photos import private_attachment
from .transport import InputRejected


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
        if action == "back":
            if draft.pop("winter", None):
                return draft, ""
            return self.back(draft)
        if action == "winter":
            if self.stage(draft) in ("welcome", "category") and not draft.get("editing"):
                draft["winter"] = True
                return draft, ""
            if not from_button:
                action = None
        if draft.get("winter"):
            choice = text if not from_button else ""
            if action and action.startswith("winter:"):
                choice = action[7:]
            for i, (cat, title) in enumerate(WINTER_OPTIONS, 1):
                if choice in (str(i), title):
                    draft.pop("winter")
                    draft["category"] = cat
                    draft["preset"] = draft["description"] = title
                    return draft, ""
        if action == "resume":
            if draft.pop("editing", None):
                draft.pop("custom", None)
            return draft, ""
        if action == "category_edit":
            if draft.get("category"):
                draft["editing"] = "category"
            return draft, ""
        if action == "geo_edit":
            if self.stage(draft) == "review":
                draft["editing"] = "location"
            return draft, ""
        if action == "photo_skip":
            if self.ready(draft) and self.stage(draft) in ("photo", "review"):
                draft.pop("editing", None)
                draft.pop("attachment", None)
                draft.pop("photo", None)
                draft.pop("bad_photo", None)
                draft["photo_skipped"] = True
                return draft, "Продолжаем без фото."
            return draft, ""
        if action == "confirm":
            if isinstance(self.backend, Reports) and draft.get("photo") and not draft.get("attachment"):
                draft.pop("photo")
                draft["bad_photo"] = True
                return draft, "Пришлите фото ещё раз или продолжите без него."
            if (draft.get("editing") or not self.ready(draft) or draft.get("bad_photo")
                    or self.stage(draft) != "review"):
                return draft, "Заявка ещё не отправлена." if draft else ""
            if not in_city(draft["lat"], draft["lon"]):
                draft["editing"] = "location"
                return draft, "Точка за пределами Майкопа. Выберите другое место."
            data = {field: draft[field] for field in ("category", "description", "lat", "lon", "photo") if field in draft}
            if isinstance(self.backend, Reports):
                if draft.get("preset") in PRESETS[draft["category"]]:
                    data["title"] = draft["preset"]
                if draft.get("attachment"):
                    data["attachment"] = draft["attachment"]
            else:
                data.setdefault("description", "Без описания")
            try:
                report_id, status = self.backend.report(digest, data)
            except InputRejected:
                if isinstance(self.backend, Reports):
                    draft["editing"] = "location"
                    return draft, "Точка за пределами Майкопа. Выберите другое место."
                if "photo" in draft:
                    draft.pop("photo", None)
                    draft["bad_photo"] = True
                    return draft, "Не получилось принять фото. Попробуйте другое или продолжите без фото."
                return {}, "Не получилось принять заявку. Начните заново и проверьте описание и место."
            if isinstance(self.backend, Reports) and status == "pending":
                return {}, f"Заявка №{report_id} · На модерации"
            return {}, report_notice(report_id, status)
        if action == "edit":
            if self.stage(draft) == "description":
                draft["custom"] = True
            return draft, ""
        if not from_button and draft.get("custom") and action and action.startswith("cat:"):
            action = None
        if action and action.startswith("desc:"):
            choice = preset(draft.get("category"), action[5:])
            if self.stage(draft) != "description" or not choice:
                return draft, ""
            draft.pop("editing", None)
            draft["preset"] = draft["description"] = choice
            draft.pop("custom", None)
            return draft, ""
        if action and action.startswith("cat:"):
            cat = action[4:]
            if cat not in CATEGORIES or (from_button and self.stage(draft) != "category"):
                return draft, ""
            if draft.get("category") != cat:
                draft.pop("custom", None)
            draft.pop("editing", None)
            draft.pop("winter", None)
            draft["category"] = cat
        elif from_button and action != "geo":
            return draft, ""
        notices = []
        point = geo_from(msg)
        if not point and not action and draft.get("category") and "," in text:
            point = geo_from({"geo": {"coordinates": text.split(",")}})
            if point:
                text = ""
        if point and not in_city(*point):
            notices.append("Точка за пределами Майкопа. Пришлите точку в черте города.")
            if draft.get("category"):
                draft["editing"] = "location"
        elif point:
            if draft.get("editing") == "location":
                draft.pop("editing")
            draft["lat"], draft["lon"] = point
        elif "geo" in msg or action == "geo":
            notices.append("Место не получено. Отметьте проблему на карте и отправьте геометку.")
        attachments = msg.get("attachments")
        photo = next((a for a in attachments[:20] if isinstance(a, dict) and a.get("type") == "photo"), None) if isinstance(attachments, list) else None
        if photo is not None:
            if draft.get("editing") == "photo":
                draft.pop("editing")
            data_url = self.photos.get(photo.get("photo"))
            draft.pop("photo_skipped", None)
            draft.pop("attachment", None)
            reference = private_attachment(photo["photo"]) if data_url else None
            if data_url and (reference or not isinstance(self.backend, Reports)):
                if reference:
                    draft["attachment"] = reference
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
                if draft.get("editing") == "description":
                    draft.pop("editing")
                    draft.pop("preset", None)
                draft["description"] = text
                draft.pop("custom", None)
        return draft, " ".join(notices)

    @staticmethod
    def ready(draft):
        return all(k in draft for k in ("category", "lat", "lon"))

    def back(self, draft):
        stage = self.stage(draft)
        if stage == "description" and draft.pop("custom", None):
            return draft, ""
        previous = {
            "review": "photo" if self.photos.enabled else "location",
            "photo": "location",
            "location": "description",
            "description": "category",
        }
        if stage not in previous:
            return draft, ""
        draft["editing"] = previous[stage]
        return draft, "Черновик сохранён."

    def stage(self, draft):
        if draft.get("editing"):
            return draft["editing"]
        if not draft:
            return "welcome"
        if not draft.get("category"):
            return "category"
        if not draft.get("description") and "lat" not in draft and not draft.get("photo"):
            return "description"
        if "lat" not in draft or "lon" not in draft:
            return "location"
        if draft.get("bad_photo") or (self.photos.enabled and not (draft.get("photo") or draft.get("photo_skipped"))):
            return "photo"
        return "review"

    def prompt(self, draft):
        return render_prompt(self.stage(draft), draft, self.photos.enabled)

from .categories import CATEGORIES, PRESETS
from .incoming import geo_from, incoming_action
from .prompts import PRIVACY, render_prompt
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
        return render_prompt(self.stage(draft), draft, self.photos.enabled)

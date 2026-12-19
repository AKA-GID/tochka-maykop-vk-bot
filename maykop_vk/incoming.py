import json
import math

from .categories import ALIASES


TEXT_ACTIONS = {
    "снег и лёд": "winter", "снег и лед": "winter", "зима": "winter",
    "модерация": "mod", "сообщить о проблеме": "start",
    "назад": "back", "/back": "back", "продолжить": "resume",
    "начать": "start", "старт": "start", "/start": "start", "новая заявка": "start",
    "отмена": "cancel", "/cancel": "cancel", "без фото": "photo_skip",
    "удалить фото": "photo_skip", "пропустить фото": "photo_skip",
    "отправить": "confirm", "отправить на проверку": "confirm", "/send": "confirm",
    "написать самому": "edit", "изменить место": "geo_edit", "помощь": "help", "/help": "help",
}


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
    return TEXT_ACTIONS.get(text.casefold().strip(" !.?")), None, False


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

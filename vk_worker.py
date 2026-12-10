"""Private, outbound-only VK Bots Long Poll adapter for Точка Майкоп."""
import argparse
import base64
import hashlib
import json
import logging
import math
import os
import re
import sqlite3
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

API = "https://api.vk.com/method/"
GROUP_API = "5.199"
MAX_PHOTO = 2 * 1024 * 1024
MAX_REPLY = 4 * 1024 * 1024
PHOTO_SUFFIXES = ("userapi.com",)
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


class Temporary(Exception):
    """Retry without emitting exception data."""


class InputRejected(Exception):
    pass


class ConfigError(Exception):
    pass


class VKError(Exception):
    def __init__(self, code):
        self.code = code


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def https_host(url, match, *, query_ok=True):
    try:
        p = urlsplit(url)
        return bool(
            p.scheme == "https" and p.hostname and match(p.hostname)
            and p.port in (None, 443) and p.username is None and p.password is None
            and not p.fragment and (query_ok or not p.query)
            and not any(ord(ch) < 33 or ord(ch) > 126 or ch == "\\" for ch in url)
        )
    except (TypeError, ValueError):
        return False


class Transport:
    def __init__(self):
        # Also avoid environment proxies carrying tokens, media URLs or local traffic.
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def bytes(self, url, *, data=None, headers=None, cap=MAX_REPLY, timeout=12):
        req = Request(url, data=data, headers=headers or {})
        with self.opener.open(req, timeout=timeout) as response:
            if response.headers.get("Content-Encoding", "identity") != "identity":
                raise ValueError("unexpected content encoding")
            declared = response.headers.get("Content-Length")
            if declared is not None and not 0 <= int(declared) <= cap:
                raise ValueError("invalid or oversized document")
            blob = response.read(cap + 1)
            if len(blob) > cap:
                raise ValueError("oversized document")
            return blob, response.headers.get_content_type()

    def json(self, url, **kwargs):
        try:
            blob, _ = self.bytes(url, **kwargs)
            data = json.loads(blob)
            if isinstance(data, dict):
                return data
        except HTTPError:
            raise
        except (URLError, OSError, ValueError):
            pass
        raise Temporary()


class VK:
    def __init__(self, token, transport, version=GROUP_API):
        self.token, self.transport, self.version = token, transport, version

    def call(self, method, **params):
        try:
            result = self.transport.json(
                API + method, data=urlencode({**params, "access_token": self.token, "v": self.version}).encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        except HTTPError:
            raise Temporary() from None
        if "error" in result:
            error = result["error"]
            raise VKError(error.get("error_code") if isinstance(error, dict) else None)
        if "response" not in result:
            raise Temporary()
        return result["response"]

    def group(self, fallback, ref):
        def read(params):
            try:
                body = self.call("groups.getById", **params)
            except VKError as exc:
                if exc.code in (1, 6, 9, 10, 29):
                    raise Temporary() from None
                return None
            groups = body.get("groups", []) if isinstance(body, dict) else body
            if isinstance(groups, list) and len(groups) == 1 and isinstance(groups[0], dict):
                return groups[0]
            return None

        own = read({})
        own_id = positive(own.get("id")) if own else None
        own_ref = own.get("screen_name") if own else None
        if own_id and isinstance(own_ref, str) and own_ref.casefold() == ref.casefold():
            if fallback and fallback != own_id:
                raise ConfigError("VK_GROUP_ID не совпадает с сообществом ключа.")
            return own_id
        if own_id and isinstance(own_ref, str) and own_ref and not fallback:
            raise ConfigError("Ключ относится к другому адресу сообщества; проверьте VK_GROUP_REF.")
        named = read({"group_id": ref})
        named_id = positive(named.get("id")) if named else None
        if named_id:
            if (own_id and own_id != named_id) or (fallback and fallback != named_id):
                raise ConfigError("Ключ или VK_GROUP_ID относятся к другому сообществу.")
            return named_id
        if fallback and own_id == fallback and not own_ref:
            return fallback  # Explicit pin verified by the token itself.
        raise ConfigError("Не удалось подтвердить ID сообщества. Проверьте VK_GROUP_REF и VK_GROUP_ID.")

    def check_permissions(self):
        try:
            result = self.call("groups.getTokenPermissions")
        except VKError as exc:
            if exc.code in (1, 6, 9, 10, 29):
                raise Temporary() from None
            raise ConfigError("VK не подтвердил права ключа сообщества.") from None
        perms = result.get("permissions") if isinstance(result, dict) else None
        if not isinstance(perms, list) or not any(
            isinstance(perm, dict) and perm.get("name") == "messages" and positive(perm.get("setting"))
            for perm in perms
        ):
            raise ConfigError("Для ключа сообщества требуется право «Сообщения». VK не подтвердил его.")

    def check_settings(self, group):
        try:
            settings = self.call("groups.getLongPollSettings", group_id=group)
        except VKError as exc:
            if exc.code in (1, 6, 9, 10, 29):
                raise Temporary() from None
            raise ConfigError("VK не подтвердил настройки Bots Long Poll указанного сообщества.") from None
        if not isinstance(settings, dict) or settings.get("is_enabled") not in (True, 1, "1"):
            raise ConfigError("В сообществе отключён Bots Long Poll или VK не подтвердил его.")
        events = settings.get("events")
        if not isinstance(events, dict) or events.get("message_new") not in (True, 1, "1"):
            raise ConfigError("В Bots Long Poll не выбран тип события «Входящее сообщение» (message_new).")
        raw_version = settings.get("api_version")
        if not isinstance(raw_version, str) or not re.fullmatch(r"[0-9]{1,3}\.[0-9]{1,4}", raw_version):
            raise ConfigError("VK не подтвердил версию событий Bots Long Poll.")
        version = tuple(map(int, raw_version.split(".")))
        if version < (5, 103):
            raise ConfigError("В Bots Long Poll выберите версию API не ниже 5.103.")

    def longpoll_server(self, group):
        try:
            state = self.call("groups.getLongPollServer", group_id=group)
        except VKError as exc:
            if exc.code in (5, 7, 15, 27, 100, 203, 2000, 2001):
                raise ConfigError("VK отклонил запуск Long Poll: проверьте ключ, права и настройку сообщества.") from None
            raise Temporary() from None
        if not isinstance(state, dict) or not valid_ts(state.get("ts")) or not isinstance(state.get("key"), str):
            raise Temporary()
        url = state.get("server")
        if not isinstance(url, str) or not https_host(url, lambda host: bool(
            re.fullmatch(r"lp(?:[0-9]+)?\.vk\.(?:com|ru)", host)
        ), query_ok=False):
            raise ConfigError("VK вернул неизвестный адрес Long Poll; подключение заблокировано.")
        return state

    def poll(self, state, ts):
        url = state["server"] + "?" + urlencode({"act": "a_check", "key": state["key"], "ts": ts, "wait": 15})
        try:
            return self.transport.json(url, timeout=22)
        except HTTPError:
            raise Temporary() from None

    def send(self, peer, event_hash, message, keyboard=None):
        random_id = int(event_hash[:8], 16) % (2**31 - 1) + 1
        params = dict(peer_id=peer, random_id=random_id, message=message,
                      dont_parse_links=1, disable_mentions=1)
        if keyboard is not None:
            params["keyboard"] = json.dumps(keyboard, ensure_ascii=False, separators=(",", ":"))
        try:
            try:
                self.call("messages.send", **params)
            except VKError as exc:
                if keyboard is None or exc.code not in (100, 911, 912):
                    raise
                # A client/group with keyboards disabled must still get the text fallback.
                params.pop("keyboard")
                self.call("messages.send", **params)
        except VKError as exc:
            # Closed/deactivated recipient is definitive, not fatal to other chats.
            if exc.code not in (900, 901, 902):
                raise Temporary() from None


class Backend:
    def __init__(self, transport, base, origin):
        self.transport, self.base, self.origin = transport, base, origin
        try:
            p, outer = urlsplit(base), urlsplit(origin)
            valid = (p.scheme == "http" and p.hostname in ("127.0.0.1", "::1") and p.port
                     and p.path == "" and not p.username and p.password is None
                     and not p.query and not p.fragment
                     and (outer.scheme == "https" or (
                         outer.scheme == "http" and outer.hostname == "127.0.0.1" and outer.port
                     )) and outer.hostname and outer.path == ""
                     and outer.username is None and outer.password is None
                     and not outer.query and not outer.fragment and outer.netloc.isascii()
                     and not any(ord(ch) < 33 for ch in origin))
        except ValueError:
            valid = False
        if not valid:
            raise ConfigError("Нужны локальный HTTP-адрес API и точный origin пилота (HTTPS или http://127.0.0.1:порт).")
        self.host = outer.netloc

    def report(self, event_hash, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        try:
            result = self.transport.json(
                self.base + "/api/reports", data=body,
                headers={"Content-Type": "application/json", "Host": self.host,
                         "Origin": self.origin, "Idempotency-Key": "vk:" + event_hash[:60]},
            )
        except HTTPError as exc:
            if exc.code in (400, 413, 422) or (exc.code == 403 and "photo" in data):
                raise InputRejected() from None
            raise Temporary() from None
        if not positive(result.get("id")) or result.get("status") not in (
            "pending", "approved", "rejected", "unpublished"
        ):
            raise Temporary()
        return result["id"]


def positive(value):
    return value if type(value) is int and 0 < value < 2**63 else None


def valid_ts(value):
    return type(value) in (str, int) and re.fullmatch(r"[0-9]{1,24}", str(value)) is not None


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


class Photos:
    def __init__(self, transport, enabled):
        self.transport, self.enabled = transport, enabled

    def get(self, photo):
        if not self.enabled or not isinstance(photo, dict):
            return None
        sizes = photo.get("sizes")
        if not isinstance(sizes, list):
            return None
        choices = [s for s in sizes[:30] if isinstance(s, dict)]
        choices.sort(key=lambda s: (abs((positive(s.get("width")) or 0) - 800)), reverse=False)
        for choice in choices[:6]:
            url = choice.get("url")
            if not isinstance(url, str) or not https_host(
                url, lambda host: any(host.endswith("." + suffix) for suffix in PHOTO_SUFFIXES)
            ):
                continue
            try:
                blob, mime = self.transport.bytes(url, cap=MAX_PHOTO, timeout=6)
            except (URLError, OSError, ValueError):
                continue
            if (mime == "image/jpeg" and blob.startswith(b"\xff\xd8") and blob.endswith(b"\xff\xd9")) or (
                mime == "image/png" and blob.startswith(b"\x89PNG\r\n\x1a\n")
            ):
                return "data:" + mime + ";base64," + base64.b64encode(blob).decode()
        return None


class Worker:
    def __init__(self, db, vk, backend, photos):
        self.db, self.vk, self.backend, self.photos = db, vk, backend, photos
        db.executescript("""
            PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS seen (g INTEGER, peer INTEGER, ev TEXT, t INTEGER,
              PRIMARY KEY(g,peer,ev));
            CREATE TABLE IF NOT EXISTS draft (g INTEGER, peer INTEGER, state TEXT, t INTEGER,
              PRIMARY KEY(g,peer));
            CREATE TABLE IF NOT EXISTS cursor (g INTEGER PRIMARY KEY, ts TEXT NOT NULL);
        """)

    def cursor(self, group):
        row = self.db.execute("SELECT ts FROM cursor WHERE g=?", (group,)).fetchone()
        return row[0] if row else None

    def checkpoint(self, group, ts):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO cursor(g,ts) VALUES(?,?)", (group, str(ts)))
            self.db.execute("DELETE FROM seen WHERE t < ?", (int(time.time()) - 7 * 86400,))
            self.db.execute("DELETE FROM draft WHERE t < ?", (int(time.time()) - 86400,))

    def event(self, group, update):
        if (not isinstance(update, dict) or update.get("type") != "message_new"
                or update.get("group_id") != group):
            return False
        obj = update.get("object")
        if not isinstance(obj, dict):
            return False
        msg = obj.get("message")
        if not isinstance(msg, dict) or msg.get("out"):
            return False
        peer = positive(msg.get("peer_id"))
        if peer is None or peer != positive(msg.get("from_id")):
            return False  # Never take reports from public/group conversations.
        eid = update.get("event_id")
        if isinstance(eid, str) and 1 <= len(eid) <= 160:
            eid = "event:" + eid
        else:
            mid = positive(msg.get("conversation_message_id")) or positive(msg.get("id"))
            if mid is None:
                return False
            eid = "message:" + str(mid)
        digest = hashlib.sha256(f"{group}:{peer}:{eid}".encode()).hexdigest()
        now = int(time.time())
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if not self.db.execute("INSERT OR IGNORE INTO seen VALUES(?,?,?,?)", (group, peer, digest, now)).rowcount:
                return False
            row = self.db.execute("SELECT state FROM draft WHERE g=? AND peer=? AND t>=?",
                                  (group, peer, now - 86400)).fetchone()
            draft = json.loads(row[0]) if row else {}
            # Derive stable revisions from the existing event digest so a transaction
            # retry sends identical VK buttons. The revision is never sent to the backend.
            previous = json.dumps(draft, sort_keys=True)
            draft, notice = self.advance(draft, msg, digest)
            if draft and (json.dumps(draft, sort_keys=True) != previous or "rev" not in draft):
                draft["rev"] = digest[:24]
            reply, keys = self.prompt(draft)
            if notice:
                reply = notice + "\n\n" + reply
            if draft:
                self.db.execute("INSERT OR REPLACE INTO draft VALUES(?,?,?,?)", (group, peer, json.dumps(draft), now))
            else:
                self.db.execute("DELETE FROM draft WHERE g=? AND peer=?", (group, peer))

            client_info = obj.get("client_info")
            if isinstance(client_info, dict):
                if client_info.get("keyboard") is False:
                    keys = None
                elif isinstance(client_info.get("button_actions"), list) and "location" not in client_info["button_actions"]:
                    keys["buttons"] = [row for row in keys["buttons"] if row[0]["action"]["type"] != "location"]
            self.vk.send(peer, digest, reply, keys)
        return True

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


def tick(vk, worker, group, state, ts):
    data = vk.poll(state, ts)
    if "failed" in data:
        if data["failed"] == 2:
            fresh = vk.longpoll_server(group)
            return fresh, ts
        if data["failed"] == 3:
            fresh = vk.longpoll_server(group)
            ts = str(fresh["ts"])
        elif data["failed"] == 1 and valid_ts(data.get("ts")):
            ts = str(data["ts"])
            fresh = state
        else:
            raise Temporary()
        worker.checkpoint(group, ts)
        return fresh, ts
    updates = data.get("updates")
    if not isinstance(updates, list) or not valid_ts(data.get("ts")):
        raise Temporary()
    for update in updates:
        worker.event(group, update)
    ts = str(data["ts"])
    worker.checkpoint(group, ts)
    return state, ts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="проверить ключ и настройки VK без записей и отправки сообщений")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    token = os.environ.get("VK_COMMUNITY_TOKEN", "").strip()
    if not token:
        if args.check:
            logging.error("Ключ сообщества VK не настроен.")
            return 2
        logging.info("Интеграция VK выключена: ключ сообщества не настроен.")
        return 0
    os.umask(0o077)
    fallback = os.environ.get("VK_GROUP_ID", "")
    if fallback and not re.fullmatch(r"[1-9][0-9]{0,17}", fallback):
        logging.error("Некорректный VK_GROUP_ID.")
        return 2
    ref = os.environ.get("VK_GROUP_REF", "tochka_maykop")
    if not re.fullmatch(r"[a-zA-Z0-9._]{1,64}", ref):
        logging.error("Некорректный VK_GROUP_REF.")
        return 2
    transport = Transport()
    vk = VK(token, transport)
    pinned_group = int(fallback) if fallback else None
    try:
        if args.check:
            vk.check_permissions()
            group = vk.group(pinned_group, ref)
            vk.check_settings(group)
            vk.longpoll_server(group)
            logging.info("Ключ сообщества VK и Bots Long Poll прошли проверку для ID %s.", group)
            return 0
        backend = Backend(transport, os.environ.get("MAYKOP_VK_BACKEND", "http://127.0.0.1:8080"),
                          os.environ.get("MAYKOP_PUBLIC_ORIGIN", ""))
        path = os.environ.get("MAYKOP_VK_DB", "vk-worker.sqlite3")
        # A single process per database prevents competing cursors.
        import fcntl
        with open(path + ".lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with sqlite3.connect(path) as db:
                worker = Worker(db, vk, backend, Photos(transport, os.environ.get("MAYKOP_VK_ALLOW_PHOTOS") == "1"))
                group, state, ts, delay = None, None, None, 2
                while True:
                    try:
                        if group is None:
                            vk.check_permissions()
                            resolved = vk.group(pinned_group, ref)
                            vk.check_settings(resolved)
                            group = resolved
                        if state is None:
                            state = vk.longpoll_server(group)
                            ts = worker.cursor(group) or str(state["ts"])
                        state, ts = tick(vk, worker, group, state, ts)
                        delay = 2
                    except (Temporary, VKError):
                        logging.warning("VK или локальное API временно недоступны; повтор через %s с.", delay)
                        time.sleep(delay)
                        delay = min(delay * 2, 60)
    except ConfigError as exc:
        logging.error("%s", str(exc))
        return 2
    except (Temporary, VKError):
        logging.error("VK не ответил на безопасную проверку; повторите позже.")
        return 2
    except (OSError, sqlite3.Error):
        logging.error("Локальная БД VK недоступна или её уже использует другой процесс.")
        return 2
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())

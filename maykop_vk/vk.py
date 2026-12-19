import json
import re
from urllib.error import HTTPError
from urllib.parse import urlencode

from .transport import ConfigError, Temporary, https_host
from .validation import positive, valid_ts


API = "https://api.vk.com/method/"
GROUP_API = "5.199"

class VKError(Exception):
    def __init__(self, code):
        self.code = code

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

    def send(self, peer, event_hash, message, keyboard=None, attachment=None):
        random_id = int(event_hash[:8], 16) % (2**31 - 1) + 1
        params = dict(peer_id=peer, random_id=random_id, message=message,
                      dont_parse_links=1, disable_mentions=1)
        if keyboard is not None:
            params["keyboard"] = json.dumps(keyboard, ensure_ascii=False, separators=(",", ":"))
        if attachment:
            params["attachment"] = attachment
        while True:
            try:
                self.call("messages.send", **params)
                return
            except VKError as exc:
                if exc.code in (900, 901, 902):
                    return
                if "attachment" in params and exc.code in (15, 100, 129):
                    params.pop("attachment")
                    params["message"] += "\nФото недоступно в ВК."
                elif "keyboard" in params and exc.code in (100, 911, 912):
                    params.pop("keyboard")
                else:
                    raise Temporary() from None

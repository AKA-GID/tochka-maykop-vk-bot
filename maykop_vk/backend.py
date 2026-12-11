import json
from urllib.error import HTTPError
from urllib.parse import urlsplit

from .transport import ConfigError, InputRejected, Temporary
from .validation import positive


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
        if not isinstance(result, dict) or not positive(result.get("id")) or result.get("status") not in (
            "pending", "approved", "rejected", "unpublished"
        ):
            raise Temporary()
        return result["id"], result["status"]

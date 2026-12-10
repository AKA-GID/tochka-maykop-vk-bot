import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


MAX_REPLY = 4 * 1024 * 1024

class Temporary(Exception):
    """Retry without emitting exception data."""


class InputRejected(Exception):
    pass


class ConfigError(Exception):
    pass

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

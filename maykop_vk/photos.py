import base64
from urllib.error import URLError

from .transport import https_host
from .validation import positive


MAX_PHOTO = 2 * 1024 * 1024
PHOTO_SUFFIXES = ("userapi.com",)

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


def private_attachment(photo):
    """Only reuse a single structured VK photo reference in the moderator DM."""
    import re
    owner, number = photo.get("owner_id"), positive(photo.get("id"))
    key = photo.get("access_key", "")
    if (type(owner) is not int or not owner or not number or not isinstance(key, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{0,256}", key)):
        return None
    return f"photo{owner}_{number}" + ("_" + key if key else "")

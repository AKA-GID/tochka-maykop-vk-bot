"""Private, outbound-only VK Bots Long Poll adapter for Точка Майкоп."""
import argparse
import logging
import os
import re
import sqlite3
import time

from maykop_vk.backend import Backend
from maykop_vk.incoming import geo_from
from maykop_vk.reports import Reports, moderator_ids
from maykop_vk.photos import Photos
from maykop_vk.transport import ConfigError, Temporary, Transport
from maykop_vk.vk import API, VK, VKError
from maykop_vk.worker import Worker, tick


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
        moderators = moderator_ids(os.environ.get("VK_MODERATOR_IDS", ""))
        local = os.environ.get("MAYKOP_LOCAL") == "1"
        if (local and not pinned_group) or (moderators and not local):
            raise ConfigError("Для очереди нужны MAYKOP_LOCAL=1 и VK_GROUP_ID.")
        if args.check:
            vk.check_permissions()
            group = vk.group(pinned_group, ref)
            vk.check_settings(group)
            vk.longpoll_server(group)
            logging.info("Ключ сообщества VK и Bots Long Poll прошли проверку для ID %s.", group)
            return 0
        backend = None if local else Backend(
            transport, os.environ.get("MAYKOP_VK_BACKEND", "http://127.0.0.1:8080"),
            os.environ.get("MAYKOP_PUBLIC_ORIGIN", ""),
        )
        path = os.environ.get("MAYKOP_VK_DB", "vk-worker.sqlite3")
        # A single process per database prevents competing cursors.
        import fcntl
        with open(path + ".lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with sqlite3.connect(path) as db:
                if local:
                    backend = Reports(db, pinned_group)
                photos = Photos(transport, os.environ.get("MAYKOP_VK_ALLOW_PHOTOS") == "1")
                worker = Worker(db, vk, backend, photos, moderators)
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

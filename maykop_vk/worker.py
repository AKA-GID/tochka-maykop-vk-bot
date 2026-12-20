import hashlib
import json
import time

from .conversation import Conversation
from .reports import Reports
from .incoming import incoming_action
from .moderation import moderate
from .prompts import button
from .storage import DraftStore
from .validation import positive, valid_ts
from .transport import Temporary


class Worker(Conversation):
    def __init__(self, db, vk, backend, photos, moderators=()):
        super().__init__(backend, photos)
        self.db = db
        self.store = DraftStore(db)
        self.vk = vk
        self.moderators = frozenset(moderators)

    def cursor(self, group):
        return self.store.cursor(group)

    def checkpoint(self, group, ts):
        self.store.checkpoint(group, ts)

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
        if peer is None or peer >= 2_000_000_000 or peer != positive(msg.get("from_id")):
            return False  # Never take reports from public/group conversations.
        local = isinstance(self.backend, Reports)
        if local and group != self.backend.group:
            return False
        authorized = local and peer in self.moderators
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
        with self.store.event(group, peer, digest, now) as is_new:
            if not is_new:
                return False
            draft = self.store.load(group, peer, now)
            action, _, _ = incoming_action(msg, str(msg.get("text", "")).strip())
            attachment = None
            moderator_action = action and action.split(":", 1)[0] == "mod"
            if moderator_action and not (authorized and action == "mod:exit"):
                if not authorized:
                    reply, keys = self.prompt(draft)
                    reply = "Нет доступа к модерации.\n" + reply
                else:
                    reply, keys, attachment = moderate(self.backend, peer, action)
            else:
                previous = json.dumps(draft, sort_keys=True)
                if action == "mod:exit":
                    notice = ""
                else:
                    draft, notice = self.advance(draft, msg, digest)
                if draft and (json.dumps(draft, sort_keys=True) != previous or "rev" not in draft):
                    draft["rev"] = digest[:24]
                reply, keys = self.prompt(draft)
                if authorized:
                    keys["buttons"].append([button("Модерация", "mod")])
                if notice:
                    reply = notice + "\n\n" + reply
                self.store.save(group, peer, draft, now)

            client_info = obj.get("client_info")
            if isinstance(client_info, dict):
                if client_info.get("keyboard") is False:
                    keys = None
                elif isinstance(client_info.get("button_actions"), list):
                    supported = client_info["button_actions"]
                    keys["buttons"] = [row for row in keys["buttons"]
                                       if row[0]["action"]["type"] == "text" or row[0]["action"]["type"] in supported]
            if attachment:
                self.vk.send(peer, digest, reply, keys, attachment=attachment)
            else:
                self.vk.send(peer, digest, reply, keys)
        return True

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

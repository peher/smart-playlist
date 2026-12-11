"""In-memory synchronized Listening Rooms ("Écoute commune") & lightweight chat."""

from __future__ import annotations

import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .auth import User

ROOM_MODES = ("broadcast", "dj", "open")
ALLOWED_REACTIONS = ("🔥", "❤️", "🕺", "👏", "🤯", "🎧", "🎵", "✨")
MEMBER_TIMEOUT_SEC = 45.0
EMPTY_ROOM_TTL_SEC = 300.0
IDLE_ROOM_TTL_SEC = 3600.0 * 4
MAX_QUEUE_SIZE = 400
MAX_MESSAGES = 120
MAX_CHAT_LEN = 300


def is_personal_broadcast_allowed(user: Optional[User]) -> bool:
    """Return True if this user is allowed to run a personal live broadcast room.

    Defaults strictly to the `Pat` account (case-insensitive), configurable via
    `SMARTPL_AUTO_BROADCAST_USERS` (comma-separated usernames). Also allowed in
    single-user/solo mode (`user is None`).
    """
    if user is None:
        return True
    raw = os.environ.get("SMARTPL_AUTO_BROADCAST_USERS", "pat")
    allowed = {u.strip().lower() for u in raw.split(",") if u.strip()}
    return (user.username or "").strip().lower() in allowed


def _user_identity(user: Optional[User]) -> Tuple[str, Optional[int], str, str, str]:
    if user is None:
        return "solo", None, "local", "Local", "admin"
    return (
        f"u:{user.id}",
        user.id,
        user.username,
        user.display_name or user.username,
        user.role,
    )


def _personal_room_id(username: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", (username or "user").lower()).strip("-") or "user"
    return f"live-{slug[:24]}"


@dataclass
class ListeningRoom:
    id: str
    name: str
    mode: str  # "broadcast" | "dj" | "open"
    is_personal: bool
    host_user_id: Optional[int]
    host_username: str
    host_display_name: str
    queue: List[Dict[str, Any]] = field(default_factory=list)
    current_index: int = -1
    is_playing: bool = False
    position_at_ref: float = 0.0
    ref_ts: float = field(default_factory=time.time)
    version: int = 1
    members: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    messages: List[Dict[str, Any]] = field(default_factory=list)
    next_msg_seq: int = 1
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    empty_since: Optional[float] = None


class ListeningRoomManager:
    """Thread-safe manager for synchronized listening rooms with long-polling."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._rooms: Dict[str, ListeningRoom] = {}

    # --- Internal helpers (caller must hold self._lock) ---

    def _bump(self, room: ListeningRoom, now: Optional[float] = None) -> None:
        room.version += 1
        room.updated_at = now if now is not None else time.time()
        self._cond.notify_all()

    def _current_position(self, room: ListeningRoom, now: float) -> float:
        if room.current_index < 0 or room.current_index >= len(room.queue):
            return 0.0
        pos = room.position_at_ref
        if room.is_playing:
            pos += max(0.0, now - room.ref_ts)
        dur = float(room.queue[room.current_index].get("duration") or 0.0)
        if dur > 0:
            pos = min(pos, dur)
        return max(0.0, pos)

    def _advance_if_needed(self, room: ListeningRoom, now: float) -> bool:
        """Advance track index if current track has naturally finished."""
        if not room.is_playing or room.current_index < 0 or room.current_index >= len(room.queue):
            return False
        changed = False
        grace = 10.0 if room.is_personal else 1.5
        while room.is_playing and 0 <= room.current_index < len(room.queue):
            cur = room.queue[room.current_index]
            dur = float(cur.get("duration") or 0.0)
            if dur <= 0.5:
                break
            elapsed = room.position_at_ref + max(0.0, now - room.ref_ts)
            if elapsed < dur + grace:
                break
            if room.current_index + 1 < len(room.queue):
                room.current_index += 1
                room.position_at_ref = max(0.0, elapsed - dur)
                room.ref_ts = now
                changed = True
            else:
                room.is_playing = False
                room.position_at_ref = dur
                room.ref_ts = now
                changed = True
                break
        if changed:
            self._bump(room, now)
        return changed

    def _prune_members(self, room: ListeningRoom, now: float) -> bool:
        stale = [
            k for k, m in room.members.items()
            if (now - float(m.get("last_seen") or 0.0)) > MEMBER_TIMEOUT_SEC
        ]
        if stale:
            for k in stale:
                room.members.pop(k, None)
            if not room.members and room.empty_since is None:
                room.empty_since = now
            self._bump(room, now)
            return True
        if not room.members and room.empty_since is None:
            room.empty_since = now
        elif room.members:
            room.empty_since = None
        return False

    def _cleanup_expired_rooms(self, now: float) -> None:
        to_delete: List[str] = []
        for rid, room in self._rooms.items():
            self._advance_if_needed(room, now)
            self._prune_members(room, now)
            # Keep an actively playing personal broadcast (e.g. from DSub/Symfonium) alive until track finishes
            if room.is_personal and room.is_playing:
                continue
            if not room.members and room.empty_since is not None:
                if (now - room.empty_since) > EMPTY_ROOM_TTL_SEC:
                    to_delete.append(rid)
                    continue
            if (now - room.updated_at) > IDLE_ROOM_TTL_SEC and not room.is_playing:
                to_delete.append(rid)
        for rid in to_delete:
            self._rooms.pop(rid, None)
        if to_delete:
            self._cond.notify_all()

    def _touch_member(self, room: ListeningRoom, user: Optional[User], now: float, announce: bool = False) -> bool:
        mkey, uid, uname, dname, role = _user_identity(user)
        existed = mkey in room.members
        if existed:
            room.members[mkey]["last_seen"] = now
            room.members[mkey]["display_name"] = dname
            room.empty_since = None
            return False
        room.members[mkey] = {
            "key": mkey,
            "user_id": uid,
            "username": uname,
            "display_name": dname,
            "role": role,
            "joined_at": now,
            "last_seen": now,
        }
        room.empty_since = None
        if announce:
            self._append_message(room, kind="system", user=user, text=f"{dname} a rejoint le salon", now=now)
        else:
            self._bump(room, now)
        return True

    def _append_message(
        self,
        room: ListeningRoom,
        kind: str,
        user: Optional[User],
        text: str = "",
        emoji: str = "",
        now: Optional[float] = None,
    ) -> Dict[str, Any]:
        ts = now if now is not None else time.time()
        _, uid, uname, dname, _ = _user_identity(user)
        msg = {
            "seq": room.next_msg_seq,
            "kind": kind,
            "user_id": uid,
            "username": uname,
            "display_name": dname,
            "text": text,
            "emoji": emoji,
            "ts": round(ts, 3),
        }
        room.next_msg_seq += 1
        room.messages.append(msg)
        if len(room.messages) > MAX_MESSAGES:
            room.messages = room.messages[-MAX_MESSAGES:]
        self._bump(room, ts)
        return msg

    def _permissions(self, room: ListeningRoom, user: Optional[User]) -> Dict[str, bool]:
        if user is None:
            is_host = True
        else:
            is_host = (user.role == "admin") or (room.host_user_id is not None and user.id == room.host_user_id)
        can_control = is_host or (room.mode == "open")
        can_add_queue = is_host or (room.mode in ("dj", "open"))
        return {
            "is_host": is_host,
            "can_control": can_control,
            "can_add_queue": can_add_queue,
            "can_manage": is_host,
        }

    def _prepare_queue_items(self, tracks: List[Dict[str, Any]], added_by: str) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for t in tracks[:MAX_QUEUE_SIZE]:
            item = dict(t)
            item["added_by"] = added_by
            item["uid"] = secrets.token_hex(4)
            out.append(item)
        return out

    def _serialize_summary(self, room: ListeningRoom, now: float, user: Optional[User]) -> Dict[str, Any]:
        cur = room.queue[room.current_index] if 0 <= room.current_index < len(room.queue) else None
        perms = self._permissions(room, user)
        mkey, *_ = _user_identity(user)
        return {
            "id": room.id,
            "name": room.name,
            "mode": room.mode,
            "is_personal": room.is_personal,
            "host_username": room.host_username,
            "host_display_name": room.host_display_name,
            "listener_count": len(room.members),
            "members": [
                {"username": m["username"], "display_name": m["display_name"]}
                for m in sorted(room.members.values(), key=lambda x: x["joined_at"])
            ],
            "is_member": mkey in room.members,
            "is_playing": room.is_playing,
            "position": round(self._current_position(room, now), 3),
            "queue_count": len(room.queue),
            "current_index": room.current_index,
            "current_track": cur,
            "permissions": perms,
            "version": room.version,
        }

    def _serialize_full(self, room: ListeningRoom, now: float, user: Optional[User]) -> Dict[str, Any]:
        pos = self._current_position(room, now)
        perms = self._permissions(room, user)
        return {
            "id": room.id,
            "name": room.name,
            "mode": room.mode,
            "is_personal": room.is_personal,
            "host_user_id": room.host_user_id,
            "host_username": room.host_username,
            "host_display_name": room.host_display_name,
            "queue": room.queue,
            "current_index": room.current_index,
            "current_track": room.queue[room.current_index] if 0 <= room.current_index < len(room.queue) else None,
            "is_playing": room.is_playing,
            "position": round(pos, 3),
            "position_at_ref": round(room.position_at_ref, 3),
            "ref_ts": round(room.ref_ts, 4),
            "server_ts": round(now, 4),
            "version": room.version,
            "listener_count": len(room.members),
            "members": [
                {
                    "username": m["username"],
                    "display_name": m["display_name"],
                    "is_host": (m["user_id"] == room.host_user_id and room.host_user_id is not None)
                    or (room.host_user_id is None and m["username"] == room.host_username),
                }
                for m in sorted(room.members.values(), key=lambda x: x["joined_at"])
            ],
            "messages": room.messages,
            "permissions": perms,
            "created_at": round(room.created_at, 3),
        }

    # --- Public API ---

    def list_rooms(self, user: Optional[User]) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            self._cleanup_expired_rooms(now)
            for r in self._rooms.values():
                self._advance_if_needed(r, now)
            items = [
                self._serialize_summary(r, now, user)
                for r in sorted(
                    self._rooms.values(),
                    key=lambda x: (not x.is_personal, -len(x.members), -x.updated_at),
                )
            ]
            _, uid, uname, _, _ = _user_identity(user)
            personal_id = _personal_room_id(uname)
            my_personal = personal_id if (personal_id in self._rooms and self._rooms[personal_id].is_personal and self._rooms[personal_id].host_user_id == uid) else None
            return {
                "rooms": items,
                "my_personal_room_id": my_personal,
                "server_ts": round(now, 4),
            }

    def create_room(
        self,
        user: Optional[User],
        name: str,
        mode: str = "dj",
        tracks: Optional[List[Dict[str, Any]]] = None,
        current_index: int = 0,
        position: float = 0.0,
        is_playing: bool = False,
        is_personal: bool = False,
    ) -> Dict[str, Any]:
        now = time.time()
        _, uid, uname, dname, _ = _user_identity(user)
        clean_mode = mode if mode in ROOM_MODES else "dj"
        clean_name = (name or "").strip()[:80]
        if not clean_name:
            clean_name = f"Écoute de {dname}" if is_personal else f"Salon de {dname}"

        with self._lock:
            self._cleanup_expired_rooms(now)
            if is_personal:
                rid = _personal_room_id(uname)
                clean_mode = "broadcast"
                if rid in self._rooms:
                    room = self._rooms[rid]
                    room.name = clean_name
                    room.mode = "broadcast"
                    room.host_user_id = uid
                    room.host_username = uname
                    room.host_display_name = dname
                    if tracks is not None:
                        room.queue = self._prepare_queue_items(tracks, dname)
                        if room.queue:
                            room.current_index = max(0, min(int(current_index), len(room.queue) - 1))
                            room.position_at_ref = max(0.0, float(position or 0.0))
                            room.is_playing = bool(is_playing)
                        else:
                            room.current_index = -1
                            room.position_at_ref = 0.0
                            room.is_playing = False
                        room.ref_ts = now
                    self._touch_member(room, user, now, announce=False)
                    self._bump(room, now)
                    return self._serialize_full(room, now, user)
            else:
                rid = secrets.token_hex(3)
                while rid in self._rooms:
                    rid = secrets.token_hex(3)

            q = self._prepare_queue_items(tracks or [], dname)
            idx = max(0, min(int(current_index), len(q) - 1)) if q else -1
            room = ListeningRoom(
                id=rid,
                name=clean_name,
                mode=clean_mode,
                is_personal=bool(is_personal),
                host_user_id=uid,
                host_username=uname,
                host_display_name=dname,
                queue=q,
                current_index=idx,
                is_playing=bool(is_playing) if idx >= 0 else False,
                position_at_ref=max(0.0, float(position or 0.0)) if idx >= 0 else 0.0,
                ref_ts=now,
                created_at=now,
                updated_at=now,
            )
            self._rooms[rid] = room
            self._touch_member(room, user, now, announce=False)
            intro = (
                f"📡 {dname} diffuse son écoute en direct (lecture seule pour les auditeurs)"
                if is_personal
                else f"📻 {dname} a créé le salon « {clean_name} »"
            )
            self._append_message(room, kind="system", user=user, text=intro, now=now)
            return self._serialize_full(room, now, user)

    def sync_personal_from_external(
        self,
        user: Optional[User],
        track: Dict[str, Any],
        client: str = "Subsonic",
    ) -> Optional[Dict[str, Any]]:
        """Auto-start/update personal broadcast when an allowed user plays via Subsonic/DSub."""
        if user is None or not is_personal_broadcast_allowed(user) or not track:
            return None
        now = time.time()
        _, uid, uname, dname, _ = _user_identity(user)
        rid = _personal_room_id(uname)
        tpath = track.get("path") or ""
        with self._lock:
            existing = self._rooms.get(rid)
            if existing and existing.is_personal:
                cur = existing.queue[existing.current_index] if 0 <= existing.current_index < len(existing.queue) else None
                # Avoid resetting position if stream.view + scrobble.view fire back-to-back for the same song
                if cur and cur.get("path") == tpath and existing.is_playing and (now - existing.ref_ts) < 15.0:
                    self._touch_member(existing, user, now, announce=False)
                    return self._serialize_full(existing, now, user)
        return self.create_room(
            user=user,
            name=f"Écoute de {dname}",
            mode="broadcast",
            tracks=[track],
            current_index=0,
            position=0.0,
            is_playing=True,
            is_personal=True,
        )

    def get_room(
        self,
        room_id: str,
        user: Optional[User],
        since_version: Optional[int] = None,
        wait_sec: float = 0.0,
        heartbeat: bool = False,
        host_pos: Optional[float] = None,
    ) -> Optional[Dict[str, Any]]:
        with self._lock:
            room = self._rooms.get(room_id)
            if not room:
                return None
            now = time.time()
            if heartbeat:
                self._touch_member(room, user, now, announce=False)
            if (
                host_pos is not None
                and room.is_personal
                and room.is_playing
                and self._permissions(room, user)["is_host"]
                and 0 <= room.current_index < len(room.queue)
            ):
                clean_hp = max(0.0, float(host_pos))
                est = self._current_position(room, now)
                room.position_at_ref = clean_hp
                room.ref_ts = now
                if abs(clean_hp - est) > 2.5:
                    self._bump(room, now)
            self._prune_members(room, now)
            self._advance_if_needed(room, now)

            if since_version is not None and room.version <= since_version and wait_sec > 0:
                deadline = time.monotonic() + min(15.0, max(0.0, wait_sec))
                while True:
                    room = self._rooms.get(room_id)
                    if not room:
                        return None
                    now = time.time()
                    self._advance_if_needed(room, now)
                    if room.version > since_version:
                        break
                    rem = deadline - time.monotonic()
                    if rem <= 0:
                        break
                    sleep_step = min(rem, 2.0)
                    if room.is_playing and 0 <= room.current_index < len(room.queue):
                        dur = float(room.queue[room.current_index].get("duration") or 0.0)
                        if dur > 0.5:
                            pos = self._current_position(room, now)
                            to_end = max(0.25, dur - pos + 0.4)
                            sleep_step = min(sleep_step, to_end)
                    self._cond.wait(timeout=sleep_step)
                room = self._rooms.get(room_id)
                if not room:
                    return None
                now = time.time()
                if heartbeat:
                    self._touch_member(room, user, now, announce=False)
                self._prune_members(room, now)
                self._advance_if_needed(room, now)

            return self._serialize_full(room, now, user)

    def join_room(self, room_id: str, user: Optional[User]) -> Optional[Dict[str, Any]]:
        now = time.time()
        with self._lock:
            room = self._rooms.get(room_id)
            if not room:
                return None
            self._prune_members(room, now)
            self._advance_if_needed(room, now)
            self._touch_member(room, user, now, announce=True)
            return self._serialize_full(room, now, user)

    def leave_room(self, room_id: str, user: Optional[User], close_if_host: bool = False) -> Tuple[int, Dict[str, Any]]:
        now = time.time()
        with self._lock:
            room = self._rooms.get(room_id)
            if not room:
                return 200, {"left": True, "closed": True}
            mkey, _, _, dname, _ = _user_identity(user)
            perms = self._permissions(room, user)
            if close_if_host and perms["is_host"] and room.is_personal:
                self._rooms.pop(room_id, None)
                self._cond.notify_all()
                return 200, {"left": True, "closed": True}
            if mkey in room.members:
                room.members.pop(mkey, None)
                if not room.members:
                    room.empty_since = now
                self._append_message(room, kind="system", user=user, text=f"{dname} a quitté le salon", now=now)
            return 200, {"left": True, "closed": False}

    def delete_room(self, room_id: str, user: Optional[User]) -> Tuple[int, Dict[str, Any]]:
        with self._lock:
            room = self._rooms.get(room_id)
            if not room:
                return 404, {"error": "Salon introuvable."}
            if not self._permissions(room, user)["can_manage"]:
                return 403, {"error": "Seul l'hôte ou un administrateur peut fermer ce salon."}
            self._rooms.pop(room_id, None)
            self._cond.notify_all()
            return 200, {"deleted": room_id}

    def update_settings(
        self,
        room_id: str,
        user: Optional[User],
        name: Optional[str] = None,
        mode: Optional[str] = None,
    ) -> Tuple[int, Dict[str, Any]]:
        now = time.time()
        with self._lock:
            room = self._rooms.get(room_id)
            if not room:
                return 404, {"error": "Salon introuvable."}
            if not self._permissions(room, user)["can_manage"]:
                return 403, {"error": "Seul l'hôte ou un administrateur peut modifier les réglages du salon."}
            changed_notes: List[str] = []
            if name is not None:
                clean = str(name).strip()[:80]
                if clean and clean != room.name:
                    room.name = clean
                    changed_notes.append(f"renommé en « {clean} »")
            if mode is not None and mode in ROOM_MODES and mode != room.mode:
                if room.is_personal and mode != "broadcast":
                    return 400, {"error": "Votre diffusion personnelle reste en mode lecture seule pour les auditeurs."}
                room.mode = mode
                labels = {
                    "broadcast": "Diffusion seule",
                    "dj": "DJ + Jukebox",
                    "open": "Collaboratif ouvert",
                }
                changed_notes.append(f"mode passé en « {labels[mode]} »")
            if changed_notes:
                self._append_message(room, kind="system", user=user, text="Salon " + ", ".join(changed_notes), now=now)
            else:
                self._bump(room, now)
            return 200, self._serialize_full(room, now, user)

    def control_playback(
        self,
        room_id: str,
        user: Optional[User],
        action: str,
        position: Optional[float] = None,
        index: Optional[int] = None,
        tracks: Optional[List[Dict[str, Any]]] = None,
        is_playing: Optional[bool] = None,
    ) -> Tuple[int, Dict[str, Any]]:
        now = time.time()
        with self._lock:
            room = self._rooms.get(room_id)
            if not room:
                return 404, {"error": "Salon introuvable."}
            perms = self._permissions(room, user)
            if not perms["can_control"]:
                return 403, {"error": "Seul l'hôte peut contrôler la lecture dans ce salon."}
            self._touch_member(room, user, now, announce=False)
            self._advance_if_needed(room, now)
            _, _, _, dname, _ = _user_identity(user)

            act = (action or "").strip().lower()
            if act == "sync_full":
                if tracks is not None:
                    room.queue = self._prepare_queue_items(tracks, dname)
                if room.queue:
                    idx = room.current_index if index is None else int(index)
                    room.current_index = max(0, min(idx, len(room.queue) - 1))
                    room.position_at_ref = max(0.0, float(position if position is not None else 0.0))
                    room.is_playing = bool(is_playing) if is_playing is not None else room.is_playing
                else:
                    room.current_index = -1
                    room.position_at_ref = 0.0
                    room.is_playing = False
                room.ref_ts = now
            elif act == "play":
                if not room.queue:
                    return 400, {"error": "La file du salon est vide."}
                if room.current_index < 0:
                    room.current_index = 0
                cur_pos = float(position) if position is not None else self._current_position(room, now)
                room.position_at_ref = max(0.0, cur_pos)
                room.ref_ts = now
                room.is_playing = True
            elif act == "pause":
                cur_pos = float(position) if position is not None else self._current_position(room, now)
                room.position_at_ref = max(0.0, cur_pos)
                room.ref_ts = now
                room.is_playing = False
            elif act == "seek":
                if room.current_index < 0 or room.current_index >= len(room.queue):
                    return 400, {"error": "Aucun morceau actif."}
                pos = max(0.0, float(position or 0.0))
                dur = float(room.queue[room.current_index].get("duration") or 0.0)
                if dur > 0:
                    pos = min(pos, dur)
                room.position_at_ref = pos
                room.ref_ts = now
            elif act == "jump":
                if not room.queue:
                    return 400, {"error": "La file du salon est vide."}
                idx = int(index if index is not None else 0)
                if idx < 0 or idx >= len(room.queue):
                    return 400, {"error": "Index de piste invalide."}
                room.current_index = idx
                room.position_at_ref = max(0.0, float(position or 0.0))
                room.ref_ts = now
                room.is_playing = True if is_playing is None else bool(is_playing)
            elif act == "next":
                if not room.queue:
                    return 400, {"error": "La file du salon est vide."}
                if room.current_index + 1 < len(room.queue):
                    room.current_index += 1
                    room.position_at_ref = 0.0
                    room.ref_ts = now
                    room.is_playing = True
                else:
                    return 400, {"error": "Fin de la file du salon atteinte."}
            elif act == "prev":
                if not room.queue:
                    return 400, {"error": "La file du salon est vide."}
                if self._current_position(room, now) > 3.0:
                    room.position_at_ref = 0.0
                    room.ref_ts = now
                elif room.current_index > 0:
                    room.current_index -= 1
                    room.position_at_ref = 0.0
                    room.ref_ts = now
                    room.is_playing = True
                else:
                    room.position_at_ref = 0.0
                    room.ref_ts = now
            else:
                return 400, {"error": f"Action inconnue : {action}"}

            self._bump(room, now)
            return 200, self._serialize_full(room, now, user)

    def modify_queue(
        self,
        room_id: str,
        user: Optional[User],
        action: str,
        tracks: Optional[List[Dict[str, Any]]] = None,
        index: Optional[int] = None,
        to_index: Optional[int] = None,
    ) -> Tuple[int, Dict[str, Any]]:
        now = time.time()
        with self._lock:
            room = self._rooms.get(room_id)
            if not room:
                return 404, {"error": "Salon introuvable."}
            perms = self._permissions(room, user)
            act = (action or "").strip().lower()
            if act in ("add", "play_next"):
                if not perms["can_add_queue"]:
                    return 403, {"error": "Ce salon est en diffusion seule : seul l'hôte peut modifier la file."}
            else:
                if not perms["can_control"]:
                    return 403, {"error": "Seul l'hôte peut réorganiser ou retirer des titres de ce salon."}

            self._touch_member(room, user, now, announce=False)
            self._advance_if_needed(room, now)
            _, _, _, dname, _ = _user_identity(user)

            if act in ("add", "play_next"):
                new_items = self._prepare_queue_items(tracks or [], dname)
                if not new_items:
                    return 400, {"error": "Aucune piste valide à ajouter."}
                space = max(0, MAX_QUEUE_SIZE - len(room.queue))
                if space <= 0:
                    return 400, {"error": f"File du salon pleine ({MAX_QUEUE_SIZE} titres max)."}
                new_items = new_items[:space]
                was_empty = len(room.queue) == 0 or room.current_index < 0
                if act == "play_next" and not was_empty:
                    pos = min(len(room.queue), room.current_index + 1)
                    room.queue[pos:pos] = new_items
                else:
                    room.queue.extend(new_items)
                if was_empty:
                    room.current_index = 0
                    room.position_at_ref = 0.0
                    room.ref_ts = now
                    room.is_playing = True
                if len(new_items) == 1:
                    t0 = new_items[0]
                    note = f"🎵 {dname} a ajouté « {t0.get('artist', '?')} — {t0.get('title', '?')} »"
                else:
                    note = f"🎵 {dname} a ajouté {len(new_items)} titres à la file"
                self._append_message(room, kind="system", user=user, text=note, now=now)
                return 200, self._serialize_full(room, now, user)

            if act == "replace":
                new_items = self._prepare_queue_items(tracks or [], dname)
                room.queue = new_items
                if new_items:
                    room.current_index = max(0, min(int(index or 0), len(new_items) - 1))
                    room.position_at_ref = 0.0
                    room.ref_ts = now
                    room.is_playing = True
                else:
                    room.current_index = -1
                    room.position_at_ref = 0.0
                    room.ref_ts = now
                    room.is_playing = False
                self._bump(room, now)
                return 200, self._serialize_full(room, now, user)

            if act == "remove":
                if index is None or index < 0 or index >= len(room.queue):
                    return 400, {"error": "Index invalide."}
                room.queue.pop(index)
                if not room.queue:
                    room.current_index = -1
                    room.position_at_ref = 0.0
                    room.is_playing = False
                    room.ref_ts = now
                elif index < room.current_index:
                    room.current_index -= 1
                elif index == room.current_index:
                    room.current_index = min(index, len(room.queue) - 1)
                    room.position_at_ref = 0.0
                    room.ref_ts = now
                self._bump(room, now)
                return 200, self._serialize_full(room, now, user)

            if act == "move":
                if (
                    index is None
                    or to_index is None
                    or index < 0
                    or to_index < 0
                    or index >= len(room.queue)
                    or to_index >= len(room.queue)
                ):
                    return 400, {"error": "Index de déplacement invalide."}
                if index != to_index:
                    item = room.queue.pop(index)
                    room.queue.insert(to_index, item)
                    if room.current_index == index:
                        room.current_index = to_index
                    elif index < room.current_index <= to_index:
                        room.current_index -= 1
                    elif to_index <= room.current_index < index:
                        room.current_index += 1
                    self._bump(room, now)
                return 200, self._serialize_full(room, now, user)

            if act == "clear":
                room.queue = []
                room.current_index = -1
                room.position_at_ref = 0.0
                room.is_playing = False
                room.ref_ts = now
                self._bump(room, now)
                return 200, self._serialize_full(room, now, user)

            return 400, {"error": f"Action de file inconnue : {action}"}

    def post_chat(
        self,
        room_id: str,
        user: Optional[User],
        text: str = "",
        emoji: str = "",
    ) -> Tuple[int, Dict[str, Any]]:
        now = time.time()
        with self._lock:
            room = self._rooms.get(room_id)
            if not room:
                return 404, {"error": "Salon introuvable."}
            self._touch_member(room, user, now, announce=False)
            clean_emoji = (emoji or "").strip()
            clean_text = (text or "").strip()
            if clean_emoji:
                if len(clean_emoji) > 8:
                    return 400, {"error": "Réaction invalide."}
                msg = self._append_message(room, kind="react", user=user, emoji=clean_emoji, now=now)
                return 200, {"message": msg, "version": room.version}
            if not clean_text:
                return 400, {"error": "Le message ne peut pas être vide."}
            if len(clean_text) > MAX_CHAT_LEN:
                clean_text = clean_text[:MAX_CHAT_LEN]
            msg = self._append_message(room, kind="chat", user=user, text=clean_text, now=now)
            return 200, {"message": msg, "version": room.version}

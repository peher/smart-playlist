"""Subsonic / OpenSubsonic REST API implementation for DSub and compatible clients.

Exposes `/rest/<method>` and `/rest/<method>.view` (GET & POST) supporting XML,
JSON, and JSONP responses, folder & ID3 browsing, streaming with HTTP Range,
cover art extraction, playlists, stars, scrobbling, and `smartpl` acoustic
similarity for `getSimilarSongs` / `getSimilarSongs2`.
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import os
import random
import re
import sqlite3
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import __version__
from .auth import User, authenticate_subsonic, list_users
from .db import (
    IGNORED_ARTICLES_HEADER,
    Track,
    _row_to_track,
    delete_playlist,
    get_playlist,
    get_starred_items,
    get_starred_keys,
    get_track_play_counts,
    list_playlists,
    load_tracks,
    normalize_search,
    record_play,
    save_playlist,
    sort_key_ignore_articles,
    star_item,
    unstar_item,
)
from .engine import track_acoustic_distance

SUBSONIC_API_VERSION = "1.16.1"
SUBSONIC_XMLNS = "http://subsonic.org/restapi"

_TRACK_NUM_RE = re.compile(
    r"(?:^|[\s\-_.])(\d{1,3})\s*[-._)]\s+|^(?:cd\d+[-_\s]*)?(\d{1,3})[\s\-._]",
    re.IGNORECASE,
)
_COVER_FILENAMES = (
    "cover.jpg",
    "folder.jpg",
    "front.jpg",
    "album.jpg",
    "cover.jpeg",
    "folder.jpeg",
    "cover.png",
    "folder.png",
)


def log_play_event(username: str, client: str, track: Track) -> None:
    """Emit a structured play log line to stdout (captured by systemd/journalctl)."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    alb = f" [{track.album}]" if track.album else ""
    print(f"[PLAY] {stamp} | {username} ({client or 'Web'}) -> {track.artist or '?'} — {track.title or '?'}{alb}", flush=True)


def _short_id(prefix: str, key: str) -> str:
    digest = hashlib.sha1(key.encode("utf-8", "surrogateescape")).hexdigest()[:16]
    return f"{prefix}-{digest}"


def _iso_time(ts: Optional[float]) -> str:
    if not ts:
        ts = time.time()
    return datetime.datetime.fromtimestamp(float(ts), tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _index_letter(name: str) -> str:
    s = sort_key_ignore_articles(name)
    for ch in s:
        if "a" <= ch <= "z":
            return ch.upper()
    return "#"


def _guess_track_number(path: str) -> int:
    stem = os.path.splitext(os.path.basename(path))[0]
    m = _TRACK_NUM_RE.search(stem)
    if m:
        raw = m.group(1) or m.group(2)
        if raw and raw.isdigit():
            val = int(raw)
            if 1 <= val <= 300:
                return val
    return 0


def _album_key(artist: str, album: str) -> str:
    return f"{artist or 'Artiste inconnu'}\x1f{album or 'Album inconnu'}"


def _xml_bool(v: Any) -> str:
    return "true" if v else "false"


def _dict_to_xml_el(tag: str, data: Any) -> ET.Element:
    el = ET.Element(tag)
    if isinstance(data, dict):
        for k, v in data.items():
            if v is None:
                continue
            if k == "_text":
                el.text = str(v)
            elif isinstance(v, list):
                for item in v:
                    el.append(_dict_to_xml_el(k, item))
            elif isinstance(v, dict):
                el.append(_dict_to_xml_el(k, v))
            elif isinstance(v, bool):
                el.set(k, _xml_bool(v))
            else:
                el.set(k, str(v))
    elif data is not None:
        el.text = str(data)
    return el


def _prepare_json_obj(val: Any) -> Any:
    if isinstance(val, dict):
        out: Dict[str, Any] = {}
        for k, v in val.items():
            if v is None:
                continue
            out["value" if k == "_text" else k] = _prepare_json_obj(v)
        return out
    if isinstance(val, list):
        return [_prepare_json_obj(x) for x in val]
    return val


def format_subsonic_response(
    payload: Dict[str, Any],
    fmt: str = "xml",
    callback: str = "",
    status: str = "ok",
) -> Tuple[str, bytes]:
    """Serialize a Subsonic response dict into XML, JSON, or JSONP."""
    root_obj: Dict[str, Any] = {
        "status": status,
        "version": SUBSONIC_API_VERSION,
        "type": "smart-playlist",
        "serverVersion": __version__,
        "openSubsonic": True,
    }
    root_obj.update(payload)

    clean_fmt = (fmt or "xml").strip().lower()
    if clean_fmt in ("json", "jsonp"):
        body = json.dumps({"subsonic-response": _prepare_json_obj(root_obj)}, ensure_ascii=False)
        if clean_fmt == "jsonp":
            cb = re.sub(r"[^A-Za-z0-9_.$]", "", callback or "callback") or "callback"
            return "application/javascript; charset=utf-8", f"{cb}({body});".encode("utf-8")
        return "application/json; charset=utf-8", body.encode("utf-8")

    root_el = _dict_to_xml_el("subsonic-response", root_obj)
    root_el.set("xmlns", SUBSONIC_XMLNS)
    xml_bytes = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root_el, encoding="utf-8")
    return "application/xml; charset=utf-8", xml_bytes


def format_subsonic_error(
    code: int,
    message: str,
    fmt: str = "xml",
    callback: str = "",
) -> Tuple[str, bytes]:
    return format_subsonic_response(
        {"error": {"code": int(code), "message": message}},
        fmt=fmt,
        callback=callback,
        status="failed",
    )


class SubsonicCatalog:
    """Thread-safe in-memory O(1) ID catalog synchronized with SQLite tracks."""

    def __init__(
        self,
        library_dir: str,
        on_now_playing_fn: Optional[Callable[[Optional[User], Track, str], None]] = None,
    ) -> None:
        self.library_dir = os.path.abspath(library_dir)
        self._on_now_playing_fn = on_now_playing_fn
        self._lock = threading.RLock()
        self._version_sig: Tuple[int, float] = (-1, -1.0)
        self.track_id_to_path: Dict[str, str] = {}
        self.path_to_track_id: Dict[str, str] = {}
        self.artist_id_to_name: Dict[str, str] = {}
        self.artist_name_to_id: Dict[str, str] = {}
        self.album_id_to_key: Dict[str, Tuple[str, str]] = {}
        self.album_key_to_id: Dict[Tuple[str, str], str] = {}
        self.dir_id_to_rel: Dict[str, str] = {}
        self.rel_to_dir_id: Dict[str, str] = {}
        self.dir_children_dirs: Dict[str, List[str]] = {}
        self.dir_children_tracks: Dict[str, List[str]] = {}
        self.artist_albums: Dict[str, List[Tuple[str, str]]] = {}
        self.album_tracks: Dict[Tuple[str, str], List[str]] = {}
        self.now_playing: Dict[int, Dict[str, Any]] = {}

    def _rel_path(self, abs_path: str) -> str:
        try:
            rel = os.path.relpath(abs_path, self.library_dir)
            if not rel.startswith(".."):
                return rel.replace(os.sep, "/")
        except ValueError:
            pass
        return abs_path

    def ensure_fresh(self, conn: sqlite3.Connection) -> None:
        sig_row = conn.execute("SELECT COUNT(*) AS cnt, COALESCE(MAX(mtime), 0.0) AS mx FROM tracks").fetchone()
        sig = (int(sig_row["cnt"]), float(sig_row["mx"]))
        with self._lock:
            if sig == self._version_sig:
                return
            self._rebuild_locked(conn, sig)

    def _rebuild_locked(self, conn: sqlite3.Connection, sig: Tuple[int, float]) -> None:
        t2p: Dict[str, str] = {}
        p2t: Dict[str, str] = {}
        ar2n: Dict[str, str] = {}
        n2ar: Dict[str, str] = {}
        al2k: Dict[str, Tuple[str, str]] = {}
        k2al: Dict[Tuple[str, str], str] = {}
        d2r: Dict[str, str] = {"root": ""}
        r2d: Dict[str, str] = {"": "root"}
        d_sub: Dict[str, set[str]] = {"": set()}
        d_tr: Dict[str, List[str]] = {}
        ar_albs: Dict[str, set[Tuple[str, str]]] = {}
        alb_trs: Dict[Tuple[str, str], List[str]] = {}

        rows = conn.execute(
            "SELECT path, artist, album FROM tracks ORDER BY path ASC"
        ).fetchall()

        for r in rows:
            p = r["path"]
            rel = self._rel_path(p)
            tid = _short_id("tr", rel)
            t2p[tid] = p
            p2t[p] = tid

            artist = (r["artist"] or "Artiste inconnu").strip()
            album = (r["album"] or "Album inconnu").strip()
            if artist not in n2ar:
                aid = _short_id("ar", artist)
                n2ar[artist] = aid
                ar2n[aid] = artist

            akey = (artist, album)
            if akey not in k2al:
                alid = _short_id("al", _album_key(artist, album))
                k2al[akey] = alid
                al2k[alid] = akey
            ar_albs.setdefault(artist, set()).add(akey)
            alb_trs.setdefault(akey, []).append(p)

            # Build folder tree from relative path
            rel_dir = os.path.dirname(rel) if "/" in rel else ""
            if rel_dir:
                parts = rel_dir.split("/")
                cur = ""
                for part in parts:
                    nxt = f"{cur}/{part}" if cur else part
                    if nxt not in r2d:
                        did = _short_id("dr", nxt)
                        r2d[nxt] = did
                        d2r[did] = nxt
                    d_sub.setdefault(cur, set()).add(nxt)
                    d_sub.setdefault(nxt, set())
                    cur = nxt
            d_tr.setdefault(rel_dir, []).append(p)

        self.track_id_to_path = t2p
        self.path_to_track_id = p2t
        self.artist_id_to_name = ar2n
        self.artist_name_to_id = n2ar
        self.album_id_to_key = al2k
        self.album_key_to_id = k2al
        self.dir_id_to_rel = d2r
        self.rel_to_dir_id = r2d
        self.dir_children_dirs = {k: sorted(v, key=lambda s: normalize_search(os.path.basename(s))) for k, v in d_sub.items()}
        self.dir_children_tracks = d_tr
        self.artist_albums = {k: sorted(v, key=lambda ab: normalize_search(ab[1])) for k, v in ar_albs.items()}
        self.album_tracks = alb_trs
        self._version_sig = sig

    def record_now_playing(self, user: Optional[User], track: Track, client: str = "DSub") -> None:
        uid = user.id if user is not None else 0
        uname = user.username if user is not None else "local"
        dname = (user.display_name or user.username) if user is not None else "Local"
        with self._lock:
            self.now_playing[uid] = {
                "user_id": uid,
                "username": uname,
                "display_name": dname,
                "client": (client or "Web")[:32],
                "track_path": track.path,
                "duration": float(track.duration or 0.0),
                "started_at": time.time(),
            }
        if self._on_now_playing_fn is not None:
            try:
                self._on_now_playing_fn(user, track, (client or "Web")[:32])
            except Exception:
                pass

    def clear_now_playing(self, user_id: int) -> None:
        with self._lock:
            self.now_playing.pop(int(user_id), None)

    def snapshot_now_playing(self) -> List[Dict[str, Any]]:
        now = time.time()
        active: List[Dict[str, Any]] = []
        expired: List[int] = []
        with self._lock:
            for uid, item in self.now_playing.items():
                age = now - float(item["started_at"])
                max_age = min(1800.0, max(300.0, float(item.get("duration") or 0.0) + 90.0))
                if age > max_age:
                    expired.append(uid)
                else:
                    copy_it = dict(item)
                    copy_it["seconds_ago"] = max(0, int(age))
                    active.append(copy_it)
            for uid in expired:
                self.now_playing.pop(uid, None)
        active.sort(key=lambda x: x["started_at"], reverse=True)
        return active


def _find_folder_cover(mp3_path: str) -> Optional[Tuple[str, bytes]]:
    folder = os.path.dirname(mp3_path)
    try:
        entries = {f.lower(): f for f in os.listdir(folder)}
    except OSError:
        return None
    for cand in _COVER_FILENAMES:
        real = entries.get(cand)
        if real:
            full = os.path.join(folder, real)
            try:
                data = open(full, "rb").read()
                mime = "image/png" if real.lower().endswith(".png") else "image/jpeg"
                return mime, data
            except OSError:
                continue
    return None


def _resize_cover_if_requested(mime: str, data: bytes, size: Optional[int]) -> Tuple[str, bytes]:
    if not size or size <= 0 or size > 2000:
        return mime, data
    try:
        from PIL import Image  # type: ignore
    except ImportError:
        return mime, data
    try:
        im = Image.open(io.BytesIO(data))
        if max(im.size) <= size:
            return mime, data
        im.thumbnail((size, size))
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=84, optimize=True)
        return "image/jpeg", buf.getvalue()
    except Exception:
        return mime, data


class SubsonicDispatcher:
    """Handles all `/rest/*` Subsonic/OpenSubsonic API actions."""

    def __init__(
        self,
        db_path: str,
        library_dir: str,
        extract_cover_fn: Callable[[str], Optional[Tuple[str, bytes]]],
        get_analyzed_tracks_fn: Optional[Callable[[sqlite3.Connection], List[Track]]] = None,
        load_cover_fn: Optional[Callable[[str, Optional[int]], Optional[Tuple[str, bytes, str]]]] = None,
        on_now_playing_fn: Optional[Callable[[Optional[User], Track, str], None]] = None,
    ) -> None:
        self.db_path = db_path
        self.library_dir = os.path.abspath(library_dir)
        self.catalog = SubsonicCatalog(self.library_dir, on_now_playing_fn=on_now_playing_fn)
        self._extract_cover_fn = extract_cover_fn
        self._get_analyzed_tracks_fn = get_analyzed_tracks_fn
        self._load_cover_fn = load_cover_fn

    def _p(self, params: Dict[str, List[str]], key: str, default: str = "") -> str:
        vals = params.get(key)
        return vals[0] if vals else default

    def _p_int(self, params: Dict[str, List[str]], key: str, default: int) -> int:
        raw = self._p(params, key, "").strip()
        if not raw:
            return default
        try:
            return int(raw)
        except ValueError:
            return default

    def _song_obj(
        self,
        t: Track,
        starred_tracks: Optional[set[str]] = None,
        play_counts: Optional[Dict[str, int]] = None,
    ) -> Dict[str, Any]:
        cat = self.catalog
        tid = cat.path_to_track_id.get(t.path) or _short_id("tr", cat._rel_path(t.path))
        artist = (t.artist or "Artiste inconnu").strip()
        album = (t.album or "Album inconnu").strip()
        aid = cat.artist_name_to_id.get(artist) or _short_id("ar", artist)
        alid = cat.album_key_to_id.get((artist, album)) or _short_id("al", _album_key(artist, album))
        rel = cat._rel_path(t.path)
        rel_dir = os.path.dirname(rel) if "/" in rel else ""
        parent_id = cat.rel_to_dir_id.get(rel_dir, "root")
        dur = int(round(t.duration)) if t.duration and t.duration > 0 else 0
        bitrate = int(round((t.size * 8) / (t.duration * 1000.0))) if t.duration and t.duration > 1.0 and t.size > 0 else 192
        obj: Dict[str, Any] = {
            "id": tid,
            "parent": parent_id,
            "isDir": False,
            "title": t.title or os.path.splitext(os.path.basename(t.path))[0],
            "album": album,
            "artist": artist,
            "track": _guess_track_number(t.path) or 1,
            "genre": t.genre or "",
            "coverArt": tid,
            "size": int(t.size),
            "contentType": "audio/mpeg",
            "suffix": "mp3",
            "duration": dur,
            "bitRate": bitrate,
            "path": rel,
            "isVideo": False,
            "created": _iso_time(t.mtime),
            "albumId": alid,
            "artistId": aid,
            "type": "music",
            "mediaType": "song",
        }
        if t.year:
            obj["year"] = int(t.year)
        if t.analyzed and t.bpm and t.bpm > 0:
            obj["bpm"] = int(round(t.bpm))
        if play_counts is not None:
            obj["playCount"] = int(play_counts.get(t.path, 0))
        if starred_tracks is not None and t.path in starred_tracks:
            obj["starred"] = _iso_time(time.time())
        return obj

    def _album_summary_map(
        self,
        conn: sqlite3.Connection,
        starred_albums: Optional[set[str]] = None,
    ) -> Dict[Tuple[str, str], Dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT
                CASE WHEN artist = '' THEN 'Artiste inconnu' ELSE artist END AS art,
                CASE WHEN album = '' THEN 'Album inconnu' ELSE album END AS alb,
                COUNT(*) AS song_count,
                COALESCE(SUM(duration), 0.0) AS total_dur,
                MAX(year) AS yr,
                MAX(genre) AS gen,
                MAX(mtime) AS max_mtime,
                MIN(path) AS sample_path
            FROM tracks
            GROUP BY art, alb
            """
        ).fetchall()
        cat = self.catalog
        out: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for r in rows:
            artist = r["art"].strip()
            album = r["alb"].strip()
            akey = (artist, album)
            alid = cat.album_key_to_id.get(akey) or _short_id("al", _album_key(artist, album))
            aid = cat.artist_name_to_id.get(artist) or _short_id("ar", artist)
            sample_tid = cat.path_to_track_id.get(r["sample_path"], alid)
            obj: Dict[str, Any] = {
                "id": alid,
                "name": album,
                "title": album,
                "album": album,
                "artist": artist,
                "artistId": aid,
                "coverArt": sample_tid,
                "songCount": int(r["song_count"]),
                "duration": int(round(r["total_dur"] or 0.0)),
                "created": _iso_time(r["max_mtime"]),
                "isDir": True,
            }
            if r["yr"]:
                obj["year"] = int(r["yr"])
            if r["gen"]:
                obj["genre"] = r["gen"]
            if starred_albums is not None and _album_key(artist, album) in starred_albums:
                obj["starred"] = _iso_time(time.time())
            out[akey] = obj
        return out

    def _load_tracks_by_paths(self, conn: sqlite3.Connection, paths: Sequence[str]) -> Dict[str, Track]:
        if not paths:
            return {}
        out: Dict[str, Track] = {}
        # Chunk to stay safely below SQLite's 999 bind parameter limit on older SQLite builds
        for i in range(0, len(paths), 400):
            chunk = paths[i : i + 400]
            ph = ",".join("?" for _ in chunk)
            for r in conn.execute(f"SELECT * FROM tracks WHERE path IN ({ph})", tuple(chunk)).fetchall():
                out[r["path"]] = _row_to_track(r)
        return out

    def _resolve_cover_path(self, conn: sqlite3.Connection, cover_id: str) -> Optional[str]:
        cat = self.catalog
        if cover_id in cat.track_id_to_path:
            return cat.track_id_to_path[cover_id]
        if cover_id in cat.album_id_to_key:
            akey = cat.album_id_to_key[cover_id]
            paths = cat.album_tracks.get(akey) or []
            return paths[0] if paths else None
        if cover_id in cat.artist_id_to_name:
            aname = cat.artist_id_to_name[cover_id]
            for akey in cat.artist_albums.get(aname, []):
                paths = cat.album_tracks.get(akey) or []
                if paths:
                    return paths[0]
            return None
        if cover_id in cat.dir_id_to_rel:
            rel_dir = cat.dir_id_to_rel[cover_id]
            direct = cat.dir_children_tracks.get(rel_dir) or []
            if direct:
                return direct[0]
            for sub in cat.dir_children_dirs.get(rel_dir, []):
                sub_tr = cat.dir_children_tracks.get(sub) or []
                if sub_tr:
                    return sub_tr[0]
            return None
        if cover_id.startswith("pl-"):
            try:
                pid = int(cover_id[3:])
                _, trs = get_playlist(conn, pid)
                return trs[0].path if trs else None
            except ValueError:
                return None
        return None

    def dispatch(
        self,
        conn: sqlite3.Connection,
        action: str,
        params: Dict[str, List[str]],
        stream_file_cb: Callable[[str, bool, Optional[str]], None],
        send_bytes_cb: Callable[[int, str, bytes, Optional[Dict[str, str]]], None],
    ) -> Optional[Tuple[str, bytes]]:
        """Execute a Subsonic action.

        Returns `(content_type, body_bytes)` for XML/JSON responses, or `None` if
        a binary response (`stream`, `download`, `getCoverArt`) was already written.
        """
        fmt = self._p(params, "f", "xml")
        cb = self._p(params, "callback", "")

        user, err_code, err_msg = authenticate_subsonic(conn, self.db_path, params)
        if user is None:
            return format_subsonic_error(err_code, err_msg, fmt=fmt, callback=cb)

        self.catalog.ensure_fresh(conn)
        act = action.strip()

        # --- System ---
        if act == "ping":
            return format_subsonic_response({}, fmt=fmt, callback=cb)

        if act == "getLicense":
            return format_subsonic_response(
                {"license": {"valid": True, "email": f"{user.username}@smart-playlist.local"}},
                fmt=fmt,
                callback=cb,
            )

        if act == "getOpenSubsonicExtensions":
            return format_subsonic_response(
                {
                    "openSubsonicExtensions": [
                        {"name": "formPost", "versions": [1]},
                        {"name": "songLyrics", "versions": [1]},
                    ]
                },
                fmt=fmt,
                callback=cb,
            )

        if act == "getUser":
            target_name = self._p(params, "username", user.username)
            target = user
            if target_name.lower() != user.username.lower():
                if user.role != "admin":
                    return format_subsonic_error(50, "Accès refusé.", fmt=fmt, callback=cb)
                found = next((u for u in list_users(conn) if u.username.lower() == target_name.lower()), None)
                if not found:
                    return format_subsonic_error(70, "Utilisateur introuvable.", fmt=fmt, callback=cb)
                target = found
            return format_subsonic_response({"user": self._user_obj(target)}, fmt=fmt, callback=cb)

        if act == "getUsers":
            if user.role != "admin":
                return format_subsonic_error(50, "Accès réservé aux administrateurs.", fmt=fmt, callback=cb)
            return format_subsonic_response(
                {"users": {"user": [self._user_obj(u) for u in list_users(conn)]}},
                fmt=fmt,
                callback=cb,
            )

        if act == "getMusicFolders":
            return format_subsonic_response(
                {"musicFolders": {"musicFolder": [{"id": 1, "name": "Bibliothèque"}]}},
                fmt=fmt,
                callback=cb,
            )

        if act in ("getScanStatus", "startScan"):
            cnt = int(conn.execute("SELECT COUNT(*) FROM tracks").fetchone()[0])
            return format_subsonic_response(
                {"scanStatus": {"scanning": False, "count": cnt}},
                fmt=fmt,
                callback=cb,
            )

        # --- Media streaming & Cover Art ---
        if act in ("stream", "download"):
            tid = self._p(params, "id", "").strip()
            path = self.catalog.track_id_to_path.get(tid)
            if not path or not os.path.isfile(path):
                return format_subsonic_error(70, "Fichier audio introuvable.", fmt=fmt, callback=cb)
            row = conn.execute("SELECT * FROM tracks WHERE path = ?", (path,)).fetchone()
            if row and act == "stream":
                tr_obj = _row_to_track(row)
                client_name = self._p(params, "c", "DSub").strip() or "DSub"
                self.catalog.record_now_playing(user, tr_obj, client=client_name)
                if record_play(conn, path, user_id=user.id, client=client_name, dedupe_seconds=120.0):
                    log_play_event(user.username, client_name, tr_obj)
            fname = os.path.basename(path) if act == "download" else None
            stream_file_cb(path, act == "download", fname)
            return None

        if act == "getCoverArt":
            cid = self._p(params, "id", "").strip()
            size = self._p_int(params, "size", 0)
            mp3_path = self._resolve_cover_path(conn, cid)
            if not mp3_path or not os.path.isfile(mp3_path):
                return format_subsonic_error(70, "Pochette introuvable.", fmt=fmt, callback=cb)
            req_size = size if size > 0 else None
            if self._load_cover_fn is not None:
                loaded = self._load_cover_fn(mp3_path, req_size)
                if not loaded:
                    return format_subsonic_error(70, "Aucune pochette disponible.", fmt=fmt, callback=cb)
                mime, data, etag = loaded
                send_bytes_cb(200, mime, data, {"Cache-Control": "public, max-age=86400", "ETag": etag})
                return None
            art = self._extract_cover_fn(mp3_path) or _find_folder_cover(mp3_path)
            if not art:
                return format_subsonic_error(70, "Aucune pochette disponible.", fmt=fmt, callback=cb)
            mime, data = _resize_cover_if_requested(art[0], art[1], req_size)
            send_bytes_cb(200, mime, data, {"Cache-Control": "public, max-age=86400"})
            return None

        # --- Folder Browsing (DSub Folder mode) ---
        if act == "getIndexes":
            top_dirs = self.catalog.dir_children_dirs.get("", [])
            grouped: Dict[str, List[Dict[str, Any]]] = {}
            for rel_d in top_dirs:
                name = os.path.basename(rel_d)
                did = self.catalog.rel_to_dir_id[rel_d]
                letter = _index_letter(name)
                grouped.setdefault(letter, []).append({"id": did, "name": name})
            indexes = [{"name": k, "artist": grouped[k]} for k in sorted(grouped.keys())]
            root_tracks = self.catalog.dir_children_tracks.get("", [])
            payload: Dict[str, Any] = {
                "indexes": {
                    "lastModified": int(self.catalog._version_sig[1] * 1000) if self.catalog._version_sig[1] > 0 else 0,
                    "ignoredArticles": IGNORED_ARTICLES_HEADER,
                    "index": indexes,
                }
            }
            if root_tracks:
                tmap = self._load_tracks_by_paths(conn, root_tracks)
                starred_t = get_starred_keys(conn, user.id, "track")
                payload["indexes"]["child"] = [self._song_obj(tmap[p], starred_t) for p in root_tracks if p in tmap]
            return format_subsonic_response(payload, fmt=fmt, callback=cb)

        if act == "getMusicDirectory":
            did = self._p(params, "id", "root").strip() or "root"
            if did == "1":
                did = "root"
            if did not in self.catalog.dir_id_to_rel:
                return format_subsonic_error(70, "Dossier introuvable.", fmt=fmt, callback=cb)
            rel_dir = self.catalog.dir_id_to_rel[did]
            parent_rel = os.path.dirname(rel_dir) if "/" in rel_dir else ""
            parent_id = self.catalog.rel_to_dir_id.get(parent_rel, "root") if rel_dir else None
            children: List[Dict[str, Any]] = []
            for sub_rel in self.catalog.dir_children_dirs.get(rel_dir, []):
                sub_id = self.catalog.rel_to_dir_id[sub_rel]
                sub_name = os.path.basename(sub_rel)
                cover_p = self._resolve_cover_path(conn, sub_id)
                child_obj: Dict[str, Any] = {
                    "id": sub_id,
                    "parent": did,
                    "isDir": True,
                    "title": sub_name,
                    "name": sub_name,
                    "artist": os.path.basename(rel_dir) if rel_dir else sub_name,
                }
                if cover_p and cover_p in self.catalog.path_to_track_id:
                    child_obj["coverArt"] = self.catalog.path_to_track_id[cover_p]
                children.append(child_obj)
            tpaths = self.catalog.dir_children_tracks.get(rel_dir, [])
            if tpaths:
                tmap = self._load_tracks_by_paths(conn, tpaths)
                starred_t = get_starred_keys(conn, user.id, "track")
                pcounts = get_track_play_counts(conn, user.id)
                ordered = sorted(
                    [tmap[p] for p in tpaths if p in tmap],
                    key=lambda tr: (_guess_track_number(tr.path) or 9999, normalize_search(os.path.basename(tr.path))),
                )
                children.extend(self._song_obj(tr, starred_t, pcounts) for tr in ordered)
            dir_obj: Dict[str, Any] = {
                "id": did,
                "name": os.path.basename(rel_dir) if rel_dir else "Bibliothèque",
                "child": children,
            }
            if parent_id:
                dir_obj["parent"] = parent_id
            return format_subsonic_response({"directory": dir_obj}, fmt=fmt, callback=cb)

        # --- ID3 Tag Browsing (DSub ID3 mode) ---
        if act == "getArtists":
            starred_ar = get_starred_keys(conn, user.id, "artist")
            grouped: Dict[str, List[Dict[str, Any]]] = {}
            for artist, aid in sorted(
                self.catalog.artist_name_to_id.items(),
                key=lambda kv: (sort_key_ignore_articles(kv[0]), normalize_search(kv[0])),
            ):
                albs = self.catalog.artist_albums.get(artist, [])
                item: Dict[str, Any] = {
                    "id": aid,
                    "name": artist,
                    "albumCount": len(albs),
                    "coverArt": aid,
                }
                if artist in starred_ar:
                    item["starred"] = _iso_time(time.time())
                grouped.setdefault(_index_letter(artist), []).append(item)
            indexes = [{"name": k, "artist": grouped[k]} for k in sorted(grouped.keys())]
            return format_subsonic_response(
                {"artists": {"ignoredArticles": IGNORED_ARTICLES_HEADER, "index": indexes}},
                fmt=fmt,
                callback=cb,
            )

        if act == "getArtist":
            aid = self._p(params, "id", "").strip()
            artist = self.catalog.artist_id_to_name.get(aid)
            if not artist:
                return format_subsonic_error(70, "Artiste introuvable.", fmt=fmt, callback=cb)
            starred_ar = get_starred_keys(conn, user.id, "artist")
            starred_al = get_starred_keys(conn, user.id, "album")
            alb_map = self._album_summary_map(conn, starred_al)
            albs = [alb_map[k] for k in self.catalog.artist_albums.get(artist, []) if k in alb_map]
            albs.sort(key=lambda a: (a.get("year") or 9999, sort_key_ignore_articles(a["name"]), normalize_search(a["name"])))
            ar_obj: Dict[str, Any] = {
                "id": aid,
                "name": artist,
                "albumCount": len(albs),
                "coverArt": aid,
                "album": albs,
            }
            if artist in starred_ar:
                ar_obj["starred"] = _iso_time(time.time())
            return format_subsonic_response({"artist": ar_obj}, fmt=fmt, callback=cb)

        if act in ("getArtistInfo", "getArtistInfo2"):
            aid = self._p(params, "id", "").strip()
            count = min(30, max(1, self._p_int(params, "count", 10)))
            artist = self.catalog.artist_id_to_name.get(aid)
            if not artist and aid in self.catalog.dir_id_to_rel:
                artist = os.path.basename(self.catalog.dir_id_to_rel[aid])
            sim_artists: List[Dict[str, Any]] = []
            if artist:
                sim_artists = self._similar_artists(conn, artist, count)
            key = "artistInfo2" if act == "getArtistInfo2" else "artistInfo"
            return format_subsonic_response(
                {key: {"biography": "", "similarArtist": sim_artists}},
                fmt=fmt,
                callback=cb,
            )

        if act == "getAlbum":
            alid = self._p(params, "id", "").strip()
            akey = self.catalog.album_id_to_key.get(alid)
            if not akey:
                return format_subsonic_error(70, "Album introuvable.", fmt=fmt, callback=cb)
            starred_al = get_starred_keys(conn, user.id, "album")
            starred_t = get_starred_keys(conn, user.id, "track")
            pcounts = get_track_play_counts(conn, user.id)
            alb_map = self._album_summary_map(conn, starred_al)
            alb_obj = dict(alb_map.get(akey, {"id": alid, "name": akey[1], "artist": akey[0]}))
            tpaths = self.catalog.album_tracks.get(akey, [])
            tmap = self._load_tracks_by_paths(conn, tpaths)
            ordered = sorted(
                [tmap[p] for p in tpaths if p in tmap],
                key=lambda tr: (_guess_track_number(tr.path) or 9999, normalize_search(os.path.basename(tr.path))),
            )
            alb_obj["song"] = [self._song_obj(tr, starred_t, pcounts) for tr in ordered]
            return format_subsonic_response({"album": alb_obj}, fmt=fmt, callback=cb)

        if act == "getSong":
            tid = self._p(params, "id", "").strip()
            path = self.catalog.track_id_to_path.get(tid)
            if not path:
                return format_subsonic_error(70, "Titre introuvable.", fmt=fmt, callback=cb)
            row = conn.execute("SELECT * FROM tracks WHERE path = ?", (path,)).fetchone()
            if not row:
                return format_subsonic_error(70, "Titre introuvable.", fmt=fmt, callback=cb)
            starred_t = get_starred_keys(conn, user.id, "track")
            pcounts = get_track_play_counts(conn, user.id)
            return format_subsonic_response({"song": self._song_obj(_row_to_track(row), starred_t, pcounts)}, fmt=fmt, callback=cb)

        if act in ("getAlbumList", "getAlbumList2"):
            ltype = self._p(params, "type", "alphabeticalByName").strip()
            size = min(500, max(1, self._p_int(params, "size", 20)))
            offset = max(0, self._p_int(params, "offset", 0))
            starred_al = get_starred_keys(conn, user.id, "album")
            alb_map = self._album_summary_map(conn, starred_al)
            items = list(alb_map.values())

            if ltype == "random":
                random.shuffle(items)
            elif ltype == "newest":
                items.sort(key=lambda a: a.get("created", ""), reverse=True)
            elif ltype == "recent":
                rec_rows = conn.execute(
                    """
                    SELECT CASE WHEN t.artist = '' THEN 'Artiste inconnu' ELSE t.artist END AS art,
                           CASE WHEN t.album = '' THEN 'Album inconnu' ELSE t.album END AS alb,
                           MAX(ph.played_at) AS lp
                    FROM play_history ph JOIN tracks t ON t.path = ph.track_path
                    WHERE ph.user_id = ?
                    GROUP BY art, alb ORDER BY lp DESC
                    """,
                    (user.id,),
                ).fetchall()
                items = [alb_map[(r["art"].strip(), r["alb"].strip())] for r in rec_rows if (r["art"].strip(), r["alb"].strip()) in alb_map]
            elif ltype == "frequent":
                freq_rows = conn.execute(
                    """
                    SELECT CASE WHEN t.artist = '' THEN 'Artiste inconnu' ELSE t.artist END AS art,
                           CASE WHEN t.album = '' THEN 'Album inconnu' ELSE t.album END AS alb,
                           COUNT(*) AS cnt
                    FROM play_history ph JOIN tracks t ON t.path = ph.track_path
                    WHERE ph.user_id = ?
                    GROUP BY art, alb ORDER BY cnt DESC
                    """,
                    (user.id,),
                ).fetchall()
                items = [alb_map[(r["art"].strip(), r["alb"].strip())] for r in freq_rows if (r["art"].strip(), r["alb"].strip()) in alb_map]
            elif ltype == "starred":
                items = [a for k, a in alb_map.items() if _album_key(k[0], k[1]) in starred_al]
                items.sort(key=lambda a: (sort_key_ignore_articles(a["name"]), normalize_search(a["name"])))
            elif ltype == "byYear":
                y1 = self._p_int(params, "fromYear", 1900)
                y2 = self._p_int(params, "toYear", 2100)
                lo, hi = (y1, y2) if y1 <= y2 else (y2, y1)
                items = [a for a in items if a.get("year") and lo <= int(a["year"]) <= hi]
                items.sort(key=lambda a: (int(a.get("year") or 0), sort_key_ignore_articles(a["name"]), normalize_search(a["name"])), reverse=(y1 > y2))
            elif ltype == "byGenre":
                g_target = normalize_search(self._p(params, "genre", ""))
                items = [a for a in items if normalize_search(a.get("genre", "")) == g_target]
                items.sort(key=lambda a: (sort_key_ignore_articles(a["name"]), normalize_search(a["name"])))
            elif ltype == "alphabeticalByArtist":
                items.sort(key=lambda a: (sort_key_ignore_articles(a["artist"]), sort_key_ignore_articles(a["name"]), normalize_search(a["artist"]), normalize_search(a["name"])))
            else:  # alphabeticalByName / highest / fallback
                items.sort(key=lambda a: (sort_key_ignore_articles(a["name"]), normalize_search(a["name"])))

            page = items[offset : offset + size]
            wrapper = "albumList2" if act == "getAlbumList2" else "albumList"
            return format_subsonic_response({wrapper: {"album": page}}, fmt=fmt, callback=cb)

        if act == "getGenres":
            rows = conn.execute(
                """
                SELECT genre, COUNT(*) AS song_cnt, COUNT(DISTINCT artist || char(31) || album) AS alb_cnt
                FROM tracks
                WHERE genre != ''
                GROUP BY genre
                ORDER BY genre COLLATE NOCASE ASC
                """
            ).fetchall()
            genres = [
                {"_text": r["genre"], "songCount": int(r["song_cnt"]), "albumCount": int(r["alb_cnt"])}
                for r in rows
            ]
            return format_subsonic_response({"genres": {"genre": genres}}, fmt=fmt, callback=cb)

        if act == "getSongsByGenre":
            genre = self._p(params, "genre", "").strip()
            count = min(500, max(1, self._p_int(params, "count", 20)))
            offset = max(0, self._p_int(params, "offset", 0))
            rows = conn.execute(
                "SELECT * FROM tracks WHERE LOWER(genre) = LOWER(?) ORDER BY artist COLLATE NOCASE, album COLLATE NOCASE, path LIMIT ? OFFSET ?",
                (genre, count, offset),
            ).fetchall()
            starred_t = get_starred_keys(conn, user.id, "track")
            pcounts = get_track_play_counts(conn, user.id)
            return format_subsonic_response(
                {"songsByGenre": {"song": [self._song_obj(_row_to_track(r), starred_t, pcounts) for r in rows]}},
                fmt=fmt,
                callback=cb,
            )

        if act == "getTopSongs":
            artist_q = self._p(params, "artist", "").strip()
            count = min(100, max(1, self._p_int(params, "count", 50)))
            rows = conn.execute(
                "SELECT * FROM tracks WHERE LOWER(artist) = LOWER(?) ORDER BY album COLLATE NOCASE, path LIMIT ?",
                (artist_q, count),
            ).fetchall()
            starred_t = get_starred_keys(conn, user.id, "track")
            pcounts = get_track_play_counts(conn, user.id)
            return format_subsonic_response(
                {"topSongs": {"song": [self._song_obj(_row_to_track(r), starred_t, pcounts) for r in rows]}},
                fmt=fmt,
                callback=cb,
            )

        # --- Search ---
        if act in ("search2", "search3"):
            q = self._p(params, "query", "").strip().strip('"').strip("'")
            ar_cnt = min(100, max(0, self._p_int(params, "artistCount", 20)))
            ar_off = max(0, self._p_int(params, "artistOffset", 0))
            al_cnt = min(100, max(0, self._p_int(params, "albumCount", 20)))
            al_off = max(0, self._p_int(params, "albumOffset", 0))
            so_cnt = min(200, max(0, self._p_int(params, "songCount", 20)))
            so_off = max(0, self._p_int(params, "songOffset", 0))

            tokens = normalize_search(q).split() if q else []
            starred_ar = get_starred_keys(conn, user.id, "artist")
            starred_al = get_starred_keys(conn, user.id, "album")
            starred_t = get_starred_keys(conn, user.id, "track")

            # Artists
            matched_ar: List[Dict[str, Any]] = []
            if ar_cnt > 0:
                for artist, aid in sorted(
                    self.catalog.artist_name_to_id.items(),
                    key=lambda kv: (sort_key_ignore_articles(kv[0]), normalize_search(kv[0])),
                ):
                    hay = normalize_search(artist)
                    if not tokens or all(tok in hay for tok in tokens):
                        item: Dict[str, Any] = {
                            "id": aid,
                            "name": artist,
                            "albumCount": len(self.catalog.artist_albums.get(artist, [])),
                            "coverArt": aid,
                        }
                        if artist in starred_ar:
                            item["starred"] = _iso_time(time.time())
                        matched_ar.append(item)
                matched_ar = matched_ar[ar_off : ar_off + ar_cnt]

            # Albums
            matched_al: List[Dict[str, Any]] = []
            if al_cnt > 0:
                alb_map = self._album_summary_map(conn, starred_al)
                for (artist, album), aobj in sorted(alb_map.items(), key=lambda kv: normalize_search(kv[0][1])):
                    hay = normalize_search(f"{artist} {album}")
                    if not tokens or all(tok in hay for tok in tokens):
                        matched_al.append(aobj)
                matched_al = matched_al[al_off : al_off + al_cnt]

            # Songs
            matched_so: List[Dict[str, Any]] = []
            if so_cnt > 0:
                if not tokens:
                    rows = conn.execute(
                        "SELECT * FROM tracks ORDER BY artist COLLATE NOCASE, title COLLATE NOCASE LIMIT ? OFFSET ?",
                        (so_cnt, so_off),
                    ).fetchall()
                    matched_so = [self._song_obj(_row_to_track(r), starred_t) for r in rows]
                else:
                    rows = conn.execute("SELECT * FROM tracks ORDER BY artist COLLATE NOCASE, title COLLATE NOCASE").fetchall()
                    hits = []
                    for r in rows:
                        hay = normalize_search(f"{r['artist']} {r['title']} {r['album']} {r['genre']}")
                        if all(tok in hay for tok in tokens):
                            hits.append(r)
                    matched_so = [self._song_obj(_row_to_track(r), starred_t) for r in hits[so_off : so_off + so_cnt]]

            wrapper = "searchResult3" if act == "search3" else "searchResult2"
            return format_subsonic_response(
                {wrapper: {"artist": matched_ar, "album": matched_al, "song": matched_so}},
                fmt=fmt,
                callback=cb,
            )

        # --- Random & SmartPL Acoustic Radio ---
        if act == "getRandomSongs":
            size = min(500, max(1, self._p_int(params, "size", 20)))
            genre = self._p(params, "genre", "").strip()
            y_from = self._p(params, "fromYear", "").strip()
            y_to = self._p(params, "toYear", "").strip()
            where = []
            args: List[Any] = []
            if genre:
                where.append("LOWER(genre) = LOWER(?)")
                args.append(genre)
            if y_from.isdigit():
                where.append("year IS NOT NULL AND year >= ?")
                args.append(int(y_from))
            if y_to.isdigit():
                where.append("year IS NOT NULL AND year <= ?")
                args.append(int(y_to))
            sql_w = (" WHERE " + " AND ".join(where)) if where else ""
            rows = conn.execute(f"SELECT * FROM tracks{sql_w} ORDER BY RANDOM() LIMIT ?", args + [size]).fetchall()
            starred_t = get_starred_keys(conn, user.id, "track")
            pcounts = get_track_play_counts(conn, user.id)
            return format_subsonic_response(
                {"randomSongs": {"song": [self._song_obj(_row_to_track(r), starred_t, pcounts) for r in rows]}},
                fmt=fmt,
                callback=cb,
            )

        if act in ("getSimilarSongs", "getSimilarSongs2"):
            seed_id = self._p(params, "id", "").strip()
            count = min(100, max(1, self._p_int(params, "count", 50)))
            seeds = self._resolve_seed_tracks(conn, seed_id)
            if not seeds:
                return format_subsonic_error(70, "Élément de référence introuvable.", fmt=fmt, callback=cb)
            similar_tracks = self._smartpl_similar_tracks(conn, seeds, count)
            starred_t = get_starred_keys(conn, user.id, "track")
            pcounts = get_track_play_counts(conn, user.id)
            wrapper = "similarSongs2" if act == "getSimilarSongs2" else "similarSongs"
            return format_subsonic_response(
                {wrapper: {"song": [self._song_obj(t, starred_t, pcounts) for t in similar_tracks]}},
                fmt=fmt,
                callback=cb,
            )

        # --- Playlists ---
        if act == "getPlaylists":
            pls = list_playlists(conn, user_id=user.id, is_admin=(user.role == "admin"))
            pl_list = [
                {
                    "id": f"pl-{p.id}",
                    "name": p.name,
                    "owner": p.owner_name or "admin",
                    "public": bool(p.is_public),
                    "songCount": int(p.track_count),
                    "duration": int(round(p.total_duration)),
                    "created": _iso_time(p.created_at),
                    "changed": _iso_time(p.updated_at),
                    "coverArt": f"pl-{p.id}",
                }
                for p in pls
            ]
            return format_subsonic_response({"playlists": {"playlist": pl_list}}, fmt=fmt, callback=cb)

        if act == "getPlaylist":
            pid = self._parse_playlist_id(self._p(params, "id", ""))
            if pid is None:
                return format_subsonic_error(70, "Playlist introuvable.", fmt=fmt, callback=cb)
            pl, tracks = get_playlist(conn, pid)
            if not pl:
                return format_subsonic_error(70, "Playlist introuvable.", fmt=fmt, callback=cb)
            if not (pl.is_public or user.role == "admin" or pl.owner_id == user.id):
                return format_subsonic_error(50, "Accès refusé à cette playlist privée.", fmt=fmt, callback=cb)
            starred_t = get_starred_keys(conn, user.id, "track")
            pcounts = get_track_play_counts(conn, user.id)
            pl_obj: Dict[str, Any] = {
                "id": f"pl-{pl.id}",
                "name": pl.name,
                "owner": pl.owner_name or "admin",
                "public": bool(pl.is_public),
                "songCount": len(tracks),
                "duration": int(round(pl.total_duration)),
                "created": _iso_time(pl.created_at),
                "changed": _iso_time(pl.updated_at),
                "coverArt": f"pl-{pl.id}",
                "entry": [self._song_obj(t, starred_t, pcounts) for t in tracks],
            }
            return format_subsonic_response({"playlist": pl_obj}, fmt=fmt, callback=cb)

        if act == "createPlaylist":
            pid = self._parse_playlist_id(self._p(params, "playlistId", ""))
            name = self._p(params, "name", "").strip()
            song_ids = params.get("songId", [])
            tpaths = [self.catalog.track_id_to_path[sid] for sid in song_ids if sid in self.catalog.track_id_to_path]
            tmap = self._load_tracks_by_paths(conn, tpaths)
            ordered = [tmap[p] for p in tpaths if p in tmap]

            if pid is not None:
                existing, _ = get_playlist(conn, pid)
                if not existing:
                    return format_subsonic_error(70, "Playlist introuvable.", fmt=fmt, callback=cb)
                if user.role != "admin" and existing.owner_id != user.id:
                    return format_subsonic_error(50, "Accès refusé.", fmt=fmt, callback=cb)
                target_name = name or existing.name
            else:
                if not name:
                    return format_subsonic_error(10, "Paramètre name ou playlistId requis.", fmt=fmt, callback=cb)
                existing, _ = get_playlist(conn, name)
                if existing and user.role != "admin" and existing.owner_id != user.id:
                    return format_subsonic_error(50, "Une playlist appartenant à un autre utilisateur porte ce nom.", fmt=fmt, callback=cb)
                target_name = name

            saved = save_playlist(
                conn,
                name=target_name,
                tracks=ordered,
                kind="subsonic",
                order_mode="manual",
                owner_id=user.id,
                is_public=True,
            )
            _, saved_tracks = get_playlist(conn, saved.id)
            starred_t = get_starred_keys(conn, user.id, "track")
            return format_subsonic_response(
                {
                    "playlist": {
                        "id": f"pl-{saved.id}",
                        "name": saved.name,
                        "owner": saved.owner_name or user.username,
                        "public": bool(saved.is_public),
                        "songCount": len(saved_tracks),
                        "duration": int(round(saved.total_duration)),
                        "created": _iso_time(saved.created_at),
                        "changed": _iso_time(saved.updated_at),
                        "entry": [self._song_obj(t, starred_t) for t in saved_tracks],
                    }
                },
                fmt=fmt,
                callback=cb,
            )

        if act == "updatePlaylist":
            pid = self._parse_playlist_id(self._p(params, "playlistId", ""))
            if pid is None:
                return format_subsonic_error(10, "Paramètre playlistId requis.", fmt=fmt, callback=cb)
            pl, tracks = get_playlist(conn, pid)
            if not pl:
                return format_subsonic_error(70, "Playlist introuvable.", fmt=fmt, callback=cb)
            if user.role != "admin" and pl.owner_id != user.id:
                return format_subsonic_error(50, "Accès refusé.", fmt=fmt, callback=cb)

            # Remove indices first (highest index first to keep positions valid)
            rem_indices = sorted(
                {int(idx) for idx in params.get("songIndexToRemove", []) if idx.isdigit()},
                reverse=True,
            )
            cur_tracks = list(tracks)
            for idx in rem_indices:
                if 0 <= idx < len(cur_tracks):
                    cur_tracks.pop(idx)

            # Append songs
            add_ids = params.get("songIdToAdd", [])
            if add_ids:
                add_paths = [self.catalog.track_id_to_path[sid] for sid in add_ids if sid in self.catalog.track_id_to_path]
                tmap = self._load_tracks_by_paths(conn, add_paths)
                for p in add_paths:
                    if p in tmap:
                        cur_tracks.append(tmap[p])

            new_name = self._p(params, "name", "").strip() or pl.name
            pub_raw = self._p(params, "public", "").strip().lower()
            new_pub: Optional[bool] = None
            if pub_raw in ("true", "1"):
                new_pub = True
            elif pub_raw in ("false", "0"):
                new_pub = False

            if new_name != pl.name:
                try:
                    conn.execute("UPDATE playlists SET name = ?, updated_at = ? WHERE id = ?", (new_name, time.time(), pl.id))
                    conn.commit()
                except sqlite3.IntegrityError:
                    return format_subsonic_error(0, "Une playlist porte déjà ce nom.", fmt=fmt, callback=cb)

            save_playlist(
                conn,
                name=new_name,
                tracks=cur_tracks,
                kind=pl.kind,
                params=pl.params,
                order_mode=pl.order_mode,
                owner_id=pl.owner_id or user.id,
                is_public=new_pub if new_pub is not None else pl.is_public,
            )
            return format_subsonic_response({}, fmt=fmt, callback=cb)

        if act == "deletePlaylist":
            pid = self._parse_playlist_id(self._p(params, "id", ""))
            if pid is None:
                return format_subsonic_error(10, "Paramètre id requis.", fmt=fmt, callback=cb)
            pl, _ = get_playlist(conn, pid)
            if not pl:
                return format_subsonic_error(70, "Playlist introuvable.", fmt=fmt, callback=cb)
            if user.role != "admin" and pl.owner_id != user.id:
                return format_subsonic_error(50, "Accès refusé.", fmt=fmt, callback=cb)
            delete_playlist(conn, pid)
            return format_subsonic_response({}, fmt=fmt, callback=cb)

        # --- Stars & Scrobble & Now Playing ---
        if act in ("star", "unstar"):
            fn = star_item if act == "star" else unstar_item
            for sid in params.get("id", []):
                if sid in self.catalog.track_id_to_path:
                    fn(conn, user.id, "track", self.catalog.track_id_to_path[sid])
                elif sid in self.catalog.album_id_to_key:
                    k = self.catalog.album_id_to_key[sid]
                    fn(conn, user.id, "album", _album_key(k[0], k[1]))
                elif sid in self.catalog.artist_id_to_name:
                    fn(conn, user.id, "artist", self.catalog.artist_id_to_name[sid])
            for alid in params.get("albumId", []):
                if alid in self.catalog.album_id_to_key:
                    k = self.catalog.album_id_to_key[alid]
                    fn(conn, user.id, "album", _album_key(k[0], k[1]))
            for aid in params.get("artistId", []):
                if aid in self.catalog.artist_id_to_name:
                    fn(conn, user.id, "artist", self.catalog.artist_id_to_name[aid])
            return format_subsonic_response({}, fmt=fmt, callback=cb)

        if act in ("getStarred", "getStarred2"):
            items = get_starred_items(conn, user.id)
            ar_keys = [it["item_key"] for it in items if it["item_type"] == "artist"]
            al_keys = [it["item_key"] for it in items if it["item_type"] == "album"]
            tr_paths = [it["item_key"] for it in items if it["item_type"] == "track"]

            starred_ar_objs = []
            for artist in ar_keys:
                aid = self.catalog.artist_name_to_id.get(artist)
                if aid:
                    starred_ar_objs.append(
                        {
                            "id": aid,
                            "name": artist,
                            "albumCount": len(self.catalog.artist_albums.get(artist, [])),
                            "coverArt": aid,
                            "starred": _iso_time(time.time()),
                        }
                    )

            alb_map = self._album_summary_map(conn, set(al_keys))
            starred_al_objs = []
            for ak_str in al_keys:
                parts = ak_str.split("\x1f", 1)
                if len(parts) == 2 and (parts[0], parts[1]) in alb_map:
                    starred_al_objs.append(alb_map[(parts[0], parts[1])])

            tmap = self._load_tracks_by_paths(conn, tr_paths)
            pcounts = get_track_play_counts(conn, user.id)
            starred_set = set(tr_paths)
            starred_so_objs = [self._song_obj(tmap[p], starred_set, pcounts) for p in tr_paths if p in tmap]

            wrapper = "starred2" if act == "getStarred2" else "starred"
            return format_subsonic_response(
                {wrapper: {"artist": starred_ar_objs, "album": starred_al_objs, "song": starred_so_objs}},
                fmt=fmt,
                callback=cb,
            )

        if act == "scrobble":
            ids = params.get("id", [])
            submission = self._p(params, "submission", "true").strip().lower() != "false"
            client_name = self._p(params, "c", "DSub").strip() or "DSub"
            for sid in ids:
                path = self.catalog.track_id_to_path.get(sid)
                if not path:
                    continue
                row = conn.execute("SELECT * FROM tracks WHERE path = ?", (path,)).fetchone()
                if submission:
                    if record_play(conn, path, user_id=user.id, client=client_name, dedupe_seconds=120.0) and row:
                        log_play_event(user.username, client_name, _row_to_track(row))
                elif row:
                    self.catalog.record_now_playing(user, _row_to_track(row), client=client_name)
            return format_subsonic_response({}, fmt=fmt, callback=cb)

        if act == "getNowPlaying":
            entries = []
            starred_t = get_starred_keys(conn, user.id, "track")
            for item in self.catalog.snapshot_now_playing():
                row = conn.execute("SELECT * FROM tracks WHERE path = ?", (item["track_path"],)).fetchone()
                if not row:
                    continue
                obj = self._song_obj(_row_to_track(row), starred_t)
                obj["username"] = item["username"]
                obj["minutesAgo"] = int(item["seconds_ago"] // 60)
                obj["playerId"] = 1
                obj["playerName"] = item.get("client") or "Web"
                entries.append(obj)
            return format_subsonic_response({"nowPlaying": {"entry": entries}}, fmt=fmt, callback=cb)

        # Graceful empty responses for optional DSub endpoints (bookmarks, podcasts, internet radio, chat, lyrics)
        if act == "getBookmarks":
            return format_subsonic_response({"bookmarks": {}}, fmt=fmt, callback=cb)
        if act == "getPodcasts":
            return format_subsonic_response({"podcasts": {}}, fmt=fmt, callback=cb)
        if act == "getInternetRadioStations":
            return format_subsonic_response({"internetRadioStations": {}}, fmt=fmt, callback=cb)
        if act == "getChatMessages":
            return format_subsonic_response({"chatMessages": {}}, fmt=fmt, callback=cb)
        if act == "getLyrics":
            return format_subsonic_response({"lyrics": {}}, fmt=fmt, callback=cb)
        if act == "getPlayQueue":
            return format_subsonic_response({}, fmt=fmt, callback=cb)
        if act == "savePlayQueue":
            return format_subsonic_response({}, fmt=fmt, callback=cb)

        return format_subsonic_error(0, f"Endpoint Subsonic non pris en charge : {act}", fmt=fmt, callback=cb)

    def _user_obj(self, u: User) -> Dict[str, Any]:
        is_adm = u.role == "admin"
        return {
            "username": u.username,
            "scrobblingEnabled": True,
            "adminRole": is_adm,
            "settingsRole": is_adm,
            "downloadRole": True,
            "uploadRole": False,
            "playlistRole": True,
            "coverArtRole": is_adm,
            "commentRole": False,
            "podcastRole": False,
            "streamRole": True,
            "jukeboxRole": False,
            "shareRole": False,
            "videoConversionRole": False,
            "folder": [1],
        }

    def _parse_playlist_id(self, raw: str) -> Optional[int]:
        s = (raw or "").strip()
        if s.startswith("pl-"):
            s = s[3:]
        return int(s) if s.isdigit() else None

    def _resolve_seed_tracks(self, conn: sqlite3.Connection, seed_id: str) -> List[Track]:
        cat = self.catalog
        paths: List[str] = []
        if seed_id in cat.track_id_to_path:
            paths = [cat.track_id_to_path[seed_id]]
        elif seed_id in cat.album_id_to_key:
            paths = list(cat.album_tracks.get(cat.album_id_to_key[seed_id], []))
        elif seed_id in cat.artist_id_to_name:
            aname = cat.artist_id_to_name[seed_id]
            for akey in cat.artist_albums.get(aname, []):
                paths.extend(cat.album_tracks.get(akey, []))
        elif seed_id in cat.dir_id_to_rel:
            rel_dir = cat.dir_id_to_rel[seed_id]
            paths.extend(cat.dir_children_tracks.get(rel_dir, []))
            for sub in cat.dir_children_dirs.get(rel_dir, []):
                paths.extend(cat.dir_children_tracks.get(sub, []))
        tmap = self._load_tracks_by_paths(conn, paths[:40])
        return [tmap[p] for p in paths[:40] if p in tmap]

    def _smartpl_similar_tracks(
        self,
        conn: sqlite3.Connection,
        seeds: Sequence[Track],
        count: int,
    ) -> List[Track]:
        analyzed_seeds = [s for s in seeds if s.analyzed]
        if not analyzed_seeds:
            return []
        seed_paths = {s.path for s in seeds}
        all_analyzed = (
            self._get_analyzed_tracks_fn(conn)
            if self._get_analyzed_tracks_fn is not None
            else load_tracks(conn, analyzed_only=True)
        )
        # Sample up to 12 seeds if artist/album has many tracks to stay super snappy
        ref_seeds = analyzed_seeds[:12]
        scored: List[Tuple[float, Track]] = []
        for cand in all_analyzed:
            if cand.path in seed_paths:
                continue
            d = min(track_acoustic_distance(s, cand) for s in ref_seeds)
            scored.append((d, cand))
        scored.sort(key=lambda pair: pair[0])

        # Enforce light artist diversity (max 2 per artist) for radio feel
        chosen: List[Track] = []
        artist_counts: Dict[str, int] = {}
        for _, tr in scored:
            ak = normalize_search(tr.artist)
            if artist_counts.get(ak, 0) >= 2:
                continue
            chosen.append(tr)
            artist_counts[ak] = artist_counts.get(ak, 0) + 1
            if len(chosen) >= count:
                break
        return chosen

    def _similar_artists(self, conn: sqlite3.Connection, artist: str, count: int) -> List[Dict[str, Any]]:
        albs = self.catalog.artist_albums.get(artist, [])
        paths: List[str] = []
        for akey in albs:
            paths.extend(self.catalog.album_tracks.get(akey, []))
        tmap = self._load_tracks_by_paths(conn, paths[:10])
        seeds = [tmap[p] for p in paths[:10] if p in tmap and tmap[p].analyzed]
        if not seeds:
            return []
        sim_tracks = self._smartpl_similar_tracks(conn, seeds, count=count * 4)
        seen = {normalize_search(artist)}
        out: List[Dict[str, Any]] = []
        for tr in sim_tracks:
            ar_name = (tr.artist or "").strip()
            ar_norm = normalize_search(ar_name)
            if not ar_name or ar_norm in seen:
                continue
            seen.add(ar_norm)
            aid = self.catalog.artist_name_to_id.get(ar_name)
            if not aid:
                continue
            out.append(
                {
                    "id": aid,
                    "name": ar_name,
                    "albumCount": len(self.catalog.artist_albums.get(ar_name, [])),
                    "coverArt": aid,
                }
            )
            if len(out) >= count:
                break
        return out

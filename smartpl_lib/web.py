"""Zero-dependency local web server & JSON API for smart-playlist (`smartpl web`)."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import random
import re
import sqlite3
import tempfile
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple

from mutagen.id3 import ID3, ID3NoHeaderError

from . import __version__
from .alexa import AlexaSkillManager
from .analyzer import ANALYSIS_VERSION
from .auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_DAYS,
    User,
    authenticate_web,
    create_session,
    create_user,
    delete_session,
    delete_user,
    get_session_user,
    get_user_by_id,
    get_user_by_username,
    has_users,
    list_users,
    set_user_active,
    set_user_password,
    set_user_role,
    verify_password,
)
from .db import (
    DEFAULT_DB_PATH,
    DEFAULT_LIBRARY_DIR,
    Track,
    _row_to_track,
    add_tracks_to_playlist,
    create_recommendation,
    create_share_link,
    delete_alexa_speaker,
    delete_playlist,
    delete_recommendation,
    delete_share_link,
    get_alexa_speaker,
    get_cached_lyrics,
    get_community_activity,
    get_personal_stats,
    get_playlist,
    get_playlist_track_paths,
    get_recent_plays,
    get_share_link,
    get_starred_items,
    get_starred_keys,
    get_stats,
    increment_share_views,
    list_alexa_speakers,
    list_playlists,
    list_recommendations,
    list_share_links,
    load_tracks,
    normalize_search,
    open_db,
    query_play_logs,
    record_play,
    remove_track_from_playlist,
    rename_playlist,
    save_alexa_speaker,
    save_cached_lyrics,
    save_playlist,
    sort_key_ignore_articles,
    star_item,
    sync_library,
    toggle_recommendation_like,
    unstar_item,
    update_playlist_collaborative,
    update_playlist_visibility,
)
from .engine import (
    MOODS,
    CustomCriteria,
    camelot_transition_cost,
    generate_custom_playlist,
    generate_journey_playlist,
    generate_mood_playlist,
    generate_similar_playlist,
    order_tracks,
    search_artists,
    search_tracks,
    track_acoustic_distance,
)
from .extras import (
    query_blend,
    query_random_album,
    query_time_machine,
    render_guest_share_html,
    resolve_share_tracks,
)
from .quiz import QuizManager
from .rooms import ListeningRoomManager, is_personal_broadcast_allowed
from .subsonic import (
    SubsonicDispatcher,
    _album_key,
    _find_folder_cover,
    _guess_track_number,
    _resize_cover_if_requested,
    log_play_event,
)

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
UI_HTML_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_ui.html")
I18N_JS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "i18n.js")
FAVICON_SVG = (
    b"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
    b"<defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'>"
    b"<stop offset='0%' stop-color='#58a6ff'/><stop offset='100%' stop-color='#a371f7'/>"
    b"</linearGradient></defs>"
    b"<rect width='64' height='64' rx='16' fill='#0d1117'/>"
    b"<circle cx='32' cy='32' r='24' fill='none' stroke='url(#g)' stroke-width='3.5' opacity='0.35'/>"
    b"<circle cx='32' cy='32' r='18' fill='none' stroke='url(#g)' stroke-width='2' opacity='0.22'/>"
    b"<path d='M26 42V21l20-4v19' fill='none' stroke='url(#g)' stroke-width='4.5' stroke-linecap='round' stroke-linejoin='round'/>"
    b"<circle cx='21.5' cy='43' r='5.5' fill='url(#g)'/>"
    b"<circle cx='41.5' cy='38' r='5.5' fill='url(#g)'/>"
    b"</svg>"
)

PWA_MANIFEST_BYTES = json.dumps(
    {
        "name": "zikPR — Bibliothèque musicale",
        "short_name": "zikPR",
        "description": "Bibliothèque musicale, radio acoustique et playlists intelligentes",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#0d1117",
        "theme_color": "#0d1117",
        "lang": "fr",
        "icons": [
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
            {"src": "/favicon.ico", "sizes": "16x16 32x32 48x48 64x64", "type": "image/x-icon"},
        ],
    },
    ensure_ascii=False,
).encode("utf-8")

PWA_SW_JS = (
    b"const CACHE_NAME = 'smartpl-static-v4';\n"
    b"const OFFLINE_CACHE = 'smartpl-offline-v1';\n"
    b"const STATIC_ASSETS = ['/manifest.json', '/favicon.ico', '/favicon-32.png', '/icon-192.png', '/icon-512.png'];\n"
    b"const OFFLINE_URLS = new Set();\n"
    b"async function refreshOfflineIndex() {\n"
    b"  try {\n"
    b"    const c = await caches.open(OFFLINE_CACHE);\n"
    b"    const keys = await c.keys();\n"
    b"    OFFLINE_URLS.clear();\n"
    b"    for (const r of keys) OFFLINE_URLS.add(r.url);\n"
    b"  } catch {}\n"
    b"}\n"
    b"refreshOfflineIndex();\n"
    b"self.addEventListener('install', ev => {\n"
    b"  ev.waitUntil(Promise.all([caches.open(CACHE_NAME).then(c => c.addAll(STATIC_ASSETS)).catch(() => {}), refreshOfflineIndex()]));\n"
    b"  self.skipWaiting();\n"
    b"});\n"
    b"self.addEventListener('activate', ev => {\n"
    b"  ev.waitUntil(Promise.all([\n"
    b"    caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE_NAME && k !== OFFLINE_CACHE).map(k => caches.delete(k)))),\n"
    b"    refreshOfflineIndex()\n"
    b"  ]));\n"
    b"  self.clients.claim();\n"
    b"});\n"
    b"self.addEventListener('message', ev => {\n"
    b"  if (ev.data && ev.data.type === 'OFFLINE_SYNC') refreshOfflineIndex();\n"
    b"});\n"
    b"async function serveCachedAudio(req) {\n"
    b"  const cache = await caches.open(OFFLINE_CACHE);\n"
    b"  const hit = await cache.match(req.url);\n"
    b"  if (!hit) return fetch(req);\n"
    b"  const range = req.headers.get('Range');\n"
    b"  if (!range) return hit;\n"
    b"  const buf = await hit.arrayBuffer();\n"
    b"  const total = buf.byteLength;\n"
    b"  const m = /bytes=(\\d*)-(\\d*)/.exec(range);\n"
    b"  if (!m) return hit;\n"
    b"  const start = m[1] ? parseInt(m[1], 10) : 0;\n"
    b"  const end = m[2] ? Math.min(total - 1, parseInt(m[2], 10)) : total - 1;\n"
    b"  if (start >= total || start > end) return new Response(null, { status: 416, headers: { 'Content-Range': 'bytes */' + total } });\n"
    b"  const slice = buf.slice(start, end + 1);\n"
    b"  return new Response(slice, {\n"
    b"    status: 206,\n"
    b"    headers: {\n"
    b"      'Content-Type': hit.headers.get('Content-Type') || 'audio/mpeg',\n"
    b"      'Content-Length': String(slice.byteLength),\n"
    b"      'Content-Range': 'bytes ' + start + '-' + end + '/' + total,\n"
    b"      'Accept-Ranges': 'bytes',\n"
    b"    },\n"
    b"  });\n"
    b"}\n"
    b"self.addEventListener('fetch', ev => {\n"
    b"  const url = new URL(ev.request.url);\n"
    b"  if (ev.request.method !== 'GET' || url.pathname.startsWith('/rest/')) return;\n"
    b"  // Only intercept /api/audio or /api/cover when explicitly cached offline so normal streaming stays 100% native\n"
    b"  if (url.pathname === '/api/audio' && OFFLINE_URLS.has(ev.request.url)) {\n"
    b"    ev.respondWith(serveCachedAudio(ev.request));\n"
    b"    return;\n"
    b"  }\n"
    b"  if (url.pathname === '/api/cover' && OFFLINE_URLS.has(ev.request.url)) {\n"
    b"    ev.respondWith(caches.open(OFFLINE_CACHE).then(c => c.match(ev.request.url)).then(r => r || fetch(ev.request)));\n"
    b"    return;\n"
    b"  }\n"
    b"  if (STATIC_ASSETS.includes(url.pathname)) {\n"
    b"    ev.respondWith(caches.match(ev.request).then(r => r || fetch(ev.request)));\n"
    b"  }\n"
    b"});\n"
)

_STATIC_ICON_CACHE: Dict[str, Tuple[str, bytes]] = {}


def _load_static_icon(filename: str, content_type: str) -> Tuple[str, bytes]:
    if filename in _STATIC_ICON_CACHE:
        return _STATIC_ICON_CACHE[filename]
    disk_path = os.path.join(ASSETS_DIR, filename)
    if os.path.isfile(disk_path):
        try:
            with open(disk_path, "rb") as fh:
                res = (content_type, fh.read())
                _STATIC_ICON_CACHE[filename] = res
                return res
        except OSError:
            pass
    return ("image/svg+xml", FAVICON_SVG)


def _get_pwa_icon(size: int) -> Tuple[str, bytes]:
    return _load_static_icon(f"icon-{size}.png", "image/png")

_SORT_COLUMNS = {
    "artist": "artist",
    "title": "title",
    "album": "album",
    "genre": "genre",
    "year": "year",
    "bpm": "bpm",
    "energy": "energy",
    "brightness": "brightness",
    "groove": "groove",
    "acousticness": "acousticness",
    "vocalness": "vocalness",
    "duration": "duration",
    "size": "size",
    "camelot": "camelot",
}


def _track_to_dict(t: Track) -> Dict[str, Any]:
    return {
        "path": t.path,
        "artist": t.artist,
        "album": t.album,
        "title": t.title,
        "genre": t.genre,
        "year": t.year,
        "duration": round(t.duration, 1),
        "size": t.size,
        "analyzed": t.analyzed,
        "analysis_version": t.analysis_version,
        "bpm": round(t.bpm, 1),
        "beat_clarity": round(t.beat_clarity, 3),
        "lufs": round(t.lufs, 1),
        "lra": round(t.lra, 1),
        "centroid": round(t.centroid, 1),
        "bass_ratio": round(t.bass_ratio, 3),
        "mid_ratio": round(t.mid_ratio, 3),
        "treble_ratio": round(t.treble_ratio, 3),
        "energy": round(t.energy, 3),
        "brightness": round(t.brightness, 3),
        "groove": round(t.groove, 3),
        "onset_density": round(t.onset_density, 2),
        "crest_factor": round(t.crest_factor, 1),
        "acousticness": round(t.acousticness, 3),
        "vocalness": round(t.vocalness, 3),
        "dynamic_variance": round(t.dynamic_variance, 3),
        "key_name": t.key_name,
        "key_mode": t.key_mode,
        "camelot": t.camelot,
        "key_strength": round(t.key_strength, 3),
    }


def _build_overview(conn: sqlite3.Connection, library_dir: str, db_path: str) -> Dict[str, Any]:
    st = get_stats(conn)
    actual_db = conn.execute("PRAGMA database_list").fetchone()["file"] or db_path

    # BPM histogram (10-BPM buckets from 60 to 180+)
    bpm_buckets = [
        ("<70", 0, 70),
        ("70-80", 70, 80),
        ("80-90", 80, 90),
        ("90-100", 90, 100),
        ("100-110", 100, 110),
        ("110-120", 110, 120),
        ("120-130", 120, 130),
        ("130-140", 130, 140),
        ("140-150", 140, 150),
        ("150-165", 150, 165),
        ("165+", 165, 9999),
    ]
    bpm_hist = []
    for label, lo, hi in bpm_buckets:
        cnt = conn.execute(
            "SELECT COUNT(*) FROM tracks WHERE analyzed = 1 AND bpm > 0 AND bpm >= ? AND bpm < ?",
            (lo, hi),
        ).fetchone()[0]
        bpm_hist.append({"label": label, "count": cnt})

    # Energy histogram (10 bins 0.0..1.0)
    energy_hist = []
    for i in range(10):
        lo = i / 10.0
        hi = (i + 1) / 10.0
        if i == 9:
            cnt = conn.execute(
                "SELECT COUNT(*) FROM tracks WHERE analyzed = 1 AND energy >= ? AND energy <= 1.01",
                (lo,),
            ).fetchone()[0]
        else:
            cnt = conn.execute(
                "SELECT COUNT(*) FROM tracks WHERE analyzed = 1 AND energy >= ? AND energy < ?",
                (lo, hi),
            ).fetchone()[0]
        energy_hist.append({"label": f"{int(lo * 100)}-{int(hi * 100)}%", "count": cnt})

    # Decades distribution
    dec_rows = conn.execute(
        """
        SELECT (year / 10) * 10 AS dec, COUNT(*) AS cnt
        FROM tracks
        WHERE year IS NOT NULL AND year >= 1920 AND year <= 2039
        GROUP BY dec
        ORDER BY dec ASC
        """
    ).fetchall()
    decades = [{"label": f"{r['dec']}s", "year": r["dec"], "count": r["cnt"]} for r in dec_rows]

    # Top 16 genres
    genre_rows = conn.execute(
        """
        SELECT genre, COUNT(*) AS cnt
        FROM tracks
        WHERE genre != ''
        GROUP BY genre
        ORDER BY cnt DESC, genre ASC
        LIMIT 16
        """
    ).fetchall()
    top_genres = [{"genre": r["genre"], "count": r["cnt"]} for r in genre_rows]

    # Full 24 Camelot wheel counts
    cam_rows = conn.execute(
        """
        SELECT camelot, key_name, COUNT(*) AS cnt
        FROM tracks
        WHERE analyzed = 1 AND analysis_version >= ? AND camelot != ''
        GROUP BY camelot, key_name
        """,
        (ANALYSIS_VERSION,),
    ).fetchall()
    camelot_map: Dict[str, Dict[str, Any]] = {}
    for r in cam_rows:
        camelot_map[r["camelot"]] = {"camelot": r["camelot"], "key_name": r["key_name"], "count": r["cnt"]}

    all_genres = [
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT genre FROM tracks WHERE genre != '' ORDER BY genre COLLATE NOCASE"
        ).fetchall()
    ]

    moods_meta = [
        {
            "key": m.key,
            "label": m.label,
            "description": m.description,
            "default_order": m.default_order,
        }
        for m in MOODS.values()
    ]

    return {
        "version": __version__,
        "library_dir": library_dir,
        "db_path": actual_db,
        "stats": st,
        "bpm_hist": bpm_hist,
        "energy_hist": energy_hist,
        "decades": decades,
        "top_genres": top_genres,
        "camelot": camelot_map,
        "genres": all_genres,
        "moods": moods_meta,
    }


def _query_scatter(conn: sqlite3.Connection, params: Dict[str, List[str]]) -> Dict[str, Any]:
    genre = (params.get("genre", [""])[0] or "").strip()
    mode = (params.get("mode", [""])[0] or "").strip()
    limit = min(4000, max(100, int(params.get("limit", ["1800"])[0] or 1800)))

    where = ["analyzed = 1"]
    args: List[Any] = []
    if genre:
        where.append("LOWER(genre) = LOWER(?)")
        args.append(genre)
    if mode in ("major", "minor"):
        where.append("key_mode = ?")
        args.append(mode)

    sql_where = " AND ".join(where)
    total_matching = conn.execute(f"SELECT COUNT(*) FROM tracks WHERE {sql_where}", args).fetchone()[0]

    # Deterministic stride sampling across path order so the scatter stays representative & fast
    stride = max(1, total_matching // limit)
    rows = conn.execute(
        f"""
        SELECT path, artist, title, album, genre, year, bpm, energy, brightness, groove,
               acousticness, vocalness, onset_density, crest_factor, dynamic_variance,
               key_name, key_mode, camelot, analysis_version
        FROM tracks
        WHERE {sql_where}
        ORDER BY path
        """,
        args,
    ).fetchall()

    points = []
    for idx, r in enumerate(rows):
        if stride > 1 and (idx % stride) != 0:
            continue
        points.append(
            {
                "path": r["path"],
                "artist": r["artist"],
                "title": r["title"],
                "album": r["album"],
                "genre": r["genre"],
                "year": r["year"],
                "bpm": round(r["bpm"], 1),
                "energy": round(r["energy"], 3),
                "brightness": round(r["brightness"], 3),
                "groove": round(r["groove"], 3),
                "acousticness": round(r["acousticness"], 3),
                "vocalness": round(r["vocalness"], 3),
                "onset_density": round(r["onset_density"], 2),
                "crest_factor": round(r["crest_factor"], 1),
                "dynamic_variance": round(r["dynamic_variance"], 3),
                "key_name": r["key_name"],
                "key_mode": r["key_mode"],
                "camelot": r["camelot"],
                "v2": r["analysis_version"] >= ANALYSIS_VERSION,
            }
        )
        if len(points) >= limit:
            break

    return {"total": total_matching, "sampled": len(points), "points": points}


def _query_tracks(
    conn: sqlite3.Connection,
    params: Dict[str, List[str]],
    user: Optional[User] = None,
) -> Dict[str, Any]:
    q = (params.get("q", [""])[0] or "").strip()
    genre = (params.get("genre", [""])[0] or "").strip()
    mode = (params.get("mode", [""])[0] or "").strip()
    analyzed_f = (params.get("analyzed", [""])[0] or "").strip()
    unused_f = (params.get("unused", [""])[0] or "").strip()
    sort_key = _SORT_COLUMNS.get(params.get("sort", ["artist"])[0], "artist")
    sort_dir = "DESC" if (params.get("dir", ["asc"])[0] or "").lower() == "desc" else "ASC"
    page = max(1, int(params.get("page", ["1"])[0] or 1))
    per_page = min(200, max(10, int(params.get("per_page", ["50"])[0] or 50)))

    def _opt_float(name: str) -> Optional[float]:
        raw = (params.get(name, [""])[0] or "").strip()
        if not raw:
            return None
        try:
            return float(raw)
        except ValueError:
            return None

    bpm_min = _opt_float("bpm_min")
    bpm_max = _opt_float("bpm_max")
    e_min = _opt_float("e_min")
    e_max = _opt_float("e_max")
    b_min = _opt_float("b_min")
    b_max = _opt_float("b_max")
    a_min = _opt_float("a_min")
    a_max = _opt_float("a_max")
    v_min = _opt_float("v_min")
    v_max = _opt_float("v_max")
    y_min = _opt_float("year_min")
    y_max = _opt_float("year_max")

    where: List[str] = []
    args: List[Any] = []

    if genre:
        where.append("LOWER(genre) = LOWER(?)")
        args.append(genre)
    if mode in ("major", "minor"):
        where.append("key_mode = ?")
        args.append(mode)
    if analyzed_f == "1":
        where.append("analyzed = 1")
    elif analyzed_f == "2":
        where.append("analyzed = 1 AND analysis_version >= ?")
        args.append(ANALYSIS_VERSION)
    elif analyzed_f == "0":
        where.append("analyzed = 0")
    if bpm_min is not None:
        where.append("analyzed = 1 AND bpm >= ?")
        args.append(bpm_min)
    if bpm_max is not None:
        where.append("analyzed = 1 AND bpm > 0 AND bpm <= ?")
        args.append(bpm_max)
    if e_min is not None:
        where.append("analyzed = 1 AND energy >= ?")
        args.append(e_min)
    if e_max is not None:
        where.append("analyzed = 1 AND energy <= ?")
        args.append(e_max)
    if b_min is not None:
        where.append("analyzed = 1 AND brightness >= ?")
        args.append(b_min)
    if b_max is not None:
        where.append("analyzed = 1 AND brightness <= ?")
        args.append(b_max)
    if a_min is not None:
        where.append("analyzed = 1 AND analysis_version >= ? AND acousticness >= ?")
        args.extend([ANALYSIS_VERSION, a_min])
    if a_max is not None:
        where.append("analyzed = 1 AND analysis_version >= ? AND acousticness <= ?")
        args.extend([ANALYSIS_VERSION, a_max])
    if v_min is not None:
        where.append("analyzed = 1 AND analysis_version >= ? AND vocalness >= ?")
        args.extend([ANALYSIS_VERSION, v_min])
    if v_max is not None:
        where.append("analyzed = 1 AND analysis_version >= ? AND vocalness <= ?")
        args.extend([ANALYSIS_VERSION, v_max])
    if y_min is not None:
        where.append("year IS NOT NULL AND year >= ?")
        args.append(int(y_min))
    if y_max is not None:
        where.append("year IS NOT NULL AND year <= ?")
        args.append(int(y_max))
    if unused_f == "1":
        where.append("NOT EXISTS (SELECT 1 FROM playlist_tracks pt WHERE pt.track_path = tracks.path)")
    elif unused_f == "0":
        where.append("EXISTS (SELECT 1 FROM playlist_tracks pt WHERE pt.track_path = tracks.path)")

    # Accent-insensitive search in Python when `q` is provided, fast SQL pagination otherwise
    sql_where = (" WHERE " + " AND ".join(where)) if where else ""
    order_sql = f" ORDER BY {sort_key} COLLATE NOCASE {sort_dir}, artist COLLATE NOCASE ASC, title COLLATE NOCASE ASC"

    if q:
        tokens = normalize_search(q).split()
        rows = conn.execute(f"SELECT * FROM tracks{sql_where}{order_sql}", args).fetchall()
        matched = []
        for r in rows:
            hay = normalize_search(f"{r['artist']} {r['title']} {r['album']} {r['genre']}")
            if all(tok in hay for tok in tokens):
                matched.append(r)
        total = len(matched)
        start = (page - 1) * per_page
        page_rows = matched[start : start + per_page]
    else:
        total = conn.execute(f"SELECT COUNT(*) FROM tracks{sql_where}", args).fetchone()[0]
        offset = (page - 1) * per_page
        page_rows = conn.execute(
            f"SELECT * FROM tracks{sql_where}{order_sql} LIMIT ? OFFSET ?",
            args + [per_page, offset],
        ).fetchall()

    page_dicts = [_track_to_dict(_row_to_track(r)) for r in page_rows]
    # Attach playlist membership names for the star indicator (1 fast query per page)
    if page_dicts:
        paths = [d["path"] for d in page_dicts]
        placeholders = ",".join("?" for _ in paths)
        pl_rows = conn.execute(
            f"""
            SELECT pt.track_path, p.name
            FROM playlist_tracks pt
            JOIN playlists p ON p.id = pt.playlist_id
            WHERE pt.track_path IN ({placeholders})
            ORDER BY p.name ASC
            """,
            tuple(paths),
        ).fetchall()
        pl_map: Dict[str, List[str]] = {}
        for pr in pl_rows:
            pl_map.setdefault(pr["track_path"], []).append(pr["name"])
        starred_set = get_starred_keys(conn, user.id, "track") if user else set()
        for d in page_dicts:
            d["playlists"] = pl_map.get(d["path"], [])
            d["starred"] = d["path"] in starred_set

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": max(1, (total + per_page - 1) // per_page),
        "tracks": page_dicts,
    }


def _query_similar(
    conn: sqlite3.Connection,
    params: Dict[str, List[str]],
    analyzed_tracks: Optional[List[Track]] = None,
) -> Dict[str, Any]:
    path = (params.get("path", [""])[0] or "").strip()
    limit = min(50, max(5, int(params.get("limit", ["15"])[0] or 15)))
    if not path:
        return {"error": "Paramètre path requis"}

    row = conn.execute("SELECT * FROM tracks WHERE path = ?", (path,)).fetchone()
    if not row:
        return {"error": "Titre introuvable"}
    seed = _row_to_track(row)
    if not seed.analyzed:
        return {"seed": _track_to_dict(seed), "similar": [], "note": "Titre pas encore analysé audio."}

    all_analyzed = analyzed_tracks if analyzed_tracks is not None else load_tracks(conn, analyzed_only=True)
    scored: List[Tuple[float, Track]] = []
    for t in all_analyzed:
        if t.path == seed.path:
            continue
        d = track_acoustic_distance(seed, t)
        scored.append((d, t))
    scored.sort(key=lambda pair: pair[0])

    similar_out = []
    for d, t in scored[:limit]:
        td = _track_to_dict(t)
        td["similarity"] = round(100.0 * (2.718281828 ** (-0.45 * d)), 1)
        similar_out.append(td)

    return {"seed": _track_to_dict(seed), "similar": similar_out}


def _letter_bucket(norm: str) -> str:
    if norm:
        ch = norm[0].upper()
        if "A" <= ch <= "Z":
            return ch
    return "#"


def _query_albums(
    conn: sqlite3.Connection,
    params: Dict[str, List[str]],
    user: Optional[User] = None,
    cached_base: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    q = (params.get("q", [""])[0] or "").strip()
    genre = (params.get("genre", [""])[0] or "").strip()
    letter = (params.get("letter", [""])[0] or "").strip().upper()
    sort = (params.get("sort", ["artist"])[0] or "artist").strip()
    page = max(1, int(params.get("page", ["1"])[0] or 1))
    per_page = min(500, max(12, int(params.get("per_page", ["48"])[0] or 48)))

    if cached_base is not None:
        base_items = cached_base
    else:
        rows = conn.execute(
            """
            SELECT
                CASE WHEN artist = '' THEN 'Artiste inconnu' ELSE artist END AS art,
                CASE WHEN album = '' THEN 'Album inconnu' ELSE album END AS alb,
                COUNT(*) AS song_count,
                COALESCE(SUM(duration), 0.0) AS total_duration,
                COALESCE(SUM(size), 0) AS total_size,
                MAX(year) AS year,
                MAX(genre) AS genre,
                MAX(mtime) AS max_mtime,
                MIN(path) AS cover_path,
                AVG(CASE WHEN analyzed = 1 AND bpm > 0 THEN bpm END) AS avg_bpm,
                AVG(CASE WHEN analyzed = 1 THEN energy END) AS avg_energy
            FROM tracks
            GROUP BY art, alb
            """
        ).fetchall()
        base_items = _build_albums_base(rows)

    starred_al = get_starred_keys(conn, user.id, "album") if user else set()
    tokens = normalize_search(q).split() if q else []
    genre_low = genre.lower()

    items = []
    for rec in base_items:
        if letter and rec.get("letter") != letter:
            continue
        if genre_low and rec["genre_low"] != genre_low:
            continue
        if tokens and not all(tok in rec["hay"] for tok in tokens):
            continue
        is_st = rec["album_key"] in starred_al
        if sort == "starred" and not is_st:
            continue
        item = dict(rec["data"])
        item["starred"] = is_st
        items.append((rec, item))

    if sort == "random":
        import random
        random.shuffle(items)
    elif sort == "recent":
        items.sort(key=lambda pair: pair[0]["mtime"], reverse=True)
    elif sort == "year_desc":
        items.sort(key=lambda pair: (pair[0]["year_or_0"], pair[0]["alb_sort"], pair[0]["alb_norm"]), reverse=True)
    elif sort == "year_asc":
        items.sort(key=lambda pair: (pair[0]["year_or_9999"], pair[0]["alb_sort"], pair[0]["alb_norm"]))
    elif sort == "album":
        items.sort(key=lambda pair: (pair[0]["alb_sort"], pair[0]["art_sort"], pair[0]["alb_norm"], pair[0]["art_norm"]))
    else:  # artist / starred
        items.sort(key=lambda pair: (pair[0]["art_sort"], pair[0]["year_or_9999"], pair[0]["alb_sort"], pair[0]["art_norm"], pair[0]["alb_norm"]))

    total = len(items)
    start = (page - 1) * per_page
    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": max(1, (total + per_page - 1) // per_page),
        "albums": [pair[1] for pair in items[start : start + per_page]],
    }


def _build_albums_base(rows: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for r in rows:
        art = r["art"].strip()
        alb = r["alb"].strip()
        gen = r["genre"] or ""
        yr = r["year"]
        data = {
            "artist": art,
            "album": alb,
            "song_count": int(r["song_count"]),
            "total_duration": round(float(r["total_duration"] or 0.0), 1),
            "total_size": int(r["total_size"] or 0),
            "year": yr,
            "genre": gen,
            "mtime": float(r["max_mtime"] or 0.0),
            "cover_path": r["cover_path"],
            "avg_bpm": round(float(r["avg_bpm"]), 1) if r["avg_bpm"] else 0.0,
            "avg_energy": round(float(r["avg_energy"]), 2) if r["avg_energy"] is not None else 0.0,
            "starred": False,
        }
        art_norm = normalize_search(art)
        alb_norm = normalize_search(alb)
        art_sort = sort_key_ignore_articles(art)
        alb_sort = sort_key_ignore_articles(alb)
        out.append(
            {
                "data": data,
                "album_key": _album_key(art, alb),
                "genre_low": gen.lower(),
                "art_norm": art_norm,
                "alb_norm": alb_norm,
                "art_sort": art_sort,
                "alb_sort": alb_sort,
                "letter": _letter_bucket(alb_sort),
                "hay": normalize_search(f"{art} {alb} {gen}"),
                "mtime": data["mtime"],
                "year_or_0": yr or 0,
                "year_or_9999": yr or 9999,
            }
        )
    return out


def _query_album_detail(
    conn: sqlite3.Connection,
    artist: str,
    album: str,
    user: Optional[User] = None,
) -> Optional[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM tracks
        WHERE (CASE WHEN artist = '' THEN 'Artiste inconnu' ELSE artist END) = ?
          AND (CASE WHEN album = '' THEN 'Album inconnu' ELSE album END) = ?
        """,
        (artist, album),
    ).fetchall()
    if not rows:
        return None
    tracks = [_row_to_track(r) for r in rows]
    tracks.sort(key=lambda t: (_guess_track_number(t.path) or 9999, normalize_search(os.path.basename(t.path))))

    starred_t = get_starred_keys(conn, user.id, "track") if user else set()
    starred_al = get_starred_keys(conn, user.id, "album") if user else set()
    paths = [t.path for t in tracks]
    ph = ",".join("?" for _ in paths)
    pl_rows = conn.execute(
        f"""
        SELECT pt.track_path, p.name
        FROM playlist_tracks pt JOIN playlists p ON p.id = pt.playlist_id
        WHERE pt.track_path IN ({ph}) ORDER BY p.name ASC
        """,
        tuple(paths),
    ).fetchall()
    pl_map: Dict[str, List[str]] = {}
    for pr in pl_rows:
        pl_map.setdefault(pr["track_path"], []).append(pr["name"])

    out_tracks = []
    for idx, t in enumerate(tracks, 1):
        d = _track_to_dict(t)
        d["track_num"] = _guess_track_number(t.path) or idx
        d["starred"] = t.path in starred_t
        d["playlists"] = pl_map.get(t.path, [])
        out_tracks.append(d)

    analyzed = [t for t in tracks if t.analyzed]
    bpms = [t.bpm for t in analyzed if t.bpm > 0]
    years = [t.year for t in tracks if t.year]
    genres = [t.genre for t in tracks if t.genre]
    return {
        "artist": artist,
        "album": album,
        "year": max(years) if years else None,
        "genre": genres[0] if genres else "",
        "song_count": len(tracks),
        "total_duration": round(sum(t.duration for t in tracks), 1),
        "total_size": sum(t.size for t in tracks),
        "avg_bpm": round(sum(bpms) / len(bpms), 1) if bpms else 0.0,
        "avg_energy": round(sum(t.energy for t in analyzed) / len(analyzed), 2) if analyzed else 0.0,
        "cover_path": tracks[0].path,
        "starred": _album_key(artist, album) in starred_al,
        "tracks": out_tracks,
    }


def _build_artists_base(rows: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for r in rows:
        art = r["art"].strip()
        norm = normalize_search(art)
        sort_k = sort_key_ignore_articles(art)
        first_ch = _letter_bucket(sort_k)
        out.append(
            {
                "data": {
                    "artist": art,
                    "album_count": int(r["album_count"]),
                    "track_count": int(r["track_count"]),
                    "cover_path": r["cover_path"],
                    "genre": r["genre"] or "",
                    "starred": False,
                },
                "artist": art,
                "norm": norm,
                "sort_key": sort_k,
                "letter": first_ch,
            }
        )
    out.sort(key=lambda x: (x["sort_key"], x["norm"]))
    return out


def _query_artists(
    conn: sqlite3.Connection,
    params: Dict[str, List[str]],
    user: Optional[User] = None,
    cached_base: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    q = (params.get("q", [""])[0] or "").strip()
    letter = (params.get("letter", [""])[0] or "").strip().upper()
    page = max(1, int(params.get("page", ["1"])[0] or 1))
    per_page = min(500, max(12, int(params.get("per_page", ["60"])[0] or 60)))

    if cached_base is not None:
        base_items = cached_base
    else:
        rows = conn.execute(
            """
            SELECT
                CASE WHEN artist = '' THEN 'Artiste inconnu' ELSE artist END AS art,
                COUNT(*) AS track_count,
                COUNT(DISTINCT CASE WHEN album = '' THEN 'Album inconnu' ELSE album END) AS album_count,
                MIN(path) AS cover_path,
                MAX(genre) AS genre
            FROM tracks
            GROUP BY art
            """
        ).fetchall()
        base_items = _build_artists_base(rows)

    starred_ar = get_starred_keys(conn, user.id, "artist") if user else set()
    tokens = normalize_search(q).split() if q else []

    items = []
    for rec in base_items:
        if letter and rec["letter"] != letter:
            continue
        if tokens and not all(tok in rec["norm"] for tok in tokens):
            continue
        d = dict(rec["data"])
        d["starred"] = rec["artist"] in starred_ar
        items.append(d)

    total = len(items)
    start = (page - 1) * per_page
    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": max(1, (total + per_page - 1) // per_page),
        "artists": items[start : start + per_page],
    }


def _query_artist_detail(
    conn: sqlite3.Connection,
    artist: str,
    user: Optional[User] = None,
) -> Optional[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            CASE WHEN album = '' THEN 'Album inconnu' ELSE album END AS alb,
            COUNT(*) AS song_count,
            COALESCE(SUM(duration), 0.0) AS total_duration,
            MAX(year) AS year,
            MAX(genre) AS genre,
            MIN(path) AS cover_path
        FROM tracks
        WHERE (CASE WHEN artist = '' THEN 'Artiste inconnu' ELSE artist END) = ?
        GROUP BY alb
        """,
        (artist,),
    ).fetchall()
    if not rows:
        return None
    starred_ar = get_starred_keys(conn, user.id, "artist") if user else set()
    starred_al = get_starred_keys(conn, user.id, "album") if user else set()
    albums = [
        {
            "artist": artist,
            "album": r["alb"].strip(),
            "song_count": int(r["song_count"]),
            "total_duration": round(float(r["total_duration"] or 0.0), 1),
            "year": r["year"],
            "genre": r["genre"] or "",
            "cover_path": r["cover_path"],
            "starred": _album_key(artist, r["alb"].strip()) in starred_al,
        }
        for r in rows
    ]
    albums.sort(key=lambda a: (a["year"] or 9999, sort_key_ignore_articles(a["album"]), normalize_search(a["album"])))
    total_tracks = sum(a["song_count"] for a in albums)
    return {
        "artist": artist,
        "album_count": len(albums),
        "track_count": total_tracks,
        "cover_path": albums[0]["cover_path"],
        "starred": artist in starred_ar,
        "albums": albums,
    }


def _evaluate_smart_playlist(
    conn: sqlite3.Connection,
    params: Dict[str, Any],
    user: Optional[User] = None,
    analyzed_tracks: Optional[List[Track]] = None,
) -> List[Track]:
    """Evaluate a dynamic Smart Playlist's rules against the live library."""
    rules = params if isinstance(params, dict) else {}
    source = str(rules.get("source") or "all").strip().lower()
    mood_key = str(rules.get("mood") or "").strip().lower()
    order_mode = str(rules.get("order") or "flow").strip().lower()
    limit = min(200, max(5, int(rules.get("limit") or 40)))
    max_per_artist = int(rules.get("max_per_artist") if rules.get("max_per_artist") is not None else 2)

    def _opt_f(k: str) -> Optional[float]:
        v = rules.get(k)
        return float(v) if v not in (None, "") else None

    def _opt_i(k: str) -> Optional[int]:
        v = rules.get(k)
        return int(v) if v not in (None, "") else None

    bpm_min = _opt_f("bpm_min")
    bpm_max = _opt_f("bpm_max")
    e_min = _opt_f("energy_min")
    e_max = _opt_f("energy_max")
    ac_min = _opt_f("acoustic_min")
    vo_min = _opt_f("vocal_min")
    vo_max = _opt_f("vocal_max")
    year_min = _opt_i("year_min")
    year_max = _opt_i("year_max")
    key_mode = str(rules.get("key_mode") or "").strip().lower() or None
    genre_raw = rules.get("genre") or rules.get("genres") or ""
    if isinstance(genre_raw, list):
        genres = [str(g).strip() for g in genre_raw if str(g).strip()]
    else:
        genres = [g.strip() for g in str(genre_raw).split(",") if g.strip()]

    if source == "mood" and mood_key in MOODS:
        pool = analyzed_tracks if analyzed_tracks is not None else load_tracks(conn, analyzed_only=True)
        return generate_mood_playlist(
            pool,
            mood_key,
            target_minutes=None,
            target_count=limit,
            max_per_artist=max_per_artist,
            genres=genres or None,
            year_min=year_min,
            year_max=year_max,
            order_mode=order_mode if order_mode in ("flow", "ramp_up", "ramp_down", "relevance") else MOODS[mood_key].default_order,
        )

    where: List[str] = []
    args: List[Any] = []

    if source == "starred":
        if user is not None:
            where.append("path IN (SELECT item_key FROM user_stars WHERE user_id = ? AND item_type = 'track')")
            args.append(user.id)
        else:
            where.append("path IN (SELECT item_key FROM user_stars WHERE item_type = 'track')")
    elif source == "unplayed":
        if user is not None:
            where.append("path NOT IN (SELECT DISTINCT track_path FROM play_history WHERE user_id = ?)")
            args.append(user.id)
        else:
            where.append("path NOT IN (SELECT DISTINCT track_path FROM play_history)")
    elif source == "recent_added":
        days = max(1, int(rules.get("days") or 30))
        where.append("added_at >= ?")
        args.append(time.time() - days * 86400.0)

    if bpm_min is not None:
        where.append("analyzed = 1 AND bpm >= ?")
        args.append(bpm_min)
    if bpm_max is not None:
        where.append("analyzed = 1 AND bpm > 0 AND bpm <= ?")
        args.append(bpm_max)
    if e_min is not None:
        where.append("analyzed = 1 AND energy >= ?")
        args.append(e_min)
    if e_max is not None:
        where.append("analyzed = 1 AND energy <= ?")
        args.append(e_max)
    if ac_min is not None:
        where.append("analyzed = 1 AND acousticness >= ?")
        args.append(ac_min)
    if vo_min is not None:
        where.append("analyzed = 1 AND vocalness >= ?")
        args.append(vo_min)
    if vo_max is not None:
        where.append("analyzed = 1 AND vocalness <= ?")
        args.append(vo_max)
    if year_min is not None:
        where.append("year IS NOT NULL AND year >= ?")
        args.append(year_min)
    if year_max is not None:
        where.append("year IS NOT NULL AND year <= ?")
        args.append(year_max)
    if key_mode in ("major", "minor"):
        where.append("analyzed = 1 AND key_mode = ?")
        args.append(key_mode)

    sql_where = (" WHERE " + " AND ".join(where)) if where else ""
    order_sql = "ORDER BY added_at DESC" if (source == "recent_added" or order_mode == "recent_added") else "ORDER BY RANDOM()"
    rows = conn.execute(f"SELECT * FROM tracks{sql_where} {order_sql} LIMIT ?", args + [max(limit * 6, 300)]).fetchall()
    cands = [_row_to_track(r) for r in rows]

    if genres:
        gkeys = [normalize_search(g) for g in genres]
        cands = [t for t in cands if any(gk in normalize_search(t.genre) for gk in gkeys)]

    # Enforce artist diversity when selecting down to `limit`
    selected: List[Track] = []
    art_counts: Dict[str, int] = {}
    for t in cands:
        ak = normalize_search(t.artist) or t.path
        if max_per_artist > 0 and art_counts.get(ak, 0) >= max_per_artist:
            continue
        selected.append(t)
        art_counts[ak] = art_counts.get(ak, 0) + 1
        if len(selected) >= limit:
            break
    if len(selected) < limit:
        seen = {t.path for t in selected}
        for t in cands:
            if t.path not in seen:
                selected.append(t)
                if len(selected) >= limit:
                    break

    if not selected:
        return []
    if order_mode in ("flow", "ramp_up", "ramp_down"):
        analyzed_sub = [t for t in selected if t.analyzed]
        unanalyzed_sub = [t for t in selected if not t.analyzed]
        if len(analyzed_sub) >= 3:
            analyzed_sub = order_tracks(analyzed_sub, mode=order_mode)
        return analyzed_sub + unanalyzed_sub
    return selected


def _resolve_playlist_tracks(
    conn: sqlite3.Connection,
    pl: Any,
    static_tracks: List[Track],
    user: Optional[User] = None,
    analyzed_tracks: Optional[List[Track]] = None,
) -> List[Track]:
    if getattr(pl, "is_smart", False):
        return _evaluate_smart_playlist(conn, pl.params, user=user, analyzed_tracks=analyzed_tracks)
    return static_tracks


def _query_radio_next(
    conn: sqlite3.Connection,
    seed_path: str,
    exclude_paths: List[str],
    limit: int = 3,
    analyzed_tracks: Optional[List[Track]] = None,
) -> Dict[str, Any]:
    """Pick the next smooth acoustically-similar track(s) for Infinite Radio / Auto-DJ."""
    limit = min(10, max(1, int(limit or 3)))
    excluded = set(exclude_paths or [])
    if seed_path:
        excluded.add(seed_path)

    seed_row = conn.execute("SELECT * FROM tracks WHERE path = ?", (seed_path,)).fetchone() if seed_path else None
    seed = _row_to_track(seed_row) if seed_row else None
    seed_artist = normalize_search(seed.artist) if seed else ""

    # Avoid artists from the most recently played tracks in exclude_paths
    recent_artists: set[str] = set()
    if seed_artist:
        recent_artists.add(seed_artist)
    tail = [p for p in (exclude_paths or [])[-4:] if p]
    if tail:
        ph = ",".join("?" for _ in tail)
        for r in conn.execute(f"SELECT artist FROM tracks WHERE path IN ({ph})", tuple(tail)).fetchall():
            na = normalize_search(r["artist"])
            if na:
                recent_artists.add(na)

    picked: List[Track] = []
    if seed and seed.analyzed:
        pool = analyzed_tracks if analyzed_tracks is not None else load_tracks(conn, analyzed_only=True)
        scored: List[Tuple[float, Track]] = []
        for t in pool:
            if t.path in excluded:
                continue
            d = track_acoustic_distance(seed, t) + 0.35 * camelot_transition_cost(seed, t)
            na = normalize_search(t.artist)
            if na and na in recent_artists:
                d += 1.6
            scored.append((d, t))
        scored.sort(key=lambda x: x[0])
        # Pick with gentle randomness from top matches so infinite radio stays fresh
        top_window = scored[: max(18, limit * 8)]
        rng = random.Random()
        used_art: set[str] = set()
        while top_window and len(picked) < limit:
            k = min(len(top_window), 8)
            weights = [1.0 / (idx + 1.0) for idx in range(k)]
            chosen_idx = rng.choices(range(k), weights=weights, k=1)[0]
            _, cand = top_window.pop(chosen_idx)
            na = normalize_search(cand.artist)
            if na and na in used_art and len(top_window) > limit:
                continue
            picked.append(cand)
            if na:
                used_art.add(na)

    if len(picked) < limit:
        # Fallback: same genre or random unexcluded tracks
        need = limit - len(picked)
        for p in picked:
            excluded.add(p.path)
        fallback_rows: List[sqlite3.Row] = []
        if seed and seed.genre:
            fallback_rows = conn.execute(
                "SELECT * FROM tracks WHERE LOWER(genre) = LOWER(?) ORDER BY RANDOM() LIMIT ?",
                (seed.genre, need * 6 + 20),
            ).fetchall()
        if len(fallback_rows) < need * 2:
            fallback_rows.extend(
                conn.execute("SELECT * FROM tracks ORDER BY RANDOM() LIMIT ?", (need * 6 + 30,)).fetchall()
            )
        for r in fallback_rows:
            if r["path"] in excluded:
                continue
            picked.append(_row_to_track(r))
            excluded.add(r["path"])
            if len(picked) >= limit:
                break

    return {"tracks": [_track_to_dict(t) for t in picked]}


def _query_quick_mix(
    conn: sqlite3.Connection,
    kind: str,
    count: int = 25,
    user: Optional[User] = None,
    analyzed_tracks: Optional[List[Track]] = None,
) -> Dict[str, Any]:
    """Generate an instant 1-click mix from the Bibliothèque header."""
    clean_kind = (kind or "").strip().lower()
    count = min(100, max(5, int(count or 25)))
    if clean_kind == "random":
        sample_limit = min(300, max(count * 3, count))
        rows = conn.execute("SELECT * FROM tracks ORDER BY RANDOM() LIMIT ?", (sample_limit,)).fetchall()
        pool = [_row_to_track(r) for r in rows]
        selected: List[Track] = []
        overflow: List[Track] = []
        seen_artists: Dict[str, int] = {}
        for tr in pool:
            art_key = (tr.artist or "").strip().lower()
            if not art_key or seen_artists.get(art_key, 0) < 1:
                selected.append(tr)
                if art_key:
                    seen_artists[art_key] = seen_artists.get(art_key, 0) + 1
                if len(selected) >= count:
                    break
            else:
                overflow.append(tr)
        if len(selected) < count and overflow:
            selected.extend(overflow[: count - len(selected)])
        return {"kind": "random", "label": "Lecture aléatoire", "tracks": [_track_to_dict(t) for t in selected]}

    if clean_kind in MOODS:
        pool = analyzed_tracks if analyzed_tracks is not None else load_tracks(conn, analyzed_only=True)
        tracks = generate_mood_playlist(
            pool,
            clean_kind,
            target_minutes=None,
            target_count=count,
            max_per_artist=2,
            order_mode=MOODS[clean_kind].default_order,
        )
        return {"kind": clean_kind, "label": MOODS[clean_kind].label, "tracks": [_track_to_dict(t) for t in tracks]}

    if clean_kind == "favorites":
        tracks = _evaluate_smart_playlist(
            conn,
            {"source": "starred", "limit": count, "order": "flow", "max_per_artist": 2},
            user=user,
            analyzed_tracks=analyzed_tracks,
        )
        return {"kind": "favorites", "label": "Mix de mes favoris", "tracks": [_track_to_dict(t) for t in tracks]}

    if clean_kind == "forgotten":
        tracks = _evaluate_smart_playlist(
            conn,
            {"source": "unplayed", "limit": count, "order": "flow", "max_per_artist": 1},
            user=user,
            analyzed_tracks=analyzed_tracks,
        )
        return {"kind": "forgotten", "label": "Oubliés de la bibliothèque", "tracks": [_track_to_dict(t) for t in tracks]}

    if clean_kind == "recent_added":
        tracks = _evaluate_smart_playlist(
            conn,
            {"source": "recent_added", "days": 90, "limit": count, "order": "recent_added", "max_per_artist": 2},
            user=user,
            analyzed_tracks=analyzed_tracks,
        )
        if not tracks:
            rows = conn.execute("SELECT * FROM tracks ORDER BY added_at DESC LIMIT ?", (count,)).fetchall()
            tracks = [_row_to_track(r) for r in rows]
        return {"kind": "recent_added", "label": "Ajouts récents", "tracks": [_track_to_dict(t) for t in tracks]}

    return {"error": f"Mix inconnu : {clean_kind}"}


def _format_lrc_ts(ms: int) -> str:
    ms = max(0, int(ms))
    m = ms // 60000
    s = (ms % 60000) / 1000.0
    return f"[{m:02d}:{s:05.2f}]"


def _extract_embedded_lyrics(mp3_path: str) -> Tuple[str, str]:
    """Read USLT (plain) and SYLT (synced) lyrics frames embedded in an MP3."""
    plain = ""
    synced = ""
    try:
        tags = ID3(mp3_path)
    except (ID3NoHeaderError, OSError, Exception):
        return "", ""

    for frame in tags.getall("USLT"):
        txt = (getattr(frame, "text", None) or "").strip()
        if txt:
            plain = txt
            break

    for frame in tags.getall("SYLT"):
        entries = getattr(frame, "text", None) or []
        if entries:
            fmt = getattr(frame, "format", 2)  # 2 = milliseconds
            lines = []
            for text_part, ts in entries:
                ms = int(ts) if fmt == 2 else int(ts)
                lines.append(f"{_format_lrc_ts(ms)} {str(text_part).strip()}")
            if lines:
                synced = "\n".join(lines)
                break

    if not plain and synced:
        plain = re.sub(r"^\[\d{2}:\d{2}(?:\.\d{1,3})?\]\s*", "", synced, flags=re.MULTILINE).strip()
    return plain, synced


def _fetch_lyrics(conn: sqlite3.Connection, tr: Track, refresh: bool = False) -> Dict[str, Any]:
    """Retrieve lyrics: embedded ID3 tags -> SQLite cache -> LRCLIB online fallback."""
    emb_plain, emb_synced = _extract_embedded_lyrics(tr.path)
    if emb_plain or emb_synced:
        return {
            "found": True,
            "plain": emb_plain,
            "synced": emb_synced,
            "source": "tags",
        }

    cached = get_cached_lyrics(conn, tr.path)
    if cached and not refresh:
        age = time.time() - cached["fetched_at"]
        has_any = bool(cached["plain"] or cached["synced"])
        if has_any or age < 7 * 86400.0:
            return {
                "found": has_any,
                "plain": cached["plain"],
                "synced": cached["synced"],
                "source": cached["source"] or ("lrclib" if has_any else "none"),
            }

    plain = ""
    synced = ""
    source = "none"
    if tr.artist and tr.title:
        try:
            q_params: Dict[str, str] = {
                "artist_name": tr.artist,
                "track_name": tr.title,
            }
            if tr.album:
                q_params["album_name"] = tr.album
            if tr.duration and tr.duration > 10:
                q_params["duration"] = str(int(round(tr.duration)))
            url = "https://lrclib.net/api/get?" + urllib.parse.urlencode(q_params)
            req = urllib.request.Request(
                url,
                headers={"User-Agent": f"smart-playlist/{__version__} (+https://github.com/peher/smart-playlist)"},
            )
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                if resp.status == 200:
                    payload = json.loads(resp.read().decode("utf-8", "replace"))
                    synced = (payload.get("syncedLyrics") or "").strip()
                    plain = (payload.get("plainLyrics") or "").strip()
                    if synced or plain:
                        source = "lrclib"
        except Exception:
            pass

    try:
        save_cached_lyrics(conn, tr.path, plain, synced, source)
    except Exception:
        pass

    return {
        "found": bool(plain or synced),
        "plain": plain,
        "synced": synced,
        "source": source,
    }


def _has_cover_fast(mp3_path: str) -> bool:
    if _find_folder_cover(mp3_path) is not None:
        return True
    try:
        tags = ID3(mp3_path)
        return bool(tags.getall("APIC"))
    except Exception:
        return False


def _run_library_audit(conn: sqlite3.Connection, cache: "_RuntimeCache") -> Dict[str, Any]:
    """Audit the library for duplicates, incomplete albums, missing covers, and tag gaps."""
    rows = conn.execute(
        "SELECT path, artist, album, title, genre, year, duration, size, analyzed FROM tracks"
    ).fetchall()

    # 1. Potential duplicates: identical normalized (artist, title) with close duration (<= 4s)
    dup_buckets: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    missing_artist = 0
    missing_album = 0
    missing_year = 0
    missing_genre = 0
    unanalyzed = 0
    tag_samples: List[Dict[str, Any]] = []

    albums_tracks: Dict[Tuple[str, str], List[sqlite3.Row]] = {}

    for r in rows:
        art = (r["artist"] or "").strip()
        alb = (r["album"] or "").strip()
        tit = (r["title"] or "").strip()
        gen = (r["genre"] or "").strip()
        yr = r["year"]
        issues: List[str] = []
        if not art:
            missing_artist += 1
            issues.append("artiste")
        if not alb:
            missing_album += 1
            issues.append("album")
        if not yr:
            missing_year += 1
            issues.append("année")
        if not gen:
            missing_genre += 1
            issues.append("genre")
        if not r["analyzed"]:
            unanalyzed += 1
        if issues and len(tag_samples) < 120:
            tag_samples.append(
                {
                    "path": r["path"],
                    "artist": art or "Artiste inconnu",
                    "album": alb or "Album inconnu",
                    "title": tit or os.path.basename(r["path"]),
                    "issues": issues,
                }
            )

        na = normalize_search(art)
        nt = normalize_search(tit)
        if na and nt:
            dup_buckets.setdefault((na, nt), []).append(
                {
                    "path": r["path"],
                    "artist": art,
                    "album": alb or "Album inconnu",
                    "title": tit,
                    "duration": round(float(r["duration"] or 0.0), 1),
                    "size": int(r["size"] or 0),
                }
            )

        ak = (art or "Artiste inconnu", alb or "Album inconnu")
        albums_tracks.setdefault(ak, []).append(r)

    duplicates: List[Dict[str, Any]] = []
    for _key, items in dup_buckets.items():
        if len(items) < 2:
            continue
        # Confirm at least one pair has similar duration (<= 4s diff) to reduce false positives on live/remix
        items.sort(key=lambda x: x["duration"])
        has_close = any(abs(items[i + 1]["duration"] - items[i]["duration"]) <= 4.0 for i in range(len(items) - 1))
        if has_close:
            duplicates.append(
                {
                    "artist": items[0]["artist"],
                    "title": items[0]["title"],
                    "count": len(items),
                    "items": items,
                }
            )
    duplicates.sort(key=lambda d: (-d["count"], normalize_search(d["artist"]), normalize_search(d["title"])))

    # 2. Incomplete albums (missing track numbers in a sequential sequence 1..N)
    incomplete_albums: List[Dict[str, Any]] = []
    for (art, alb), trs in albums_tracks.items():
        if len(trs) < 3 or alb == "Album inconnu":
            continue
        nums = sorted({n for r in trs if (n := _guess_track_number(r["path"])) is not None and 1 <= n <= 60})
        if len(nums) < 3:
            continue
        mx = nums[-1]
        if mx > 50 or mx > len(nums) + 12:
            continue
        expected = set(range(1, mx + 1))
        missing = sorted(expected - set(nums))
        if missing:
            incomplete_albums.append(
                {
                    "artist": art,
                    "album": alb,
                    "present": len(nums),
                    "expected_max": mx,
                    "missing_numbers": missing[:15],
                    "cover_path": trs[0]["path"],
                }
            )
    incomplete_albums.sort(key=lambda a: (normalize_search(a["artist"]), normalize_search(a["album"])))

    # 3. Albums without cover art
    albums_base = cache.get_albums_base(conn)
    missing_covers: List[Dict[str, Any]] = []
    for rec in albums_base:
        d = rec["data"]
        cp = d.get("cover_path") or ""
        if not cp or not os.path.isfile(cp) or not _has_cover_fast(cp):
            missing_covers.append(
                {
                    "artist": d["artist"],
                    "album": d["album"],
                    "song_count": d["song_count"],
                    "year": d.get("year"),
                }
            )
    missing_covers.sort(key=lambda a: (normalize_search(a["artist"]), normalize_search(a["album"])))

    return {
        "total_tracks": len(rows),
        "total_albums": len(albums_base),
        "duplicates_total": len(duplicates),
        "duplicates": duplicates[:100],
        "incomplete_total": len(incomplete_albums),
        "incomplete_albums": incomplete_albums[:150],
        "missing_covers_total": len(missing_covers),
        "missing_covers": missing_covers[:200],
        "tag_issues": {
            "missing_artist": missing_artist,
            "missing_album": missing_album,
            "missing_year": missing_year,
            "missing_genre": missing_genre,
            "unanalyzed": unanalyzed,
            "samples": tag_samples,
        },
    }


def _build_playlist_detail(
    conn: sqlite3.Connection,
    pl_id: int,
    user: Optional[User] = None,
    analyzed_tracks: Optional[List[Track]] = None,
) -> Optional[Dict[str, Any]]:
    pl, static_tracks = get_playlist(conn, pl_id)
    if not pl:
        return None
    tracks = _resolve_playlist_tracks(conn, pl, static_tracks, user=user, analyzed_tracks=analyzed_tracks)
    analyzed = [t for t in tracks if t.analyzed]
    analyzed_v2 = [t for t in analyzed if t.analysis_version >= ANALYSIS_VERSION]

    def _avg(vals: List[float], default: float = 0.0) -> float:
        return round(sum(vals) / len(vals), 3) if vals else default

    radar = {
        "energy": _avg([t.energy for t in analyzed]),
        "brightness": _avg([t.brightness for t in analyzed]),
        "groove": _avg([t.groove for t in analyzed]),
        "acousticness": _avg([t.acousticness for t in analyzed_v2], 0.5) if analyzed_v2 else 0.0,
        "vocalness": _avg([t.vocalness for t in analyzed_v2], 0.5) if analyzed_v2 else 0.0,
        "onset_norm": _avg([min(1.0, t.onset_density / 5.5) for t in analyzed_v2]) if analyzed_v2 else 0.0,
    }
    genre_counts: Dict[str, int] = {}
    key_counts: Dict[str, int] = {}
    for t in tracks:
        if t.genre:
            genre_counts[t.genre] = genre_counts.get(t.genre, 0) + 1
        if t.analyzed and t.key_name:
            k = f"{t.key_name} ({t.camelot})" if t.camelot else t.key_name
            key_counts[k] = key_counts.get(k, 0) + 1

    top_genres = [
        {"genre": g, "count": c}
        for g, c in sorted(genre_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    ]
    top_keys = [
        {"key": k, "count": c}
        for k, c in sorted(key_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
    ]

    tot_dur = sum(t.duration for t in tracks)
    tot_size = sum(t.size for t in tracks)
    bpms = [t.bpm for t in analyzed if t.bpm > 0]
    avg_bpm = round(sum(bpms) / len(bpms), 1) if bpms else 0.0
    avg_energy = round(sum(t.energy for t in analyzed) / len(analyzed), 2) if analyzed else 0.0

    return {
        "playlist": {
            "id": pl.id,
            "name": pl.name,
            "kind": pl.kind,
            "order_mode": pl.order_mode,
            "params": pl.params,
            "source_path": pl.source_path,
            "last_export_path": pl.last_export_path,
            "track_count": len(tracks),
            "analyzed_count": len(analyzed),
            "total_duration": round(tot_dur, 1),
            "total_size": tot_size,
            "avg_bpm": avg_bpm,
            "avg_energy": avg_energy,
            "owner_id": pl.owner_id,
            "owner_name": pl.owner_name,
            "is_public": pl.is_public,
            "is_smart": pl.is_smart,
            "is_collaborative": pl.is_collaborative,
            "updated_at": pl.updated_at,
        },
        "radar": radar,
        "top_genres": top_genres,
        "top_keys": top_keys,
        "tracks": [_track_to_dict(t) for t in tracks],
    }


def _handle_generate(
    conn: sqlite3.Connection,
    body: Dict[str, Any],
    analyzed_tracks: Optional[List[Track]] = None,
) -> Tuple[int, Dict[str, Any]]:
    mode = body.get("mode", "mood")
    goal_type = body.get("goal_type", "minutes")
    goal_val = float(body.get("goal_value") or 60)
    target_minutes = goal_val if goal_type == "minutes" else None
    target_count = int(goal_val) if goal_type == "count" else None
    target_mb = goal_val if goal_type == "mb" else None
    max_artist = int(body.get("max_artist") if body.get("max_artist") is not None else 2)
    exclude_used = bool(body.get("exclude_used", False))
    order_mode = body.get("order_mode") or "flow"

    all_tracks = analyzed_tracks if analyzed_tracks is not None else load_tracks(conn, analyzed_only=True)
    if not all_tracks:
        return 400, {"error": "Aucun titre analysé disponible en base."}

    exclude_paths = get_playlist_track_paths(conn) if exclude_used else None

    def _opt_f(k: str) -> Optional[float]:
        v = body.get(k)
        return float(v) if v not in (None, "") else None

    def _opt_i(k: str) -> Optional[int]:
        v = body.get(k)
        return int(v) if v not in (None, "") else None

    genres_raw = body.get("genres") or ""
    if isinstance(genres_raw, str):
        genres = [g.strip() for g in genres_raw.split(",") if g.strip()] or None
    elif isinstance(genres_raw, list):
        genres = [str(g).strip() for g in genres_raw if str(g).strip()] or None
    else:
        genres = None

    year_min = _opt_i("year_min")
    year_max = _opt_i("year_max")
    params_store: Dict[str, Any] = {
        "target_minutes": target_minutes,
        "target_count": target_count,
        "target_mb": target_mb,
        "max_per_artist": max_artist,
        "exclude_used": exclude_used,
    }

    if mode == "mood":
        mood_key = body.get("mood", "calme")
        if mood_key not in MOODS:
            return 400, {"error": f"Ambiance inconnue : {mood_key}"}
        pl = generate_mood_playlist(
            all_tracks,
            mood_key,
            target_minutes=target_minutes,
            target_count=target_count,
            target_mb=target_mb,
            max_per_artist=max_artist,
            genres=genres,
            year_min=year_min,
            year_max=year_max,
            exclude_paths=exclude_paths,
            order_mode=order_mode,
        )
        params_store.update({"mood": mood_key, "genres": genres, "year_min": year_min, "year_max": year_max})
        kind = "mood"
    elif mode == "similar":
        seed_type = body.get("seed_type", "all_playlists")
        include_seeds = False
        seeds: List[Track] = []
        if seed_type == "all_playlists":
            used = get_playlist_track_paths(conn)
            seeds = [t for t in all_tracks if t.path in used and t.analyzed]
        elif seed_type == "playlist":
            pid = _opt_i("seed_playlist_id")
            if pid is None:
                return 400, {"error": "Sélectionnez une playlist de référence."}
            _, ptrs = get_playlist(conn, pid)
            seeds = [t for t in ptrs if t.analyzed]
        elif seed_type == "artist":
            q = (body.get("seed_query") or "").strip()
            matches = search_artists(all_tracks, q, limit=1)
            if matches:
                seeds = matches[0][1]
        elif seed_type == "track":
            q = (body.get("seed_query") or "").strip()
            path = (body.get("seed_path") or "").strip()
            if path:
                seeds = [t for t in all_tracks if t.path == path]
            elif q:
                matches = search_tracks(all_tracks, q, limit=1)
                seeds = matches[:1]
            include_seeds = not exclude_used

        if not seeds:
            return 400, {"error": "Aucun titre analysé trouvé pour cette référence."}

        pl = generate_similar_playlist(
            all_tracks,
            seeds,
            target_minutes=target_minutes,
            target_count=target_count,
            target_mb=target_mb,
            max_per_artist=max_artist,
            include_seeds=include_seeds,
            exclude_paths=exclude_paths,
            order_mode=order_mode,
        )
        params_store.update({"seed_paths": [s.path for s in seeds], "include_seeds": include_seeds})
        kind = "similar"
    else:
        crit = CustomCriteria(
            bpm_min=_opt_f("bpm_min"),
            bpm_max=_opt_f("bpm_max"),
            energy_min=_opt_f("energy_min"),
            energy_max=_opt_f("energy_max"),
            brightness_min=_opt_f("brightness_min"),
            brightness_max=_opt_f("brightness_max"),
            vocal_min=_opt_f("vocal_min"),
            vocal_max=_opt_f("vocal_max"),
            acoustic_min=_opt_f("acoustic_min"),
            acoustic_max=_opt_f("acoustic_max"),
            key_mode=(body.get("key_mode") or "").strip() or None,
            genres=genres,
            year_min=year_min,
            year_max=year_max,
        )
        pl = generate_custom_playlist(
            all_tracks,
            crit,
            target_minutes=target_minutes,
            target_count=target_count,
            target_mb=target_mb,
            max_per_artist=max_artist,
            exclude_paths=exclude_paths,
            order_mode=order_mode,
        )
        params_store.update(
            {
                "bpm_min": crit.bpm_min,
                "bpm_max": crit.bpm_max,
                "energy_min": crit.energy_min,
                "energy_max": crit.energy_max,
                "brightness_min": crit.brightness_min,
                "brightness_max": crit.brightness_max,
                "vocal_min": crit.vocal_min,
                "vocal_max": crit.vocal_max,
                "acoustic_min": crit.acoustic_min,
                "acoustic_max": crit.acoustic_max,
                "key_mode": crit.key_mode,
                "genres": genres,
                "year_min": year_min,
                "year_max": year_max,
            }
        )
        kind = "custom"

    total_dur = sum(t.duration for t in pl)
    total_size = sum(t.size for t in pl)
    bpms = [t.bpm for t in pl if t.bpm > 0]
    avg_bpm = round(sum(bpms) / len(bpms), 1) if bpms else 0.0
    avg_energy = round(sum(t.energy for t in pl) / len(pl), 2) if pl else 0.0

    return 200, {
        "kind": kind,
        "order_mode": order_mode,
        "params": params_store,
        "summary": {
            "count": len(pl),
            "total_duration": round(total_dur, 1),
            "total_size": total_size,
            "avg_bpm": avg_bpm,
            "avg_energy": avg_energy,
        },
        "tracks": [_track_to_dict(t) for t in pl],
    }


def _extract_cover_art(mp3_path: str) -> Optional[Tuple[str, bytes]]:
    """Extract embedded APIC cover art (preferring FRONT_COVER type 3) from an MP3."""
    try:
        tags = ID3(mp3_path)
    except (ID3NoHeaderError, OSError, Exception):
        return None
    apics = tags.getall("APIC")
    if not apics:
        return None
    chosen = next((a for a in apics if getattr(a, "type", None) == 3), apics[0])
    data = getattr(chosen, "data", None)
    if not data:
        return None
    mime = getattr(chosen, "mime", None) or "image/jpeg"
    if not mime.startswith("image/"):
        mime = "image/jpeg"
    return mime, bytes(data)


def _render_m3u8_text(tracks: List[Track], base_dir: Optional[str] = None) -> str:
    lines = ["#EXTM3U"]
    for t in tracks:
        dur = int(round(t.duration)) if t.duration and t.duration > 0 else -1
        label = f"{t.artist} - {t.title}" if t.artist else t.title
        lines.append(f"#EXTINF:{dur},{label}")
        if base_dir:
            try:
                ref = os.path.relpath(t.path, base_dir)
            except ValueError:
                ref = t.path
        else:
            ref = t.path
        lines.append(ref)
    return "\n".join(lines) + "\n"


def _sanitize_filename(name: str, fallback: str = "download", max_len: int = 120) -> str:
    clean = re.sub(r'[\x00-\x1f/\\:*?"<>|]+', "_", str(name or ""))
    clean = re.sub(r"\s+", " ", clean).strip(" .")
    if not clean:
        return fallback
    if len(clean) > max_len:
        clean = clean[:max_len].rstrip(" .") or fallback
    return clean


def _content_disposition_attachment(filename: str) -> str:
    clean = _sanitize_filename(filename, fallback="download", max_len=160)
    ascii_norm = unicodedata.normalize("NFKD", clean).encode("ascii", "ignore").decode("ascii")
    ascii_fb = re.sub(r'["\\\r\n]+', "_", ascii_norm)
    ascii_fb = re.sub(r"\s+", " ", ascii_fb).strip(" .") or "download"
    utf8_enc = urllib.parse.quote(clean, safe="")
    return f'attachment; filename="{ascii_fb}"; filename*=UTF-8\'\'{utf8_enc}'


def _track_download_name(t: Track) -> str:
    ext = os.path.splitext(t.path)[1] or ".mp3"
    if t.artist and t.title:
        base = f"{t.artist} - {t.title}"
    elif t.title:
        base = t.title
    else:
        base = os.path.splitext(os.path.basename(t.path))[0]
    return _sanitize_filename(base, fallback="track") + ext


def _unique_arcname(folder: str, filename: str, seen: set[str]) -> str:
    base, ext = os.path.splitext(filename)
    cand = filename
    n = 2
    while cand.lower() in seen:
        cand = f"{base} ({n}){ext}"
        n += 1
    seen.add(cand.lower())
    return f"{folder}/{cand}" if folder else cand


class _CountingStreamWriter:
    """Non-seekable writable wrapper that tracks byte offset for streaming ZipFile."""

    def __init__(self, raw: Any) -> None:
        self._raw = raw
        self._pos = 0

    def write(self, b: bytes) -> int:
        n = len(b)
        if n:
            self._raw.write(b)
            self._pos += n
        return n

    def flush(self) -> None:
        self._raw.flush()

    def tell(self) -> int:
        return self._pos

    def writable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return False


class _LibraryScanManager:
    """Thread-safe background library scanner for `/api/scan/*`."""

    def __init__(self, db_path: str, library_dir: str, on_done: Optional[Any] = None) -> None:
        self.db_path = db_path
        self.library_dir = library_dir
        self._on_done = on_done
        self._lock = threading.Lock()
        self._state: Dict[str, Any] = {
            "running": False,
            "tags_only": True,
            "phase": "idle",
            "done": 0,
            "total": 0,
            "started_at": None,
            "finished_at": None,
            "last_result": None,
            "error": "",
        }

    def status(self) -> Dict[str, Any]:
        import time as _time
        with self._lock:
            out = dict(self._state)
            if out.get("started_at"):
                end_t = out["finished_at"] if out.get("finished_at") else _time.time()
                out["elapsed"] = round(max(0.0, float(end_t) - float(out["started_at"])), 1)
            else:
                out["elapsed"] = 0.0
            return out

    def start(self, tags_only: bool = True) -> Tuple[bool, Dict[str, Any]]:
        import time as _time
        with self._lock:
            if self._state["running"]:
                return False, dict(self._state)
            self._state.update(
                {
                    "running": True,
                    "tags_only": bool(tags_only),
                    "phase": "walk",
                    "done": 0,
                    "total": 0,
                    "started_at": _time.time(),
                    "finished_at": None,
                    "error": "",
                }
            )

        def _progress(phase: str, done: int, total: int, _elapsed: float) -> None:
            with self._lock:
                self._state["phase"] = phase
                self._state["done"] = int(done)
                self._state["total"] = int(total)

        def _run() -> None:
            conn = open_db(self.db_path)
            try:
                res = sync_library(
                    conn,
                    library_dir=self.library_dir,
                    tags_only=bool(tags_only),
                    progress_cb=_progress,
                )
                if self._on_done:
                    try:
                        self._on_done()
                    except Exception:
                        pass
                with self._lock:
                    self._state.update(
                        {
                            "running": False,
                            "phase": "done",
                            "finished_at": _time.time(),
                            "last_result": {
                                "on_disk": res["on_disk"],
                                "tagged": res["tagged"],
                                "analyzed": res["analyzed"],
                                "removed": res["removed"],
                                "errors": res["errors"],
                                "bad_encoding": res["bad_encoding"],
                            },
                            "error": "",
                        }
                    )
            except Exception as exc:
                with self._lock:
                    self._state.update(
                        {
                            "running": False,
                            "phase": "error",
                            "finished_at": _time.time(),
                            "error": str(exc),
                        }
                    )
            finally:
                conn.close()

        threading.Thread(target=_run, daemon=True).start()
        return True, self.status()


class _RuntimeCache:
    """Thread-safe RAM + disk cover cache invalidated automatically on DB changes."""

    def __init__(self, db_path: str, library_dir: str) -> None:
        self.db_path = db_path
        self.library_dir = library_dir
        self._lock = threading.RLock()
        self._sig: Optional[Tuple[int, float, int, int]] = None
        self._analyzed_tracks: Optional[List[Track]] = None
        self._albums_base: Optional[List[Dict[str, Any]]] = None
        self._artists_base: Optional[List[Dict[str, Any]]] = None
        self._tracks_search_index: Optional[List[Tuple[str, str]]] = None
        self._meta: Optional[Dict[str, Any]] = None
        self._cover_dir = self._init_cover_dir()

    def _init_cover_dir(self) -> str:
        xdg = os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))
        cand = os.path.join(xdg, "smart-playlist", "covers")
        try:
            os.makedirs(cand, exist_ok=True)
            return cand
        except OSError:
            fb = os.path.join(tempfile.gettempdir(), "smartpl_covers")
            os.makedirs(fb, exist_ok=True)
            return fb

    def invalidate(self) -> None:
        with self._lock:
            self._sig = None
            self._analyzed_tracks = None
            self._albums_base = None
            self._artists_base = None
            self._tracks_search_index = None
            self._meta = None

    def _check_sig(self, conn: sqlite3.Connection) -> None:
        r = conn.execute(
            "SELECT COUNT(*) AS c, COALESCE(MAX(mtime), 0.0) AS m, "
            "COALESCE(SUM(analyzed), 0) AS a, COALESCE(SUM(analysis_version), 0) AS v FROM tracks"
        ).fetchone()
        sig = (int(r["c"]), float(r["m"]), int(r["a"]), int(r["v"]))
        with self._lock:
            if sig != self._sig:
                self._sig = sig
                self._analyzed_tracks = None
                self._albums_base = None
                self._artists_base = None
                self._tracks_search_index = None
                self._meta = None

    def get_analyzed_tracks(self, conn: sqlite3.Connection) -> List[Track]:
        self._check_sig(conn)
        with self._lock:
            if self._analyzed_tracks is not None:
                return self._analyzed_tracks
        tracks = load_tracks(conn, analyzed_only=True)
        with self._lock:
            self._analyzed_tracks = tracks
            return tracks

    def get_albums_base(self, conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        self._check_sig(conn)
        with self._lock:
            if self._albums_base is not None:
                return self._albums_base
        rows = conn.execute(
            """
            SELECT
                CASE WHEN artist = '' THEN 'Artiste inconnu' ELSE artist END AS art,
                CASE WHEN album = '' THEN 'Album inconnu' ELSE album END AS alb,
                COUNT(*) AS song_count,
                COALESCE(SUM(duration), 0.0) AS total_duration,
                COALESCE(SUM(size), 0) AS total_size,
                MAX(year) AS year,
                MAX(genre) AS genre,
                MAX(mtime) AS max_mtime,
                MIN(path) AS cover_path,
                AVG(CASE WHEN analyzed = 1 AND bpm > 0 THEN bpm END) AS avg_bpm,
                AVG(CASE WHEN analyzed = 1 THEN energy END) AS avg_energy
            FROM tracks
            GROUP BY art, alb
            """
        ).fetchall()
        base = _build_albums_base(rows)
        with self._lock:
            self._albums_base = base
            return base

    def get_artists_base(self, conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        self._check_sig(conn)
        with self._lock:
            if self._artists_base is not None:
                return self._artists_base
        rows = conn.execute(
            """
            SELECT
                CASE WHEN artist = '' THEN 'Artiste inconnu' ELSE artist END AS art,
                COUNT(*) AS track_count,
                COUNT(DISTINCT CASE WHEN album = '' THEN 'Album inconnu' ELSE album END) AS album_count,
                MIN(path) AS cover_path,
                MAX(genre) AS genre
            FROM tracks
            GROUP BY art
            """
        ).fetchall()
        base = _build_artists_base(rows)
        with self._lock:
            self._artists_base = base
            return base

    def get_tracks_search_index(self, conn: sqlite3.Connection) -> List[Tuple[str, str]]:
        self._check_sig(conn)
        with self._lock:
            if self._tracks_search_index is not None:
                return self._tracks_search_index
        rows = conn.execute("SELECT path, artist, title, album FROM tracks").fetchall()
        entries = [
            (
                normalize_search(r["artist"] or ""),
                normalize_search(r["title"] or ""),
                normalize_search(f"{r['artist']} {r['title']} {r['album']}"),
                r["path"],
            )
            for r in rows
        ]
        entries.sort(key=lambda e: (e[0], e[1]))
        index = [(e[2], e[3]) for e in entries]
        with self._lock:
            self._tracks_search_index = index
            return index

    def get_meta(self, conn: sqlite3.Connection) -> Dict[str, Any]:
        self._check_sig(conn)
        with self._lock:
            if self._meta is not None:
                return self._meta
        row = conn.execute(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN analyzed = 1 THEN 1 ELSE 0 END) AS analyzed,
                   SUM(CASE WHEN analyzed = 1 AND analysis_version >= ? THEN 1 ELSE 0 END) AS analyzed_v2
            FROM tracks
            """,
            (ANALYSIS_VERSION,),
        ).fetchone()
        all_genres = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT genre FROM tracks WHERE genre != '' ORDER BY genre COLLATE NOCASE"
            ).fetchall()
        ]
        moods_meta = [
            {"key": m.key, "label": m.label, "description": m.description, "default_order": m.default_order}
            for m in MOODS.values()
        ]
        meta = {
            "version": __version__,
            "library_dir": self.library_dir,
            "stats": {
                "total": int(row["total"] or 0),
                "analyzed": int(row["analyzed"] or 0),
                "analyzed_v2": int(row["analyzed_v2"] or 0),
            },
            "genres": all_genres,
            "moods": moods_meta,
        }
        with self._lock:
            self._meta = meta
            return meta

    def get_cover(self, track_path: str, size: Optional[int] = None) -> Optional[Tuple[str, bytes, str]]:
        """Extract/resize cover art with persistent disk cache + ETag."""
        try:
            st = os.stat(track_path)
            mtime_int = int(st.st_mtime)
        except OSError:
            return None
        clean_size = size if (size and 0 < size <= 2000) else 0
        key = hashlib.sha1(f"{track_path}|{mtime_int}|{clean_size}".encode("utf-8", "surrogateescape")).hexdigest()
        etag = f'"{key[:16]}"'

        for ext, mime in ((".jpg", "image/jpeg"), (".png", "image/png"), (".webp", "image/webp")):
            cached = os.path.join(self._cover_dir, key + ext)
            if os.path.isfile(cached):
                try:
                    return mime, open(cached, "rb").read(), etag
                except OSError:
                    pass

        art = _extract_cover_art(track_path) or _find_folder_cover(track_path)
        if not art:
            return None
        mime, data = _resize_cover_if_requested(art[0], art[1], clean_size if clean_size > 0 else None)
        ext = ".png" if "png" in mime else (".webp" if "webp" in mime else ".jpg")
        cached = os.path.join(self._cover_dir, key + ext)
        try:
            tmp = cached + f".{threading.get_ident()}.tmp"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, cached)
        except OSError:
            pass
        return mime, data, etag


def _query_global_search(
    conn: sqlite3.Connection,
    q: str,
    limit: int,
    cache: _RuntimeCache,
    user: Optional[User] = None,
) -> Dict[str, Any]:
    tokens = normalize_search(q).split()
    if not tokens:
        return {"artists": [], "albums": [], "tracks": []}

    artists_out = []
    for rec in cache.get_artists_base(conn):
        if all(tok in rec["norm"] for tok in tokens):
            artists_out.append(rec["data"])
            if len(artists_out) >= limit:
                break

    albums_out = []
    for rec in cache.get_albums_base(conn):
        if all(tok in rec["hay"] for tok in tokens):
            albums_out.append(rec["data"])
            if len(albums_out) >= limit:
                break

    matched_paths: List[str] = []
    for hay, p in cache.get_tracks_search_index(conn):
        if all(tok in hay for tok in tokens):
            matched_paths.append(p)
            if len(matched_paths) >= limit:
                break

    tracks_out: List[Dict[str, Any]] = []
    if matched_paths:
        starred_t = get_starred_keys(conn, user.id, "track") if user else set()
        ph = ",".join("?" for _ in matched_paths)
        by_path = {
            r["path"]: _track_to_dict(_row_to_track(r))
            for r in conn.execute(f"SELECT * FROM tracks WHERE path IN ({ph})", tuple(matched_paths)).fetchall()
        }
        for p in matched_paths:
            d = by_path.get(p)
            if d is not None:
                d["starred"] = p in starred_t
                tracks_out.append(d)

    return {"artists": artists_out, "albums": albums_out, "tracks": tracks_out}


def create_server(
    db_path: str = DEFAULT_DB_PATH,
    library_dir: str = DEFAULT_LIBRARY_DIR,
    host: str = "127.0.0.1",
    port: int = 8765,
    require_auth: Optional[bool] = None,
) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer for smart-playlist."""
    cache = _RuntimeCache(db_path=db_path, library_dir=library_dir)
    rooms = ListeningRoomManager()
    quiz_mgr = QuizManager()
    alexa = AlexaSkillManager()

    def _on_subsonic_now_playing(user: Optional[User], track: Track, client: str) -> None:
        if client != "Web" and user is not None and is_personal_broadcast_allowed(user):
            rooms.sync_personal_from_external(user, _track_to_dict(track), client=client)

    subsonic = SubsonicDispatcher(
        db_path=db_path,
        library_dir=library_dir,
        extract_cover_fn=_extract_cover_art,
        get_analyzed_tracks_fn=cache.get_analyzed_tracks,
        load_cover_fn=cache.get_cover,
        on_now_playing_fn=_on_subsonic_now_playing,
    )

    def _invalidate_all() -> None:
        cache.invalidate()
        with subsonic.catalog._lock:
            subsonic.catalog._version_sig = (-1, -1.0)

    scanner = _LibraryScanManager(db_path=db_path, library_dir=library_dir, on_done=_invalidate_all)

    app_dir = os.environ.get("SMARTPL_APK_DIR") or os.path.join(
        os.path.dirname(os.path.abspath(db_path)), "android_app"
    )
    apk_file_path = os.path.join(app_dir, "zikpr.apk")
    meta_file_path = os.path.join(app_dir, "zikpr-app.json")
    _apk_lock = threading.Lock()
    _apk_hash_cache: Dict[str, Tuple[int, float, str]] = {}

    def _get_android_app_meta() -> Dict[str, Any]:
        with _apk_lock:
            if not os.path.isfile(apk_file_path):
                return {
                    "available": False,
                    "version_code": 0,
                    "version_name": "",
                    "size": 0,
                    "sha256": "",
                    "notes": "",
                    "updated_at": 0.0,
                    "download_url": "/api/app/apk",
                }
            st = os.stat(apk_file_path)
            size = int(st.st_size)
            mtime = float(st.st_mtime)
            meta: Dict[str, Any] = {}
            if os.path.isfile(meta_file_path):
                try:
                    with open(meta_file_path, "r", encoding="utf-8") as fh:
                        loaded = json.load(fh)
                        if isinstance(loaded, dict):
                            meta = loaded
                except Exception:
                    meta = {}
            cached = _apk_hash_cache.get(apk_file_path)
            if cached and cached[0] == size and cached[1] == mtime:
                sha = cached[2]
            elif isinstance(meta.get("sha256"), str) and len(meta["sha256"]) == 64 and meta.get("size") == size:
                sha = meta["sha256"]
                _apk_hash_cache[apk_file_path] = (size, mtime, sha)
            else:
                h = hashlib.sha256()
                with open(apk_file_path, "rb") as fh:
                    while True:
                        chunk = fh.read(65536)
                        if not chunk:
                            break
                        h.update(chunk)
                sha = h.hexdigest()
                _apk_hash_cache[apk_file_path] = (size, mtime, sha)
            return {
                "available": True,
                "version_code": int(meta.get("version_code") or 1),
                "version_name": str(meta.get("version_name") or "1.0.0"),
                "size": size,
                "sha256": sha,
                "notes": str(meta.get("notes") or ""),
                "updated_at": float(meta.get("updated_at") or mtime),
                "download_url": "/api/app/apk",
            }

    def _save_android_app_apk(
        raw_bytes: bytes,
        version_code: Optional[int],
        version_name: str,
        notes: str = "",
    ) -> Dict[str, Any]:
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
                names = set(zf.namelist())
                if "AndroidManifest.xml" not in names or not any(n.endswith(".dex") for n in names):
                    raise ValueError("Ce fichier n'est pas un APK Android valide (AndroidManifest.xml/dex manquant).")
        except zipfile.BadZipFile as exc:
            raise ValueError("Fichier APK invalide (archive ZIP corrompue).") from exc

        with _apk_lock:
            os.makedirs(app_dir, exist_ok=True)
            prev_code = 0
            if os.path.isfile(meta_file_path):
                try:
                    with open(meta_file_path, "r", encoding="utf-8") as fh:
                        prev_code = int((json.load(fh) or {}).get("version_code") or 0)
                except Exception:
                    prev_code = 0
            vcode = int(version_code) if (version_code is not None and version_code > 0) else (prev_code + 1)
            vname = (version_name or "").strip()[:32] or f"1.0.{vcode}"
            sha = hashlib.sha256(raw_bytes).hexdigest()
            now_ts = time.time()

            tmp_apk = apk_file_path + ".tmp"
            with open(tmp_apk, "wb") as fh:
                fh.write(raw_bytes)
            os.replace(tmp_apk, apk_file_path)

            meta_obj = {
                "version_code": vcode,
                "version_name": vname,
                "size": len(raw_bytes),
                "sha256": sha,
                "notes": (notes or "").strip()[:500],
                "updated_at": now_ts,
            }
            tmp_meta = meta_file_path + ".tmp"
            with open(tmp_meta, "w", encoding="utf-8") as fh:
                json.dump(meta_obj, fh, ensure_ascii=False, indent=2)
            os.replace(tmp_meta, meta_file_path)
            st = os.stat(apk_file_path)
            _apk_hash_cache[apk_file_path] = (int(st.st_size), float(st.st_mtime), sha)
            return {
                "available": True,
                **meta_obj,
                "download_url": "/api/app/apk",
            }

    def _resolve_track_dicts(conn: sqlite3.Connection, raw_paths: Any) -> List[Dict[str, Any]]:
        if isinstance(raw_paths, str):
            paths = [raw_paths]
        elif isinstance(raw_paths, list):
            paths = [str(p) for p in raw_paths if p]
        else:
            return []
        if not paths:
            return []
        uniq = list(dict.fromkeys(paths))
        by_path: Dict[str, Dict[str, Any]] = {}
        # Chunk IN queries safely under SQLite variable limits
        for i in range(0, len(uniq), 400):
            chunk = uniq[i : i + 400]
            ph = ",".join("?" for _ in chunk)
            for r in conn.execute(f"SELECT * FROM tracks WHERE path IN ({ph})", tuple(chunk)).fetchall():
                by_path[r["path"]] = _track_to_dict(_row_to_track(r))
        return [by_path[p] for p in paths if p in by_path]

    class SmartPLHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep terminal quiet unless SMARTPL_WEB_DEBUG=1
            if os.environ.get("SMARTPL_WEB_DEBUG"):
                super().log_message(fmt, *args)

        def _accepts_gzip(self) -> bool:
            ae = (self.headers.get("Accept-Encoding") or "").lower()
            return "gzip" in ae

        def _is_compressible(self, content_type: str) -> bool:
            ct = (content_type or "").lower()
            return ct.startswith(("text/", "application/json", "application/xml", "application/javascript", "image/svg+xml"))

        def _send_json(self, code: int, payload: Any, extra_headers: Optional[Dict[str, str]] = None) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(code, "application/json; charset=utf-8", raw, extra_headers)

        def _send_bytes(self, code: int, content_type: str, data: bytes, extra_headers: Optional[Dict[str, str]] = None) -> None:
            use_gz = len(data) >= 1024 and self._accepts_gzip() and self._is_compressible(content_type)
            body = gzip.compress(data, compresslevel=5) if use_gz else data
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if not (extra_headers and any(k.lower() == "cache-control" for k in extra_headers)):
                self.send_header("Cache-Control", "no-store")
            if use_gz:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _get_session_token(self) -> str:
            auth_hdr = (self.headers.get("Authorization") or "").strip()
            if auth_hdr.lower().startswith("bearer "):
                tok = auth_hdr[7:].strip()
                if tok:
                    return tok
            raw_cookie = self.headers.get("Cookie") or ""
            if not raw_cookie:
                return ""
            c = SimpleCookie()
            try:
                c.load(raw_cookie)
            except Exception:
                return ""
            morsel = c.get(SESSION_COOKIE_NAME)
            return morsel.value if morsel else ""

        def _is_https(self) -> bool:
            proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
            return proto == "https"

        def _public_base_url(self) -> str:
            override = (os.environ.get("SMARTPL_PUBLIC_URL") or "").strip().rstrip("/")
            if override:
                return override
            proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() or "http"
            host_hdr = (
                self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "127.0.0.1:8765"
            ).split(",")[0].strip()
            return f"{proto}://{host_hdr}"

        def _session_cookie_header(self, token: str, clear: bool = False) -> str:
            max_age = 0 if clear else SESSION_TTL_DAYS * 86400
            val = "" if clear else token
            parts = [
                f"{SESSION_COOKIE_NAME}={val}",
                "Path=/",
                f"Max-Age={max_age}",
                "HttpOnly",
                "SameSite=Lax",
            ]
            if self._is_https():
                parts.append("Secure")
            return "; ".join(parts)

        def _resolve_auth(self, conn: sqlite3.Connection) -> Tuple[bool, Optional[User]]:
            auth_active = require_auth if require_auth is not None else has_users(conn)
            if not auth_active:
                return False, None
            user = get_session_user(conn, self._get_session_token())
            return True, user

        def _require_auth(self, conn: sqlite3.Connection) -> Tuple[bool, Optional[User]]:
            auth_active, user = self._resolve_auth(conn)
            if auth_active and user is None:
                self._send_json(401, {"error": "Authentification requise.", "auth_required": True})
                return False, None
            return True, user

        def _require_admin(self, conn: sqlite3.Connection) -> Optional[User]:
            ok, user = self._require_auth(conn)
            if not ok:
                return None
            if user is None or user.role != "admin":
                self._send_json(403, {"error": "Accès réservé aux administrateurs."})
                return None
            return user

        def _require_admin_or_solo(self, conn: sqlite3.Connection) -> bool:
            auth_active, user = self._resolve_auth(conn)
            if not auth_active:
                return True
            if user is None:
                self._send_json(401, {"error": "Authentification requise.", "auth_required": True})
                return False
            if user.role != "admin":
                self._send_json(403, {"error": "Accès réservé aux administrateurs."})
                return False
            return True

        def _can_view_playlist(self, pl: Any, user: Optional[User]) -> bool:
            if user is None or user.role == "admin":
                return True
            return bool(pl.is_public) or (pl.owner_id == user.id)

        def _can_edit_playlist(self, pl: Any, user: Optional[User]) -> bool:
            if user is None or user.role == "admin":
                return True
            return pl.owner_id == user.id

        def _can_add_to_playlist(self, pl: Any, user: Optional[User]) -> bool:
            if getattr(pl, "is_smart", False):
                return False
            if self._can_edit_playlist(pl, user):
                return True
            return bool(getattr(pl, "is_public", False) and getattr(pl, "is_collaborative", False))

        def _stream_audio_file(
            self,
            file_path: str,
            as_attachment: bool = False,
            download_name: Optional[str] = None,
            content_type: str = "audio/mpeg",
        ) -> None:
            try:
                file_size = os.path.getsize(file_path)
            except OSError:
                self._send_json(404, {"error": "Fichier illisible"})
                return
            if file_size <= 0:
                self._send_json(404, {"error": "Fichier audio vide ou corrompu"})
                return

            range_hdr = self.headers.get("Range")
            start = 0
            end = file_size - 1
            status = 200

            if range_hdr and range_hdr.startswith("bytes="):
                m = re.match(r"bytes=(\d*)-(\d*)", range_hdr.strip())
                if m:
                    s_str, e_str = m.group(1), m.group(2)
                    if s_str:
                        start = int(s_str)
                        end = int(e_str) if e_str else file_size - 1
                    elif e_str:
                        suffix = int(e_str)
                        start = max(0, file_size - suffix)
                        end = file_size - 1
                    if start >= file_size or start > end:
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{file_size}")
                        self.end_headers()
                        return
                    end = min(end, file_size - 1)
                    status = 206

            length = end - start + 1
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            if as_attachment:
                self.send_header("Cache-Control", "no-store")
                self.send_header(
                    "Content-Disposition",
                    _content_disposition_attachment(download_name or os.path.basename(file_path)),
                )
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
            self.end_headers()

            try:
                with open(file_path, "rb") as fh:
                    fh.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = fh.read(min(65536, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _stream_zip_download(
            self,
            zip_filename: str,
            file_entries: List[Tuple[str, str]],
            extra_entries: Optional[List[Tuple[str, bytes]]] = None,
        ) -> None:
            """Stream an uncompressed ZIP (ZIP_STORED) directly over HTTP with minimal RAM."""
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", _content_disposition_attachment(zip_filename))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()

            writer = _CountingStreamWriter(self.wfile)
            try:
                with zipfile.ZipFile(writer, mode="w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
                    for file_path, arcname in file_entries:
                        try:
                            fh = open(file_path, "rb")
                        except OSError:
                            continue
                        with fh:
                            zi = zipfile.ZipInfo.from_file(file_path, arcname=arcname)
                            zi.compress_type = zipfile.ZIP_STORED
                            with zf.open(zi, "w") as dst:
                                while True:
                                    chunk = fh.read(65536)
                                    if not chunk:
                                        break
                                    dst.write(chunk)
                    if extra_entries:
                        for arcname, payload in extra_entries:
                            zi = zipfile.ZipInfo(filename=arcname)
                            zi.compress_type = zipfile.ZIP_STORED
                            zf.writestr(zi, payload)
                writer.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _handle_subsonic(self, path: str, qs: Dict[str, List[str]], is_post: bool = False) -> None:
            m = re.match(r"^/rest/([A-Za-z0-9_]+?)(?:\.view)?$", path)
            if not m:
                self._send_json(404, {"error": "Endpoint Subsonic invalide"})
                return
            action = m.group(1)
            params: Dict[str, List[str]] = {k: list(v) for k, v in qs.items()}
            if is_post:
                length = int(self.headers.get("Content-Length", "0") or 0)
                if 0 < length <= 2_000_000:
                    raw = self.rfile.read(length).decode("utf-8", "replace")
                    ctype = (self.headers.get("Content-Type") or "").lower()
                    if "application/x-www-form-urlencoded" in ctype or "=" in raw:
                        form_qs = urllib.parse.parse_qs(raw, keep_blank_values=True)
                        for k, vals in form_qs.items():
                            params.setdefault(k, []).extend(vals)

            conn = open_db(db_path)
            try:
                res = subsonic.dispatch(
                    conn,
                    action=action,
                    params=params,
                    stream_file_cb=self._stream_audio_file,
                    send_bytes_cb=self._send_bytes,
                )
                if res is not None:
                    ctype, body_bytes = res
                    self._send_bytes(200, ctype, body_bytes)
            finally:
                conn.close()

        def _read_json_body(self) -> Optional[Dict[str, Any]]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0 or length > 5_000_000:
                return None
            raw = self.rfile.read(length)
            try:
                val = json.loads(raw.decode("utf-8"))
                return val if isinstance(val, dict) else None
            except Exception:
                return None

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path.startswith("/rest/"):
                self._handle_subsonic(path, qs, is_post=False)
                return

            if path == "/favicon.ico":
                ctype, data = _load_static_icon("favicon.ico", "image/x-icon")
                self._send_bytes(200, ctype, data, {"Cache-Control": "public, max-age=86400"})
                return
            if path == "/favicon-32.png":
                ctype, data = _load_static_icon("favicon-32.png", "image/png")
                self._send_bytes(200, ctype, data, {"Cache-Control": "public, max-age=86400"})
                return
            if path == "/manifest.json":
                self._send_bytes(200, "application/manifest+json; charset=utf-8", PWA_MANIFEST_BYTES, {"Cache-Control": "public, max-age=3600"})
                return
            if path == "/sw.js":
                self._send_bytes(200, "application/javascript; charset=utf-8", PWA_SW_JS, {"Cache-Control": "no-cache"})
                return
            if path == "/i18n.js":
                try:
                    js_bytes = open(I18N_JS_PATH, "rb").read()
                except OSError as exc:
                    self._send_json(500, {"error": str(exc)})
                    return
                self._send_bytes(200, "application/javascript; charset=utf-8", js_bytes, {"Cache-Control": "no-store"})
                return
            if path == "/icon-192.png":
                ctype, data = _get_pwa_icon(192)
                self._send_bytes(200, ctype, data, {"Cache-Control": "public, max-age=604800"})
                return
            if path == "/icon-512.png":
                ctype, data = _get_pwa_icon(512)
                self._send_bytes(200, ctype, data, {"Cache-Control": "public, max-age=604800"})
                return

            if path in ("/", "/index.html"):
                try:
                    html = open(UI_HTML_PATH, "rb").read()
                except OSError as exc:
                    self._send_json(500, {"error": str(exc)})
                    return
                self._send_bytes(200, "text/html; charset=utf-8", html)
                return

            m_alexa_media = re.match(r"^/api/alexa/(audio|cover)/([A-Za-z0-9_-]{8,64})$", path)
            if m_alexa_media:
                kind, mtok = m_alexa_media.group(1), m_alexa_media.group(2)
                fpath = alexa.resolve_media_token(mtok)
                if not fpath or not os.path.isfile(fpath):
                    self._send_json(404, {"error": "Média Alexa expiré ou introuvable."})
                    return
                if kind == "audio":
                    self._stream_audio_file(fpath)
                    return
                art = cache.get_cover(fpath, size=512)
                if not art:
                    ctype, data = _get_pwa_icon(512)
                    self._send_bytes(200, ctype, data, {"Cache-Control": "public, max-age=86400"})
                    return
                mime, data, etag = art
                self._send_bytes(200, mime, data, {"Cache-Control": "public, max-age=86400", "ETag": etag})
                return

            m_share_page = re.match(r"^/s/([A-Za-z0-9]{4,32})$", path)
            if m_share_page:
                self._send_bytes(200, "text/html; charset=utf-8", render_guest_share_html(m_share_page.group(1)))
                return

            conn = open_db(db_path)
            try:
                m_pub_share = re.match(r"^/api/public/share/([A-Za-z0-9]{4,32})(?:/(audio|cover)/(\d+))?$", path)
                if m_pub_share:
                    tok = m_pub_share.group(1)
                    sub_kind = m_pub_share.group(2)
                    sub_idx = int(m_pub_share.group(3)) if m_pub_share.group(3) is not None else None
                    sh = get_share_link(conn, tok)
                    if not sh:
                        self._send_json(404, {"error": "Lien de partage introuvable ou révoqué."})
                        return
                    if sh["expired"]:
                        self._send_json(410, {"error": "Ce lien de partage a expiré."})
                        return
                    trs = resolve_share_tracks(
                        conn,
                        sh,
                        lambda c, pl, st: _resolve_playlist_tracks(c, pl, st, user=None, analyzed_tracks=cache.get_analyzed_tracks(c)),
                    )
                    if not trs:
                        self._send_json(404, {"error": "Contenu partagé introuvable."})
                        return
                    if sub_kind is None:
                        increment_share_views(conn, tok)
                        self._send_json(
                            200,
                            {
                                "token": tok,
                                "item_type": sh["item_type"],
                                "title": sh["title"],
                                "creator_name": sh["creator_name"],
                                "expires_at": sh["expires_at"],
                                "views": sh["views"] + 1,
                                "tracks": [
                                    {
                                        "index": idx,
                                        "artist": t.artist,
                                        "album": t.album,
                                        "title": t.title,
                                        "year": t.year,
                                        "duration": round(t.duration, 1),
                                        "audio_url": f"/api/public/share/{tok}/audio/{idx}",
                                        "cover_url": f"/api/public/share/{tok}/cover/{idx}",
                                    }
                                    for idx, t in enumerate(trs)
                                ],
                            },
                        )
                        return
                    if sub_idx is None or sub_idx < 0 or sub_idx >= len(trs):
                        self._send_json(404, {"error": "Piste introuvable dans ce partage."})
                        return
                    target_tr = trs[sub_idx]
                    if sub_kind == "audio":
                        if not os.path.isfile(target_tr.path):
                            self._send_json(404, {"error": "Fichier audio absent sur disque."})
                            return
                        self._stream_audio_file(target_tr.path)
                        return
                    art = cache.get_cover(target_tr.path, size=480)
                    if not art:
                        self._send_json(404, {"error": "Pas de pochette"})
                        return
                    mime, data, etag = art
                    self._send_bytes(200, mime, data, {"Cache-Control": "public, max-age=86400", "ETag": etag})
                    return

                if path == "/api/auth/me":
                    auth_active, user = self._resolve_auth(conn)
                    can_bc = is_personal_broadcast_allowed(user) if (not auth_active or user is not None) else False
                    self._send_json(
                        200,
                        {
                            "auth_required": auth_active,
                            "authenticated": (not auth_active) or (user is not None),
                            "user": user.to_dict() if user else None,
                            "can_personal_broadcast": can_bc,
                            "auto_broadcast": bool(user is not None and is_personal_broadcast_allowed(user)),
                        },
                    )
                    return

                ok, user = self._require_auth(conn)
                if not ok:
                    return

                if path == "/api/users":
                    if not self._require_admin(conn):
                        return
                    self._send_json(200, {"users": [u.to_dict() for u in list_users(conn)]})
                    return

                if path == "/api/starred":
                    if user is None:
                        self._send_json(200, {"items": [], "track_paths": [], "tracks": [], "albums": []})
                        return
                    items = get_starred_items(conn, user.id)
                    track_paths = [it["item_key"] for it in items if it["item_type"] == "track"]
                    starred_tracks_out = []
                    if track_paths:
                        ph = ",".join("?" for _ in track_paths)
                        trows = conn.execute(f"SELECT * FROM tracks WHERE path IN ({ph})", tuple(track_paths)).fetchall()
                        by_p = {r["path"]: _row_to_track(r) for r in trows}
                        for p in track_paths:
                            if p in by_p:
                                d = _track_to_dict(by_p[p])
                                d["starred"] = True
                                starred_tracks_out.append(d)
                    al_res = _query_albums(
                        conn,
                        {"sort": ["starred"], "per_page": ["120"]},
                        user=user,
                        cached_base=cache.get_albums_base(conn),
                    )
                    self._send_json(
                        200,
                        {
                            "items": items,
                            "track_paths": track_paths,
                            "tracks": starred_tracks_out,
                            "albums": al_res["albums"],
                        },
                    )
                    return

                if path == "/api/meta":
                    self._send_json(200, cache.get_meta(conn))
                    return
                if path == "/api/search":
                    q_val = (qs.get("q", [""])[0] or "").strip()
                    lim = min(20, max(3, int(qs.get("limit", ["8"])[0] or 8)))
                    self._send_json(200, _query_global_search(conn, q_val, lim, cache, user=user))
                    return
                if path == "/api/albums/index":
                    base = cache.get_albums_base(conn)
                    counts_map: Dict[str, int] = {}
                    for rec in base:
                        l_key = rec["letter"]
                        counts_map[l_key] = counts_map.get(l_key, 0) + 1
                    letters_order = sorted(k for k in counts_map.keys() if k != "#")
                    if "#" in counts_map:
                        letters_order.append("#")
                    self._send_json(
                        200,
                        {
                            "total": len(base),
                            "groups": [{"letter": l, "count": counts_map[l]} for l in letters_order],
                        },
                    )
                    return
                if path == "/api/albums":
                    self._send_json(
                        200,
                        _query_albums(conn, qs, user=user, cached_base=cache.get_albums_base(conn)),
                    )
                    return
                if path == "/api/album":
                    art = (qs.get("artist", [""])[0] or "").strip()
                    alb = (qs.get("album", [""])[0] or "").strip()
                    det = _query_album_detail(conn, art, alb, user=user)
                    if not det:
                        self._send_json(404, {"error": "Album introuvable"})
                        return
                    self._send_json(200, det)
                    return
                if path == "/api/artists/index":
                    base = cache.get_artists_base(conn)
                    groups_map: Dict[str, List[Dict[str, Any]]] = {}
                    for rec in base:
                        d = rec["data"]
                        letter = rec["letter"]
                        groups_map.setdefault(letter, []).append(
                            {
                                "artist": d["artist"],
                                "album_count": d["album_count"],
                                "track_count": d["track_count"],
                                "cover_path": d.get("cover_path") or "",
                            }
                        )
                    letters_order = sorted(k for k in groups_map.keys() if k != "#")
                    if "#" in groups_map:
                        letters_order.append("#")
                    self._send_json(
                        200,
                        {
                            "total": len(base),
                            "groups": [{"letter": l, "artists": groups_map[l]} for l in letters_order],
                        },
                    )
                    return
                if path == "/api/artists":
                    self._send_json(
                        200,
                        _query_artists(conn, qs, user=user, cached_base=cache.get_artists_base(conn)),
                    )
                    return
                if path == "/api/artist":
                    art = (qs.get("artist", [""])[0] or "").strip()
                    det = _query_artist_detail(conn, art, user=user)
                    if not det:
                        self._send_json(404, {"error": "Artiste introuvable"})
                        return
                    self._send_json(200, det)
                    return

                if path == "/api/admin/plays":
                    if not self._require_admin_or_solo(conn):
                        return
                    uname_f = (qs.get("user", [""])[0] or "").strip()
                    q_f = (qs.get("q", [""])[0] or "").strip()
                    pg = int(qs.get("page", ["1"])[0] or 1)
                    pp = int(qs.get("per_page", ["50"])[0] or 50)
                    res = query_play_logs(conn, username=uname_f, q=q_f, page=pg, per_page=pp)
                    all_u = [u.username for u in list_users(conn)]
                    self._send_json(
                        200,
                        {
                            "total": res["total"],
                            "page": res["page"],
                            "per_page": res["per_page"],
                            "pages": res["pages"],
                            "per_user": res["per_user"],
                            "users": all_u,
                            "entries": [
                                {
                                    "id": e["id"],
                                    "played_at": e["played_at"],
                                    "username": e["username"],
                                    "display_name": e["display_name"],
                                    "client": e["client"],
                                    "track": _track_to_dict(e["track"]),
                                }
                                for e in res["entries"]
                            ],
                        },
                    )
                    return

                if path == "/api/scan/status":
                    self._send_json(200, scanner.status())
                    return

                if path == "/api/admin/audit":
                    if not self._require_admin_or_solo(conn):
                        return
                    self._send_json(200, _run_library_audit(conn, cache))
                    return

                if path == "/api/activity":
                    period = (qs.get("period", ["all"])[0] or "all").strip().lower()
                    uname_f = (qs.get("user", [""])[0] or "").strip()
                    q_f = (qs.get("q", [""])[0] or "").strip()
                    pg = int(qs.get("page", ["1"])[0] or 1)
                    pp = int(qs.get("per_page", ["50"])[0] or 50)
                    act = get_community_activity(
                        conn,
                        period=period,
                        username=uname_f,
                        q=q_f,
                        page=pg,
                        per_page=pp,
                    )
                    self._send_json(
                        200,
                        {
                            "period": act["period"],
                            "summary": {
                                **{k: v for k, v in act["summary"].items() if k != "top_tracks"},
                                "top_tracks": [
                                    {**_track_to_dict(t["track"]), "plays": t["plays"], "listeners": t["listeners"]}
                                    for t in act["summary"]["top_tracks"]
                                ],
                            },
                            "users_stats": [
                                {
                                    **{k: v for k, v in u.items() if k != "last_track"},
                                    "last_track": _track_to_dict(u["last_track"]) if u["last_track"] else None,
                                }
                                for u in act["users_stats"]
                            ],
                            "users": act["users"],
                            "total": act["total"],
                            "page": act["page"],
                            "per_page": act["per_page"],
                            "pages": act["pages"],
                            "entries": [
                                {
                                    "id": e["id"],
                                    "played_at": e["played_at"],
                                    "username": e["username"],
                                    "display_name": e["display_name"],
                                    "client": e["client"],
                                    "track": _track_to_dict(e["track"]),
                                }
                                for e in act["entries"]
                            ],
                        },
                    )
                    return

                if path == "/api/stats/personal":
                    period = (qs.get("period", ["all"])[0] or "all").strip().lower()
                    target_uname = (qs.get("user", [""])[0] or "").strip()
                    target_uid = user.id if user else None
                    target_label = (user.display_name or user.username) if user else "Bibliothèque locale"
                    resolved_uname = user.username if user else "local"
                    if target_uname:
                        if target_uname.lower() == "local":
                            target_uid = None
                            target_label = "Bibliothèque locale"
                            resolved_uname = "local"
                        else:
                            tu = get_user_by_username(conn, target_uname)
                            if not tu:
                                self._send_json(404, {"error": "Utilisateur introuvable"})
                                return
                            target_uid = tu.id
                            target_label = tu.display_name or tu.username
                            resolved_uname = tu.username
                    st = get_personal_stats(conn, user_id=target_uid, period=period)
                    st["user"] = {"username": resolved_uname, "display_name": target_label}
                    st["top_tracks"] = [
                        {**_track_to_dict(tr), "plays": cnt}
                        for tr, cnt in st.get("top_tracks", [])
                    ]
                    self._send_json(200, st)
                    return

                if path == "/api/quick-mix":
                    kind = (qs.get("kind", [""])[0] or "").strip().lower()
                    cnt = int(qs.get("count", ["25"])[0] or 25)
                    res = _query_quick_mix(conn, kind, count=cnt, user=user, analyzed_tracks=cache.get_analyzed_tracks(conn))
                    self._send_json(400 if "error" in res else 200, res)
                    return

                if path == "/api/lyrics":
                    track_path = qs.get("path", [""])[0] or ""
                    if not track_path:
                        self._send_json(400, {"error": "Paramètre path requis"})
                        return
                    row = conn.execute("SELECT * FROM tracks WHERE path = ?", (track_path,)).fetchone()
                    if not row:
                        self._send_json(404, {"error": "Titre introuvable"})
                        return
                    refresh = (qs.get("refresh", ["0"])[0] or "0") == "1"
                    self._send_json(200, _fetch_lyrics(conn, _row_to_track(row), refresh=refresh))
                    return

                if path == "/api/random-album":
                    g_f = (qs.get("genre", [""])[0] or "").strip()
                    dec_raw = (qs.get("decade", [""])[0] or "").strip()
                    dec_i = int(dec_raw) if dec_raw.isdigit() else None
                    unp = (qs.get("unplayed", ["0"])[0] or "0") == "1"
                    alb_res = query_random_album(
                        conn, cache.get_albums_base(conn), genre=g_f, decade=dec_i, unplayed=unp, user=user
                    )
                    if not alb_res:
                        self._send_json(404, {"error": "Aucun album ne correspond à ces filtres."})
                        return
                    self._send_json(200, alb_res)
                    return

                if path == "/api/time-machine":
                    yr_raw = (qs.get("year", [""])[0] or "").strip()
                    yr_i = int(yr_raw) if yr_raw.isdigit() else None
                    self._send_json(200, query_time_machine(conn, cache.get_albums_base(conn), year=yr_i, user=user))
                    return

                if path == "/api/blend/users":
                    all_u = [u for u in list_users(conn) if u.is_active and (user is None or u.id != user.id)]
                    self._send_json(
                        200,
                        {
                            "users": [
                                {"id": u.id, "username": u.username, "display_name": u.display_name or u.username}
                                for u in all_u
                            ]
                        },
                    )
                    return

                if path == "/api/blend":
                    if user is None:
                        self._send_json(400, {"error": "Le Mix Duo nécessite le mode multi-utilisateurs."})
                        return
                    oid_raw = (qs.get("other_user_id", [""])[0] or "").strip()
                    if not oid_raw.isdigit():
                        self._send_json(400, {"error": "Paramètre other_user_id requis."})
                        return
                    other_u = get_user_by_id(conn, int(oid_raw))
                    if not other_u or not other_u.is_active:
                        self._send_json(404, {"error": "Utilisateur introuvable."})
                        return
                    self._send_json(
                        200,
                        query_blend(conn, me=user, other=other_u, analyzed_tracks=cache.get_analyzed_tracks(conn)),
                    )
                    return

                if path == "/api/recommendations":
                    recs = list_recommendations(conn, viewer_user_id=user.id if user else None, limit=100)
                    for rec in recs:
                        rec["can_delete"] = (user is None) or (user.role == "admin") or (rec["user_id"] == user.id)
                    self._send_json(200, {"recommendations": recs})
                    return

                if path == "/api/shares":
                    is_adm = (user is None) or (user.role == "admin")
                    links = list_share_links(conn, created_by=user.id if user else None, is_admin=is_adm)
                    self._send_json(200, {"shares": links})
                    return

                if path == "/api/alexa/remote":
                    target_name = (os.environ.get("SMARTPL_ALEXA_USER") or "Pat").strip().lower()
                    can_ctrl = (
                        (user is None)
                        or (user.role == "admin")
                        or (user.username.strip().lower() == target_name)
                    )
                    if not can_ctrl:
                        self._send_json(200, {"can_control": False, "staged": None, "active_devices": [], "speakers": []})
                        return
                    rstate = alexa.get_remote_state()
                    speakers = list_alexa_speakers(conn)
                    self._send_json(
                        200,
                        {
                            "can_control": True,
                            "staged": rstate["staged"],
                            "active_devices": rstate["active_devices"],
                            "speakers": speakers,
                        },
                    )
                    return

                m_room_quiz = re.match(r"^/api/rooms/([A-Za-z0-9_-]{2,40})/quiz$", path)
                if m_room_quiz:
                    qid = quiz_mgr.get_room_quiz_id(m_room_quiz.group(1))
                    snap = quiz_mgr.get_quiz(qid, user=user) if qid else None
                    self._send_json(200, {"quiz": snap})
                    return

                m_quiz_audio = re.match(r"^/api/quiz/([A-Za-z0-9_-]{4,24})/audio/(\d+)$", path)
                if m_quiz_audio:
                    qid = m_quiz_audio.group(1)
                    ridx = int(m_quiz_audio.group(2))
                    fpath = quiz_mgr.get_round_audio_path(qid, ridx)
                    if not fpath or not os.path.isfile(fpath):
                        self._send_json(404, {"error": "Extrait audio indisponible."})
                        return
                    self._stream_audio_file(fpath)
                    return

                m_quiz_get = re.match(r"^/api/quiz/([A-Za-z0-9_-]{4,24})$", path)
                if m_quiz_get:
                    qid = m_quiz_get.group(1)
                    since_raw = qs.get("since_version", [""])[0]
                    since_v = int(since_raw) if since_raw.isdigit() else None
                    try:
                        wait_s = min(12.0, max(0.0, float(qs.get("wait", ["0"])[0] or 0.0)))
                    except ValueError:
                        wait_s = 0.0
                    conn.close()
                    snap = quiz_mgr.get_quiz(qid, user=user, since_version=since_v, wait_sec=wait_s)
                    if not snap:
                        self._send_json(404, {"error": "Partie de Blind Test introuvable."})
                        return
                    self._send_json(200, snap)
                    return

                if path == "/api/rooms":
                    self._send_json(200, rooms.list_rooms(user))
                    return

                m_room_get = re.match(r"^/api/rooms/([A-Za-z0-9_-]{2,40})$", path)
                if m_room_get:
                    rid = m_room_get.group(1)
                    since_raw = qs.get("since_version", [""])[0]
                    since_v = int(since_raw) if since_raw.isdigit() else None
                    try:
                        wait_s = min(15.0, max(0.0, float(qs.get("wait", ["0"])[0] or 0.0)))
                    except ValueError:
                        wait_s = 0.0
                    hb = (qs.get("heartbeat", ["0"])[0] or "0") == "1"
                    hp_raw = (qs.get("host_pos", [""])[0] or "").strip()
                    try:
                        host_pos = float(hp_raw) if hp_raw else None
                    except ValueError:
                        host_pos = None
                    conn.close()
                    snap = rooms.get_room(
                        rid, user=user, since_version=since_v, wait_sec=wait_s, heartbeat=hb, host_pos=host_pos
                    )
                    if not snap:
                        self._send_json(404, {"error": "Ce salon a été fermé ou n'existe plus.", "room_closed": True})
                        return
                    self._send_json(200, snap)
                    return

                if path == "/api/now-playing":
                    entries_out = []
                    for item in subsonic.catalog.snapshot_now_playing():
                        trow = conn.execute("SELECT * FROM tracks WHERE path = ?", (item["track_path"],)).fetchone()
                        if not trow:
                            continue
                        entries_out.append(
                            {
                                "username": item["username"],
                                "display_name": item["display_name"],
                                "client": item["client"],
                                "started_at": item["started_at"],
                                "seconds_ago": item["seconds_ago"],
                                "track": _track_to_dict(_row_to_track(trow)),
                            }
                        )
                    r_info = rooms.list_rooms(user)
                    self._send_json(
                        200,
                        {
                            "entries": entries_out,
                            "rooms": r_info["rooms"],
                            "my_personal_room_id": r_info["my_personal_room_id"],
                        },
                    )
                    return

                if path == "/api/recent":
                    lim = min(200, max(5, int(qs.get("limit", ["50"])[0] or 50)))
                    recent = get_recent_plays(conn, user_id=user.id if user else None, limit=lim)
                    out = []
                    for tr, ts in recent:
                        d = _track_to_dict(tr)
                        d["played_at"] = ts
                        out.append(d)
                    self._send_json(200, {"tracks": out})
                    return

                if path == "/api/overview":
                    self._send_json(200, _build_overview(conn, library_dir, db_path))
                    return
                if path == "/api/scatter":
                    self._send_json(200, _query_scatter(conn, qs))
                    return
                if path == "/api/tracks":
                    self._send_json(200, _query_tracks(conn, qs, user=user))
                    return
                if path == "/api/similar":
                    res = _query_similar(conn, qs, analyzed_tracks=cache.get_analyzed_tracks(conn))
                    self._send_json(400 if "error" in res else 200, res)
                    return
                if path == "/api/audio":
                    track_path = qs.get("path", [""])[0] or ""
                    if not track_path:
                        self._send_json(400, {"error": "Paramètre path requis"})
                        return
                    row = conn.execute("SELECT path FROM tracks WHERE path = ?", (track_path,)).fetchone()
                    if not row or not os.path.isfile(track_path):
                        self._send_json(404, {"error": "Fichier audio introuvable"})
                        return
                    self._stream_audio_file(track_path)
                    return
                if path == "/api/cover":
                    track_path = qs.get("path", [""])[0] or ""
                    if not track_path:
                        self._send_json(400, {"error": "Paramètre path requis"})
                        return
                    row = conn.execute("SELECT path FROM tracks WHERE path = ?", (track_path,)).fetchone()
                    if not row or not os.path.isfile(track_path):
                        self._send_json(404, {"error": "Pochette introuvable"})
                        return
                    size_raw = (qs.get("size", [""])[0] or "").strip()
                    req_size = int(size_raw) if size_raw.isdigit() else None
                    loaded = cache.get_cover(track_path, req_size)
                    if not loaded:
                        self._send_json(404, {"error": "Aucune pochette disponible"})
                        return
                    mime, img_bytes, etag = loaded
                    inm = (self.headers.get("If-None-Match") or "").strip()
                    if inm and inm == etag:
                        self.send_response(304)
                        self.send_header("ETag", etag)
                        self.send_header("Cache-Control", "public, max-age=86400")
                        self.end_headers()
                        return
                    self._send_bytes(200, mime, img_bytes, {"Cache-Control": "public, max-age=86400", "ETag": etag})
                    return
                if path == "/api/playlists":
                    pls = list_playlists(
                        conn,
                        user_id=user.id if user else None,
                        is_admin=(user.role == "admin") if user else True,
                    )
                    self._send_json(
                        200,
                        {
                            "playlists": [
                                {
                                    "id": p.id,
                                    "name": p.name,
                                    "kind": p.kind,
                                    "order_mode": p.order_mode,
                                    "track_count": p.track_count,
                                    "analyzed_count": p.analyzed_count,
                                    "total_duration": round(p.total_duration, 1),
                                    "total_size": p.total_size,
                                    "avg_bpm": p.avg_bpm,
                                    "avg_energy": p.avg_energy,
                                    "owner_id": p.owner_id,
                                    "owner_name": p.owner_name,
                                    "is_public": p.is_public,
                                    "is_smart": p.is_smart,
                                    "is_collaborative": p.is_collaborative,
                                    "can_edit": self._can_edit_playlist(p, user),
                                    "can_add": self._can_add_to_playlist(p, user),
                                    "updated_at": p.updated_at,
                                }
                                for p in pls
                            ]
                        },
                    )
                    return

                if path == "/api/download/track":
                    track_path = qs.get("path", [""])[0] or ""
                    if not track_path:
                        self._send_json(400, {"error": "Paramètre path requis"})
                        return
                    row = conn.execute("SELECT * FROM tracks WHERE path = ?", (track_path,)).fetchone()
                    if not row or not os.path.isfile(track_path):
                        self._send_json(404, {"error": "Fichier audio introuvable"})
                        return
                    tr_obj = _row_to_track(row)
                    self._stream_audio_file(
                        track_path,
                        as_attachment=True,
                        download_name=_track_download_name(tr_obj),
                    )
                    return

                if path == "/api/download/album":
                    art = (qs.get("artist", [""])[0] or "").strip()
                    alb = (qs.get("album", [""])[0] or "").strip()
                    if not art or not alb:
                        self._send_json(400, {"error": "Paramètres artist et album requis"})
                        return
                    rows = conn.execute(
                        """
                        SELECT * FROM tracks
                        WHERE (CASE WHEN artist = '' THEN 'Artiste inconnu' ELSE artist END) = ?
                          AND (CASE WHEN album = '' THEN 'Album inconnu' ELSE album END) = ?
                        """,
                        (art, alb),
                    ).fetchall()
                    if not rows:
                        self._send_json(404, {"error": "Album introuvable"})
                        return
                    tracks = [_row_to_track(r) for r in rows]
                    tracks.sort(
                        key=lambda t: (_guess_track_number(t.path) or 9999, normalize_search(os.path.basename(t.path)))
                    )
                    existing = [t for t in tracks if os.path.isfile(t.path)]
                    if not existing:
                        self._send_json(404, {"error": "Aucun fichier audio disponible pour cet album"})
                        return
                    folder = _sanitize_filename(f"{art} - {alb}", fallback="album")
                    width = 3 if len(existing) >= 100 else 2
                    seen_names: set[str] = set()
                    entries: List[Tuple[str, str]] = []
                    for idx, t in enumerate(existing, 1):
                        ext = os.path.splitext(t.path)[1] or ".mp3"
                        num = _guess_track_number(t.path) or idx
                        stem = _sanitize_filename(
                            t.title or os.path.splitext(os.path.basename(t.path))[0],
                            fallback=f"track_{idx}",
                        )
                        fname = f"{num:0{width}d} - {stem}{ext}"
                        entries.append((t.path, _unique_arcname(folder, fname, seen_names)))
                    extras: List[Tuple[str, bytes]] = []
                    cov = _extract_cover_art(existing[0].path) or _find_folder_cover(existing[0].path)
                    if cov:
                        c_mime, c_bytes = cov
                        c_ext = ".png" if "png" in c_mime else (".webp" if "webp" in c_mime else ".jpg")
                        extras.append((f"{folder}/cover{c_ext}", c_bytes))
                    self._stream_zip_download(f"{folder}.zip", entries, extra_entries=extras)
                    return

                m_m3u = re.match(r"^/api/playlists/(\d+)/m3u8$", path)
                if m_m3u:
                    pid = int(m_m3u.group(1))
                    pl, static_tracks = get_playlist(conn, pid)
                    if not pl:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if not self._can_view_playlist(pl, user):
                        self._send_json(403, {"error": "Accès refusé à cette playlist privée."})
                        return
                    tracks = _resolve_playlist_tracks(conn, pl, static_tracks, user=user, analyzed_tracks=cache.get_analyzed_tracks(conn))
                    rel = (qs.get("relative", ["0"])[0] or "0") == "1"
                    sibling_pl = os.path.join(os.path.dirname(os.path.abspath(library_dir.rstrip("/"))), "playlists")
                    pl_base = sibling_pl if os.path.isdir(sibling_pl) else os.path.join(library_dir, "playlists")
                    base = pl_base if rel else None
                    m3u_txt = _render_m3u8_text(tracks, base_dir=base).encode("utf-8")
                    safe_fn = _sanitize_filename(pl.name, fallback=f"playlist_{pid}")
                    self._send_bytes(
                        200,
                        "audio/x-mpegurl; charset=utf-8",
                        m3u_txt,
                        {"Content-Disposition": _content_disposition_attachment(f"{safe_fn}.m3u8")},
                    )
                    return

                m_pl_dl = re.match(r"^/api/playlists/(\d+)/download$", path)
                if m_pl_dl:
                    pid = int(m_pl_dl.group(1))
                    pl, static_tracks = get_playlist(conn, pid)
                    if not pl:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if not self._can_view_playlist(pl, user):
                        self._send_json(403, {"error": "Accès refusé à cette playlist privée."})
                        return
                    tracks = _resolve_playlist_tracks(conn, pl, static_tracks, user=user, analyzed_tracks=cache.get_analyzed_tracks(conn))
                    existing = [t for t in tracks if os.path.isfile(t.path)]
                    if not existing:
                        self._send_json(404, {"error": "Aucun fichier audio disponible dans cette playlist"})
                        return
                    folder = _sanitize_filename(pl.name, fallback=f"playlist_{pid}")
                    width = 3 if len(existing) >= 100 else 2
                    seen_names: set[str] = set()
                    entries: List[Tuple[str, str]] = []
                    m3u_lines = ["#EXTM3U"]
                    for idx, t in enumerate(existing, 1):
                        ext = os.path.splitext(t.path)[1] or ".mp3"
                        lbl = (
                            f"{t.artist} - {t.title}"
                            if (t.artist and t.title)
                            else (t.title or os.path.splitext(os.path.basename(t.path))[0])
                        )
                        fname = f"{idx:0{width}d} - {_sanitize_filename(lbl, fallback=f'track_{idx}')}{ext}"
                        arcname = _unique_arcname(folder, fname, seen_names)
                        rel_name = arcname.split("/", 1)[1] if "/" in arcname else arcname
                        entries.append((t.path, arcname))
                        dur = int(round(t.duration)) if t.duration and t.duration > 0 else -1
                        m3u_lines.append(f"#EXTINF:{dur},{lbl}")
                        m3u_lines.append(rel_name)
                    m3u_bytes = ("\n".join(m3u_lines) + "\n").encode("utf-8")
                    self._stream_zip_download(
                        f"{folder}.zip",
                        entries,
                        extra_entries=[(f"{folder}/{folder}.m3u8", m3u_bytes)],
                    )
                    return

                m_pl = re.match(r"^/api/playlists/(\d+)$", path)
                if m_pl:
                    pid = int(m_pl.group(1))
                    pl_obj, _ = get_playlist(conn, pid)
                    if not pl_obj:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if not self._can_view_playlist(pl_obj, user):
                        self._send_json(403, {"error": "Accès refusé à cette playlist privée."})
                        return
                    detail = _build_playlist_detail(conn, pid, user=user, analyzed_tracks=cache.get_analyzed_tracks(conn))
                    if not detail:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    detail["playlist"]["can_edit"] = self._can_edit_playlist(pl_obj, user)
                    detail["playlist"]["can_add"] = self._can_add_to_playlist(pl_obj, user)
                    self._send_json(200, detail)
                    return

                if path == "/api/app/version":
                    self._send_json(200, _get_android_app_meta())
                    return

                if path == "/api/app/apk":
                    meta = _get_android_app_meta()
                    if not meta.get("available") or not os.path.isfile(apk_file_path):
                        self._send_json(404, {"error": "Aucune application Android publiée pour le moment."})
                        return
                    ver_lbl = _sanitize_filename(meta.get("version_name") or "android", fallback="android")
                    self._stream_audio_file(
                        apk_file_path,
                        as_attachment=True,
                        download_name=f"zikPR-{ver_lbl}.apk",
                        content_type="application/vnd.android.package-archive",
                    )
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Route introuvable"})
            finally:
                conn.close()

        def do_HEAD(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            m_alexa_media = re.match(r"^/api/alexa/(audio|cover)/([A-Za-z0-9_-]{8,64})$", parsed.path)
            if m_alexa_media:
                kind, mtok = m_alexa_media.group(1), m_alexa_media.group(2)
                fpath = alexa.resolve_media_token(mtok)
                if not fpath or not os.path.isfile(fpath):
                    self.send_response(404)
                    self.end_headers()
                    return
                if kind == "audio":
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/mpeg")
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Length", str(os.path.getsize(fpath)))
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.end_headers()
                return
            self.send_response(405)
            self.end_headers()

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/api/alexa":
                length = int(self.headers.get("Content-Length", "0") or 0)
                if length <= 0 or length > 2_000_000:
                    self._send_json(400, {"error": "Corps Alexa invalide."})
                    return
                raw_body = self.rfile.read(length)
                try:
                    alexa_body = json.loads(raw_body.decode("utf-8"))
                    if not isinstance(alexa_body, dict):
                        raise ValueError("JSON objet requis")
                except Exception:
                    self._send_json(400, {"error": "JSON Alexa invalide."})
                    return
                ok_sig, err_sig = alexa.verifier.verify(self.headers, raw_body, alexa_body)
                if not ok_sig:
                    print(f"[ALEXA] Refus 400 : {err_sig}", flush=True)
                    self._send_json(400, {"error": err_sig or "Signature Alexa invalide."})
                    return
                req_obj = alexa_body.get("request") or {}
                req_label = req_obj.get("type") or "?"
                if req_label == "IntentRequest":
                    req_label = f"Intent:{(req_obj.get('intent') or {}).get('name', '?')}"
                print(f"[ALEXA] Requête OK : {req_label}", flush=True)
                conn = open_db(db_path)
                try:
                    resp_payload = alexa.handle_request(
                        conn=conn,
                        body=alexa_body,
                        base_url=self._public_base_url(),
                        cache=cache,
                        subsonic=subsonic,
                        rooms=rooms,
                        resolve_playlist_fn=lambda c, pl, st, user=None: _resolve_playlist_tracks(
                            c, pl, st, user=user, analyzed_tracks=cache.get_analyzed_tracks(c)
                        ),
                        quick_mix_fn=_query_quick_mix,
                        track_to_dict_fn=_track_to_dict,
                    )
                    self._send_json(200, resp_payload)
                finally:
                    conn.close()
                return

            if path.startswith("/rest/"):
                qs = urllib.parse.parse_qs(parsed.query)
                self._handle_subsonic(path, qs, is_post=True)
                return

            conn = open_db(db_path)
            try:
                if path == "/api/auth/logout":
                    tok = self._get_session_token()
                    if tok:
                        delete_session(conn, tok)
                    self._send_json(200, {"ok": True}, {"Set-Cookie": self._session_cookie_header("", clear=True)})
                    return

                if path == "/api/admin/app/apk":
                    if not self._require_admin_or_solo(conn):
                        return
                    length = int(self.headers.get("Content-Length", "0") or 0)
                    if length <= 0 or length > 120 * 1024 * 1024:
                        self._send_json(400, {"error": "Taille de fichier APK invalide (max 120 Mo)."})
                        return
                    raw_apk = self.rfile.read(length)
                    qs_p = urllib.parse.parse_qs(parsed.query)
                    vcode_raw = (qs_p.get("version_code", [""])[0] or self.headers.get("X-Version-Code") or "").strip()
                    vname_raw = (qs_p.get("version_name", [""])[0] or self.headers.get("X-Version-Name") or "").strip()
                    notes_raw = (qs_p.get("notes", [""])[0] or self.headers.get("X-Release-Notes") or "").strip()
                    vcode_int = int(vcode_raw) if vcode_raw.isdigit() else None
                    try:
                        saved_meta = _save_android_app_apk(raw_apk, vcode_int, vname_raw, notes_raw)
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    self._send_json(200, {"ok": True, **saved_meta})
                    return

                body = self._read_json_body()
                if body is None:
                    self._send_json(400, {"error": "Corps JSON invalide"})
                    return

                if path == "/api/auth/login":
                    username = str(body.get("username") or "").strip()
                    password = str(body.get("password") or "")
                    user_ok = authenticate_web(conn, username, password)
                    if not user_ok:
                        self._send_json(401, {"error": "Nom d'utilisateur ou mot de passe incorrect."})
                        return
                    ua = self.headers.get("User-Agent") or ""
                    tok = create_session(conn, user_ok.id, user_agent=ua)
                    self._send_json(
                        200,
                        {
                            "user": user_ok.to_dict(),
                            "token": tok,
                            "can_personal_broadcast": is_personal_broadcast_allowed(user_ok),
                            "auto_broadcast": is_personal_broadcast_allowed(user_ok),
                        },
                        {"Set-Cookie": self._session_cookie_header(tok, clear=False)},
                    )
                    return

                ok, user = self._require_auth(conn)
                if not ok:
                    return

                if path == "/api/auth/password":
                    if user is None:
                        self._send_json(400, {"error": "Aucun compte connecté."})
                        return
                    cur_pw = str(body.get("current_password") or "")
                    new_pw = str(body.get("new_password") or "")
                    row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user.id,)).fetchone()
                    if not row or not verify_password(cur_pw, row["password_hash"]):
                        self._send_json(403, {"error": "Mot de passe actuel incorrect."})
                        return
                    try:
                        set_user_password(conn, db_path, user.id, new_pw, invalidate_sessions=True)
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    tok = create_session(conn, user.id, user_agent=self.headers.get("User-Agent") or "")
                    self._send_json(
                        200,
                        {"ok": True},
                        {"Set-Cookie": self._session_cookie_header(tok, clear=False)},
                    )
                    return

                if path == "/api/users":
                    if not self._require_admin(conn):
                        return
                    try:
                        created = create_user(
                            conn,
                            db_path,
                            username=str(body.get("username") or ""),
                            password=str(body.get("password") or ""),
                            role=str(body.get("role") or "user"),
                            display_name=str(body.get("display_name") or ""),
                        )
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    self._send_json(201, {"user": created.to_dict()})
                    return

                m_upw = re.match(r"^/api/users/(\d+)/password$", path)
                if m_upw:
                    if not self._require_admin(conn):
                        return
                    uid = int(m_upw.group(1))
                    try:
                        updated = set_user_password(conn, db_path, uid, str(body.get("password") or ""))
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    self._send_json(200, {"user": updated.to_dict()})
                    return

                m_urole = re.match(r"^/api/users/(\d+)/role$", path)
                if m_urole:
                    admin_u = self._require_admin(conn)
                    if not admin_u:
                        return
                    uid = int(m_urole.group(1))
                    new_role = str(body.get("role") or "").strip().lower()
                    target = get_user_by_id(conn, uid)
                    if not target:
                        self._send_json(404, {"error": "Utilisateur introuvable."})
                        return
                    if target.role == "admin" and new_role != "admin":
                        admins = [u for u in list_users(conn) if u.role == "admin" and u.is_active]
                        if len(admins) <= 1:
                            self._send_json(400, {"error": "Impossible de retirer le rôle admin au dernier administrateur actif."})
                            return
                    try:
                        updated = set_user_role(conn, uid, new_role)
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    self._send_json(200, {"user": updated.to_dict()})
                    return

                m_uact = re.match(r"^/api/users/(\d+)/active$", path)
                if m_uact:
                    admin_u = self._require_admin(conn)
                    if not admin_u:
                        return
                    uid = int(m_uact.group(1))
                    active = bool(body.get("is_active", True))
                    if uid == admin_u.id and not active:
                        self._send_json(400, {"error": "Impossible de désactiver votre propre compte."})
                        return
                    try:
                        updated = set_user_active(conn, uid, active)
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    self._send_json(200, {"user": updated.to_dict()})
                    return

                if path == "/api/star":
                    if user is None:
                        self._send_json(400, {"error": "Créez au moins un utilisateur pour utiliser les favoris personnels."})
                        return
                    item_type = str(body.get("item_type") or "track").strip()
                    item_key = str(body.get("item_key") or "").strip()
                    if not item_key:
                        self._send_json(400, {"error": "item_key requis."})
                        return
                    try:
                        star_item(conn, user.id, item_type, item_key)
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    self._send_json(200, {"starred": True, "item_type": item_type, "item_key": item_key})
                    return

                if path == "/api/scan/start":
                    if not self._require_admin_or_solo(conn):
                        return
                    tags_only = bool(body.get("tags_only", True))
                    started, st = scanner.start(tags_only=tags_only)
                    self._send_json(202 if started else 200, {"started": started, **st})
                    return

                if path == "/api/journey":
                    sp = str(body.get("start_path") or "").strip()
                    ep = str(body.get("end_path") or "").strip()
                    if not sp or not ep:
                        self._send_json(400, {"error": "Choisissez un morceau de départ (A) et un morceau d'arrivée (B)."})
                        return
                    analyzed = cache.get_analyzed_tracks(conn)
                    by_p = {t.path: t for t in analyzed}
                    tr_a = by_p.get(sp)
                    tr_b = by_p.get(ep)
                    if not tr_a or not tr_b:
                        self._send_json(400, {"error": "Les deux morceaux doivent être analysés acoustiquement."})
                        return
                    steps = int(body.get("steps") or 12)
                    max_art = int(body.get("max_per_artist") if body.get("max_per_artist") is not None else 1)
                    excl = get_playlist_track_paths(conn) if bool(body.get("exclude_used", False)) else None
                    pl = generate_journey_playlist(
                        analyzed, tr_a, tr_b, steps=steps, max_per_artist=max_art, exclude_paths=excl
                    )
                    tot_dur = sum(t.duration for t in pl)
                    tot_sz = sum(t.size for t in pl)
                    bpms = [t.bpm for t in pl if t.bpm > 0]
                    self._send_json(
                        200,
                        {
                            "kind": "journey",
                            "order_mode": "journey",
                            "params": {"start_path": sp, "end_path": ep, "steps": steps},
                            "summary": {
                                "count": len(pl),
                                "total_duration": round(tot_dur, 1),
                                "total_size": tot_sz,
                                "avg_bpm": round(sum(bpms) / len(bpms), 1) if bpms else 0.0,
                                "avg_energy": round(sum(t.energy for t in pl) / len(pl), 2) if pl else 0.0,
                            },
                            "tracks": [_track_to_dict(t) for t in pl],
                        },
                    )
                    return

                if path == "/api/recommendations":
                    itype = str(body.get("item_type") or "track").strip()
                    ikey = str(body.get("item_key") or "").strip()
                    note = str(body.get("note") or "").strip()
                    if not ikey:
                        self._send_json(400, {"error": "item_key requis."})
                        return
                    art = str(body.get("artist") or "").strip()
                    alb = str(body.get("album") or "").strip()
                    tit = str(body.get("title") or "").strip()
                    cov = str(body.get("cover_path") or "").strip()
                    if itype == "track":
                        r = conn.execute("SELECT * FROM tracks WHERE path = ?", (ikey,)).fetchone()
                        if not r:
                            self._send_json(404, {"error": "Morceau introuvable."})
                            return
                        art = art or r["artist"] or "Artiste inconnu"
                        alb = alb or r["album"] or ""
                        tit = tit or r["title"] or os.path.basename(ikey)
                        cov = cov or ikey
                    elif itype == "album":
                        if "|||" in ikey and (not art or not alb):
                            art, alb = ikey.split("|||", 1)
                        if not cov:
                            r = conn.execute(
                                "SELECT path FROM tracks WHERE (CASE WHEN artist='' THEN 'Artiste inconnu' ELSE artist END)=? AND (CASE WHEN album='' THEN 'Album inconnu' ELSE album END)=? LIMIT 1",
                                (art, alb),
                            ).fetchone()
                            if r:
                                cov = r["path"]
                        tit = tit or alb
                    try:
                        rec = create_recommendation(
                            conn,
                            user_id=user.id if user else None,
                            item_type=itype,
                            item_key=ikey,
                            artist=art,
                            album=alb,
                            title=tit,
                            cover_path=cov,
                            note=note,
                        )
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    rec["can_delete"] = True
                    self._send_json(200, {"recommendation": rec})
                    return

                m_rec_like = re.match(r"^/api/recommendations/(\d+)/like$", path)
                if m_rec_like:
                    if user is None:
                        self._send_json(400, {"error": "Connectez-vous pour aimer une pépite."})
                        return
                    try:
                        liked, cnt = toggle_recommendation_like(conn, int(m_rec_like.group(1)), user.id)
                    except KeyError as exc:
                        self._send_json(404, {"error": str(exc)})
                        return
                    self._send_json(200, {"liked": liked, "like_count": cnt})
                    return

                if path == "/api/shares":
                    itype = str(body.get("item_type") or "").strip()
                    ikey = str(body.get("item_key") or "").strip()
                    title = str(body.get("title") or "").strip()
                    exp_raw = body.get("expires_days", 7)
                    exp_days = float(exp_raw) if exp_raw not in (None, "") else 7.0
                    if itype == "playlist" and ikey.isdigit():
                        pl_obj, _ = get_playlist(conn, int(ikey))
                        if not pl_obj or not self._can_view_playlist(pl_obj, user):
                            self._send_json(404, {"error": "Playlist introuvable ou privée."})
                            return
                        title = title or pl_obj.name
                    elif itype == "track":
                        r = conn.execute("SELECT artist, title FROM tracks WHERE path = ?", (ikey,)).fetchone()
                        if not r:
                            self._send_json(404, {"error": "Morceau introuvable."})
                            return
                        title = title or f"{r['artist']} — {r['title']}"
                    elif itype == "album":
                        if "|||" not in ikey:
                            self._send_json(400, {"error": "Clé d'album invalide."})
                            return
                        a1, a2 = ikey.split("|||", 1)
                        title = title or f"{a1} — {a2}"
                    else:
                        self._send_json(400, {"error": "Type de partage invalide."})
                        return
                    sh = create_share_link(
                        conn,
                        item_type=itype,
                        item_key=ikey,
                        title=title,
                        created_by=user.id if user else None,
                        expires_days=exp_days if exp_days > 0 else None,
                    )
                    self._send_json(200, {"share": sh})
                    return

                if path == "/api/alexa/remote/send":
                    target_name = (os.environ.get("SMARTPL_ALEXA_USER") or "Pat").strip().lower()
                    can_ctrl = (
                        (user is None)
                        or (user.role == "admin")
                        or (user.username.strip().lower() == target_name)
                    )
                    if not can_ctrl:
                        self._send_json(403, {"error": "Seul l'administrateur ou le propriétaire Alexa peut piloter les enceintes Echo."})
                        return
                    sel_tracks: List[Track] = []
                    label = str(body.get("label") or "").strip()
                    auto_dj = bool(body.get("auto_dj", False))

                    raw_paths = body.get("paths")
                    if isinstance(raw_paths, list) and raw_paths:
                        clean_p = [str(p) for p in raw_paths[:200] if str(p).strip()]
                        if clean_p:
                            ph = ",".join("?" for _ in clean_p)
                            by_p = {
                                r["path"]: _row_to_track(r)
                                for r in conn.execute(f"SELECT * FROM tracks WHERE path IN ({ph})", tuple(clean_p)).fetchall()
                            }
                            sel_tracks = [by_p[p] for p in clean_p if p in by_p]
                    elif body.get("playlist_id") not in (None, ""):
                        pl_obj, static_trs = get_playlist(conn, int(body["playlist_id"]))
                        if not pl_obj or not self._can_view_playlist(pl_obj, user):
                            self._send_json(404, {"error": "Playlist introuvable ou privée."})
                            return
                        sel_tracks = _resolve_playlist_tracks(
                            conn, pl_obj, static_trs, user=user, analyzed_tracks=cache.get_analyzed_tracks(conn)
                        )
                        if not label:
                            label = f"la playlist {pl_obj.name}"
                    elif body.get("album"):
                        alb_q = str(body.get("album") or "").strip()
                        art_q = str(body.get("artist") or "").strip()
                        if art_q:
                            rows = conn.execute(
                                "SELECT * FROM tracks WHERE LOWER(album) = LOWER(?) AND LOWER(artist) = LOWER(?)",
                                (alb_q, art_q),
                            ).fetchall()
                            if not rows:
                                rows = conn.execute(
                                    "SELECT * FROM tracks WHERE LOWER(album) = LOWER(?)",
                                    (alb_q,),
                                ).fetchall()
                        else:
                            rows = conn.execute("SELECT * FROM tracks WHERE LOWER(album) = LOWER(?)", (alb_q,)).fetchall()
                        trs = [_row_to_track(r) for r in rows]
                        trs.sort(key=lambda t: (os.path.basename(t.path).lower(), t.title.lower()))
                        # Try numeric track prefix order when available
                        from .subsonic import _guess_track_number
                        trs.sort(key=lambda t: (_guess_track_number(t.path) or 9999, t.title.lower()))
                        sel_tracks = trs
                        if not label:
                            label = f"l'album {alb_q}" + (f" de {art_q}" if art_q else "")
                    elif body.get("artist"):
                        art_q = str(body.get("artist") or "").strip()
                        rows = conn.execute("SELECT * FROM tracks WHERE LOWER(artist) = LOWER(?)", (art_q,)).fetchall()
                        sel_tracks = [_row_to_track(r) for r in rows][:120]
                        auto_dj = True
                        if not label:
                            label = art_q

                    if not sel_tracks:
                        self._send_json(400, {"error": "Aucun morceau à envoyer vers Alexa."})
                        return

                    staged = alexa.stage_remote_queue(
                        sel_tracks,
                        label=label,
                        username=user.username if user else "local",
                        auto_dj=auto_dj,
                    )

                    resp_obj: Dict[str, Any] = {
                        "ok": True,
                        "staged": staged,
                        "webhook_triggered": False,
                        "webhook_ok": False,
                        "webhook_message": "",
                        "speaker_name": "",
                    }
                    sp_id = body.get("speaker_id")
                    if sp_id not in (None, "", 0, "0"):
                        sp = get_alexa_speaker(conn, int(sp_id))
                        if not sp:
                            resp_obj["webhook_message"] = "Enceinte introuvable."
                        else:
                            ok_wh, st_wh, msg_wh = alexa.trigger_speaker_webhook(sp)
                            resp_obj["webhook_triggered"] = True
                            resp_obj["webhook_ok"] = ok_wh
                            resp_obj["webhook_status"] = st_wh
                            resp_obj["webhook_message"] = msg_wh
                            resp_obj["speaker_name"] = sp["name"]
                            print(f"[ALEXA] Webhook '{sp['name']}' -> ok={ok_wh} ({msg_wh})", flush=True)
                    self._send_json(200, resp_obj)
                    return

                if path == "/api/alexa/speakers":
                    target_name = (os.environ.get("SMARTPL_ALEXA_USER") or "Pat").strip().lower()
                    can_ctrl = (
                        (user is None)
                        or (user.role == "admin")
                        or (user.username.strip().lower() == target_name)
                    )
                    if not can_ctrl:
                        self._send_json(403, {"error": "Accès réservé au propriétaire Alexa / administrateur."})
                        return
                    sp_name = str(body.get("name") or "").strip()
                    sp_url = str(body.get("webhook_url") or "").strip()
                    sp_method = str(body.get("method") or "GET").strip().upper()
                    sp_body = str(body.get("body_json") or "").strip()
                    sp_id_raw = body.get("id")
                    if not sp_name or not sp_url:
                        self._send_json(400, {"error": "Nom et URL de webhook requis."})
                        return
                    if not (sp_url.lower().startswith("http://") or sp_url.lower().startswith("https://")):
                        self._send_json(400, {"error": "L'URL doit commencer par http:// ou https://."})
                        return
                    sp = save_alexa_speaker(
                        conn,
                        name=sp_name,
                        webhook_url=sp_url,
                        method=sp_method,
                        body_json=sp_body,
                        speaker_id=int(sp_id_raw) if sp_id_raw not in (None, "") else None,
                    )
                    self._send_json(200, {"speaker": sp, "speakers": list_alexa_speakers(conn)})
                    return

                m_sp_test = re.match(r"^/api/alexa/speakers/(\d+)/test$", path)
                if m_sp_test:
                    target_name = (os.environ.get("SMARTPL_ALEXA_USER") or "Pat").strip().lower()
                    can_ctrl = (
                        (user is None)
                        or (user.role == "admin")
                        or (user.username.strip().lower() == target_name)
                    )
                    if not can_ctrl:
                        self._send_json(403, {"error": "Accès réservé au propriétaire Alexa / administrateur."})
                        return
                    sp = get_alexa_speaker(conn, int(m_sp_test.group(1)))
                    if not sp:
                        self._send_json(404, {"error": "Enceinte introuvable."})
                        return
                    ok_wh, st_wh, msg_wh = alexa.trigger_speaker_webhook(sp)
                    self._send_json(200, {"ok": ok_wh, "status": st_wh, "message": msg_wh, "speaker": sp["name"]})
                    return

                if path == "/api/quiz/start":
                    src = str(body.get("source") or "all").strip().lower()
                    room_id = str(body.get("room_id") or "").strip()
                    rounds_n = int(body.get("rounds") or 10)
                    clip_s = int(body.get("clip_sec") or 25)
                    genre_f = str(body.get("genre") or "").strip()
                    dec_raw = body.get("decade")
                    pl_id_raw = body.get("playlist_id")

                    cands: List[Track] = []
                    if src == "playlist" and pl_id_raw is not None and str(pl_id_raw).isdigit():
                        pl_obj, st_trs = get_playlist(conn, int(pl_id_raw))
                        if pl_obj and self._can_view_playlist(pl_obj, user):
                            cands = _resolve_playlist_tracks(
                                conn, pl_obj, st_trs, user=user, analyzed_tracks=cache.get_analyzed_tracks(conn)
                            )
                    elif src == "favorites" and user is not None:
                        rows = conn.execute(
                            """
                            SELECT t.* FROM user_stars us
                            JOIN tracks t ON t.path = us.item_key
                            WHERE us.user_id = ? AND us.item_type = 'track'
                            """,
                            (user.id,),
                        ).fetchall()
                        cands = [_row_to_track(r) for r in rows]
                    else:
                        where = ["artist != ''", "title != ''", "duration >= 20"]
                        args: List[Any] = []
                        if dec_raw not in (None, "") and str(dec_raw).isdigit():
                            d0 = int(dec_raw)
                            where.append("year IS NOT NULL AND year >= ? AND year < ?")
                            args.extend([d0, d0 + 10])
                        rows = conn.execute(
                            f"SELECT * FROM tracks WHERE {' AND '.join(where)} ORDER BY RANDOM() LIMIT 600",
                            tuple(args),
                        ).fetchall()
                        cands = [_row_to_track(r) for r in rows]
                        if genre_f:
                            gk = normalize_search(genre_f)
                            cands = [t for t in cands if gk in normalize_search(t.genre)]

                    code, payload = quiz_mgr.start_quiz(
                        user=user,
                        candidate_tracks=[_track_to_dict(t) for t in cands],
                        num_rounds=rounds_n,
                        clip_sec=clip_s,
                        room_id=room_id,
                    )
                    if code == 200 and room_id:
                        who = (user.display_name or user.username) if user else "Local"
                        rooms.post_chat(room_id, user=user, text=f"🎯 Blind Test lancé ({payload['total_rounds']} manches) — cliquez sur « Blind Test » pour jouer !")
                    self._send_json(code, payload)
                    return

                m_quiz_act = re.match(r"^/api/quiz/([A-Za-z0-9_-]{4,24})/(guess|next)$", path)
                if m_quiz_act:
                    qid, qact = m_quiz_act.group(1), m_quiz_act.group(2)
                    if qact == "guess":
                        code, payload = quiz_mgr.submit_guess(qid, user=user, guess_text=str(body.get("guess") or ""))
                    else:
                        code, payload = quiz_mgr.reveal_or_next(qid, user=user, action=str(body.get("action") or "next"))
                    self._send_json(code, payload)
                    return

                if path == "/api/rooms":
                    rname = str(body.get("name") or "").strip()
                    rmode = str(body.get("mode") or "dj").strip().lower()
                    tdicts = _resolve_track_dicts(conn, body.get("track_paths"))
                    idx = int(body.get("current_index") or 0)
                    pos = float(body.get("position") or 0.0)
                    playing = bool(body.get("is_playing", bool(tdicts)))
                    snap = rooms.create_room(
                        user=user,
                        name=rname,
                        mode=rmode,
                        tracks=tdicts,
                        current_index=idx,
                        position=pos,
                        is_playing=playing,
                        is_personal=False,
                    )
                    self._send_json(200, snap)
                    return

                if path == "/api/rooms/broadcast":
                    if not is_personal_broadcast_allowed(user):
                        self._send_json(403, {"error": "La diffusion personnelle automatique est réservée au compte Pat."})
                        return
                    rname = str(body.get("name") or "").strip()
                    tpaths = body.get("track_paths")
                    tdicts = _resolve_track_dicts(conn, tpaths) if tpaths is not None else None
                    idx = int(body.get("current_index") or 0)
                    pos = float(body.get("position") or 0.0)
                    playing = bool(body.get("is_playing", False))
                    snap = rooms.create_room(
                        user=user,
                        name=rname,
                        mode="broadcast",
                        tracks=tdicts,
                        current_index=idx,
                        position=pos,
                        is_playing=playing,
                        is_personal=True,
                    )
                    self._send_json(200, snap)
                    return

                m_room_act = re.match(r"^/api/rooms/([A-Za-z0-9_-]{2,40})/(join|leave|state|queue|settings|chat)$", path)
                if m_room_act:
                    rid, r_act = m_room_act.group(1), m_room_act.group(2)
                    if r_act == "join":
                        snap = rooms.join_room(rid, user=user)
                        if not snap:
                            self._send_json(404, {"error": "Salon introuvable ou fermé.", "room_closed": True})
                            return
                        self._send_json(200, snap)
                        return
                    if r_act == "leave":
                        close_if_host = bool(body.get("close_if_host", False))
                        code, payload = rooms.leave_room(rid, user=user, close_if_host=close_if_host)
                        self._send_json(code, payload)
                        return
                    if r_act == "state":
                        act = str(body.get("action") or "").strip()
                        tdicts = _resolve_track_dicts(conn, body.get("track_paths")) if "track_paths" in body else None
                        pos = float(body["position"]) if body.get("position") is not None else None
                        idx = int(body["index"]) if body.get("index") is not None else None
                        is_pl = bool(body["is_playing"]) if "is_playing" in body and body.get("is_playing") is not None else None
                        code, payload = rooms.control_playback(
                            rid, user=user, action=act, position=pos, index=idx, tracks=tdicts, is_playing=is_pl
                        )
                        self._send_json(code, payload)
                        return
                    if r_act == "queue":
                        act = str(body.get("action") or "add").strip()
                        tdicts = _resolve_track_dicts(conn, body.get("track_paths")) if "track_paths" in body else None
                        idx = int(body["index"]) if body.get("index") is not None else None
                        to_idx = int(body["to_index"]) if body.get("to_index") is not None else None
                        code, payload = rooms.modify_queue(
                            rid, user=user, action=act, tracks=tdicts, index=idx, to_index=to_idx
                        )
                        self._send_json(code, payload)
                        return
                    if r_act == "settings":
                        rname = body.get("name") if "name" in body else None
                        rmode = str(body["mode"]).strip().lower() if body.get("mode") is not None else None
                        code, payload = rooms.update_settings(rid, user=user, name=rname, mode=rmode)
                        self._send_json(code, payload)
                        return
                    if r_act == "chat":
                        txt = str(body.get("text") or "")
                        emo = str(body.get("emoji") or "")
                        code, payload = rooms.post_chat(rid, user=user, text=txt, emoji=emo)
                        self._send_json(code, payload)
                        return

                if path == "/api/now-playing/stop":
                    subsonic.catalog.clear_now_playing(user.id if user else 0)
                    self._send_json(200, {"ok": True})
                    return

                if path == "/api/play":
                    track_path = str(body.get("path") or "")
                    if not track_path:
                        self._send_json(400, {"error": "Paramètre path requis."})
                        return
                    row = conn.execute("SELECT * FROM tracks WHERE path = ?", (track_path,)).fetchone()
                    if not row:
                        self._send_json(404, {"error": "Titre introuvable."})
                        return
                    tr_obj = _row_to_track(row)
                    client_raw = str(body.get("client") or "").strip()
                    client_name = client_raw[:24] if client_raw else "Web"
                    if record_play(conn, track_path, user_id=user.id if user else None, client=client_name, dedupe_seconds=15.0):
                        log_play_event(user.username if user else "local", client_name, tr_obj)
                    subsonic.catalog.record_now_playing(user, tr_obj, client=client_name)
                    self._send_json(200, {"ok": True})
                    return

                if path == "/api/generate":
                    code, payload = _handle_generate(conn, body, analyzed_tracks=cache.get_analyzed_tracks(conn))
                    self._send_json(code, payload)
                    return

                if path == "/api/radio/next":
                    seed_path = str(body.get("path") or "")
                    excl = body.get("exclude_paths") or []
                    if not isinstance(excl, list):
                        excl = []
                    lim = int(body.get("limit") or 3)
                    res = _query_radio_next(
                        conn,
                        seed_path=seed_path,
                        exclude_paths=[str(p) for p in excl],
                        limit=lim,
                        analyzed_tracks=cache.get_analyzed_tracks(conn),
                    )
                    self._send_json(200, res)
                    return

                if path == "/api/playlists/smart":
                    name = str(body.get("name") or "").strip()
                    rules = body.get("rules") if isinstance(body.get("rules"), dict) else {}
                    if not name:
                        self._send_json(400, {"error": "Nom de playlist dynamique requis."})
                        return
                    existing_pl, _ = get_playlist(conn, name)
                    if existing_pl and not self._can_edit_playlist(existing_pl, user):
                        self._send_json(403, {"error": "Une playlist appartenant à un autre utilisateur porte déjà ce nom."})
                        return
                    is_pub_raw = body.get("is_public")
                    is_pub_val = True if is_pub_raw is None else bool(is_pub_raw)
                    order_mode = str(rules.get("order") or "flow")
                    preview_tracks = _evaluate_smart_playlist(conn, rules, user=user, analyzed_tracks=cache.get_analyzed_tracks(conn))
                    saved = save_playlist(
                        conn,
                        name=name,
                        tracks=[],
                        kind="smart",
                        params=rules,
                        order_mode=order_mode,
                        owner_id=user.id if user else None,
                        is_public=is_pub_val,
                        is_smart=True,
                        is_collaborative=False,
                    )
                    self._send_json(
                        200,
                        {
                            "id": saved.id,
                            "name": saved.name,
                            "is_smart": True,
                            "track_count": len(preview_tracks),
                            "is_public": saved.is_public,
                        },
                    )
                    return

                m_pl_collab = re.match(r"^/api/playlists/(\d+)/collaborative$", path)
                if m_pl_collab:
                    pid = int(m_pl_collab.group(1))
                    pl_obj, _ = get_playlist(conn, pid)
                    if not pl_obj:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if not self._can_edit_playlist(pl_obj, user):
                        self._send_json(403, {"error": "Seul le propriétaire ou un admin peut modifier cette playlist."})
                        return
                    if pl_obj.is_smart:
                        self._send_json(400, {"error": "Une playlist dynamique ne peut pas être collaborative."})
                        return
                    is_collab = bool(body.get("is_collaborative", True))
                    update_playlist_collaborative(conn, pid, is_collab)
                    self._send_json(200, {"id": pid, "is_collaborative": is_collab, "is_public": True if is_collab else pl_obj.is_public})
                    return

                m_pl_add = re.match(r"^/api/playlists/(\d+)/tracks/add$", path)
                if m_pl_add:
                    pid = int(m_pl_add.group(1))
                    pl_obj, _ = get_playlist(conn, pid)
                    if not pl_obj:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if pl_obj.is_smart:
                        self._send_json(400, {"error": "Impossible d'ajouter manuellement des titres dans une playlist dynamique."})
                        return
                    if not self._can_add_to_playlist(pl_obj, user):
                        self._send_json(403, {"error": "Vous n'avez pas la permission d'ajouter des titres à cette playlist."})
                        return
                    tpaths = body.get("track_paths") or []
                    if isinstance(tpaths, str):
                        tpaths = [tpaths]
                    if not isinstance(tpaths, list) or not tpaths:
                        self._send_json(400, {"error": "Liste track_paths requise."})
                        return
                    added = add_tracks_to_playlist(conn, pid, [str(p) for p in tpaths])
                    pl_after, _ = get_playlist(conn, pid)
                    self._send_json(
                        200,
                        {"id": pid, "added": added, "track_count": pl_after.track_count if pl_after else 0},
                    )
                    return

                m_pl_rem = re.match(r"^/api/playlists/(\d+)/tracks/remove$", path)
                if m_pl_rem:
                    pid = int(m_pl_rem.group(1))
                    pl_obj, _ = get_playlist(conn, pid)
                    if not pl_obj:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if not self._can_edit_playlist(pl_obj, user):
                        self._send_json(403, {"error": "Seul le propriétaire ou un admin peut modifier cette playlist."})
                        return
                    pos_raw = body.get("position")
                    if pos_raw is None:
                        self._send_json(400, {"error": "Paramètre position (1..N) requis."})
                        return
                    if not remove_track_from_playlist(conn, pid, int(pos_raw)):
                        self._send_json(404, {"error": "Position introuvable dans cette playlist."})
                        return
                    pl_after, _ = get_playlist(conn, pid)
                    self._send_json(
                        200,
                        {"id": pid, "removed": int(pos_raw), "track_count": pl_after.track_count if pl_after else 0},
                    )
                    return

                m_pl_ren = re.match(r"^/api/playlists/(\d+)/rename$", path)
                if m_pl_ren:
                    pid = int(m_pl_ren.group(1))
                    pl_obj, _ = get_playlist(conn, pid)
                    if not pl_obj:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if not self._can_edit_playlist(pl_obj, user):
                        self._send_json(403, {"error": "Seul le propriétaire ou un admin peut renommer cette playlist."})
                        return
                    new_name = str(body.get("name") or "").strip()
                    if not new_name:
                        self._send_json(400, {"error": "Le nouveau nom ne peut pas être vide."})
                        return
                    try:
                        rename_playlist(conn, pid, new_name)
                    except sqlite3.IntegrityError:
                        self._send_json(409, {"error": "Une playlist porte déjà ce nom."})
                        return
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    self._send_json(200, {"id": pid, "name": new_name})
                    return

                m_pl_vis = re.match(r"^/api/playlists/(\d+)/visibility$", path)
                if m_pl_vis:
                    pid = int(m_pl_vis.group(1))
                    pl_obj, _ = get_playlist(conn, pid)
                    if not pl_obj:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if not self._can_edit_playlist(pl_obj, user):
                        self._send_json(403, {"error": "Seul le propriétaire ou un admin peut modifier cette playlist."})
                        return
                    is_pub = bool(body.get("is_public", True))
                    update_playlist_visibility(conn, pid, is_pub)
                    self._send_json(200, {"id": pid, "is_public": is_pub})
                    return

                if path == "/api/playlists/save":
                    name = str(body.get("name") or "").strip()
                    track_paths = body.get("track_paths") or []
                    if not name or not isinstance(track_paths, list) or not track_paths:
                        self._send_json(400, {"error": "Nom et liste de pistes requis."})
                        return
                    existing_pl, _ = get_playlist(conn, name)
                    if existing_pl and not self._can_edit_playlist(existing_pl, user):
                        self._send_json(403, {"error": "Une playlist appartenant à un autre utilisateur porte déjà ce nom."})
                        return
                    placeholders = ",".join("?" for _ in track_paths)
                    rows = conn.execute(
                        f"SELECT * FROM tracks WHERE path IN ({placeholders})",
                        tuple(track_paths),
                    ).fetchall()
                    by_path = {r["path"]: _row_to_track(r) for r in rows}
                    ordered = [by_path[p] for p in track_paths if p in by_path]
                    if not ordered:
                        self._send_json(400, {"error": "Aucune piste valide trouvée en base."})
                        return
                    is_pub_raw = body.get("is_public")
                    is_pub_val = None if is_pub_raw is None else bool(is_pub_raw)
                    saved = save_playlist(
                        conn,
                        name=name,
                        tracks=ordered,
                        kind=str(body.get("kind") or "custom"),
                        params=body.get("params") if isinstance(body.get("params"), dict) else {},
                        order_mode=str(body.get("order_mode") or "flow"),
                        owner_id=user.id if user else None,
                        is_public=is_pub_val,
                    )
                    self._send_json(
                        200,
                        {
                            "id": saved.id,
                            "name": saved.name,
                            "track_count": saved.track_count,
                            "owner_name": saved.owner_name,
                            "is_public": saved.is_public,
                        },
                    )
                    return

                self._send_json(404, {"error": "Route introuvable"})
            finally:
                conn.close()

        def do_DELETE(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            conn = open_db(db_path)
            try:
                ok, user = self._require_auth(conn)
                if not ok:
                    return

                if parsed.path == "/api/star":
                    if user is None:
                        self._send_json(400, {"error": "Aucun compte connecté."})
                        return
                    item_type = (qs.get("item_type", ["track"])[0] or "track").strip()
                    item_key = (qs.get("item_key", [""])[0] or "").strip()
                    if not item_key:
                        self._send_json(400, {"error": "item_key requis."})
                        return
                    unstar_item(conn, user.id, item_type, item_key)
                    self._send_json(200, {"starred": False, "item_type": item_type, "item_key": item_key})
                    return

                m_u = re.match(r"^/api/users/(\d+)$", parsed.path)
                if m_u:
                    admin_u = self._require_admin(conn)
                    if not admin_u:
                        return
                    uid = int(m_u.group(1))
                    if uid == admin_u.id:
                        self._send_json(400, {"error": "Impossible de supprimer votre propre compte."})
                        return
                    if not delete_user(conn, uid):
                        self._send_json(404, {"error": "Utilisateur introuvable."})
                        return
                    self._send_json(200, {"deleted": uid})
                    return

                m_rec_del = re.match(r"^/api/recommendations/(\d+)$", parsed.path)
                if m_rec_del:
                    rid = int(m_rec_del.group(1))
                    row = conn.execute("SELECT user_id FROM recommendations WHERE id = ?", (rid,)).fetchone()
                    if not row:
                        self._send_json(404, {"error": "Recommandation introuvable."})
                        return
                    if user is not None and user.role != "admin" and row["user_id"] != user.id:
                        self._send_json(403, {"error": "Seul l'auteur ou un admin peut supprimer cette pépite."})
                        return
                    delete_recommendation(conn, rid)
                    self._send_json(200, {"deleted": rid})
                    return

                m_sp_del = re.match(r"^/api/alexa/speakers/(\d+)$", parsed.path)
                if m_sp_del:
                    target_name = (os.environ.get("SMARTPL_ALEXA_USER") or "Pat").strip().lower()
                    can_ctrl = (
                        (user is None)
                        or (user.role == "admin")
                        or (user.username.strip().lower() == target_name)
                    )
                    if not can_ctrl:
                        self._send_json(403, {"error": "Accès réservé au propriétaire Alexa / administrateur."})
                        return
                    deleted = delete_alexa_speaker(conn, int(m_sp_del.group(1)))
                    if not deleted:
                        self._send_json(404, {"error": "Enceinte introuvable."})
                        return
                    self._send_json(200, {"deleted": int(m_sp_del.group(1)), "speakers": list_alexa_speakers(conn)})
                    return

                m_sh_del = re.match(r"^/api/shares/([A-Za-z0-9]{4,32})$", parsed.path)
                if m_sh_del:
                    tok = m_sh_del.group(1)
                    sh = get_share_link(conn, tok)
                    if not sh:
                        self._send_json(404, {"error": "Lien de partage introuvable."})
                        return
                    if user is not None and user.role != "admin" and sh["created_by"] != user.id:
                        self._send_json(403, {"error": "Seul le créateur ou un admin peut révoquer ce lien."})
                        return
                    delete_share_link(conn, tok)
                    self._send_json(200, {"deleted": tok})
                    return

                m_room_del = re.match(r"^/api/rooms/([A-Za-z0-9_-]{2,40})$", parsed.path)
                if m_room_del:
                    rid = m_room_del.group(1)
                    code, payload = rooms.delete_room(rid, user=user)
                    self._send_json(code, payload)
                    return

                m_pl = re.match(r"^/api/playlists/(\d+)$", parsed.path)
                if m_pl:
                    pid = int(m_pl.group(1))
                    pl, _ = get_playlist(conn, pid)
                    if not pl:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if not self._can_edit_playlist(pl, user):
                        self._send_json(403, {"error": "Seul le propriétaire ou un admin peut supprimer cette playlist."})
                        return
                    delete_playlist(conn, pid)
                    self._send_json(200, {"deleted": pid, "name": pl.name})
                    return

                self._send_json(404, {"error": "Route introuvable"})
            finally:
                conn.close()

    return ThreadingHTTPServer((host, port), SmartPLHandler)


def serve_web(
    db_path: str = DEFAULT_DB_PATH,
    library_dir: str = DEFAULT_LIBRARY_DIR,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
    require_auth: Optional[bool] = None,
) -> int:
    """Start the local web dashboard until Ctrl+C."""
    # Trigger any pending legacy DB migration once cleanly on startup
    conn = open_db(db_path)
    actual_db = conn.execute("PRAGMA database_list").fetchone()["file"] or db_path
    auth_mode = require_auth if require_auth is not None else has_users(conn)
    conn.close()

    server = create_server(
        db_path=actual_db,
        library_dir=library_dir,
        host=host,
        port=port,
        require_auth=require_auth,
    )
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"Interface web smart-playlist démarrée sur : {url}")
    print(f"API Subsonic / DSub : {url}/rest/ping.view")
    print(f"Base SQLite : {actual_db}")
    print(f"Authentification : {'activée (multi-utilisateurs)' if auth_mode else 'désactivée (aucun utilisateur en base)'}")
    print("Appuyez sur Ctrl+C pour arrêter le serveur.")

    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServeur arrêté.")
    finally:
        server.server_close()
    return 0

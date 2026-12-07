"""Zero-dependency local web server & JSON API for smart-playlist (`smartpl web`)."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import threading
import unicodedata
import urllib.parse
import webbrowser
import zipfile
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple

from mutagen.id3 import ID3, ID3NoHeaderError

from . import __version__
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
    delete_playlist,
    get_playlist,
    get_playlist_track_paths,
    get_recent_plays,
    get_starred_items,
    get_starred_keys,
    get_stats,
    list_playlists,
    load_tracks,
    normalize_search,
    open_db,
    query_play_logs,
    record_play,
    remove_track_from_playlist,
    rename_playlist,
    save_playlist,
    star_item,
    sync_library,
    unstar_item,
    update_playlist_visibility,
)
from .engine import (
    MOODS,
    CustomCriteria,
    generate_custom_playlist,
    generate_mood_playlist,
    generate_similar_playlist,
    search_artists,
    search_tracks,
    track_acoustic_distance,
)
from .subsonic import (
    SubsonicDispatcher,
    _album_key,
    _find_folder_cover,
    _guess_track_number,
    _resize_cover_if_requested,
    log_play_event,
)

UI_HTML_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_ui.html")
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


def _query_albums(
    conn: sqlite3.Connection,
    params: Dict[str, List[str]],
    user: Optional[User] = None,
    cached_base: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    q = (params.get("q", [""])[0] or "").strip()
    genre = (params.get("genre", [""])[0] or "").strip()
    sort = (params.get("sort", ["artist"])[0] or "artist").strip()
    page = max(1, int(params.get("page", ["1"])[0] or 1))
    per_page = min(120, max(12, int(params.get("per_page", ["48"])[0] or 48)))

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
        items.sort(key=lambda pair: (pair[0]["year_or_0"], pair[0]["alb_norm"]), reverse=True)
    elif sort == "year_asc":
        items.sort(key=lambda pair: (pair[0]["year_or_9999"], pair[0]["alb_norm"]))
    elif sort == "album":
        items.sort(key=lambda pair: (pair[0]["alb_norm"], pair[0]["art_norm"]))
    else:  # artist / starred
        items.sort(key=lambda pair: (pair[0]["art_norm"], pair[0]["year_or_9999"], pair[0]["alb_norm"]))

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
        out.append(
            {
                "data": data,
                "album_key": _album_key(art, alb),
                "genre_low": gen.lower(),
                "art_norm": normalize_search(art),
                "alb_norm": normalize_search(alb),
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
        first_ch = next((c.upper() for c in norm if "a" <= c <= "z"), "#")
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
                "letter": first_ch,
            }
        )
    out.sort(key=lambda x: x["norm"])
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
    per_page = min(150, max(12, int(params.get("per_page", ["60"])[0] or 60)))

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
    albums.sort(key=lambda a: (a["year"] or 9999, normalize_search(a["album"])))
    total_tracks = sum(a["song_count"] for a in albums)
    return {
        "artist": artist,
        "album_count": len(albums),
        "track_count": total_tracks,
        "cover_path": albums[0]["cover_path"],
        "starred": artist in starred_ar,
        "albums": albums,
    }


def _build_playlist_detail(conn: sqlite3.Connection, pl_id: int) -> Optional[Dict[str, Any]]:
    pl, tracks = get_playlist(conn, pl_id)
    if not pl:
        return None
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

    return {
        "playlist": {
            "id": pl.id,
            "name": pl.name,
            "kind": pl.kind,
            "order_mode": pl.order_mode,
            "source_path": pl.source_path,
            "last_export_path": pl.last_export_path,
            "track_count": pl.track_count,
            "analyzed_count": pl.analyzed_count,
            "total_duration": round(pl.total_duration, 1),
            "total_size": pl.total_size,
            "avg_bpm": pl.avg_bpm,
            "avg_energy": pl.avg_energy,
            "owner_id": pl.owner_id,
            "owner_name": pl.owner_name,
            "is_public": pl.is_public,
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

    # Fast SQL pre-filter on first token when ASCII, fallback scan otherwise
    rows = conn.execute(
        "SELECT * FROM tracks ORDER BY artist COLLATE NOCASE, title COLLATE NOCASE"
    ).fetchall()
    starred_t = get_starred_keys(conn, user.id, "track") if user else set()
    tracks_out = []
    for r in rows:
        hay = normalize_search(f"{r['artist']} {r['title']} {r['album']}")
        if all(tok in hay for tok in tokens):
            d = _track_to_dict(_row_to_track(r))
            d["starred"] = d["path"] in starred_t
            tracks_out.append(d)
            if len(tracks_out) >= limit:
                break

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
    subsonic = SubsonicDispatcher(
        db_path=db_path,
        library_dir=library_dir,
        extract_cover_fn=_extract_cover_art,
        get_analyzed_tracks_fn=cache.get_analyzed_tracks,
        load_cover_fn=cache.get_cover,
    )

    def _invalidate_all() -> None:
        cache.invalidate()
        with subsonic.catalog._lock:
            subsonic.catalog._version_sig = (-1, -1.0)

    scanner = _LibraryScanManager(db_path=db_path, library_dir=library_dir, on_done=_invalidate_all)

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

        def _stream_audio_file(
            self,
            file_path: str,
            as_attachment: bool = False,
            download_name: Optional[str] = None,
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
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            if as_attachment:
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
                self._send_bytes(200, "image/svg+xml", FAVICON_SVG, {"Cache-Control": "public, max-age=86400"})
                return

            if path in ("/", "/index.html"):
                try:
                    html = open(UI_HTML_PATH, "rb").read()
                except OSError as exc:
                    self._send_json(500, {"error": str(exc)})
                    return
                self._send_bytes(200, "text/html; charset=utf-8", html)
                return

            conn = open_db(db_path)
            try:
                if path == "/api/auth/me":
                    auth_active, user = self._resolve_auth(conn)
                    self._send_json(
                        200,
                        {
                            "auth_required": auth_active,
                            "authenticated": (not auth_active) or (user is not None),
                            "user": user.to_dict() if user else None,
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
                    self._send_json(200, {"entries": entries_out})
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
                                    "can_edit": self._can_edit_playlist(p, user),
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
                    pl, tracks = get_playlist(conn, pid)
                    if not pl:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if not self._can_view_playlist(pl, user):
                        self._send_json(403, {"error": "Accès refusé à cette playlist privée."})
                        return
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
                    pl, tracks = get_playlist(conn, pid)
                    if not pl:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if not self._can_view_playlist(pl, user):
                        self._send_json(403, {"error": "Accès refusé à cette playlist privée."})
                        return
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
                    detail = _build_playlist_detail(conn, pid)
                    if not detail:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    detail["playlist"]["can_edit"] = self._can_edit_playlist(pl_obj, user)
                    self._send_json(200, detail)
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Route introuvable"})
            finally:
                conn.close()

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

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
                        {"user": user_ok.to_dict()},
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
                    if record_play(conn, track_path, user_id=user.id if user else None, client="Web", dedupe_seconds=15.0):
                        log_play_event(user.username if user else "local", "Web", tr_obj)
                    subsonic.catalog.record_now_playing(user, tr_obj, client="Web")
                    self._send_json(200, {"ok": True})
                    return

                if path == "/api/generate":
                    code, payload = _handle_generate(conn, body, analyzed_tracks=cache.get_analyzed_tracks(conn))
                    self._send_json(code, payload)
                    return

                m_pl_add = re.match(r"^/api/playlists/(\d+)/tracks/add$", path)
                if m_pl_add:
                    pid = int(m_pl_add.group(1))
                    pl_obj, _ = get_playlist(conn, pid)
                    if not pl_obj:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    if not self._can_edit_playlist(pl_obj, user):
                        self._send_json(403, {"error": "Seul le propriétaire ou un admin peut modifier cette playlist."})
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

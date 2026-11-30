"""Zero-dependency local web server & JSON API for smart-playlist (`smartpl web`)."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple

from mutagen.id3 import ID3, ID3NoHeaderError

from . import __version__
from .analyzer import ANALYSIS_VERSION
from .db import (
    DEFAULT_DB_PATH,
    DEFAULT_LIBRARY_DIR,
    Track,
    _row_to_track,
    delete_playlist,
    get_playlist,
    get_playlist_track_paths,
    get_stats,
    list_playlists,
    load_tracks,
    normalize_search,
    open_db,
    save_playlist,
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

UI_HTML_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_ui.html")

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


def _query_tracks(conn: sqlite3.Connection, params: Dict[str, List[str]]) -> Dict[str, Any]:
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
        for d in page_dicts:
            d["playlists"] = pl_map.get(d["path"], [])

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": max(1, (total + per_page - 1) // per_page),
        "tracks": page_dicts,
    }


def _query_similar(conn: sqlite3.Connection, params: Dict[str, List[str]]) -> Dict[str, Any]:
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

    all_analyzed = load_tracks(conn, analyzed_only=True)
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
            "updated_at": pl.updated_at,
        },
        "radar": radar,
        "top_genres": top_genres,
        "top_keys": top_keys,
        "tracks": [_track_to_dict(t) for t in tracks],
    }


def _handle_generate(conn: sqlite3.Connection, body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    mode = body.get("mode", "mood")
    goal_type = body.get("goal_type", "minutes")
    goal_val = float(body.get("goal_value") or 60)
    target_minutes = goal_val if goal_type == "minutes" else None
    target_count = int(goal_val) if goal_type == "count" else None
    target_mb = goal_val if goal_type == "mb" else None
    max_artist = int(body.get("max_artist") if body.get("max_artist") is not None else 2)
    exclude_used = bool(body.get("exclude_used", False))
    order_mode = body.get("order_mode") or "flow"

    all_tracks = load_tracks(conn, analyzed_only=True)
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


def create_server(
    db_path: str = DEFAULT_DB_PATH,
    library_dir: str = DEFAULT_LIBRARY_DIR,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer for smart-playlist."""

    class SmartPLHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep terminal quiet unless SMARTPL_WEB_DEBUG=1
            if os.environ.get("SMARTPL_WEB_DEBUG"):
                super().log_message(fmt, *args)

        def _send_json(self, code: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, code: int, content_type: str, data: bytes, extra_headers: Optional[Dict[str, str]] = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _stream_audio_file(self, file_path: str) -> None:
            try:
                file_size = os.path.getsize(file_path)
            except OSError:
                self._send_json(404, {"error": "Fichier illisible"})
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
                if path == "/api/overview":
                    self._send_json(200, _build_overview(conn, library_dir, db_path))
                    return
                if path == "/api/scatter":
                    self._send_json(200, _query_scatter(conn, qs))
                    return
                if path == "/api/tracks":
                    self._send_json(200, _query_tracks(conn, qs))
                    return
                if path == "/api/similar":
                    res = _query_similar(conn, qs)
                    self._send_json(400 if "error" in res else 200, res)
                    return
                if path == "/api/audio":
                    track_path = (qs.get("path", [""])[0] or "").strip()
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
                    track_path = (qs.get("path", [""])[0] or "").strip()
                    if not track_path:
                        self._send_json(400, {"error": "Paramètre path requis"})
                        return
                    row = conn.execute("SELECT path FROM tracks WHERE path = ?", (track_path,)).fetchone()
                    if not row or not os.path.isfile(track_path):
                        self._send_json(404, {"error": "Pochette introuvable"})
                        return
                    art = _extract_cover_art(track_path)
                    if not art:
                        self._send_json(404, {"error": "Aucune pochette embarquée"})
                        return
                    mime, img_bytes = art
                    self._send_bytes(200, mime, img_bytes, {"Cache-Control": "public, max-age=3600"})
                    return
                if path == "/api/playlists":
                    pls = list_playlists(conn)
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
                                    "updated_at": p.updated_at,
                                }
                                for p in pls
                            ]
                        },
                    )
                    return

                m_m3u = re.match(r"^/api/playlists/(\d+)/m3u8$", path)
                if m_m3u:
                    pid = int(m_m3u.group(1))
                    pl, tracks = get_playlist(conn, pid)
                    if not pl:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    rel = (qs.get("relative", ["0"])[0] or "0") == "1"
                    sibling_pl = os.path.join(os.path.dirname(os.path.abspath(library_dir.rstrip("/"))), "playlists")
                    pl_base = sibling_pl if os.path.isdir(sibling_pl) else os.path.join(library_dir, "playlists")
                    base = pl_base if rel else None
                    m3u_txt = _render_m3u8_text(tracks, base_dir=base).encode("utf-8")
                    safe_fn = re.sub(r"[^\w\-. ]+", "_", pl.name).strip() or f"playlist_{pid}"
                    self._send_bytes(
                        200,
                        "audio/x-mpegurl; charset=utf-8",
                        m3u_txt,
                        {"Content-Disposition": f'attachment; filename="{safe_fn}.m3u8"'},
                    )
                    return

                m_pl = re.match(r"^/api/playlists/(\d+)$", path)
                if m_pl:
                    detail = _build_playlist_detail(conn, int(m_pl.group(1)))
                    if not detail:
                        self._send_json(404, {"error": "Playlist introuvable"})
                        return
                    self._send_json(200, detail)
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Route introuvable"})
            finally:
                conn.close()

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            body = self._read_json_body()
            if body is None:
                self._send_json(400, {"error": "Corps JSON invalide"})
                return

            conn = open_db(db_path)
            try:
                if path == "/api/generate":
                    code, payload = _handle_generate(conn, body)
                    self._send_json(code, payload)
                    return

                if path == "/api/playlists/save":
                    name = str(body.get("name") or "").strip()
                    track_paths = body.get("track_paths") or []
                    if not name or not isinstance(track_paths, list) or not track_paths:
                        self._send_json(400, {"error": "Nom et liste de pistes requis."})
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
                    saved = save_playlist(
                        conn,
                        name=name,
                        tracks=ordered,
                        kind=str(body.get("kind") or "custom"),
                        params=body.get("params") if isinstance(body.get("params"), dict) else {},
                        order_mode=str(body.get("order_mode") or "flow"),
                    )
                    self._send_json(200, {"id": saved.id, "name": saved.name, "track_count": saved.track_count})
                    return

                self._send_json(404, {"error": "Route introuvable"})
            finally:
                conn.close()

        def do_DELETE(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            m_pl = re.match(r"^/api/playlists/(\d+)$", parsed.path)
            if not m_pl:
                self._send_json(404, {"error": "Route introuvable"})
                return
            conn = open_db(db_path)
            try:
                pid = int(m_pl.group(1))
                pl, _ = get_playlist(conn, pid)
                if not pl:
                    self._send_json(404, {"error": "Playlist introuvable"})
                    return
                delete_playlist(conn, pid)
                self._send_json(200, {"deleted": pid, "name": pl.name})
            finally:
                conn.close()

    return ThreadingHTTPServer((host, port), SmartPLHandler)


def serve_web(
    db_path: str = DEFAULT_DB_PATH,
    library_dir: str = DEFAULT_LIBRARY_DIR,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
) -> int:
    """Start the local web dashboard until Ctrl+C."""
    # Trigger any pending legacy DB migration once cleanly on startup
    conn = open_db(db_path)
    actual_db = conn.execute("PRAGMA database_list").fetchone()["file"] or db_path
    conn.close()

    server = create_server(db_path=actual_db, library_dir=library_dir, host=host, port=port)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"Interface web smart-playlist démarrée sur : {url}")
    print(f"Base SQLite : {actual_db}")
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

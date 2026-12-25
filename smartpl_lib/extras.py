"""Extra discovery, social Blend, Time Machine & guest share helpers for smart-playlist."""

from __future__ import annotations

import math
import random
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple

from .auth import User
from .db import (
    Track,
    _row_to_track,
    get_playlist,
    get_starred_keys,
    normalize_search,
)
from .engine import order_tracks
from .subsonic import _album_key, _guess_track_number


def _track_dict(t: Track) -> Dict[str, Any]:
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
        "lufs": round(t.lufs, 1),
        "energy": round(t.energy, 3),
        "brightness": round(t.brightness, 3),
        "groove": round(t.groove, 3),
        "acousticness": round(t.acousticness, 3),
        "vocalness": round(t.vocalness, 3),
        "onset_density": round(t.onset_density, 2),
        "key_name": t.key_name,
        "key_mode": t.key_mode,
        "camelot": t.camelot,
    }


def query_random_album(
    conn: sqlite3.Connection,
    albums_base: List[Dict[str, Any]],
    genre: str = "",
    decade: Optional[int] = None,
    unplayed: bool = False,
    user: Optional[User] = None,
) -> Optional[Dict[str, Any]]:
    """Pick a random album matching optional genre, decade, and unplayed filters."""
    cands = albums_base
    if genre.strip():
        gk = normalize_search(genre)
        cands = [r for r in cands if gk in normalize_search(r["data"].get("genre") or "")]
    if decade is not None:
        d0 = int(decade)
        cands = [r for r in cands if r["data"].get("year") and d0 <= int(r["data"]["year"]) < d0 + 10]
    if unplayed:
        if user is not None:
            played_rows = conn.execute(
                "SELECT DISTINCT artist, album FROM tracks WHERE path IN (SELECT DISTINCT track_path FROM play_history WHERE user_id = ?)",
                (user.id,),
            ).fetchall()
        else:
            played_rows = conn.execute(
                "SELECT DISTINCT artist, album FROM tracks WHERE path IN (SELECT DISTINCT track_path FROM play_history)"
            ).fetchall()
        played_keys = {
            _album_key(r["artist"] or "Artiste inconnu", r["album"] or "Album inconnu") for r in played_rows
        }
        filtered = [r for r in cands if _album_key(r["data"]["artist"], r["data"]["album"]) not in played_keys]
        if filtered:
            cands = filtered

    if not cands:
        return None

    chosen = random.choice(cands)["data"]
    art = chosen["artist"]
    alb = chosen["album"]
    rows = conn.execute(
        """
        SELECT * FROM tracks
        WHERE (CASE WHEN artist = '' THEN 'Artiste inconnu' ELSE artist END) = ?
          AND (CASE WHEN album = '' THEN 'Album inconnu' ELSE album END) = ?
        ORDER BY path ASC
        """,
        (art, alb),
    ).fetchall()
    trs = [_row_to_track(r) for r in rows]
    trs.sort(key=lambda t: (_guess_track_number(t.path) or 9999, t.path))
    starred_t = get_starred_keys(conn, user.id, "track") if user else set()
    tracks_out = []
    for t in trs:
        d = _track_dict(t)
        d["starred"] = t.path in starred_t
        tracks_out.append(d)

    return {
        "artist": art,
        "album": alb,
        "year": chosen.get("year"),
        "genre": chosen.get("genre") or "",
        "song_count": len(tracks_out),
        "total_duration": round(sum(t.duration for t in trs), 1),
        "cover_path": trs[0].path if trs else chosen.get("cover_path", ""),
        "tracks": tracks_out,
    }


def query_time_machine(
    conn: sqlite3.Connection,
    albums_base: List[Dict[str, Any]],
    year: Optional[int] = None,
    user: Optional[User] = None,
) -> Dict[str, Any]:
    """Return available release years, albums for the chosen year, and personal listening memories."""
    year_counts: Dict[int, Dict[str, int]] = {}
    for rec in albums_base:
        y = rec["data"].get("year")
        if y is None:
            continue
        yi = int(y)
        if not (1920 <= yi <= 2035):
            continue
        b = year_counts.setdefault(yi, {"year": yi, "album_count": 0, "track_count": 0})
        b["album_count"] += 1
        b["track_count"] += int(rec["data"].get("song_count") or 0)

    years_list = sorted(year_counts.values(), key=lambda x: -x["year"])
    selected_year: Optional[int] = None
    if year is not None and int(year) in year_counts:
        selected_year = int(year)
    elif years_list:
        # Pick a rich year (prefer top-20 years with most albums, or first)
        top_y = sorted(years_list, key=lambda x: -x["album_count"])[:20]
        selected_year = top_y[0]["year"] if top_y else years_list[0]["year"]

    starred_al = get_starred_keys(conn, user.id, "album") if user else set()
    albums_out: List[Dict[str, Any]] = []
    if selected_year is not None:
        for rec in albums_base:
            d = rec["data"]
            if d.get("year") == selected_year:
                item = dict(d)
                item["starred"] = _album_key(d["artist"], d["album"]) in starred_al
                albums_out.append(item)
        albums_out.sort(key=lambda a: (normalize_search(a["artist"]), normalize_search(a["album"])))

    # Personal listening memories ("il y a 1 an", "il y a 1 mois", "il y a 1 semaine")
    now = time.time()
    mem_windows = [
        ("year_ago", "Il y a environ 1 an", now - 380 * 86400, now - 350 * 86400),
        ("month_ago", "Il y a environ 1 mois", now - 37 * 86400, now - 23 * 86400),
        ("week_ago", "La semaine dernière", now - 14 * 86400, now - 5 * 86400),
    ]
    memories: List[Dict[str, Any]] = []
    for key, label, t_lo, t_hi in mem_windows:
        if user is not None:
            mrows = conn.execute(
                """
                SELECT t.*, MAX(ph.played_at) AS last_ts, COUNT(*) AS plays
                FROM play_history ph
                JOIN tracks t ON t.path = ph.track_path
                WHERE ph.user_id = ? AND ph.played_at >= ? AND ph.played_at <= ?
                GROUP BY t.path
                ORDER BY plays DESC, last_ts DESC
                LIMIT 12
                """,
                (user.id, t_lo, t_hi),
            ).fetchall()
        else:
            mrows = conn.execute(
                """
                SELECT t.*, MAX(ph.played_at) AS last_ts, COUNT(*) AS plays
                FROM play_history ph
                JOIN tracks t ON t.path = ph.track_path
                WHERE ph.played_at >= ? AND ph.played_at <= ?
                GROUP BY t.path
                ORDER BY plays DESC, last_ts DESC
                LIMIT 12
                """,
                (t_lo, t_hi),
            ).fetchall()
        if mrows:
            memories.append(
                {
                    "key": key,
                    "label": label,
                    "tracks": [
                        {**_track_dict(_row_to_track(r)), "played_at": float(r["last_ts"]), "plays": int(r["plays"])}
                        for r in mrows
                    ],
                }
            )

    return {
        "years": years_list,
        "selected_year": selected_year,
        "albums": albums_out[:250],
        "memories": memories,
    }


def _user_taste_snapshot(conn: sqlite3.Connection, user_id: int) -> Dict[str, Any]:
    """Collect a user's weighted tracks, top artists, and acoustic radar profile."""
    weights: Dict[str, float] = {}
    tracks_by_path: Dict[str, Track] = {}

    # Starred tracks get strong weight (+4)
    s_rows = conn.execute(
        """
        SELECT t.* FROM user_stars us
        JOIN tracks t ON t.path = us.item_key
        WHERE us.user_id = ? AND us.item_type = 'track'
        """,
        (user_id,),
    ).fetchall()
    for r in s_rows:
        tr = _row_to_track(r)
        tracks_by_path[tr.path] = tr
        weights[tr.path] = weights.get(tr.path, 0.0) + 4.0

    # Play history (weighted by play count, capped to avoid 1 track dominating)
    p_rows = conn.execute(
        """
        SELECT t.*, COUNT(*) AS cnt
        FROM play_history ph
        JOIN tracks t ON t.path = ph.track_path
        WHERE ph.user_id = ?
        GROUP BY t.path
        ORDER BY cnt DESC
        LIMIT 300
        """,
        (user_id,),
    ).fetchall()
    for r in p_rows:
        tr = _row_to_track(r)
        tracks_by_path[tr.path] = tr
        weights[tr.path] = weights.get(tr.path, 0.0) + min(8.0, float(r["cnt"]))

    # Tracks from user's own playlists (+2)
    pl_rows = conn.execute(
        """
        SELECT DISTINCT t.*
        FROM playlists p
        JOIN playlist_tracks pt ON pt.playlist_id = p.id
        JOIN tracks t ON t.path = pt.track_path
        WHERE p.owner_id = ? AND p.is_smart = 0
        LIMIT 250
        """,
        (user_id,),
    ).fetchall()
    for r in pl_rows:
        tr = _row_to_track(r)
        tracks_by_path[tr.path] = tr
        weights[tr.path] = weights.get(tr.path, 0.0) + 2.0

    artist_weights: Dict[str, float] = {}
    artist_display: Dict[str, str] = {}
    artist_cover: Dict[str, str] = {}
    tot_w = 0.0
    sums = {"energy": 0.0, "brightness": 0.0, "groove": 0.0, "acousticness": 0.0, "vocalness": 0.0, "onset_norm": 0.0}
    bpm_sum = 0.0
    bpm_w = 0.0

    for p, w in weights.items():
        tr = tracks_by_path[p]
        if tr.artist:
            ak = normalize_search(tr.artist)
            artist_weights[ak] = artist_weights.get(ak, 0.0) + w
            artist_display.setdefault(ak, tr.artist)
            artist_cover.setdefault(ak, tr.path)
        if tr.analyzed:
            tot_w += w
            sums["energy"] += tr.energy * w
            sums["brightness"] += tr.brightness * w
            sums["groove"] += tr.groove * w
            sums["acousticness"] += tr.acousticness * w
            sums["vocalness"] += tr.vocalness * w
            sums["onset_norm"] += min(1.0, tr.onset_density / 5.5) * w
            if tr.bpm > 0:
                bpm_sum += tr.bpm * w
                bpm_w += w

    radar = {k: round(v / tot_w, 3) if tot_w > 0 else 0.0 for k, v in sums.items()}
    return {
        "weights": weights,
        "tracks": tracks_by_path,
        "artist_weights": artist_weights,
        "artist_display": artist_display,
        "artist_cover": artist_cover,
        "radar": radar,
        "avg_bpm": round(bpm_sum / bpm_w, 1) if bpm_w > 0 else 0.0,
        "has_data": bool(weights),
    }


def query_blend(
    conn: sqlite3.Connection,
    me: User,
    other: User,
    analyzed_tracks: Optional[List[Track]] = None,
) -> Dict[str, Any]:
    """Compute musical compatibility & a smooth Duo Blend playlist between two users."""
    t_me = _user_taste_snapshot(conn, me.id)
    t_ot = _user_taste_snapshot(conn, other.id)

    # 1. Artist overlap (weighted Jaccard)
    all_arts = set(t_me["artist_weights"].keys()) | set(t_ot["artist_weights"].keys())
    shared_keys = set(t_me["artist_weights"].keys()) & set(t_ot["artist_weights"].keys())
    if all_arts:
        num = sum(min(t_me["artist_weights"].get(k, 0.0), t_ot["artist_weights"].get(k, 0.0)) for k in all_arts)
        den = sum(max(t_me["artist_weights"].get(k, 0.0), t_ot["artist_weights"].get(k, 0.0)) for k in all_arts)
        artist_sim = (num / den) if den > 0 else 0.0
    else:
        artist_sim = 0.0

    # 2. Acoustic radar similarity
    axes = ("energy", "brightness", "groove", "acousticness", "vocalness", "onset_norm")
    if t_me["has_data"] and t_ot["has_data"]:
        v1 = [t_me["radar"][a] for a in axes]
        v2 = [t_ot["radar"][a] for a in axes]
        dist = math.sqrt(sum((v1[i] - v2[i]) ** 2 for i in range(len(axes))) / len(axes))
        acoustic_sim = max(0.0, 1.0 - dist * 1.8)
    else:
        acoustic_sim = 0.5

    # Combined compatibility score (percentage 0..100)
    if not t_me["has_data"] or not t_ot["has_data"]:
        compat = 50
    else:
        compat = int(round(min(99, max(12, (artist_sim * 0.45 + acoustic_sim * 0.55) * 100))))

    shared_artists = sorted(
        [
            {
                "artist": t_me["artist_display"].get(k) or t_ot["artist_display"].get(k, k),
                "cover_path": t_me["artist_cover"].get(k) or t_ot["artist_cover"].get(k, ""),
                "score": round(t_me["artist_weights"][k] + t_ot["artist_weights"][k], 1),
            }
            for k in shared_keys
        ],
        key=lambda x: -x["score"],
    )[:12]

    # Discovery tracks from other (that me doesn't have) & vice-versa
    discover_from_other = [
        _track_dict(t_ot["tracks"][p])
        for p, _w in sorted(t_ot["weights"].items(), key=lambda kv: -kv[1])
        if p not in t_me["weights"]
    ][:10]
    share_with_other = [
        _track_dict(t_me["tracks"][p])
        for p, _w in sorted(t_me["weights"].items(), key=lambda kv: -kv[1])
        if p not in t_ot["weights"]
    ][:10]

    # Build 30-track Mix Duo: shared tracks first, then alternating top tracks from me & other
    chosen: List[Track] = []
    seen_p: set[str] = set()
    art_cnt: Dict[str, int] = {}

    def _try_add(tr: Track) -> bool:
        if tr.path in seen_p:
            return False
        ak = normalize_search(tr.artist) or tr.path
        if art_cnt.get(ak, 0) >= 2:
            return False
        chosen.append(tr)
        seen_p.add(tr.path)
        art_cnt[ak] = art_cnt.get(ak, 0) + 1
        return True

    shared_track_paths = sorted(
        set(t_me["weights"].keys()) & set(t_ot["weights"].keys()),
        key=lambda p: -(t_me["weights"][p] + t_ot["weights"][p]),
    )
    for p in shared_track_paths:
        _try_add(t_me["tracks"][p])
        if len(chosen) >= 10:
            break

    me_ranked = [t_me["tracks"][p] for p, _ in sorted(t_me["weights"].items(), key=lambda kv: -kv[1])]
    ot_ranked = [t_ot["tracks"][p] for p, _ in sorted(t_ot["weights"].items(), key=lambda kv: -kv[1])]
    i_me = i_ot = 0
    while len(chosen) < 30 and (i_me < len(me_ranked) or i_ot < len(ot_ranked)):
        if i_me < len(me_ranked):
            _try_add(me_ranked[i_me])
            i_me += 1
        if len(chosen) < 30 and i_ot < len(ot_ranked):
            _try_add(ot_ranked[i_ot])
            i_ot += 1

    # Fill remainder with tracks close to the midpoint acoustic profile if needed
    if len(chosen) < 15 and analyzed_tracks:
        mid = {a: (t_me["radar"][a] + t_ot["radar"][a]) / 2.0 for a in axes}
        pool = list(analyzed_tracks)
        random.shuffle(pool)
        pool.sort(
            key=lambda tr: (tr.energy - mid["energy"]) ** 2
            + (tr.brightness - mid["brightness"]) ** 2
            + (tr.groove - mid["groove"]) ** 2
            + (tr.acousticness - mid["acousticness"]) ** 2
        )
        for tr in pool[:80]:
            _try_add(tr)
            if len(chosen) >= 25:
                break

    analyzed_sub = [t for t in chosen if t.analyzed]
    unanalyzed_sub = [t for t in chosen if not t.analyzed]
    if len(analyzed_sub) >= 3:
        analyzed_sub = order_tracks(analyzed_sub, mode="flow")
    ordered_blend = analyzed_sub + unanalyzed_sub

    return {
        "me": {
            "id": me.id,
            "username": me.username,
            "display_name": me.display_name or me.username,
            "radar": t_me["radar"],
            "avg_bpm": t_me["avg_bpm"],
            "has_data": t_me["has_data"],
        },
        "other": {
            "id": other.id,
            "username": other.username,
            "display_name": other.display_name or other.username,
            "radar": t_ot["radar"],
            "avg_bpm": t_ot["avg_bpm"],
            "has_data": t_ot["has_data"],
        },
        "compatibility": compat,
        "shared_artists": shared_artists,
        "discover_from_other": discover_from_other,
        "share_with_other": share_with_other,
        "blend_tracks": [_track_dict(t) for t in ordered_blend],
    }


def resolve_share_tracks(
    conn: sqlite3.Connection,
    share: Dict[str, Any],
    resolve_playlist_fn: Any,
) -> List[Track]:
    """Resolve the list of Track objects covered by a guest share token."""
    itype = share["item_type"]
    ikey = share["item_key"]
    if itype == "track":
        r = conn.execute("SELECT * FROM tracks WHERE path = ?", (ikey,)).fetchone()
        return [_row_to_track(r)] if r else []
    if itype == "album":
        if "|||" not in ikey:
            return []
        art, alb = ikey.split("|||", 1)
        rows = conn.execute(
            """
            SELECT * FROM tracks
            WHERE (CASE WHEN artist = '' THEN 'Artiste inconnu' ELSE artist END) = ?
              AND (CASE WHEN album = '' THEN 'Album inconnu' ELSE album END) = ?
            ORDER BY path ASC
            """,
            (art, alb),
        ).fetchall()
        trs = [_row_to_track(r) for r in rows]
        trs.sort(key=lambda t: (_guess_track_number(t.path) or 9999, t.path))
        return trs
    if itype == "playlist":
        if not str(ikey).isdigit():
            return []
        pl, static_trs = get_playlist(conn, int(ikey))
        if not pl:
            return []
        return resolve_playlist_fn(conn, pl, static_trs)
    return []


def render_guest_share_html(token: str) -> bytes:
    """Standalone zero-dependency multilingual (FR/EN/ES/DE/FIL) guest player page for `/s/<token>`."""
    safe_tok = "".join(c for c in token if c.isalnum())
    html = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Partage musical — zikPR</title>
<link rel="icon" href="/favicon.ico">
<style>
:root {{ --bg:#0d1117; --s1:#161b22; --s2:#21262d; --b:#30363d; --t:#e6edf3; --m:#8b949e; --a:#58a6ff; --a2:#a371f7; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--t); min-height:100dvh; display:flex; flex-direction:column; align-items:center; padding:24px 14px 48px; overflow-x:hidden; }}
.card {{ width:min(760px,100%); background:var(--s1); border:1px solid var(--b); border-radius:16px; padding:20px; box-shadow:0 12px 36px rgba(0,0,0,0.45); }}
.topbar {{ display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:12px; }}
.lang-sel {{ background:var(--s2); border:1px solid var(--b); color:var(--t); border-radius:8px; padding:4px 8px; font-size:0.8rem; font-weight:600; cursor:pointer; }}
.lang-sel:hover {{ border-color:var(--a); }}
.head {{ display:flex; gap:18px; align-items:center; flex-wrap:wrap; margin-bottom:16px; }}
.cov {{ width:128px; height:128px; border-radius:12px; background:var(--s2); border:1px solid var(--b); overflow:hidden; display:flex; align-items:center; justify-content:center; font-size:2.4rem; color:var(--m); flex-shrink:0; }}
.cov img {{ width:100%; height:100%; object-fit:cover; }}
h1 {{ margin:0 0 6px 0; font-size:1.35rem; word-break:break-word; }}
.sub {{ color:var(--m); font-size:0.86rem; }}
.player {{ background:var(--s2); border:1px solid var(--b); border-radius:12px; padding:12px; margin-bottom:16px; }}
.p-now {{ font-weight:700; margin-bottom:6px; font-size:0.95rem; }}
.p-row {{ display:flex; gap:8px; align-items:center; flex-wrap:wrap; }}
audio {{ flex:1; min-width:200px; width:100%; height:38px; }}
.btn {{ background:var(--s1); border:1px solid var(--b); color:var(--t); padding:6px 12px; border-radius:8px; cursor:pointer; font-size:0.85rem; touch-action:manipulation; }}
.btn:hover {{ border-color:var(--a); color:var(--a); }}
.btn.pri {{ background:var(--a); border-color:var(--a); color:#fff; font-weight:600; }}
.tbl-wrap {{ overflow-x:auto; -webkit-overflow-scrolling:touch; max-width:100%; }}
table {{ width:100%; border-collapse:collapse; font-size:0.88rem; }}
td,th {{ padding:8px 6px; border-bottom:1px solid var(--b); text-align:left; }}
tr:hover {{ background:var(--s2); cursor:pointer; }}
tr.on {{ background:rgba(88,166,255,0.16); }}
.err {{ text-align:center; padding:40px 16px; color:#f85149; font-size:1.02rem; }}
@media (max-width:560px) {{
  body {{ padding:12px 10px 32px; }}
  .card {{ padding:14px; border-radius:14px; }}
  .cov {{ width:96px; height:96px; }}
  h1 {{ font-size:1.15rem; }}
  audio {{ min-width:0; }}
  .btn {{ min-height:36px; }}
  td,th {{ padding:9px 5px; font-size:0.82rem; }}
}}
</style>
</head>
<body>
<div class="card" id="app"><div style="text-align:center;padding:30px;color:var(--m)" id="loadMsg">Chargement du partage…</div></div>
<script>
const TOKEN = {safe_tok!r};
const MSG = {{
  fr: {{ locale:'fr-FR', page:'Partage musical', badge:'♪ zikPR • Partage invité', loading:'Chargement du partage…', sharedBy:'Partagé par', track:'titre', tracks:'titres', expires:'Expire le', play:'▶ Écouter', clickToPlay:'Cliquez sur un titre pour lancer la lecture', artist:'Artiste', title:'Titre', duration:'Durée', invalid:'Lien invalide ou expiré.', fallback:'Partage' }},
  en: {{ locale:'en-US', page:'Music share', badge:'♪ zikPR • Guest share', loading:'Loading share…', sharedBy:'Shared by', track:'track', tracks:'tracks', expires:'Expires on', play:'▶ Play', clickToPlay:'Click a track to start playback', artist:'Artist', title:'Title', duration:'Duration', invalid:'Invalid or expired link.', fallback:'Share' }},
  es: {{ locale:'es-ES', page:'Compartir música', badge:'♪ zikPR • Enlace invitado', loading:'Cargando enlace…', sharedBy:'Compartido por', track:'pista', tracks:'pistas', expires:'Caduca el', play:'▶ Escuchar', clickToPlay:'Haz clic en una pista para iniciar la reproducción', artist:'Artista', title:'Título', duration:'Duración', invalid:'Enlace inválido o caducado.', fallback:'Compartido' }},
  de: {{ locale:'de-DE', page:'Musik-Freigabe', badge:'♪ zikPR • Gast-Freigabe', loading:'Freigabe wird geladen…', sharedBy:'Geteilt von', track:'Titel', tracks:'Titel', expires:'Läuft ab am', play:'▶ Anhören', clickToPlay:'Titel anklicken, um die Wiedergabe zu starten', artist:'Künstler', title:'Titel', duration:'Dauer', invalid:'Ungültiger oder abgelaufener Link.', fallback:'Freigabe' }},
  tl: {{ locale:'fil-PH', page:'Pagbabahagi ng musika', badge:'♪ zikPR • Link ng bisita', loading:'Naglo-load ng link…', sharedBy:'Ibinahagi ni', track:'kanta', tracks:'kanta', expires:'Mag-e-expire sa', play:'▶ Patugtugin', clickToPlay:'Mag-click ng kanta upang patugtugin', artist:'Artista', title:'Pamagat', duration:'Tagal', invalid:'Hindi wasto o nag-expire na link.', fallback:'Ibinahagi' }},
}};
function normLang(raw) {{
  const b = String(raw || '').toLowerCase().trim().split(/[-_]/)[0];
  if (b === 'fil' || b === 'tl') return 'tl';
  return MSG[b] ? b : '';
}}
function detectLang() {{
  try {{ const q = normLang(new URLSearchParams(location.search).get('lang')); if (q) return q; }} catch {{}}
  try {{ const s = normLang(localStorage.getItem('smartpl_lang')); if (s) return s; }} catch {{}}
  const navs = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language || 'fr'];
  for (const l of navs) {{ const c = normLang(l); if (c) return c; }}
  return 'fr';
}}
let LANG = detectLang();
let DATA = null, TRACKS = [], IDX = -1;
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
const fmt = s => {{ s = Math.max(0, Math.round(s||0)); return Math.floor(s/60)+':'+String(s%60).padStart(2,'0'); }};
const L = () => MSG[LANG] || MSG.fr;
document.documentElement.lang = LANG;
document.title = L().page + ' — zikPR';
const lm = document.getElementById('loadMsg');
if (lm) lm.textContent = L().loading;

function setGuestLang(c) {{
  if (!MSG[c]) return;
  LANG = c;
  try {{ localStorage.setItem('smartpl_lang', c); }} catch {{}}
  document.documentElement.lang = LANG;
  if (DATA) renderShare();
}}

function playIdx(i) {{
  if (i < 0 || i >= TRACKS.length) return;
  IDX = i;
  const t = TRACKS[i];
  const au = document.getElementById('au');
  document.getElementById('pNow').textContent = (t.artist ? t.artist + ' — ' : '') + t.title;
  const cov = document.getElementById('mainCov');
  cov.innerHTML = '♪';
  const img = new Image(); img.onload = () => {{ cov.innerHTML = ''; cov.appendChild(img); }}; img.src = t.cover_url;
  document.querySelectorAll('tr[data-i]').forEach(tr => tr.classList.toggle('on', Number(tr.dataset.i) === i));
  au.src = t.audio_url;
  au.play().catch(() => {{}});
}}

function renderShare() {{
  const m = L();
  const d = DATA;
  const prevAu = document.getElementById('au');
  const wasPlaying = prevAu && !prevAu.paused && prevAu.src;
  const prevTime = prevAu ? prevAu.currentTime : 0;
  const prevSrc = prevAu ? prevAu.src : '';
  const expTxt = d.expires_at ? ' • ' + m.expires + ' ' + new Date(d.expires_at*1000).toLocaleDateString(m.locale) : '';
  document.title = (d.title || m.fallback) + ' — zikPR';
  const curTrack = (IDX >= 0 && TRACKS[IDX]) ? TRACKS[IDX] : null;
  const nowTxt = curTrack ? ((curTrack.artist ? curTrack.artist + ' — ' : '') + curTrack.title) : m.clickToPlay;
  document.getElementById('app').innerHTML = `
    <div class="topbar">
      <div style="font-size:0.74rem;text-transform:uppercase;letter-spacing:0.6px;color:var(--a);font-weight:700">${{esc(m.badge)}}</div>
      <select class="lang-sel" onchange="setGuestLang(this.value)">
        <option value="fr" ${{LANG==='fr'?'selected':''}}>🇫🇷 FR</option>
        <option value="en" ${{LANG==='en'?'selected':''}}>🇬🇧 EN</option>
        <option value="es" ${{LANG==='es'?'selected':''}}>🇪🇸 ES</option>
        <option value="de" ${{LANG==='de'?'selected':''}}>🇩🇪 DE</option>
        <option value="tl" ${{LANG==='tl'?'selected':''}}>🇵🇭 FIL</option>
      </select>
    </div>
    <div class="head">
      <div class="cov" id="mainCov">${{TRACKS[Math.max(0,IDX)] ? `<img src="${{TRACKS[Math.max(0,IDX)].cover_url}}" alt="" onerror="this.remove()">` : '♪'}}</div>
      <div style="flex:1;min-width:200px">
        <h1>${{esc(d.title)}}</h1>
        <div class="sub">${{esc(m.sharedBy)}} <b>${{esc(d.creator_name)}}</b> • ${{TRACKS.length}} ${{TRACKS.length>1 ? m.tracks : m.track}}${{expTxt}}</div>
        <div style="margin-top:10px"><button class="btn pri" onclick="playIdx(0)">${{esc(m.play)}}</button></div>
      </div>
    </div>
    <div class="player">
      <div class="p-now" id="pNow">${{esc(nowTxt)}}</div>
      <div class="p-row">
        <button class="btn" onclick="playIdx(Math.max(0,IDX-1))">⏮</button>
        <audio id="au" controls preload="metadata"></audio>
        <button class="btn" onclick="playIdx(IDX+1)">⏭</button>
      </div>
    </div>
    <div class="tbl-wrap"><table>
      <thead><tr><th>#</th><th>${{esc(m.artist)}}</th><th>${{esc(m.title)}}</th><th>${{esc(m.duration)}}</th></tr></thead>
      <tbody>${{TRACKS.map((t,i) => `<tr class="${{i===IDX?'on':''}}" data-i="${{i}}" onclick="playIdx(${{i}})"><td>${{i+1}}</td><td><b>${{esc(t.artist)}}</b></td><td>${{esc(t.title)}}</td><td>${{fmt(t.duration)}}</td></tr>`).join('')}}</tbody>
    </table></div>`;
  const au = document.getElementById('au');
  if (prevSrc) {{
    au.src = prevSrc;
    au.addEventListener('loadedmetadata', () => {{ try {{ au.currentTime = prevTime; }} catch {{}} if (wasPlaying) au.play().catch(() => {{}}); }}, {{ once: true }});
  }}
  au.addEventListener('ended', () => {{ if (IDX + 1 < TRACKS.length) playIdx(IDX + 1); }});
}}

fetch('/api/public/share/' + encodeURIComponent(TOKEN))
  .then(async r => {{ const d = await r.json(); if (!r.ok) throw new Error(d.error || L().invalid); return d; }})
  .then(d => {{ DATA = d; TRACKS = d.tracks || []; renderShare(); }})
  .catch(e => {{ document.getElementById('app').innerHTML = '<div class="err">🔗 ' + esc(e.message) + '</div>'; }});
</script>
</body>
</html>"""
    return html.encode("utf-8")

"""SQLite cache and incremental indexer for the MP3 library."""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from mutagen.id3 import ID3, ID3NoHeaderError
from mutagen.mp3 import MP3

from .analyzer import ANALYSIS_VERSION, AudioFeatures, analyze_audio

DEFAULT_LIBRARY_DIR = "/oeuf/mp3"
LEGACY_DB_PATH = os.path.join(
    os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
    "smart-playlist",
    "library.db",
)
DEFAULT_DB_PATH = os.path.join(
    os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")),
    "smart-playlist",
    "library.db",
)

AUDIO_EXTENSIONS = {".mp3"}
_YEAR_RE = re.compile(r"(\d{4})")


@dataclass
class Track:
    path: str
    artist: str
    album: str
    title: str
    genre: str
    year: Optional[int]
    duration: float
    mtime: float
    size: int
    analyzed: bool
    bpm: float
    beat_clarity: float
    lufs: float
    lra: float
    centroid: float
    rolloff: float
    flatness: float
    flux_mean: float
    bass_ratio: float
    mid_ratio: float
    treble_ratio: float
    energy: float
    brightness: float
    groove: float
    # v2 enriched acoustic descriptors
    analysis_version: int = 1
    onset_density: float = 0.0
    crest_factor: float = 12.0
    acousticness: float = 0.5
    vocalness: float = 0.5
    dynamic_variance: float = 0.2
    key_name: str = ""
    key_mode: str = ""
    camelot: str = ""
    key_strength: float = 0.0
    mfcc: Tuple[float, ...] = ()


@dataclass
class SavedPlaylist:
    id: int
    name: str
    kind: str
    params: Dict[str, Any]
    order_mode: str
    source_path: str
    last_export_path: str
    created_at: float
    updated_at: float
    track_count: int = 0
    total_duration: float = 0.0
    total_size: int = 0
    analyzed_count: int = 0
    avg_bpm: float = 0.0
    avg_energy: float = 0.0


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tracks (
    path         TEXT PRIMARY KEY,
    mtime        REAL NOT NULL,
    size         INTEGER NOT NULL,
    added_at     REAL NOT NULL,
    artist       TEXT NOT NULL DEFAULT '',
    album        TEXT NOT NULL DEFAULT '',
    title        TEXT NOT NULL DEFAULT '',
    genre        TEXT NOT NULL DEFAULT '',
    year         INTEGER,
    duration     REAL NOT NULL DEFAULT 0.0,
    analyzed     INTEGER NOT NULL DEFAULT 0,
    bpm          REAL NOT NULL DEFAULT 0.0,
    beat_clarity REAL NOT NULL DEFAULT 0.0,
    lufs         REAL NOT NULL DEFAULT -23.0,
    lra          REAL NOT NULL DEFAULT 6.0,
    centroid     REAL NOT NULL DEFAULT 1000.0,
    rolloff      REAL NOT NULL DEFAULT 2500.0,
    flatness     REAL NOT NULL DEFAULT 0.02,
    flux_mean    REAL NOT NULL DEFAULT 0.005,
    bass_ratio   REAL NOT NULL DEFAULT 0.333,
    mid_ratio    REAL NOT NULL DEFAULT 0.333,
    treble_ratio REAL NOT NULL DEFAULT 0.334,
    energy           REAL NOT NULL DEFAULT 0.5,
    brightness       REAL NOT NULL DEFAULT 0.5,
    groove           REAL NOT NULL DEFAULT 0.5,
    analysis_version INTEGER NOT NULL DEFAULT 1,
    onset_density    REAL NOT NULL DEFAULT 0.0,
    crest_factor     REAL NOT NULL DEFAULT 12.0,
    acousticness     REAL NOT NULL DEFAULT 0.5,
    vocalness        REAL NOT NULL DEFAULT 0.5,
    dynamic_variance REAL NOT NULL DEFAULT 0.2,
    key_name         TEXT NOT NULL DEFAULT '',
    key_mode         TEXT NOT NULL DEFAULT '',
    camelot          TEXT NOT NULL DEFAULT '',
    key_strength     REAL NOT NULL DEFAULT 0.0,
    mfcc_json        TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_tracks_artist ON tracks(artist);
CREATE INDEX IF NOT EXISTS idx_tracks_genre ON tracks(genre);
CREATE INDEX IF NOT EXISTS idx_tracks_analyzed ON tracks(analyzed);

CREATE TABLE IF NOT EXISTS playlists (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT NOT NULL UNIQUE,
    kind             TEXT NOT NULL DEFAULT 'custom',
    params_json      TEXT NOT NULL DEFAULT '{}',
    order_mode       TEXT NOT NULL DEFAULT 'flow',
    source_path      TEXT NOT NULL DEFAULT '',
    last_export_path TEXT NOT NULL DEFAULT '',
    created_at       REAL NOT NULL,
    updated_at       REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS playlist_tracks (
    playlist_id  INTEGER NOT NULL,
    position     INTEGER NOT NULL,
    track_path   TEXT NOT NULL,
    PRIMARY KEY (playlist_id, position),
    FOREIGN KEY (playlist_id) REFERENCES playlists(id) ON DELETE CASCADE,
    FOREIGN KEY (track_path)  REFERENCES tracks(path)  ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_playlist_tracks_path ON playlist_tracks(track_path);
"""


def normalize_search(text: str) -> str:
    """Lowercase and strip accents for forgiving French/Unicode search."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.casefold().strip()


def sanitize_utf8(text: str) -> str:
    """Ensure a string contains no lone UTF-16 surrogates (which SQLite rejects)."""
    if not text:
        return ""
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        raw = text.encode("utf-8", "surrogateescape")
        for enc in ("utf-8", "cp1252", "latin-1"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", "replace")


def is_valid_utf8(text: str) -> bool:
    try:
        text.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


_V2_MIGRATION_COLUMNS: Tuple[Tuple[str, str], ...] = (
    ("analysis_version", "INTEGER NOT NULL DEFAULT 1"),
    ("onset_density", "REAL NOT NULL DEFAULT 0.0"),
    ("crest_factor", "REAL NOT NULL DEFAULT 12.0"),
    ("acousticness", "REAL NOT NULL DEFAULT 0.5"),
    ("vocalness", "REAL NOT NULL DEFAULT 0.5"),
    ("dynamic_variance", "REAL NOT NULL DEFAULT 0.2"),
    ("key_name", "TEXT NOT NULL DEFAULT ''"),
    ("key_mode", "TEXT NOT NULL DEFAULT ''"),
    ("camelot", "TEXT NOT NULL DEFAULT ''"),
    ("key_strength", "REAL NOT NULL DEFAULT 0.0"),
    ("mfcc_json", "TEXT NOT NULL DEFAULT '[]'"),
)


def _migrate_schema(conn: sqlite3.Connection) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(tracks)").fetchall()}
    added = False
    for col_name, col_def in _V2_MIGRATION_COLUMNS:
        if col_name not in cols:
            conn.execute(f"ALTER TABLE tracks ADD COLUMN {col_name} {col_def}")
            added = True
    if added:
        conn.commit()


def _maybe_migrate_legacy_db(db_path: str, legacy_path: str = LEGACY_DB_PATH) -> str:
    """Safely move legacy ~/.cache DB to ~/.local/share when not locked by an active scan."""
    abs_target = os.path.abspath(db_path)
    abs_legacy = os.path.abspath(legacy_path)
    if abs_target == abs_legacy:
        return db_path
    if os.path.exists(abs_target) or not os.path.isfile(abs_legacy):
        return db_path

    # Checkpoint WAL exclusively so we never move a DB while another process is actively writing
    try:
        chk = sqlite3.connect(abs_legacy, timeout=0.5, isolation_level=None)
        try:
            chk.execute("BEGIN EXCLUSIVE")
            chk.execute("COMMIT")
            chk.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            chk.close()
    except sqlite3.OperationalError:
        print(
            f"Note : {abs_legacy} est en cours d'utilisation ; migration vers {abs_target} reportée après le scan.",
            file=sys.stderr,
        )
        return abs_legacy

    os.makedirs(os.path.dirname(abs_target), exist_ok=True)
    shutil.move(abs_legacy, abs_target)
    for suffix in ("-wal", "-shm"):
        side = abs_legacy + suffix
        if os.path.exists(side):
            try:
                os.remove(side)
            except OSError:
                pass
    print(f"Base SQLite migrée vers : {abs_target}", file=sys.stderr)
    return abs_target


def open_db(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    if os.path.abspath(db_path) == os.path.abspath(DEFAULT_DB_PATH):
        db_path = _maybe_migrate_legacy_db(db_path)
    parent = os.path.dirname(os.path.abspath(db_path))
    os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.executescript(SCHEMA_SQL)
    _migrate_schema(conn)
    return conn


def backup_db(conn: sqlite3.Connection, dest_path: str) -> str:
    """Create a hot, consistent single-file SQLite backup (safe even onto a NAS mount)."""
    abs_dest = os.path.abspath(os.path.expanduser(dest_path))
    if os.path.isdir(abs_dest):
        stamp = time.strftime("%Y-%m-%d_%H%M%S")
        abs_dest = os.path.join(abs_dest, f"smart-playlist_{stamp}.db")
    os.makedirs(os.path.dirname(abs_dest), exist_ok=True)

    # Snapshot locally in /tmp first so SQLite never holds locks on a network NAS mount
    tmp_dir = tempfile.mkdtemp(prefix="smartpl_bak_")
    tmp_file = os.path.join(tmp_dir, "backup.db")
    try:
        dst_conn = sqlite3.connect(tmp_file)
        try:
            conn.backup(dst_conn)
            dst_conn.execute("PRAGMA journal_mode=DELETE;")
            dst_conn.commit()
        finally:
            dst_conn.close()
        shutil.copy2(tmp_file, abs_dest)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return abs_dest


def rewrite_path_prefix(conn: sqlite3.Connection, old_prefix: str, new_prefix: str) -> Dict[str, int]:
    """Transactionally rewrite a leading path prefix across tracks, playlist_tracks, and params."""
    old_p = old_prefix.rstrip("/") + "/"
    new_p = new_prefix.rstrip("/") + "/"
    if old_p == new_p:
        return {"tracks": 0, "playlist_tracks": 0, "playlists": 0}

    old_len = len(old_p)
    conn.execute("PRAGMA foreign_keys=OFF;")
    try:
        with conn:
            t_cnt = conn.execute(
                "UPDATE tracks SET path = ? || substr(path, ?) WHERE substr(path, 1, ?) = ?",
                (new_p, old_len + 1, old_len, old_p),
            ).rowcount
            pt_cnt = conn.execute(
                "UPDATE playlist_tracks SET track_path = ? || substr(track_path, ?) WHERE substr(track_path, 1, ?) = ?",
                (new_p, old_len + 1, old_len, old_p),
            ).rowcount
            pl_rows = conn.execute("SELECT id, params_json FROM playlists WHERE params_json LIKE ?", (f"%{old_p}%",)).fetchall()
            pl_cnt = 0
            for r in pl_rows:
                updated_json = r["params_json"].replace(old_p, new_p)
                if updated_json != r["params_json"]:
                    conn.execute("UPDATE playlists SET params_json = ? WHERE id = ?", (updated_json, r["id"]))
                    pl_cnt += 1
    finally:
        conn.execute("PRAGMA foreign_keys=ON;")

    fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
    if fk_errors:
        raise RuntimeError(f"Intégrité référentielle invalide après réécriture : {len(fk_errors)} erreur(s)")
    return {"tracks": t_cnt, "playlist_tracks": pt_cnt, "playlists": pl_cnt}


def _read_mp3_tags(path: str, library_dir: str) -> Tuple[str, str, str, str, Optional[int], float]:
    """Read artist, album, title, genre, year, duration using mutagen with path fallback."""
    artist = ""
    album = ""
    title = ""
    genre = ""
    year: Optional[int] = None
    duration = 0.0

    try:
        audio = MP3(path)
        if audio.info:
            duration = float(getattr(audio.info, "length", 0.0) or 0.0)
        tags = audio.tags
    except Exception:
        tags = None
        try:
            tags = ID3(path)
        except Exception:
            tags = None

    if tags:
        def _first_text(key: str) -> str:
            frame = tags.get(key)
            if not frame:
                return ""
            txt = getattr(frame, "text", None)
            if txt:
                return str(txt[0]).strip()
            return str(frame).strip()

        artist = _first_text("TPE1") or _first_text("TPE2")
        album = _first_text("TALB")
        title = _first_text("TIT2")

        tcon = tags.get("TCON")
        if tcon and getattr(tcon, "genres", None):
            for g in tcon.genres:
                g_clean = str(g).strip()
                if g_clean and g_clean.casefold() not in {"none", "unknown", "255", "(255)"}:
                    genre = g_clean
                    break

        date_str = _first_text("TDRC") or _first_text("TYER") or _first_text("TDRL")
        m = _YEAR_RE.search(date_str)
        if m:
            y = int(m.group(1))
            if 1900 <= y <= 2100:
                year = y

    # Fallback from /library/Artist/Album/Track.mp3 structure
    try:
        rel = os.path.relpath(path, library_dir)
        parts = Path(rel).parts
    except ValueError:
        parts = Path(path).parts

    if not artist and len(parts) >= 3:
        artist = parts[0]
    if not album and len(parts) >= 3:
        album = parts[1]
    if not title:
        title = Path(path).stem

    return (
        sanitize_utf8(artist),
        sanitize_utf8(album),
        sanitize_utf8(title),
        sanitize_utf8(genre),
        year,
        round(duration, 2),
    )


def _walk_audio_files(library_dir: str) -> Tuple[List[Tuple[str, float, int]], List[str]]:
    results: List[Tuple[str, float, int]] = []
    bad_paths: List[str] = []
    for root, dirs, files in os.walk(library_dir):
        dirs.sort()
        files.sort()
        for fname in files:
            ext = os.path.splitext(fname)[1].lower()
            if ext not in AUDIO_EXTENSIONS:
                continue
            full = os.path.join(root, fname)
            if not is_valid_utf8(full):
                bad_paths.append(sanitize_utf8(full))
                continue
            try:
                st = os.stat(full)
                results.append((full, float(st.st_mtime), int(st.st_size)))
            except OSError:
                continue
    return results, bad_paths


def _row_to_track(row: sqlite3.Row) -> Track:
    keys = row.keys()
    mfcc_vals: Tuple[float, ...] = ()
    if "mfcc_json" in keys and row["mfcc_json"]:
        try:
            parsed = json.loads(row["mfcc_json"])
            if isinstance(parsed, list):
                mfcc_vals = tuple(float(x) for x in parsed)
        except Exception:
            mfcc_vals = ()
    return Track(
        path=row["path"],
        artist=row["artist"],
        album=row["album"],
        title=row["title"],
        genre=row["genre"],
        year=row["year"],
        duration=row["duration"],
        mtime=row["mtime"],
        size=row["size"],
        analyzed=bool(row["analyzed"]),
        bpm=row["bpm"],
        beat_clarity=row["beat_clarity"],
        lufs=row["lufs"],
        lra=row["lra"],
        centroid=row["centroid"],
        rolloff=row["rolloff"],
        flatness=row["flatness"],
        flux_mean=row["flux_mean"],
        bass_ratio=row["bass_ratio"],
        mid_ratio=row["mid_ratio"],
        treble_ratio=row["treble_ratio"],
        energy=row["energy"],
        brightness=row["brightness"],
        groove=row["groove"],
        analysis_version=row["analysis_version"] if "analysis_version" in keys else 1,
        onset_density=row["onset_density"] if "onset_density" in keys else 0.0,
        crest_factor=row["crest_factor"] if "crest_factor" in keys else 12.0,
        acousticness=row["acousticness"] if "acousticness" in keys else 0.5,
        vocalness=row["vocalness"] if "vocalness" in keys else 0.5,
        dynamic_variance=row["dynamic_variance"] if "dynamic_variance" in keys else 0.2,
        key_name=row["key_name"] if "key_name" in keys else "",
        key_mode=row["key_mode"] if "key_mode" in keys else "",
        camelot=row["camelot"] if "camelot" in keys else "",
        key_strength=row["key_strength"] if "key_strength" in keys else 0.0,
        mfcc=mfcc_vals,
    )


def load_tracks(conn: sqlite3.Connection, analyzed_only: bool = True) -> List[Track]:
    sql = "SELECT * FROM tracks"
    if analyzed_only:
        sql += " WHERE analyzed = 1"
    rows = conn.execute(sql).fetchall()
    return [_row_to_track(r) for r in rows]


def get_stats(conn: sqlite3.Connection) -> Dict[str, Any]:
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN analyzed = 1 THEN 1 ELSE 0 END) AS analyzed,
            SUM(CASE WHEN analyzed = 1 AND analysis_version >= ? THEN 1 ELSE 0 END) AS analyzed_v2,
            COUNT(DISTINCT artist) AS artists,
            COUNT(DISTINCT album) AS albums,
            COALESCE(SUM(duration), 0) AS total_duration,
            COALESCE(SUM(size), 0) AS total_size,
            AVG(CASE WHEN analyzed = 1 AND bpm > 0 THEN bpm END) AS avg_bpm,
            MIN(CASE WHEN analyzed = 1 AND bpm > 0 THEN bpm END) AS min_bpm,
            MAX(CASE WHEN analyzed = 1 AND bpm > 0 THEN bpm END) AS max_bpm,
            AVG(CASE WHEN analyzed = 1 THEN energy END) AS avg_energy,
            AVG(CASE WHEN analyzed = 1 THEN brightness END) AS avg_brightness,
            AVG(CASE WHEN analyzed = 1 THEN groove END) AS avg_groove,
            AVG(CASE WHEN analyzed = 1 THEN lufs END) AS avg_lufs,
            AVG(CASE WHEN analyzed = 1 THEN lra END) AS avg_lra,
            AVG(CASE WHEN analyzed = 1 THEN bass_ratio END) AS avg_bass,
            AVG(CASE WHEN analyzed = 1 THEN mid_ratio END) AS avg_mid,
            AVG(CASE WHEN analyzed = 1 THEN treble_ratio END) AS avg_treble,
            AVG(CASE WHEN analyzed = 1 AND analysis_version >= ? THEN onset_density END) AS avg_onset,
            AVG(CASE WHEN analyzed = 1 AND analysis_version >= ? THEN crest_factor END) AS avg_crest,
            AVG(CASE WHEN analyzed = 1 AND analysis_version >= ? THEN acousticness END) AS avg_acoustic,
            AVG(CASE WHEN analyzed = 1 AND analysis_version >= ? THEN vocalness END) AS avg_vocal,
            AVG(CASE WHEN analyzed = 1 AND analysis_version >= ? THEN dynamic_variance END) AS avg_dyn_var,
            SUM(CASE WHEN analyzed = 1 AND energy < 0.35 THEN 1 ELSE 0 END) AS cnt_calm,
            SUM(CASE WHEN analyzed = 1 AND energy >= 0.35 AND energy <= 0.65 THEN 1 ELSE 0 END) AS cnt_mid_e,
            SUM(CASE WHEN analyzed = 1 AND energy > 0.65 THEN 1 ELSE 0 END) AS cnt_high_e,
            SUM(CASE WHEN analyzed = 1 AND bpm > 0 AND bpm < 95 THEN 1 ELSE 0 END) AS cnt_slow,
            SUM(CASE WHEN analyzed = 1 AND bpm >= 95 AND bpm <= 125 THEN 1 ELSE 0 END) AS cnt_mid_bpm,
            SUM(CASE WHEN analyzed = 1 AND bpm > 125 THEN 1 ELSE 0 END) AS cnt_fast,
            SUM(CASE WHEN analyzed = 1 AND analysis_version >= ? AND key_mode = 'major' THEN 1 ELSE 0 END) AS cnt_major,
            SUM(CASE WHEN analyzed = 1 AND analysis_version >= ? AND key_mode = 'minor' THEN 1 ELSE 0 END) AS cnt_minor
        FROM tracks
        """,
        (ANALYSIS_VERSION,) * 8,
    ).fetchone()
    top_genres = conn.execute(
        """
        SELECT genre, COUNT(*) AS cnt
        FROM tracks
        WHERE genre != ''
        GROUP BY genre
        ORDER BY cnt DESC, genre ASC
        LIMIT 12
        """
    ).fetchall()
    top_keys = conn.execute(
        """
        SELECT key_name, camelot, COUNT(*) AS cnt
        FROM tracks
        WHERE analyzed = 1 AND analysis_version >= ? AND key_name != ''
        GROUP BY key_name, camelot
        ORDER BY cnt DESC, key_name ASC
        LIMIT 6
        """,
        (ANALYSIS_VERSION,),
    ).fetchall()
    pl_count = conn.execute("SELECT COUNT(*) AS cnt FROM playlists").fetchone()["cnt"] or 0

    def _r(val: Any, ndigits: int = 2) -> float:
        return round(float(val), ndigits) if val is not None else 0.0

    return {
        "total": row["total"] or 0,
        "analyzed": row["analyzed"] or 0,
        "analyzed_v2": row["analyzed_v2"] or 0,
        "artists": row["artists"] or 0,
        "albums": row["albums"] or 0,
        "playlists": pl_count,
        "total_duration": row["total_duration"] or 0.0,
        "total_size": row["total_size"] or 0,
        "avg_bpm": _r(row["avg_bpm"], 1),
        "min_bpm": _r(row["min_bpm"], 1),
        "max_bpm": _r(row["max_bpm"], 1),
        "avg_energy": _r(row["avg_energy"], 2),
        "avg_brightness": _r(row["avg_brightness"], 2),
        "avg_groove": _r(row["avg_groove"], 2),
        "avg_lufs": _r(row["avg_lufs"], 1),
        "avg_lra": _r(row["avg_lra"], 1),
        "avg_bass": _r(row["avg_bass"], 3),
        "avg_mid": _r(row["avg_mid"], 3),
        "avg_treble": _r(row["avg_treble"], 3),
        "avg_onset": _r(row["avg_onset"], 2),
        "avg_crest": _r(row["avg_crest"], 1),
        "avg_acoustic": _r(row["avg_acoustic"], 2),
        "avg_vocal": _r(row["avg_vocal"], 2),
        "avg_dyn_var": _r(row["avg_dyn_var"], 2),
        "energy_dist": (row["cnt_calm"] or 0, row["cnt_mid_e"] or 0, row["cnt_high_e"] or 0),
        "bpm_dist": (row["cnt_slow"] or 0, row["cnt_mid_bpm"] or 0, row["cnt_fast"] or 0),
        "mode_dist": (row["cnt_major"] or 0, row["cnt_minor"] or 0),
        "top_keys": [(r["key_name"], r["camelot"], r["cnt"]) for r in top_keys],
        "top_genres": [(r["genre"], r["cnt"]) for r in top_genres],
    }


def _row_to_playlist(row: sqlite3.Row) -> SavedPlaylist:
    try:
        params = json.loads(row["params_json"] or "{}")
    except Exception:
        params = {}
    return SavedPlaylist(
        id=row["id"],
        name=row["name"],
        kind=row["kind"],
        params=params,
        order_mode=row["order_mode"],
        source_path=row["source_path"],
        last_export_path=row["last_export_path"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        track_count=row["track_count"] if "track_count" in row.keys() else 0,
        total_duration=row["total_duration"] if "total_duration" in row.keys() else 0.0,
        total_size=row["total_size"] if "total_size" in row.keys() else 0,
        analyzed_count=(row["analyzed_count"] or 0) if "analyzed_count" in row.keys() else 0,
        avg_bpm=round(row["avg_bpm"], 1) if ("avg_bpm" in row.keys() and row["avg_bpm"]) else 0.0,
        avg_energy=round(row["avg_energy"], 2) if ("avg_energy" in row.keys() and row["avg_energy"] is not None) else 0.0,
    )


def save_playlist(
    conn: sqlite3.Connection,
    name: str,
    tracks: Sequence[Track],
    kind: str = "custom",
    params: Optional[Dict[str, Any]] = None,
    order_mode: str = "flow",
    source_path: str = "",
    last_export_path: str = "",
) -> SavedPlaylist:
    """Create or update a named playlist and its ordered track list in SQLite."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Le nom de la playlist ne peut pas être vide.")

    now = time.time()
    params_json = json.dumps(params or {}, ensure_ascii=False, sort_keys=True)

    existing = conn.execute("SELECT id, created_at FROM playlists WHERE name = ?", (clean_name,)).fetchone()
    if existing:
        pl_id = existing["id"]
        conn.execute(
            """
            UPDATE playlists
            SET kind=?, params_json=?, order_mode=?,
                source_path=CASE WHEN ? != '' THEN ? ELSE source_path END,
                last_export_path=CASE WHEN ? != '' THEN ? ELSE last_export_path END,
                updated_at=?
            WHERE id=?
            """,
            (kind, params_json, order_mode, source_path, source_path, last_export_path, last_export_path, now, pl_id),
        )
        conn.execute("DELETE FROM playlist_tracks WHERE playlist_id = ?", (pl_id,))
    else:
        cur = conn.execute(
            """
            INSERT INTO playlists (name, kind, params_json, order_mode, source_path, last_export_path, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (clean_name, kind, params_json, order_mode, source_path, last_export_path, now, now),
        )
        pl_id = cur.lastrowid

    conn.executemany(
        "INSERT INTO playlist_tracks (playlist_id, position, track_path) VALUES (?, ?, ?)",
        [(pl_id, pos, t.path) for pos, t in enumerate(tracks, 1)],
    )
    conn.commit()
    pl, _ = get_playlist(conn, clean_name)
    assert pl is not None
    return pl


_PLAYLIST_SELECT_SQL = """
    SELECT p.*,
           COUNT(pt.track_path) AS track_count,
           COALESCE(SUM(t.duration), 0.0) AS total_duration,
           COALESCE(SUM(t.size), 0) AS total_size,
           SUM(CASE WHEN t.analyzed = 1 THEN 1 ELSE 0 END) AS analyzed_count,
           AVG(CASE WHEN t.analyzed = 1 AND t.bpm > 0 THEN t.bpm END) AS avg_bpm,
           AVG(CASE WHEN t.analyzed = 1 THEN t.energy END) AS avg_energy
    FROM playlists p
    LEFT JOIN playlist_tracks pt ON pt.playlist_id = p.id
    LEFT JOIN tracks t ON t.path = pt.track_path
"""


def list_playlists(conn: sqlite3.Connection) -> List[SavedPlaylist]:
    rows = conn.execute(
        _PLAYLIST_SELECT_SQL + " GROUP BY p.id ORDER BY p.updated_at DESC, p.name ASC"
    ).fetchall()
    return [_row_to_playlist(r) for r in rows]


def get_playlist(conn: sqlite3.Connection, name_or_id: str | int) -> Tuple[Optional[SavedPlaylist], List[Track]]:
    if isinstance(name_or_id, int):
        row = conn.execute(
            _PLAYLIST_SELECT_SQL + " WHERE p.id = ? GROUP BY p.id",
            (name_or_id,),
        ).fetchone()
    else:
        row = conn.execute(
            _PLAYLIST_SELECT_SQL + " WHERE p.name = ? GROUP BY p.id",
            (name_or_id,),
        ).fetchone()
        if not row:
            # Case-insensitive fallback
            all_pls = list_playlists(conn)
            target = normalize_search(name_or_id)
            for cand in all_pls:
                if normalize_search(cand.name) == target:
                    return get_playlist(conn, cand.id)
            return None, []

    if not row:
        return None, []

    pl = _row_to_playlist(row)
    trows = conn.execute(
        """
        SELECT t.*
        FROM playlist_tracks pt
        JOIN tracks t ON t.path = pt.track_path
        WHERE pt.playlist_id = ?
        ORDER BY pt.position ASC
        """,
        (pl.id,),
    ).fetchall()
    return pl, [_row_to_track(r) for r in trows]


def update_playlist_export(conn: sqlite3.Connection, playlist_id: int, export_path: str) -> None:
    conn.execute(
        "UPDATE playlists SET last_export_path = ?, updated_at = ? WHERE id = ?",
        (export_path, time.time(), playlist_id),
    )
    conn.commit()


def rename_playlist(conn: sqlite3.Connection, playlist_id: int, new_name: str) -> None:
    clean = new_name.strip()
    if not clean:
        raise ValueError("Le nouveau nom ne peut pas être vide.")
    conn.execute(
        "UPDATE playlists SET name = ?, updated_at = ? WHERE id = ?",
        (clean, time.time(), playlist_id),
    )
    conn.commit()


def delete_playlist(conn: sqlite3.Connection, playlist_id: int) -> None:
    conn.execute("DELETE FROM playlists WHERE id = ?", (playlist_id,))
    conn.commit()


def get_playlist_track_paths(
    conn: sqlite3.Connection,
    exclude_playlist_ids: Optional[Sequence[int]] = None,
) -> set[str]:
    """Return the set of all track paths currently used in saved playlists."""
    if exclude_playlist_ids:
        placeholders = ",".join("?" for _ in exclude_playlist_ids)
        rows = conn.execute(
            f"SELECT DISTINCT track_path FROM playlist_tracks WHERE playlist_id NOT IN ({placeholders})",
            tuple(exclude_playlist_ids),
        ).fetchall()
    else:
        rows = conn.execute("SELECT DISTINCT track_path FROM playlist_tracks").fetchall()
    return {r["track_path"] for r in rows}


def ensure_track_indexed(conn: sqlite3.Connection, path: str, library_dir: str = DEFAULT_LIBRARY_DIR) -> Optional[Track]:
    """Ensure a single existing audio file is present in `tracks` (reads ID3 tags if new)."""
    abs_path = os.path.abspath(path)
    if not is_valid_utf8(abs_path):
        return None
    row = conn.execute("SELECT * FROM tracks WHERE path = ?", (abs_path,)).fetchone()
    if row:
        return _row_to_track(row)
    if not os.path.isfile(abs_path):
        return None
    try:
        st = os.stat(abs_path)
    except OSError:
        return None
    artist, album, title, genre, year, duration = _read_mp3_tags(abs_path, library_dir)
    conn.execute(
        """
        INSERT OR IGNORE INTO tracks
            (path, mtime, size, added_at, artist, album, title, genre, year, duration, analyzed)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (abs_path, float(st.st_mtime), int(st.st_size), time.time(), artist, album, title, genre, year, duration),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM tracks WHERE path = ?", (abs_path,)).fetchone()
    return _row_to_track(row) if row else None


def sync_library(
    conn: sqlite3.Connection,
    library_dir: str = DEFAULT_LIBRARY_DIR,
    workers: Optional[int] = None,
    tags_only: bool = False,
    upgrade: bool = False,
    playlists_first: bool = False,
    playlists_only: bool = False,
    limit: Optional[int] = None,
    progress_cb: Optional[Callable[[str, int, int, float], None]] = None,
) -> Dict[str, Any]:
    """Incrementally scan library_dir, update tags, and extract acoustic features.

    Safe to interrupt with Ctrl+C: commits progress periodically so the next run resumes.
    When playlists_only=True, skips full-disk walk and analyzes only tracks present in saved playlists.
    When playlists_first=True, analyzes tracks present in saved playlists before the rest of the library.
    """
    t_start = time.monotonic()
    disk_files: List[Tuple[str, float, int]] = []
    bad_paths: List[str] = []
    removed: List[str] = []
    tagged_count = 0
    analyzed_count = 0
    errors = 0
    interrupted = False

    if not playlists_only:
        if not os.path.isdir(library_dir):
            raise FileNotFoundError(f"Dossier de bibliothèque introuvable : {library_dir}")

        disk_files, bad_paths = _walk_audio_files(library_dir)
        disk_map = {p: (mt, sz) for p, mt, sz in disk_files}

        existing: Dict[str, Tuple[float, int, int]] = {}
        for row in conn.execute("SELECT path, mtime, size, analyzed FROM tracks"):
            existing[row["path"]] = (row["mtime"], row["size"], row["analyzed"])

        # Remove deleted files
        removed = [p for p in existing if p not in disk_map]
        if removed:
            conn.executemany("DELETE FROM tracks WHERE path = ?", [(p,) for p in removed])
            conn.commit()

        # Phase 1: scan tags for new or modified files (parallel I/O for NAS speed)
        to_tag = [
            (p, mt, sz)
            for p, (mt, sz) in disk_map.items()
            if p not in existing
            or abs(existing[p][0] - mt) > 1.0
            or existing[p][1] != sz
        ]
        if limit is not None and limit > 0:
            to_tag = to_tag[:limit]
    else:
        to_tag = []

    now = time.time()

    TAG_UPSERT_SQL = """
        INSERT INTO tracks (path, mtime, size, added_at, artist, album, title, genre, year, duration, analyzed)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        ON CONFLICT(path) DO UPDATE SET
            mtime=excluded.mtime,
            size=excluded.size,
            artist=excluded.artist,
            album=excluded.album,
            title=excluded.title,
            genre=excluded.genre,
            year=excluded.year,
            duration=excluded.duration,
            analyzed=0
    """

    if to_tag:
        tag_workers = max(8, min(24, (workers * 2) if workers else 16))
        t_tags = time.monotonic()
        total_tags = len(to_tag)
        batch = []

        def _tag_worker(item: Tuple[str, float, int]) -> Tuple[str, float, int, str, str, str, str, Optional[int], float]:
            p, mt, sz = item
            artist, album, title, genre, year, duration = _read_mp3_tags(p, library_dir)
            return (p, mt, sz, artist, album, title, genre, year, duration)

        ex = concurrent.futures.ThreadPoolExecutor(max_workers=tag_workers)
        try:
            it_tags = iter(to_tag)
            in_flight: Dict[concurrent.futures.Future, Tuple[str, float, int]] = {}
            max_in_flight = tag_workers * 4
            for _ in range(max_in_flight):
                try:
                    item = next(it_tags)
                except StopIteration:
                    break
                in_flight[ex.submit(_tag_worker, item)] = item

            done_tags = 0
            while in_flight:
                done_set, _ = concurrent.futures.wait(
                    in_flight.keys(), return_when=concurrent.futures.FIRST_COMPLETED
                )
                for fut in done_set:
                    in_flight.pop(fut, None)
                    p, mt, sz, artist, album, title, genre, year, duration = fut.result()
                    batch.append((p, mt, sz, now, artist, album, title, genre, year, duration))
                    tagged_count += 1
                    done_tags += 1
                    try:
                        nxt = next(it_tags)
                        in_flight[ex.submit(_tag_worker, nxt)] = nxt
                    except StopIteration:
                        pass

                if len(batch) >= 100 or done_tags == total_tags:
                    conn.executemany(TAG_UPSERT_SQL, batch)
                    conn.commit()
                    batch.clear()
                    if progress_cb:
                        progress_cb("tags", done_tags, total_tags, time.monotonic() - t_tags)
        except KeyboardInterrupt:
            interrupted = True
            if batch:
                conn.executemany(TAG_UPSERT_SQL, batch)
                conn.commit()
                batch.clear()
            ex.shutdown(wait=False, cancel_futures=True)
        else:
            ex.shutdown(wait=True)

    # Phase 2: acoustic analysis for tracks with analyzed = 0 (or older analysis_version if upgrade=True)
    AUDIO_UPDATE_SQL = """
        UPDATE tracks SET
            analyzed=1,
            analysis_version=?,
            bpm=?, beat_clarity=?, lufs=?, lra=?,
            centroid=?, rolloff=?, flatness=?, flux_mean=?,
            bass_ratio=?, mid_ratio=?, treble_ratio=?,
            energy=?, brightness=?, groove=?,
            onset_density=?, crest_factor=?, acousticness=?,
            vocalness=?, dynamic_variance=?,
            key_name=?, key_mode=?, camelot=?, key_strength=?, mfcc_json=?
        WHERE path=?
    """

    if not tags_only and not interrupted:
        cond = "(t.analyzed = 0 OR t.analysis_version < ?)" if upgrade else "t.analyzed = 0"
        cond_params: Tuple[Any, ...] = (ANALYSIS_VERSION,) if upgrade else ()
        if playlists_only:
            pending_rows = conn.execute(
                f"""
                SELECT DISTINCT t.path, t.duration
                FROM tracks t
                JOIN playlist_tracks pt ON pt.track_path = t.path
                WHERE {cond}
                ORDER BY t.path
                """,
                cond_params,
            ).fetchall()
        elif playlists_first:
            pending_rows = conn.execute(
                f"""
                SELECT t.path, t.duration
                FROM tracks t
                WHERE {cond}
                ORDER BY
                    CASE WHEN EXISTS (
                        SELECT 1 FROM playlist_tracks pt WHERE pt.track_path = t.path
                    ) THEN 0 ELSE 1 END,
                    t.path
                """,
                cond_params,
            ).fetchall()
        else:
            pending_rows = conn.execute(
                f"SELECT t.path, t.duration FROM tracks t WHERE {cond} ORDER BY t.path",
                cond_params,
            ).fetchall()
        pending = [(r["path"], r["duration"]) for r in pending_rows]
        if limit is not None and limit > 0:
            pending = pending[:limit]

        if pending:
            if workers is None:
                cpu = os.cpu_count() or 2
                workers = max(1, min(8, cpu))

            t_audio = time.monotonic()
            total_pending = len(pending)
            batch_updates = []

            def _worker(item: Tuple[str, float]) -> Tuple[str, Optional[AudioFeatures]]:
                p, dur = item
                try:
                    return p, analyze_audio(p, duration=dur)
                except Exception:
                    return p, None

            ex = concurrent.futures.ThreadPoolExecutor(max_workers=workers)
            try:
                it_audio = iter(pending)
                in_flight_a: Dict[concurrent.futures.Future, Tuple[str, float]] = {}
                max_in_flight_a = workers * 3
                for _ in range(max_in_flight_a):
                    try:
                        item = next(it_audio)
                    except StopIteration:
                        break
                    in_flight_a[ex.submit(_worker, item)] = item

                done_count = 0
                while in_flight_a:
                    done_set, _ = concurrent.futures.wait(
                        in_flight_a.keys(), return_when=concurrent.futures.FIRST_COMPLETED
                    )
                    for fut in done_set:
                        in_flight_a.pop(fut, None)
                        p, feat = fut.result()
                        done_count += 1
                        if feat is not None:
                            batch_updates.append(
                                (
                                    feat.analysis_version,
                                    feat.bpm,
                                    feat.beat_clarity,
                                    feat.lufs,
                                    feat.lra,
                                    feat.centroid,
                                    feat.rolloff,
                                    feat.flatness,
                                    feat.flux_mean,
                                    feat.bass_ratio,
                                    feat.mid_ratio,
                                    feat.treble_ratio,
                                    feat.energy,
                                    feat.brightness,
                                    feat.groove,
                                    feat.onset_density,
                                    feat.crest_factor,
                                    feat.acousticness,
                                    feat.vocalness,
                                    feat.dynamic_variance,
                                    feat.key_name,
                                    feat.key_mode,
                                    feat.camelot,
                                    feat.key_strength,
                                    json.dumps(feat.mfcc),
                                    p,
                                )
                            )
                            analyzed_count += 1
                        else:
                            errors += 1
                        try:
                            nxt = next(it_audio)
                            in_flight_a[ex.submit(_worker, nxt)] = nxt
                        except StopIteration:
                            pass

                    if len(batch_updates) >= 20 or done_count == total_pending:
                        if batch_updates:
                            conn.executemany(AUDIO_UPDATE_SQL, batch_updates)
                            conn.commit()
                            batch_updates.clear()
                        if progress_cb:
                            progress_cb("audio", done_count, total_pending, time.monotonic() - t_audio)
            except KeyboardInterrupt:
                interrupted = True
                if batch_updates:
                    conn.executemany(AUDIO_UPDATE_SQL, batch_updates)
                    conn.commit()
                    batch_updates.clear()
                ex.shutdown(wait=False, cancel_futures=True)
            else:
                ex.shutdown(wait=True)

    return {
        "on_disk": len(disk_files),
        "removed": len(removed),
        "tagged": tagged_count,
        "analyzed": analyzed_count,
        "errors": errors,
        "bad_encoding": len(bad_paths),
        "bad_paths": bad_paths,
        "interrupted": int(interrupted),
    }

"""SQLite cache and incremental indexer for the MP3 library."""

from __future__ import annotations

import concurrent.futures
import gzip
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
    owner_id: Optional[int] = None
    owner_name: str = ""
    is_public: bool = True
    is_smart: bool = False
    is_collaborative: bool = False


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

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name  TEXT NOT NULL DEFAULT '',
    role          TEXT NOT NULL DEFAULT 'user',
    password_hash TEXT NOT NULL,
    subsonic_enc  TEXT NOT NULL DEFAULT '',
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    REAL NOT NULL,
    last_login_at REAL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    user_agent TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS playlists (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT NOT NULL UNIQUE,
    kind             TEXT NOT NULL DEFAULT 'custom',
    params_json      TEXT NOT NULL DEFAULT '{}',
    order_mode       TEXT NOT NULL DEFAULT 'flow',
    source_path      TEXT NOT NULL DEFAULT '',
    last_export_path TEXT NOT NULL DEFAULT '',
    owner_id         INTEGER REFERENCES users(id) ON DELETE SET NULL,
    is_public        INTEGER NOT NULL DEFAULT 1,
    is_smart         INTEGER NOT NULL DEFAULT 0,
    is_collaborative INTEGER NOT NULL DEFAULT 0,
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

CREATE TABLE IF NOT EXISTS user_stars (
    user_id    INTEGER NOT NULL,
    item_type  TEXT NOT NULL,
    item_key   TEXT NOT NULL,
    starred_at REAL NOT NULL,
    PRIMARY KEY (user_id, item_type, item_key),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_user_stars_user ON user_stars(user_id, item_type);

CREATE TABLE IF NOT EXISTS play_history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER,
    track_path TEXT NOT NULL,
    played_at  REAL NOT NULL,
    client     TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (user_id)    REFERENCES users(id)    ON DELETE CASCADE,
    FOREIGN KEY (track_path) REFERENCES tracks(path) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_play_history_user_time ON play_history(user_id, played_at DESC);
CREATE INDEX IF NOT EXISTS idx_play_history_time ON play_history(played_at DESC);
CREATE INDEX IF NOT EXISTS idx_play_history_track ON play_history(track_path);

CREATE TABLE IF NOT EXISTS track_lyrics (
    track_path TEXT PRIMARY KEY,
    plain      TEXT NOT NULL DEFAULT '',
    synced     TEXT NOT NULL DEFAULT '',
    source     TEXT NOT NULL DEFAULT '',
    fetched_at REAL NOT NULL,
    FOREIGN KEY (track_path) REFERENCES tracks(path) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS recommendations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER,
    item_type  TEXT NOT NULL,
    item_key   TEXT NOT NULL,
    artist     TEXT NOT NULL DEFAULT '',
    album      TEXT NOT NULL DEFAULT '',
    title      TEXT NOT NULL DEFAULT '',
    cover_path TEXT NOT NULL DEFAULT '',
    note       TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_recommendations_created ON recommendations(created_at DESC);

CREATE TABLE IF NOT EXISTS recommendation_likes (
    rec_id     INTEGER NOT NULL,
    user_id    INTEGER NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (rec_id, user_id),
    FOREIGN KEY (rec_id)  REFERENCES recommendations(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id)           ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS share_links (
    token      TEXT PRIMARY KEY,
    item_type  TEXT NOT NULL,
    item_key   TEXT NOT NULL,
    title      TEXT NOT NULL DEFAULT '',
    created_by INTEGER,
    created_at REAL NOT NULL,
    expires_at REAL,
    views      INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_share_links_owner ON share_links(created_by, created_at DESC);

CREATE TABLE IF NOT EXISTS alexa_speakers (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    webhook_url  TEXT NOT NULL,
    method       TEXT NOT NULL DEFAULT 'GET',
    body_json    TEXT NOT NULL DEFAULT '',
    created_at   REAL NOT NULL
);
"""


IGNORED_ARTICLES_HEADER = "The El La Los Las Le Les L'"
_LEADING_ARTICLE_RE = re.compile(
    r"^(?:(?:the|le|la|les|el|los|las)\s+|l['’]\s*)",
    re.IGNORECASE,
)


def normalize_search(text: str) -> str:
    """Lowercase and strip accents for forgiving French/Unicode search."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.casefold().strip()


def sort_key_ignore_articles(text: str) -> str:
    """Normalize text for navigation sorting/grouping, ignoring leading articles.

    Never modifies the displayed string or returns an empty result when the name
    is solely an article (e.g. 'La' stays 'la', 'The The' sorts as 'the').
    """
    norm = normalize_search(text)
    if not norm:
        return ""
    m = _LEADING_ARTICLE_RE.match(norm)
    if m:
        rest = norm[m.end():].strip()
        if rest:
            return rest
    return norm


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


_PLAYLIST_MIGRATION_COLUMNS: Tuple[Tuple[str, str], ...] = (
    ("owner_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
    ("is_public", "INTEGER NOT NULL DEFAULT 1"),
    ("is_smart", "INTEGER NOT NULL DEFAULT 0"),
    ("is_collaborative", "INTEGER NOT NULL DEFAULT 0"),
)


def _migrate_schema(conn: sqlite3.Connection) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(tracks)").fetchall()}
    added = False
    for col_name, col_def in _V2_MIGRATION_COLUMNS:
        if col_name not in cols:
            conn.execute(f"ALTER TABLE tracks ADD COLUMN {col_name} {col_def}")
            added = True
    pl_cols = {r["name"] for r in conn.execute("PRAGMA table_info(playlists)").fetchall()}
    for col_name, col_def in _PLAYLIST_MIGRATION_COLUMNS:
        if col_name not in pl_cols:
            conn.execute(f"ALTER TABLE playlists ADD COLUMN {col_name} {col_def}")
            added = True
    ph_cols = {r["name"] for r in conn.execute("PRAGMA table_info(play_history)").fetchall()}
    if "client" not in ph_cols:
        conn.execute("ALTER TABLE play_history ADD COLUMN client TEXT NOT NULL DEFAULT ''")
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
            conn.execute(
                "UPDATE play_history SET track_path = ? || substr(track_path, ?) WHERE substr(track_path, 1, ?) = ?",
                (new_p, old_len + 1, old_len, old_p),
            )
            conn.execute(
                "UPDATE user_stars SET item_key = ? || substr(item_key, ?) WHERE item_type = 'track' AND substr(item_key, 1, ?) = ?",
                (new_p, old_len + 1, old_len, old_p),
            )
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


def _walk_audio_files(
    library_dir: str,
    progress_cb: Optional[Callable[[str, int, int, float], None]] = None,
) -> Tuple[List[Tuple[str, float, int]], List[str]]:
    results: List[Tuple[str, float, int]] = []
    bad_paths: List[str] = []
    t0 = time.monotonic()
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
                if st.st_size <= 0:
                    continue
                results.append((full, float(st.st_mtime), int(st.st_size)))
                if progress_cb and (len(results) % 500) == 0:
                    progress_cb("walk", len(results), 0, time.monotonic() - t0)
            except OSError:
                continue
    if progress_cb:
        progress_cb("walk", len(results), 0, time.monotonic() - t0)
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
    keys = row.keys()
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
        track_count=row["track_count"] if "track_count" in keys else 0,
        total_duration=row["total_duration"] if "total_duration" in keys else 0.0,
        total_size=row["total_size"] if "total_size" in keys else 0,
        analyzed_count=(row["analyzed_count"] or 0) if "analyzed_count" in keys else 0,
        avg_bpm=round(row["avg_bpm"], 1) if ("avg_bpm" in keys and row["avg_bpm"]) else 0.0,
        avg_energy=round(row["avg_energy"], 2) if ("avg_energy" in keys and row["avg_energy"] is not None) else 0.0,
        owner_id=row["owner_id"] if "owner_id" in keys else None,
        owner_name=(row["owner_name"] or "") if "owner_name" in keys else "",
        is_public=bool(row["is_public"]) if ("is_public" in keys and row["is_public"] is not None) else True,
        is_smart=bool(row["is_smart"]) if ("is_smart" in keys and row["is_smart"] is not None) else False,
        is_collaborative=bool(row["is_collaborative"]) if ("is_collaborative" in keys and row["is_collaborative"] is not None) else False,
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
    owner_id: Optional[int] = None,
    is_public: Optional[bool] = None,
    is_smart: Optional[bool] = None,
    is_collaborative: Optional[bool] = None,
) -> SavedPlaylist:
    """Create or update a named playlist and its ordered track list in SQLite."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Le nom de la playlist ne peut pas être vide.")

    now = time.time()
    params_json = json.dumps(params or {}, ensure_ascii=False, sort_keys=True)

    existing = conn.execute(
        "SELECT id, created_at, owner_id, is_public, is_smart, is_collaborative FROM playlists WHERE name = ?",
        (clean_name,),
    ).fetchone()
    if existing:
        pl_id = existing["id"]
        new_owner = existing["owner_id"] if existing["owner_id"] is not None else owner_id
        new_public = int(bool(is_public)) if is_public is not None else (1 if existing["is_public"] is None else int(existing["is_public"]))
        new_smart = int(bool(is_smart)) if is_smart is not None else int(existing["is_smart"] or 0)
        new_collab = int(bool(is_collaborative)) if is_collaborative is not None else int(existing["is_collaborative"] or 0)
        if new_collab:
            new_public = 1
        conn.execute(
            """
            UPDATE playlists
            SET kind=?, params_json=?, order_mode=?,
                source_path=CASE WHEN ? != '' THEN ? ELSE source_path END,
                last_export_path=CASE WHEN ? != '' THEN ? ELSE last_export_path END,
                owner_id=?, is_public=?, is_smart=?, is_collaborative=?,
                updated_at=?
            WHERE id=?
            """,
            (kind, params_json, order_mode, source_path, source_path, last_export_path, last_export_path, new_owner, new_public, new_smart, new_collab, now, pl_id),
        )
        conn.execute("DELETE FROM playlist_tracks WHERE playlist_id = ?", (pl_id,))
    else:
        pub_val = 1 if is_public is None else int(bool(is_public))
        smart_val = 1 if is_smart else 0
        collab_val = 1 if is_collaborative else 0
        if collab_val:
            pub_val = 1
        cur = conn.execute(
            """
            INSERT INTO playlists (name, kind, params_json, order_mode, source_path, last_export_path, owner_id, is_public, is_smart, is_collaborative, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (clean_name, kind, params_json, order_mode, source_path, last_export_path, owner_id, pub_val, smart_val, collab_val, now, now),
        )
        pl_id = cur.lastrowid

    if tracks:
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
           COALESCE(u.username, '') AS owner_name,
           COUNT(pt.track_path) AS track_count,
           COALESCE(SUM(t.duration), 0.0) AS total_duration,
           COALESCE(SUM(t.size), 0) AS total_size,
           SUM(CASE WHEN t.analyzed = 1 THEN 1 ELSE 0 END) AS analyzed_count,
           AVG(CASE WHEN t.analyzed = 1 AND t.bpm > 0 THEN t.bpm END) AS avg_bpm,
           AVG(CASE WHEN t.analyzed = 1 THEN t.energy END) AS avg_energy
    FROM playlists p
    LEFT JOIN users u ON u.id = p.owner_id
    LEFT JOIN playlist_tracks pt ON pt.playlist_id = p.id
    LEFT JOIN tracks t ON t.path = pt.track_path
"""


def list_playlists(
    conn: sqlite3.Connection,
    user_id: Optional[int] = None,
    is_admin: bool = False,
) -> List[SavedPlaylist]:
    if user_id is None or is_admin:
        rows = conn.execute(
            _PLAYLIST_SELECT_SQL + " GROUP BY p.id ORDER BY p.updated_at DESC, p.name ASC"
        ).fetchall()
    else:
        rows = conn.execute(
            _PLAYLIST_SELECT_SQL + " WHERE p.is_public = 1 OR p.owner_id = ? GROUP BY p.id ORDER BY p.updated_at DESC, p.name ASC",
            (int(user_id),),
        ).fetchall()
    return [_row_to_playlist(r) for r in rows]


def update_playlist_visibility(conn: sqlite3.Connection, playlist_id: int, is_public: bool) -> None:
    if not is_public:
        conn.execute(
            "UPDATE playlists SET is_public = 0, is_collaborative = 0, updated_at = ? WHERE id = ?",
            (time.time(), playlist_id),
        )
    else:
        conn.execute(
            "UPDATE playlists SET is_public = 1, updated_at = ? WHERE id = ?",
            (time.time(), playlist_id),
        )
    conn.commit()


def update_playlist_collaborative(conn: sqlite3.Connection, playlist_id: int, is_collaborative: bool) -> None:
    if is_collaborative:
        conn.execute(
            "UPDATE playlists SET is_collaborative = 1, is_public = 1, updated_at = ? WHERE id = ?",
            (time.time(), playlist_id),
        )
    else:
        conn.execute(
            "UPDATE playlists SET is_collaborative = 0, updated_at = ? WHERE id = ?",
            (time.time(), playlist_id),
        )
    conn.commit()


def get_cached_lyrics(conn: sqlite3.Connection, track_path: str) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT plain, synced, source, fetched_at FROM track_lyrics WHERE track_path = ?",
        (track_path,),
    ).fetchone()
    if not row:
        return None
    return {
        "plain": row["plain"] or "",
        "synced": row["synced"] or "",
        "source": row["source"] or "",
        "fetched_at": float(row["fetched_at"] or 0.0),
    }


def save_cached_lyrics(
    conn: sqlite3.Connection,
    track_path: str,
    plain: str,
    synced: str,
    source: str,
) -> None:
    conn.execute(
        """
        INSERT INTO track_lyrics (track_path, plain, synced, source, fetched_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(track_path) DO UPDATE SET
            plain=excluded.plain,
            synced=excluded.synced,
            source=excluded.source,
            fetched_at=excluded.fetched_at
        """,
        (track_path, plain or "", synced or "", source or "", time.time()),
    )
    conn.commit()


def star_item(conn: sqlite3.Connection, user_id: int, item_type: str, item_key: str) -> None:
    if item_type not in ("track", "album", "artist"):
        raise ValueError(f"Type de favori invalide : {item_type}")
    conn.execute(
        "INSERT OR REPLACE INTO user_stars (user_id, item_type, item_key, starred_at) VALUES (?, ?, ?, ?)",
        (int(user_id), item_type, item_key, time.time()),
    )
    conn.commit()


def unstar_item(conn: sqlite3.Connection, user_id: int, item_type: str, item_key: str) -> None:
    conn.execute(
        "DELETE FROM user_stars WHERE user_id = ? AND item_type = ? AND item_key = ?",
        (int(user_id), item_type, item_key),
    )
    conn.commit()


def get_starred_keys(conn: sqlite3.Connection, user_id: int, item_type: str = "track") -> set[str]:
    rows = conn.execute(
        "SELECT item_key FROM user_stars WHERE user_id = ? AND item_type = ?",
        (int(user_id), item_type),
    ).fetchall()
    return {r["item_key"] for r in rows}


def get_starred_items(
    conn: sqlite3.Connection,
    user_id: int,
    item_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if item_type:
        rows = conn.execute(
            "SELECT item_type, item_key, starred_at FROM user_stars WHERE user_id = ? AND item_type = ? ORDER BY starred_at DESC",
            (int(user_id), item_type),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT item_type, item_key, starred_at FROM user_stars WHERE user_id = ? ORDER BY starred_at DESC",
            (int(user_id),),
        ).fetchall()
    return [{"item_type": r["item_type"], "item_key": r["item_key"], "starred_at": r["starred_at"]} for r in rows]


def record_play(
    conn: sqlite3.Connection,
    track_path: str,
    user_id: Optional[int] = None,
    played_at: Optional[float] = None,
    client: str = "",
    dedupe_seconds: float = 0.0,
) -> bool:
    ts = float(played_at) if played_at is not None else time.time()
    uid = int(user_id) if user_id is not None else None
    if dedupe_seconds > 0:
        cutoff = ts - float(dedupe_seconds)
        if uid is not None:
            dup = conn.execute(
                "SELECT 1 FROM play_history WHERE user_id = ? AND track_path = ? AND played_at >= ? LIMIT 1",
                (uid, track_path, cutoff),
            ).fetchone()
        else:
            dup = conn.execute(
                "SELECT 1 FROM play_history WHERE user_id IS NULL AND track_path = ? AND played_at >= ? LIMIT 1",
                (track_path, cutoff),
            ).fetchone()
        if dup:
            return False
    conn.execute(
        "INSERT INTO play_history (user_id, track_path, played_at, client) VALUES (?, ?, ?, ?)",
        (uid, track_path, ts, (client or "")[:32]),
    )
    conn.commit()
    return True


def query_play_logs(
    conn: sqlite3.Connection,
    username: str = "",
    q: str = "",
    page: int = 1,
    per_page: int = 50,
) -> Dict[str, Any]:
    """Return paginated listening logs across all users + per-user play stats."""
    page = max(1, int(page))
    per_page = min(200, max(10, int(per_page)))
    where: List[str] = []
    args: List[Any] = []
    if username.strip():
        where.append("LOWER(COALESCE(u.username, 'local')) = LOWER(?)")
        args.append(username.strip())
    sql_where = (" WHERE " + " AND ".join(where)) if where else ""

    base_from = """
        FROM play_history ph
        JOIN tracks t ON t.path = ph.track_path
        LEFT JOIN users u ON u.id = ph.user_id
    """
    select_cols = """
        SELECT ph.id AS log_id, ph.played_at, COALESCE(ph.client, '') AS client,
               COALESCE(u.username, 'local') AS username,
               COALESCE(NULLIF(u.display_name, ''), COALESCE(u.username, 'local')) AS display_name,
               t.*
    """

    tokens = normalize_search(q).split() if q.strip() else []
    if tokens:
        rows = conn.execute(
            f"{select_cols}{base_from}{sql_where} ORDER BY ph.played_at DESC, ph.id DESC",
            args,
        ).fetchall()
        matched = []
        for r in rows:
            hay = normalize_search(f"{r['username']} {r['display_name']} {r['client']} {r['artist']} {r['title']} {r['album']}")
            if all(tok in hay for tok in tokens):
                matched.append(r)
        total = len(matched)
        start = (page - 1) * per_page
        page_rows = matched[start : start + per_page]
    else:
        total = int(conn.execute(f"SELECT COUNT(*){base_from}{sql_where}", args).fetchone()[0])
        offset = (page - 1) * per_page
        page_rows = conn.execute(
            f"{select_cols}{base_from}{sql_where} ORDER BY ph.played_at DESC, ph.id DESC LIMIT ? OFFSET ?",
            args + [per_page, offset],
        ).fetchall()

    cutoff_7d = time.time() - 7 * 86400.0
    stat_rows = conn.execute(
        """
        SELECT COALESCE(u.username, 'local') AS username,
               COALESCE(NULLIF(u.display_name, ''), COALESCE(u.username, 'local')) AS display_name,
               COUNT(*) AS total_plays,
               SUM(CASE WHEN ph.played_at >= ? THEN 1 ELSE 0 END) AS plays_7d,
               MAX(ph.played_at) AS last_played_at
        FROM play_history ph
        LEFT JOIN users u ON u.id = ph.user_id
        GROUP BY COALESCE(u.username, 'local')
        ORDER BY total_plays DESC, username COLLATE NOCASE ASC
        """,
        (cutoff_7d,),
    ).fetchall()

    entries = [
        {
            "id": int(r["log_id"]),
            "played_at": float(r["played_at"]),
            "username": r["username"],
            "display_name": r["display_name"],
            "client": r["client"] or "",
            "track": _row_to_track(r),
        }
        for r in page_rows
    ]
    per_user = [
        {
            "username": r["username"],
            "display_name": r["display_name"],
            "total_plays": int(r["total_plays"]),
            "plays_7d": int(r["plays_7d"] or 0),
            "last_played_at": float(r["last_played_at"]) if r["last_played_at"] else None,
        }
        for r in stat_rows
    ]
    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": max(1, (total + per_page - 1) // per_page),
        "entries": entries,
        "per_user": per_user,
    }


def get_community_activity(
    conn: sqlite3.Connection,
    *,
    period: str = "all",
    username: str = "",
    q: str = "",
    page: int = 1,
    per_page: int = 50,
) -> Dict[str, Any]:
    """Return global KPIs, rich per-user stats, and paginated listening feed across all users."""
    now = time.time()
    cutoffs = {
        "week": now - 7 * 86400.0,
        "month": now - 30 * 86400.0,
        "year": now - 365 * 86400.0,
        "all": 0.0,
    }
    clean_period = period if period in cutoffs else "all"
    since = cutoffs[clean_period]
    cutoff_7d = now - 7 * 86400.0

    page = max(1, int(page))
    per_page = min(200, max(10, int(per_page)))

    # Fetch all registered active users so even quiet users appear in stats/dropdowns
    reg_rows = conn.execute(
        """
        SELECT username, COALESCE(NULLIF(display_name, ''), username) AS display_name
        FROM users
        WHERE is_active = 1
        ORDER BY username COLLATE NOCASE ASC
        """
    ).fetchall()

    # 7-day play counts per user (independent of selected period)
    plays_7d_map: Dict[str, int] = {}
    for r7 in conn.execute(
        """
        SELECT COALESCE(u.username, 'local') AS username, COUNT(*) AS cnt
        FROM play_history ph
        LEFT JOIN users u ON u.id = ph.user_id
        WHERE ph.played_at >= ?
        GROUP BY COALESCE(u.username, 'local')
        """,
        (cutoff_7d,),
    ).fetchall():
        plays_7d_map[r7["username"].lower()] = int(r7["cnt"])

    # Latest play overall per user (fallback when user has 0 plays in chosen period)
    latest_overall: Dict[str, Tuple[float, Track]] = {}
    for rl in conn.execute(
        """
        SELECT COALESCE(u.username, 'local') AS username, ph.played_at, t.*
        FROM play_history ph
        JOIN tracks t ON t.path = ph.track_path
        LEFT JOIN users u ON u.id = ph.user_id
        WHERE ph.id IN (
            SELECT MAX(id) FROM play_history GROUP BY COALESCE(user_id, -1)
        )
        """
    ).fetchall():
        latest_overall[rl["username"].lower()] = (float(rl["played_at"]), _row_to_track(rl))

    # All plays in the selected period
    rows = conn.execute(
        """
        SELECT ph.id AS log_id, ph.played_at, COALESCE(ph.client, '') AS client,
               COALESCE(u.username, 'local') AS username,
               COALESCE(NULLIF(u.display_name, ''), COALESCE(u.username, 'local')) AS display_name,
               t.*
        FROM play_history ph
        JOIN tracks t ON t.path = ph.track_path
        LEFT JOIN users u ON u.id = ph.user_id
        WHERE ph.played_at >= ?
        ORDER BY ph.played_at DESC, ph.id DESC
        """,
        (since,),
    ).fetchall()

    # Build per-user accumulators
    user_acc: Dict[str, Dict[str, Any]] = {}

    def _ensure_user(uname: str, dname: str) -> Dict[str, Any]:
        k = uname.lower()
        if k not in user_acc:
            lat = latest_overall.get(k)
            user_acc[k] = {
                "username": uname,
                "display_name": dname or uname,
                "total_plays": 0,
                "plays_7d": plays_7d_map.get(k, 0),
                "total_duration": 0.0,
                "unique_tracks": set(),
                "unique_artists": set(),
                "active_days": set(),
                "clients": {},
                "artists": {},
                "genres": {},
                "bpm_sum": 0.0,
                "bpm_n": 0,
                "energy_sum": 0.0,
                "energy_n": 0,
                "last_played_at": lat[0] if lat else None,
                "last_track": lat[1] if lat else None,
            }
        return user_acc[k]

    for rr in reg_rows:
        _ensure_user(rr["username"], rr["display_name"])

    # Global summary accumulators + filtered feed
    g_tracks: set[str] = set()
    g_artists: set[str] = set()
    g_duration = 0.0
    g_track_plays: Dict[str, Dict[str, Any]] = {}

    uname_filter = username.strip().lower()
    tokens = normalize_search(q).split() if q.strip() else []
    filtered_entries: List[Dict[str, Any]] = []

    for r in rows:
        tr = _row_to_track(r)
        uname = r["username"]
        dname = r["display_name"]
        client = (r["client"] or "Web").strip() or "Web"
        ts = float(r["played_at"])
        lt = time.localtime(ts)
        day_key = f"{lt.tm_year}-{lt.tm_mon:02d}-{lt.tm_mday:02d}"
        art = (tr.artist or "").strip() or "Artiste inconnu"
        gen = (tr.genre or "").strip()
        dur = float(tr.duration or 0.0)

        acc = _ensure_user(uname, dname)
        if acc["total_plays"] == 0:
            acc["last_played_at"] = ts
            acc["last_track"] = tr
        acc["total_plays"] += 1
        acc["total_duration"] += dur
        acc["unique_tracks"].add(tr.path)
        acc["unique_artists"].add(art)
        acc["active_days"].add(day_key)
        acc["clients"][client] = acc["clients"].get(client, 0) + 1
        acc["artists"][art] = acc["artists"].get(art, 0) + 1
        if gen:
            acc["genres"][gen] = acc["genres"].get(gen, 0) + 1
        if tr.bpm and tr.bpm > 0:
            acc["bpm_sum"] += float(tr.bpm)
            acc["bpm_n"] += 1
        if tr.energy is not None:
            acc["energy_sum"] += float(tr.energy)
            acc["energy_n"] += 1

        g_tracks.add(tr.path)
        g_artists.add(art)
        g_duration += dur
        tp = g_track_plays.get(tr.path)
        if tp is None:
            g_track_plays[tr.path] = {"track": tr, "plays": 1, "listeners": {uname.lower()}}
        else:
            tp["plays"] += 1
            tp["listeners"].add(uname.lower())

        # Apply feed filters
        if uname_filter and uname.lower() != uname_filter:
            continue
        if tokens:
            hay = normalize_search(f"{uname} {dname} {client} {tr.artist} {tr.title} {tr.album}")
            if not all(tok in hay for tok in tokens):
                continue
        filtered_entries.append(
            {
                "id": int(r["log_id"]),
                "played_at": ts,
                "username": uname,
                "display_name": dname,
                "client": client,
                "track": tr,
            }
        )

    users_stats = []
    for acc in user_acc.values():
        top_art = sorted(acc["artists"].items(), key=lambda kv: (-kv[1], kv[0].lower()))[:3]
        top_gen = sorted(acc["genres"].items(), key=lambda kv: (-kv[1], kv[0].lower()))[:3]
        clients_list = sorted(acc["clients"].items(), key=lambda kv: (-kv[1], kv[0].lower()))
        users_stats.append(
            {
                "username": acc["username"],
                "display_name": acc["display_name"],
                "total_plays": acc["total_plays"],
                "plays_7d": acc["plays_7d"],
                "total_duration": round(acc["total_duration"], 1),
                "unique_tracks": len(acc["unique_tracks"]),
                "unique_artists": len(acc["unique_artists"]),
                "active_days": len(acc["active_days"]),
                "avg_bpm": round(acc["bpm_sum"] / acc["bpm_n"], 1) if acc["bpm_n"] else None,
                "avg_energy": round(acc["energy_sum"] / acc["energy_n"], 3) if acc["energy_n"] else None,
                "clients": [{"client": c, "count": n} for c, n in clients_list],
                "top_artists": [{"artist": a, "plays": n} for a, n in top_art],
                "top_genres": [{"genre": g, "plays": n} for g, n in top_gen],
                "last_played_at": acc["last_played_at"],
                "last_track": acc["last_track"],
            }
        )
    users_stats.sort(key=lambda u: (-u["total_plays"], -u["plays_7d"], u["username"].lower()))

    top_tracks_all = sorted(
        g_track_plays.values(),
        key=lambda x: (-x["plays"], -len(x["listeners"]), x["track"].title.lower()),
    )[:8]

    total = len(filtered_entries)
    pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, pages)
    start = (page - 1) * per_page
    page_entries = filtered_entries[start : start + per_page]

    return {
        "period": clean_period,
        "summary": {
            "total_plays": len(rows),
            "active_users": sum(1 for u in users_stats if u["total_plays"] > 0),
            "registered_users": len(users_stats),
            "total_duration": round(g_duration, 1),
            "unique_tracks": len(g_tracks),
            "unique_artists": len(g_artists),
            "top_tracks": [
                {"track": x["track"], "plays": x["plays"], "listeners": len(x["listeners"])}
                for x in top_tracks_all
            ],
        },
        "users_stats": users_stats,
        "users": [{"username": u["username"], "display_name": u["display_name"]} for u in users_stats],
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": pages,
        "entries": page_entries,
    }


def get_recent_plays(
    conn: sqlite3.Connection,
    user_id: Optional[int] = None,
    limit: int = 50,
) -> List[Tuple[Track, float]]:
    if user_id is not None:
        rows = conn.execute(
            """
            SELECT t.*, ph.played_at
            FROM play_history ph
            JOIN tracks t ON t.path = ph.track_path
            WHERE ph.user_id = ?
            ORDER BY ph.played_at DESC
            LIMIT ?
            """,
            (int(user_id), int(limit)),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT t.*, ph.played_at
            FROM play_history ph
            JOIN tracks t ON t.path = ph.track_path
            ORDER BY ph.played_at DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
    return [(_row_to_track(r), float(r["played_at"])) for r in rows]


def get_track_play_counts(
    conn: sqlite3.Connection,
    user_id: Optional[int] = None,
) -> Dict[str, int]:
    if user_id is not None:
        rows = conn.execute(
            "SELECT track_path, COUNT(*) AS cnt FROM play_history WHERE user_id = ? GROUP BY track_path",
            (int(user_id),),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT track_path, COUNT(*) AS cnt FROM play_history GROUP BY track_path"
        ).fetchall()
    return {r["track_path"]: int(r["cnt"]) for r in rows}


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


def add_tracks_to_playlist(
    conn: sqlite3.Connection,
    playlist_id: int,
    track_paths: Sequence[str],
) -> int:
    """Append valid tracks to an existing playlist and return the number added."""
    if not track_paths:
        return 0
    row = conn.execute("SELECT COALESCE(MAX(position), 0) AS mx FROM playlist_tracks WHERE playlist_id = ?", (playlist_id,)).fetchone()
    pos = int(row["mx"]) if row else 0
    added = 0
    for p in track_paths:
        exists = conn.execute("SELECT 1 FROM tracks WHERE path = ?", (p,)).fetchone()
        if not exists:
            continue
        pos += 1
        conn.execute(
            "INSERT INTO playlist_tracks (playlist_id, position, track_path) VALUES (?, ?, ?)",
            (playlist_id, pos, p),
        )
        added += 1
    if added:
        conn.execute("UPDATE playlists SET updated_at = ? WHERE id = ?", (time.time(), playlist_id))
        conn.commit()
    return added


def remove_track_from_playlist(
    conn: sqlite3.Connection,
    playlist_id: int,
    position: int,
) -> bool:
    """Remove a track at 1-based `position` from a playlist and re-compact positions."""
    rows = conn.execute(
        "SELECT position, track_path FROM playlist_tracks WHERE playlist_id = ? ORDER BY position ASC",
        (playlist_id,),
    ).fetchall()
    idx = int(position) - 1
    if idx < 0 or idx >= len(rows):
        return False
    remaining = [r["track_path"] for i, r in enumerate(rows) if i != idx]
    conn.execute("DELETE FROM playlist_tracks WHERE playlist_id = ?", (playlist_id,))
    if remaining:
        conn.executemany(
            "INSERT INTO playlist_tracks (playlist_id, position, track_path) VALUES (?, ?, ?)",
            [(playlist_id, i, p) for i, p in enumerate(remaining, 1)],
        )
    conn.execute("UPDATE playlists SET updated_at = ? WHERE id = ?", (time.time(), playlist_id))
    conn.commit()
    return True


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

        disk_files, bad_paths = _walk_audio_files(library_dir, progress_cb=progress_cb)
        disk_map = {p: (mt, sz) for p, mt, sz in disk_files}

        existing: Dict[str, Tuple[float, int, int]] = {}
        for row in conn.execute("SELECT path, mtime, size, analyzed FROM tracks"):
            existing[row["path"]] = (row["mtime"], row["size"], row["analyzed"])

        # Remove deleted files (also clean up orphan starred track entries)
        removed = [p for p in existing if p not in disk_map]
        if removed:
            conn.executemany("DELETE FROM tracks WHERE path = ?", [(p,) for p in removed])
            conn.executemany(
                "DELETE FROM user_stars WHERE item_type = 'track' AND item_key = ?",
                [(p,) for p in removed],
            )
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

    if tags_only:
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
                duration=excluded.duration
        """
    else:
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
        if progress_cb:
            progress_cb("tags", 0, total_tags, 0.0)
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
            if progress_cb:
                progress_cb("audio", 0, total_pending, 0.0)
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


def get_personal_stats(
    conn: sqlite3.Connection,
    user_id: Optional[int] = None,
    period: str = "all",
) -> Dict[str, Any]:
    """Compute personal listening retrospective ('Wrapped') for a user and period."""
    now = time.time()
    cutoffs = {
        "week": now - 7 * 86400.0,
        "month": now - 30 * 86400.0,
        "year": now - 365 * 86400.0,
        "all": 0.0,
    }
    clean_period = period if period in cutoffs else "all"
    since = cutoffs[clean_period]

    where = ["ph.played_at >= ?"]
    args: List[Any] = [since]
    if user_id is not None:
        where.append("ph.user_id = ?")
        args.append(int(user_id))
    sql_where = " AND ".join(where)

    rows = conn.execute(
        f"""
        SELECT ph.played_at, COALESCE(ph.client, '') AS client, t.*
        FROM play_history ph
        JOIN tracks t ON t.path = ph.track_path
        WHERE {sql_where}
        ORDER BY ph.played_at DESC
        """,
        args,
    ).fetchall()

    total_plays = len(rows)
    if total_plays == 0:
        return {
            "period": clean_period,
            "total_plays": 0,
            "unique_tracks": 0,
            "unique_artists": 0,
            "total_duration": 0.0,
            "active_days": 0,
            "hours_hist": [{"label": f"{h:02d}h", "count": 0} for h in range(24)],
            "top_artists": [],
            "top_albums": [],
            "top_tracks": [],
            "top_genres": [],
            "profile": {},
            "persona": "Prêt à lancer vos premières écoutes !",
        }

    unique_tracks: set[str] = set()
    unique_artists: set[str] = set()
    active_days: set[str] = set()
    total_dur = 0.0
    hours = [0] * 24

    artist_counts: Dict[str, Dict[str, Any]] = {}
    album_counts: Dict[Tuple[str, str], Dict[str, Any]] = {}
    track_counts: Dict[str, Tuple[Track, int]] = {}
    genre_counts: Dict[str, int] = {}
    key_counts: Dict[str, int] = {}
    clients: Dict[str, int] = {}

    an_n = 0
    bpm_sum = 0.0
    bpm_n = 0
    e_sum = 0.0
    br_sum = 0.0
    gr_sum = 0.0
    ac_sum = 0.0
    vo_sum = 0.0
    on_sum = 0.0
    maj_n = 0
    min_n = 0

    for r in rows:
        tr = _row_to_track(r)
        ts = float(r["played_at"])
        lt = time.localtime(ts)
        hours[lt.tm_hour] += 1
        active_days.add(f"{lt.tm_year}-{lt.tm_mon:02d}-{lt.tm_mday:02d}")

        art = tr.artist or "Artiste inconnu"
        alb = tr.album or "Album inconnu"
        unique_tracks.add(tr.path)
        unique_artists.add(art)
        total_dur += max(0.0, float(tr.duration or 0.0))

        cl = (r["client"] or "Web").strip() or "Web"
        clients[cl] = clients.get(cl, 0) + 1

        if art not in artist_counts:
            artist_counts[art] = {"artist": art, "plays": 0, "duration": 0.0, "cover_path": tr.path}
        artist_counts[art]["plays"] += 1
        artist_counts[art]["duration"] += max(0.0, float(tr.duration or 0.0))

        ak = (art, alb)
        if ak not in album_counts:
            album_counts[ak] = {"artist": art, "album": alb, "plays": 0, "cover_path": tr.path, "year": tr.year}
        album_counts[ak]["plays"] += 1

        if tr.path in track_counts:
            track_counts[tr.path] = (tr, track_counts[tr.path][1] + 1)
        else:
            track_counts[tr.path] = (tr, 1)

        if tr.genre:
            genre_counts[tr.genre] = genre_counts.get(tr.genre, 0) + 1

        if tr.analyzed:
            an_n += 1
            if tr.bpm > 0:
                bpm_sum += tr.bpm
                bpm_n += 1
            e_sum += tr.energy
            br_sum += tr.brightness
            gr_sum += tr.groove
            ac_sum += tr.acousticness
            vo_sum += tr.vocalness
            on_sum += tr.onset_density
            if tr.key_mode == "major":
                maj_n += 1
            elif tr.key_mode == "minor":
                min_n += 1
            if tr.camelot:
                lbl = f"{tr.key_name} ({tr.camelot})" if tr.key_name else tr.camelot
                key_counts[lbl] = key_counts.get(lbl, 0) + 1

    top_artists = sorted(artist_counts.values(), key=lambda x: (-x["plays"], x["artist"].casefold()))[:10]
    top_albums = sorted(album_counts.values(), key=lambda x: (-x["plays"], x["album"].casefold()))[:10]
    top_tracks_raw = sorted(track_counts.values(), key=lambda x: (-x[1], x[0].title.casefold()))[:15]
    top_genres = [
        {"genre": g, "count": c}
        for g, c in sorted(genre_counts.items(), key=lambda kv: (-kv[1], kv[0].casefold()))[:8]
    ]

    profile: Dict[str, Any] = {}
    persona = "Mélomane éclectique"
    if an_n > 0:
        avg_e = e_sum / an_n
        avg_br = br_sum / an_n
        avg_gr = gr_sum / an_n
        avg_ac = ac_sum / an_n
        avg_vo = vo_sum / an_n
        avg_on = on_sum / an_n
        avg_bpm = (bpm_sum / bpm_n) if bpm_n else 0.0
        top_key = max(key_counts.items(), key=lambda kv: kv[1])[0] if key_counts else ""
        profile = {
            "analyzed_plays": an_n,
            "avg_bpm": round(avg_bpm, 1),
            "energy": round(avg_e, 3),
            "brightness": round(avg_br, 3),
            "groove": round(avg_gr, 3),
            "acousticness": round(avg_ac, 3),
            "vocalness": round(avg_vo, 3),
            "onset_norm": round(min(1.0, avg_on / 5.5), 3),
            "major_pct": round(100.0 * maj_n / max(1, maj_n + min_n), 1) if (maj_n + min_n) else 0.0,
            "top_key": top_key,
        }
        night_plays = sum(hours[22:24]) + sum(hours[0:5])
        if night_plays > total_plays * 0.35 and avg_e < 0.55:
            persona = "Noctambule contemplatif"
        elif avg_e >= 0.68:
            persona = "Amateur d'adrénaline sonore"
        elif avg_ac >= 0.58:
            persona = "Mélomane organique & acoustique"
        elif avg_gr >= 0.65:
            persona = "Esprit groovy & rythmique"
        elif avg_e <= 0.38:
            persona = "Explorateur d'ambiances calmes"
        elif len(unique_artists) >= max(8, total_plays * 0.6):
            persona = "Grand explorateur curieux"
        else:
            persona = "Écoute équilibrée & variée"

    return {
        "period": clean_period,
        "total_plays": total_plays,
        "unique_tracks": len(unique_tracks),
        "unique_artists": len(unique_artists),
        "total_duration": round(total_dur, 1),
        "active_days": len(active_days),
        "clients": clients,
        "hours_hist": [{"label": f"{h:02d}h", "count": hours[h]} for h in range(24)],
        "top_artists": top_artists,
        "top_albums": top_albums,
        "top_tracks": [(tr, cnt) for tr, cnt in top_tracks_raw],
        "top_genres": top_genres,
        "profile": profile,
        "persona": persona,
    }


_ANALYSIS_SYNC_COLS: Tuple[str, ...] = (
    "path",
    "size",
    "analyzed",
    "analysis_version",
    "bpm",
    "beat_clarity",
    "lufs",
    "lra",
    "centroid",
    "rolloff",
    "flatness",
    "flux_mean",
    "bass_ratio",
    "mid_ratio",
    "treble_ratio",
    "energy",
    "brightness",
    "groove",
    "onset_density",
    "crest_factor",
    "acousticness",
    "vocalness",
    "dynamic_variance",
    "key_name",
    "key_mode",
    "camelot",
    "key_strength",
    "mfcc_json",
)


def export_analysis_bundle(
    conn: sqlite3.Connection,
    output_target: Any,
    min_version: int = 1,
) -> int:
    """Export ONLY analyzed acoustic feature rows as gzipped JSONL (path or binary stream)."""
    cols_sql = ", ".join(_ANALYSIS_SYNC_COLS)
    rows = conn.execute(
        f"SELECT {cols_sql} FROM tracks WHERE analyzed = 1 AND analysis_version >= ? ORDER BY path",
        (int(min_version),),
    )

    def _write_to_gz(gz_fh: Any) -> int:
        cnt = 0
        for r in rows:
            rec = {k: r[k] for k in _ANALYSIS_SYNC_COLS}
            gz_fh.write((json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
            cnt += 1
        return cnt

    if isinstance(output_target, (str, os.PathLike)):
        out_path = os.path.abspath(str(output_target))
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        with gzip.open(out_path, "wb", compresslevel=6) as gz_fh:
            return _write_to_gz(gz_fh)
    with gzip.GzipFile(fileobj=output_target, mode="wb", compresslevel=6) as gz_fh:
        return _write_to_gz(gz_fh)


def import_analysis_bundle(
    conn: sqlite3.Connection,
    input_source: Any,
    from_prefix: str = "",
    to_prefix: str = "",
    force: bool = False,
) -> Dict[str, int]:
    """Safely merge acoustic features into existing `tracks` rows without touching users/stars/playlists/history."""
    existing: Dict[str, Tuple[int, int]] = {
        r["path"]: (int(r["analyzed"] or 0), int(r["analysis_version"] or 0))
        for r in conn.execute("SELECT path, analyzed, analysis_version FROM tracks")
    }

    update_cols = [c for c in _ANALYSIS_SYNC_COLS if c not in ("path", "size")]
    set_sql = ", ".join(f"{c}=?" for c in update_cols)
    update_sql = f"UPDATE tracks SET {set_sql} WHERE path=?"

    read_count = 0
    updated_count = 0
    skipped_existing = 0
    unmatched_count = 0
    batch: List[Tuple[Any, ...]] = []

    def _process_stream(fh: Any) -> None:
        nonlocal read_count, updated_count, skipped_existing, unmatched_count
        for raw_line in fh:
            line = raw_line.decode("utf-8", "replace").strip() if isinstance(raw_line, (bytes, bytearray)) else str(raw_line).strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            read_count += 1
            p = str(rec.get("path") or "")
            if from_prefix and p.startswith(from_prefix):
                p = to_prefix + p[len(from_prefix):]
            if p not in existing:
                unmatched_count += 1
                continue
            cur_an, cur_ver = existing[p]
            inc_ver = int(rec.get("analysis_version") or 1)
            if not force and cur_an == 1 and cur_ver >= inc_ver:
                skipped_existing += 1
                continue
            vals = tuple(rec.get(c) for c in update_cols) + (p,)
            batch.append(vals)
            existing[p] = (1, inc_ver)
            updated_count += 1
            if len(batch) >= 500:
                conn.executemany(update_sql, batch)
                conn.commit()
                batch.clear()

    if isinstance(input_source, (str, os.PathLike)):
        in_path = str(input_source)
        with open(in_path, "rb") as raw_fh:
            magic = raw_fh.read(2)
            raw_fh.seek(0)
            if magic == b"\x1f\x8b":
                with gzip.GzipFile(fileobj=raw_fh, mode="rb") as gz_fh:
                    _process_stream(gz_fh)
            else:
                _process_stream(raw_fh)
    else:
        with gzip.GzipFile(fileobj=input_source, mode="rb") as gz_fh:
            _process_stream(gz_fh)

    if batch:
        conn.executemany(update_sql, batch)
        conn.commit()
        batch.clear()

    return {
        "read": read_count,
        "updated": updated_count,
        "skipped_up_to_date": skipped_existing,
        "unmatched": unmatched_count,
    }


# --- Recommendations Wall ("Mur des pépites") ---


def create_recommendation(
    conn: sqlite3.Connection,
    user_id: Optional[int],
    item_type: str,
    item_key: str,
    artist: str = "",
    album: str = "",
    title: str = "",
    cover_path: str = "",
    note: str = "",
) -> Dict[str, Any]:
    if item_type not in ("track", "album"):
        raise ValueError("item_type doit être 'track' ou 'album'.")
    clean_note = (note or "").strip()[:320]
    now = time.time()
    cur = conn.execute(
        """
        INSERT INTO recommendations (user_id, item_type, item_key, artist, album, title, cover_path, note, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            int(user_id) if user_id is not None else None,
            item_type,
            item_key,
            (artist or "").strip(),
            (album or "").strip(),
            (title or "").strip(),
            cover_path or "",
            clean_note,
            now,
        ),
    )
    conn.commit()
    rec_id = int(cur.lastrowid)
    items = list_recommendations(conn, viewer_user_id=user_id, limit=1, rec_id=rec_id)
    return items[0]


def list_recommendations(
    conn: sqlite3.Connection,
    viewer_user_id: Optional[int] = None,
    limit: int = 80,
    rec_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    where = "WHERE r.id = ?" if rec_id is not None else ""
    args: List[Any] = [int(rec_id)] if rec_id is not None else []
    args.append(max(1, min(200, int(limit))))
    rows = conn.execute(
        f"""
        SELECT r.*,
               COALESCE(u.username, 'local') AS username,
               COALESCE(NULLIF(u.display_name, ''), COALESCE(u.username, 'local')) AS display_name,
               (SELECT COUNT(*) FROM recommendation_likes rl WHERE rl.rec_id = r.id) AS like_count
        FROM recommendations r
        LEFT JOIN users u ON u.id = r.user_id
        {where}
        ORDER BY r.created_at DESC
        LIMIT ?
        """,
        tuple(args),
    ).fetchall()
    liked_ids: set[int] = set()
    if viewer_user_id is not None and rows:
        liked_rows = conn.execute(
            "SELECT rec_id FROM recommendation_likes WHERE user_id = ?",
            (int(viewer_user_id),),
        ).fetchall()
        liked_ids = {int(lr["rec_id"]) for lr in liked_rows}
    out: List[Dict[str, Any]] = []
    for r in rows:
        rid = int(r["id"])
        out.append(
            {
                "id": rid,
                "user_id": r["user_id"],
                "username": r["username"],
                "display_name": r["display_name"],
                "item_type": r["item_type"],
                "item_key": r["item_key"],
                "artist": r["artist"],
                "album": r["album"],
                "title": r["title"],
                "cover_path": r["cover_path"],
                "note": r["note"],
                "created_at": float(r["created_at"]),
                "like_count": int(r["like_count"] or 0),
                "liked": rid in liked_ids,
            }
        )
    return out


def toggle_recommendation_like(conn: sqlite3.Connection, rec_id: int, user_id: int) -> Tuple[bool, int]:
    exists = conn.execute("SELECT 1 FROM recommendations WHERE id = ?", (int(rec_id),)).fetchone()
    if not exists:
        raise KeyError("Recommandation introuvable.")
    has_like = conn.execute(
        "SELECT 1 FROM recommendation_likes WHERE rec_id = ? AND user_id = ?",
        (int(rec_id), int(user_id)),
    ).fetchone()
    if has_like:
        conn.execute(
            "DELETE FROM recommendation_likes WHERE rec_id = ? AND user_id = ?",
            (int(rec_id), int(user_id)),
        )
        liked = False
    else:
        conn.execute(
            "INSERT INTO recommendation_likes (rec_id, user_id, created_at) VALUES (?, ?, ?)",
            (int(rec_id), int(user_id), time.time()),
        )
        liked = True
    conn.commit()
    cnt = int(
        conn.execute("SELECT COUNT(*) FROM recommendation_likes WHERE rec_id = ?", (int(rec_id),)).fetchone()[0]
    )
    return liked, cnt


def delete_recommendation(conn: sqlite3.Connection, rec_id: int) -> bool:
    cur = conn.execute("DELETE FROM recommendations WHERE id = ?", (int(rec_id),))
    conn.commit()
    return cur.rowcount > 0


# --- Guest Share Links (expiring / revocable) ---


def create_share_link(
    conn: sqlite3.Connection,
    item_type: str,
    item_key: str,
    title: str,
    created_by: Optional[int] = None,
    expires_days: Optional[float] = 7.0,
) -> Dict[str, Any]:
    import secrets as _secrets

    if item_type not in ("track", "album", "playlist"):
        raise ValueError("item_type doit être 'track', 'album' ou 'playlist'.")
    token = _secrets.token_urlsafe(9).replace("-", "").replace("_", "")[:12]
    now = time.time()
    exp = (now + float(expires_days) * 86400.0) if (expires_days is not None and float(expires_days) > 0) else None
    conn.execute(
        """
        INSERT INTO share_links (token, item_type, item_key, title, created_by, created_at, expires_at, views)
        VALUES (?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (token, item_type, item_key, (title or "")[:160], int(created_by) if created_by is not None else None, now, exp),
    )
    conn.commit()
    return get_share_link(conn, token) or {}


def get_share_link(conn: sqlite3.Connection, token: str) -> Optional[Dict[str, Any]]:
    r = conn.execute(
        """
        SELECT s.*, COALESCE(u.username, 'local') AS creator_username,
               COALESCE(NULLIF(u.display_name, ''), COALESCE(u.username, 'local')) AS creator_name
        FROM share_links s
        LEFT JOIN users u ON u.id = s.created_by
        WHERE s.token = ?
        """,
        (token,),
    ).fetchone()
    if not r:
        return None
    exp = r["expires_at"]
    expired = bool(exp is not None and time.time() > float(exp))
    return {
        "token": r["token"],
        "item_type": r["item_type"],
        "item_key": r["item_key"],
        "title": r["title"],
        "created_by": r["created_by"],
        "creator_username": r["creator_username"],
        "creator_name": r["creator_name"],
        "created_at": float(r["created_at"]),
        "expires_at": float(exp) if exp is not None else None,
        "expired": expired,
        "views": int(r["views"] or 0),
    }


def increment_share_views(conn: sqlite3.Connection, token: str) -> None:
    conn.execute("UPDATE share_links SET views = views + 1 WHERE token = ?", (token,))
    conn.commit()


def list_share_links(conn: sqlite3.Connection, created_by: Optional[int] = None, is_admin: bool = False) -> List[Dict[str, Any]]:
    if is_admin or created_by is None:
        rows = conn.execute(
            """
            SELECT s.*, COALESCE(u.username, 'local') AS creator_username,
                   COALESCE(NULLIF(u.display_name, ''), COALESCE(u.username, 'local')) AS creator_name
            FROM share_links s
            LEFT JOIN users u ON u.id = s.created_by
            ORDER BY s.created_at DESC
            LIMIT 100
            """
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT s.*, COALESCE(u.username, 'local') AS creator_username,
                   COALESCE(NULLIF(u.display_name, ''), COALESCE(u.username, 'local')) AS creator_name
            FROM share_links s
            LEFT JOIN users u ON u.id = s.created_by
            WHERE s.created_by = ?
            ORDER BY s.created_at DESC
            LIMIT 100
            """,
            (int(created_by),),
        ).fetchall()
    now = time.time()
    out: List[Dict[str, Any]] = []
    for r in rows:
        exp = r["expires_at"]
        out.append(
            {
                "token": r["token"],
                "item_type": r["item_type"],
                "item_key": r["item_key"],
                "title": r["title"],
                "created_by": r["created_by"],
                "creator_username": r["creator_username"],
                "creator_name": r["creator_name"],
                "created_at": float(r["created_at"]),
                "expires_at": float(exp) if exp is not None else None,
                "expired": bool(exp is not None and now > float(exp)),
                "views": int(r["views"] or 0),
            }
        )
    return out


def delete_share_link(conn: sqlite3.Connection, token: str) -> bool:
    cur = conn.execute("DELETE FROM share_links WHERE token = ?", (token,))
    conn.commit()
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Alexa remote speakers (Voice Monkey / Home Assistant / custom webhooks)
# ---------------------------------------------------------------------------


def list_alexa_speakers(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, name, webhook_url, method, body_json, created_at FROM alexa_speakers ORDER BY name COLLATE NOCASE ASC, id ASC"
    ).fetchall()
    return [
        {
            "id": int(r["id"]),
            "name": str(r["name"] or ""),
            "webhook_url": str(r["webhook_url"] or ""),
            "method": str(r["method"] or "GET").upper(),
            "body_json": str(r["body_json"] or ""),
            "created_at": float(r["created_at"] or 0.0),
        }
        for r in rows
    ]


def get_alexa_speaker(conn: sqlite3.Connection, speaker_id: int) -> Optional[Dict[str, Any]]:
    r = conn.execute(
        "SELECT id, name, webhook_url, method, body_json, created_at FROM alexa_speakers WHERE id = ?",
        (int(speaker_id),),
    ).fetchone()
    if not r:
        return None
    return {
        "id": int(r["id"]),
        "name": str(r["name"] or ""),
        "webhook_url": str(r["webhook_url"] or ""),
        "method": str(r["method"] or "GET").upper(),
        "body_json": str(r["body_json"] or ""),
        "created_at": float(r["created_at"] or 0.0),
    }


def save_alexa_speaker(
    conn: sqlite3.Connection,
    name: str,
    webhook_url: str,
    method: str = "GET",
    body_json: str = "",
    speaker_id: Optional[int] = None,
) -> Dict[str, Any]:
    clean_name = sanitize_utf8((name or "").strip())[:80]
    clean_url = (webhook_url or "").strip()
    clean_method = "POST" if str(method or "GET").strip().upper() == "POST" else "GET"
    clean_body = sanitize_utf8((body_json or "").strip())[:4000]
    now = time.time()
    if speaker_id is not None:
        conn.execute(
            "UPDATE alexa_speakers SET name = ?, webhook_url = ?, method = ?, body_json = ? WHERE id = ?",
            (clean_name, clean_url, clean_method, clean_body, int(speaker_id)),
        )
        conn.commit()
        res = get_alexa_speaker(conn, int(speaker_id))
        if res:
            return res
    cur = conn.execute(
        "INSERT INTO alexa_speakers (name, webhook_url, method, body_json, created_at) VALUES (?, ?, ?, ?, ?)",
        (clean_name, clean_url, clean_method, clean_body, now),
    )
    conn.commit()
    return get_alexa_speaker(conn, int(cur.lastrowid)) or {
        "id": int(cur.lastrowid),
        "name": clean_name,
        "webhook_url": clean_url,
        "method": clean_method,
        "body_json": clean_body,
        "created_at": now,
    }


def delete_alexa_speaker(conn: sqlite3.Connection, speaker_id: int) -> bool:
    cur = conn.execute("DELETE FROM alexa_speakers WHERE id = ?", (int(speaker_id),))
    conn.commit()
    return cur.rowcount > 0

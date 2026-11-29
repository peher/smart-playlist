"""M3U / M3U8 playlist export and import (with smart path resolution against the library)."""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import unquote

from .db import (
    DEFAULT_LIBRARY_DIR,
    SavedPlaylist,
    Track,
    ensure_track_indexed,
    load_tracks,
    normalize_search,
    save_playlist,
)

PLAYLIST_EXTENSIONS = {".m3u", ".m3u8"}


@dataclass
class ImportReport:
    playlist: Optional[SavedPlaylist]
    source_path: str
    total_entries: int
    matched: int
    missing: List[str]
    unanalyzed: int


def write_m3u8(
    tracks: Sequence[Track],
    output_path: str,
    relative_paths: bool = False,
) -> str:
    """Write tracks to an Extended M3U8 file (UTF-8)."""
    abs_out = os.path.abspath(output_path)
    out_dir = os.path.dirname(abs_out)
    os.makedirs(out_dir, exist_ok=True)

    lines = ["#EXTM3U"]
    for t in tracks:
        dur = int(round(t.duration)) if t.duration and t.duration > 0 else -1
        label = f"{t.artist} - {t.title}" if t.artist else t.title
        lines.append(f"#EXTINF:{dur},{label}")
        if relative_paths:
            try:
                track_ref = os.path.relpath(t.path, out_dir)
            except ValueError:
                track_ref = t.path
        else:
            track_ref = t.path
        lines.append(track_ref)

    with open(abs_out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")

    return abs_out


def _read_playlist_lines(m3u_path: str) -> List[str]:
    """Read an M3U/M3U8 file with UTF-8 (BOM-safe) and Latin-1/CP1252 fallback."""
    raw = Path(m3u_path).read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", errors="replace")
    return text.splitlines()


def parse_m3u_entries(m3u_path: str) -> List[str]:
    """Return raw track path entries from an M3U/M3U8 file (ignoring comments & blank lines)."""
    entries: List[str] = []
    for line in _read_playlist_lines(m3u_path):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        entries.append(s)
    return entries


def _normalize_entry_path(raw_entry: str) -> str:
    s = raw_entry.strip()
    if s.lower().startswith("file://"):
        s = unquote(s[7:])
        # file:///C:/... on Windows
        if re.match(r"^/[A-Za-z]:/", s):
            s = s[1:]
    s = s.replace("\\", "/")
    return s


def _build_track_lookup(tracks: Sequence[Track]) -> Tuple[Dict[str, Track], Dict[str, Track], Dict[str, Track], Dict[str, List[Track]]]:
    """Build multi-level lookup tables for resolving remapped/Windows/relative playlist paths."""
    by_exact: Dict[str, Track] = {}
    by_tail3: Dict[str, Track] = {}
    by_tail2: Dict[str, Track] = {}
    by_basename: Dict[str, List[Track]] = {}

    for t in tracks:
        norm_p = os.path.normpath(t.path)
        by_exact[norm_p] = t
        parts = Path(norm_p).parts
        if len(parts) >= 3:
            by_tail3[normalize_search("/".join(parts[-3:]))] = t
        if len(parts) >= 2:
            by_tail2[normalize_search("/".join(parts[-2:]))] = t
        by_basename.setdefault(normalize_search(parts[-1]), []).append(t)

    return by_exact, by_tail3, by_tail2, by_basename


def _is_inside_dir(path: str, base_dir: str) -> bool:
    try:
        return os.path.commonpath([os.path.abspath(path), os.path.abspath(base_dir)]) == os.path.abspath(base_dir)
    except ValueError:
        return False


def _resolve_entry(
    raw_entry: str,
    m3u_dir: str,
    library_dir: str,
    conn: sqlite3.Connection,
    by_exact: Dict[str, Track],
    by_tail3: Dict[str, Track],
    by_tail2: Dict[str, Track],
    by_basename: Dict[str, List[Track]],
) -> Optional[Track]:
    entry = _normalize_entry_path(raw_entry)
    if not entry:
        return None

    abs_lib = os.path.abspath(library_dir)

    # 1. Direct candidates strictly inside library_dir (never prefer an alias mount like /oeuf/mp3 over /stock/mp3!)
    lib_candidates: List[str] = []
    if entry.startswith("/"):
        norm_abs = os.path.normpath(entry)
        if _is_inside_dir(norm_abs, abs_lib):
            lib_candidates.append(norm_abs)
    else:
        no_drive = re.sub(r"^[A-Za-z]:/+", "", entry)
        for cand in (
            os.path.normpath(os.path.join(m3u_dir, entry)),
            os.path.normpath(os.path.join(abs_lib, entry)),
            os.path.normpath(os.path.join(abs_lib, no_drive)),
        ):
            if _is_inside_dir(cand, abs_lib) and cand not in lib_candidates:
                lib_candidates.append(cand)

    for cand in lib_candidates:
        if cand in by_exact:
            return by_exact[cand]
        if os.path.isfile(cand):
            tr = ensure_track_indexed(conn, cand, library_dir=library_dir)
            if tr is not None:
                by_exact[os.path.normpath(tr.path)] = tr
                return tr

    # 2. Remapped mountpoint / alias / Windows path -> match against library_dir in SQLite or on disk
    stripped = re.sub(r"^[A-Za-z]:/+", "", entry).lstrip("/")
    parts = [p for p in stripped.split("/") if p and p != "."]
    if len(parts) >= 3:
        k3 = normalize_search("/".join(parts[-3:]))
        if k3 in by_tail3:
            return by_tail3[k3]
    if len(parts) >= 2:
        k2 = normalize_search("/".join(parts[-2:]))
        if k2 in by_tail2:
            return by_tail2[k2]
    if parts:
        for k in (3, 2):
            if len(parts) >= k:
                disk_cand = os.path.join(abs_lib, *parts[-k:])
                if os.path.isfile(disk_cand):
                    tr = ensure_track_indexed(conn, disk_cand, library_dir=library_dir)
                    if tr is not None:
                        by_exact[os.path.normpath(tr.path)] = tr
                        return tr
        matches = by_basename.get(normalize_search(parts[-1]), [])
        if len(matches) == 1:
            return matches[0]

    return None


def import_m3u_file(
    conn: sqlite3.Connection,
    m3u_path: str,
    library_dir: str = DEFAULT_LIBRARY_DIR,
    name: Optional[str] = None,
) -> ImportReport:
    """Import an existing .m3u/.m3u8 file into the SQLite playlists table."""
    abs_m3u = os.path.abspath(os.path.expanduser(m3u_path))
    if not os.path.isfile(abs_m3u):
        raise FileNotFoundError(f"Fichier playlist introuvable : {abs_m3u}")

    m3u_dir = os.path.dirname(abs_m3u)
    entries = parse_m3u_entries(abs_m3u)
    all_tracks = [t for t in load_tracks(conn, analyzed_only=False) if _is_inside_dir(t.path, library_dir)]
    by_exact, by_tail3, by_tail2, by_basename = _build_track_lookup(all_tracks)

    matched_tracks: List[Track] = []
    missing: List[str] = []

    for raw in entries:
        tr = _resolve_entry(
            raw, m3u_dir, library_dir, conn, by_exact, by_tail3, by_tail2, by_basename
        )
        if tr is not None:
            matched_tracks.append(tr)
        else:
            missing.append(raw)

    pl_name = (name or Path(abs_m3u).stem).strip()
    saved: Optional[SavedPlaylist] = None
    if matched_tracks:
        saved = save_playlist(
            conn,
            name=pl_name,
            tracks=matched_tracks,
            kind="imported",
            params={"imported_from": abs_m3u},
            order_mode="imported",
            source_path=abs_m3u,
        )

    unanalyzed = sum(1 for t in matched_tracks if not t.analyzed)
    return ImportReport(
        playlist=saved,
        source_path=abs_m3u,
        total_entries=len(entries),
        matched=len(matched_tracks),
        missing=missing,
        unanalyzed=unanalyzed,
    )


def import_m3u_path(
    conn: sqlite3.Connection,
    path: str,
    library_dir: str = DEFAULT_LIBRARY_DIR,
    name: Optional[str] = None,
) -> List[ImportReport]:
    """Import either a single .m3u/.m3u8 file or all .m3u/.m3u8 files inside a directory."""
    abs_target = os.path.abspath(os.path.expanduser(path))
    if os.path.isfile(abs_target):
        return [import_m3u_file(conn, abs_target, library_dir=library_dir, name=name)]

    if os.path.isdir(abs_target):
        files: List[str] = []
        for root, dirs, fnames in os.walk(abs_target):
            dirs.sort()
            for f in sorted(fnames):
                if os.path.splitext(f)[1].lower() in PLAYLIST_EXTENSIONS:
                    files.append(os.path.join(root, f))
        return [import_m3u_file(conn, fp, library_dir=library_dir) for fp in files]

    raise FileNotFoundError(f"Chemin introuvable : {abs_target}")

"""Migrate users, passwords (enc:hex), stars, and playlists from a Subsonic MySQL DB."""

from __future__ import annotations

import os
import sqlite3
import subprocess
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .auth import create_user, get_user_by_username
from .db import (
    _row_to_track,
    get_playlist,
    save_playlist,
    star_item,
)
from .subsonic import _album_key


def decode_subsonic_mysql_password(raw: str) -> str:
    """Decode Subsonic's stored `enc:<hex>` password (or return plaintext)."""
    if raw.startswith("enc:"):
        return bytes.fromhex(raw[4:]).decode("utf-8")
    return raw


def _query_mysql(
    sql: str,
    mysql_user: str,
    mysql_password: str,
    mysql_db: str,
    mysql_host: str = "localhost",
) -> List[List[str]]:
    env = dict(os.environ)
    env["MYSQL_PWD"] = mysql_password
    cmd = [
        "mysql",
        "--batch",
        "--raw",
        "--skip-column-names",
        "--default-character-set=utf8mb4",
        "-h",
        mysql_host,
        "-u",
        mysql_user,
        mysql_db,
        "-e",
        sql,
    ]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
    rows: List[List[str]] = []
    for line in proc.stdout.splitlines():
        if not line:
            continue
        rows.append(line.split("\t"))
    return rows


def migrate_from_subsonic_mysql(
    conn: sqlite3.Connection,
    db_path: str,
    mysql_user: str = "subsonic",
    mysql_password: str = "",
    mysql_db: str = "subsonic",
    mysql_host: str = "localhost",
    exclude_users: Optional[Sequence[str]] = None,
    migrate_stars: bool = True,
    migrate_playlists: bool = True,
    default_existing_owner: str = "Pat",
) -> Dict[str, Any]:
    """Import users, stars (tracks/albums/artists), and playlists from Subsonic MySQL."""
    excluded = {u.strip().lower() for u in (exclude_users or []) if u.strip()}

    # 1. Users & roles (role_id = 1 is admin in Subsonic)
    admin_rows = _query_mysql(
        "SELECT username FROM user_role WHERE role_id = 1",
        mysql_user, mysql_password, mysql_db, mysql_host,
    )
    admin_set = {r[0].strip().lower() for r in admin_rows if r}

    user_rows = _query_mysql(
        "SELECT username, password FROM user ORDER BY username",
        mysql_user, mysql_password, mysql_db, mysql_host,
    )

    users_created: List[str] = []
    users_skipped: List[str] = []
    user_id_map: Dict[str, int] = {}

    for cols in user_rows:
        if len(cols) < 2:
            continue
        uname, raw_pw = cols[0].strip(), cols[1]
        if uname.lower() in excluded:
            users_skipped.append(f"{uname} (exclu)")
            continue
        existing = get_user_by_username(conn, uname)
        if existing:
            user_id_map[uname.lower()] = existing.id
            users_skipped.append(f"{uname} (déjà présent)")
            continue
        plain_pw = decode_subsonic_mysql_password(raw_pw)
        role = "admin" if uname.lower() in admin_set else "user"
        created = create_user(conn, db_path, uname, plain_pw, role=role, allow_short_password=True)
        user_id_map[uname.lower()] = created.id
        users_created.append(f"{created.username} ({created.role})")

    # Assign default owner (e.g. Pat) to pre-existing unowned playlists if present
    default_owner = get_user_by_username(conn, default_existing_owner)
    if default_owner:
        conn.execute("UPDATE playlists SET owner_id = ? WHERE owner_id IS NULL", (default_owner.id,))
        conn.commit()

    # Build fast set of valid track paths in SQLite
    valid_paths = {r["path"] for r in conn.execute("SELECT path FROM tracks").fetchall()}

    # 2. Starred items (tracks, albums, artists)
    stars_tracks = 0
    stars_albums = 0
    stars_artists = 0
    stars_unmatched = 0

    if migrate_stars:
        smf_rows = _query_mysql(
            """
            SELECT smf.username, COALESCE(mf.type, ''), COALESCE(mf.path, ''),
                   COALESCE(mf.artist, ''), COALESCE(mf.album, ''), COALESCE(mf.title, '')
            FROM starred_media_file smf
            JOIN media_file mf ON mf.id = smf.media_file_id
            """,
            mysql_user, mysql_password, mysql_db, mysql_host,
        )
        for cols in smf_rows:
            if len(cols) < 6:
                continue
            uname, mtype, mpath, mart, malb, mtit = (c.strip() for c in cols[:6])
            uid = user_id_map.get(uname.lower())
            if uid is None:
                continue
            if mtype == "MUSIC":
                if mpath in valid_paths:
                    star_item(conn, uid, "track", mpath)
                    stars_tracks += 1
                else:
                    stars_unmatched += 1
            elif mtype == "ALBUM":
                alb_name = malb or mtit or os.path.basename(mpath)
                art_name = mart or os.path.basename(os.path.dirname(mpath))
                if art_name and alb_name:
                    star_item(conn, uid, "album", _album_key(art_name, alb_name))
                    stars_albums += 1
            elif mtype == "DIRECTORY":
                art_name = mart or os.path.basename(mpath)
                if art_name:
                    star_item(conn, uid, "artist", art_name)
                    stars_artists += 1

        salb_rows = _query_mysql(
            """
            SELECT sa.username, COALESCE(a.artist, ''), COALESCE(a.name, '')
            FROM starred_album sa
            JOIN album a ON a.id = sa.album_id
            """,
            mysql_user, mysql_password, mysql_db, mysql_host,
        )
        for cols in salb_rows:
            if len(cols) < 3:
                continue
            uname, art_name, alb_name = cols[0].strip(), cols[1].strip(), cols[2].strip()
            uid = user_id_map.get(uname.lower())
            if uid is not None and art_name and alb_name:
                star_item(conn, uid, "album", _album_key(art_name, alb_name))
                stars_albums += 1

        sart_rows = _query_mysql(
            """
            SELECT sa.username, COALESCE(a.name, '')
            FROM starred_artist sa
            JOIN artist a ON a.id = sa.artist_id
            """,
            mysql_user, mysql_password, mysql_db, mysql_host,
        )
        for cols in sart_rows:
            if len(cols) < 2:
                continue
            uname, art_name = cols[0].strip(), cols[1].strip()
            uid = user_id_map.get(uname.lower())
            if uid is not None and art_name:
                star_item(conn, uid, "artist", art_name)
                stars_artists += 1

    # 3. Playlists (skipping names already in SQLite, preserving owner_id and is_public)
    playlists_imported: List[str] = []
    playlists_skipped: List[str] = []

    if migrate_playlists:
        pl_rows = _query_mysql(
            "SELECT id, username, name, is_public FROM playlist ORDER BY id ASC",
            mysql_user, mysql_password, mysql_db, mysql_host,
        )
        for cols in pl_rows:
            if len(cols) < 4:
                continue
            pl_id_s, uname, pl_name, is_pub_s = cols[0].strip(), cols[1].strip(), cols[2].strip(), cols[3].strip()
            if not pl_name or not pl_id_s.isdigit():
                continue
            uid = user_id_map.get(uname.lower())
            if uid is None:
                playlists_skipped.append(f"{pl_name} (utilisateur {uname} exclu)")
                continue
            existing_pl, _ = get_playlist(conn, pl_name)
            if existing_pl is not None:
                playlists_skipped.append(f"{pl_name} (déjà en base)")
                continue

            pf_rows = _query_mysql(
                f"""
                SELECT mf.path
                FROM playlist_file pf
                JOIN media_file mf ON mf.id = pf.media_file_id
                WHERE pf.playlist_id = {int(pl_id_s)}
                ORDER BY pf.id ASC
                """,
                mysql_user, mysql_password, mysql_db, mysql_host,
            )
            pl_paths = [r[0] for r in pf_rows if r and r[0] in valid_paths]
            if not pl_paths:
                playlists_skipped.append(f"{pl_name} (0 piste trouvée)")
                continue

            track_map = {}
            for i in range(0, len(pl_paths), 400):
                chunk = pl_paths[i : i + 400]
                ph = ",".join("?" for _ in chunk)
                for tr_row in conn.execute(f"SELECT * FROM tracks WHERE path IN ({ph})", tuple(chunk)).fetchall():
                    track_map[tr_row["path"]] = _row_to_track(tr_row)
            ordered_tracks = [track_map[p] for p in pl_paths if p in track_map]

            is_pub = is_pub_s in ("1", "true", "True")
            save_playlist(
                conn,
                name=pl_name,
                tracks=ordered_tracks,
                kind="subsonic",
                order_mode="manual",
                owner_id=uid,
                is_public=is_pub,
            )
            vis_label = "publique" if is_pub else "privée"
            playlists_imported.append(f"{pl_name} ({len(ordered_tracks)} titres, {uname}, {vis_label})")

    return {
        "users_created": users_created,
        "users_skipped": users_skipped,
        "stars_tracks": stars_tracks,
        "stars_albums": stars_albums,
        "stars_artists": stars_artists,
        "stars_unmatched": stars_unmatched,
        "playlists_imported": playlists_imported,
        "playlists_skipped": playlists_skipped,
    }

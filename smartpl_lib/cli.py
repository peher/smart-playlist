"""Interactive French terminal wizard and CLI for smart-playlist."""

from __future__ import annotations

import argparse
import datetime
import getpass
import os
import re
import shlex
import sqlite3
import subprocess
import sys
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import __version__
from .auth import (
    create_user,
    delete_user,
    list_users,
    set_user_active,
    set_user_password,
    set_user_role,
)
from .db import (
    DEFAULT_DB_PATH,
    DEFAULT_LIBRARY_DIR,
    SavedPlaylist,
    Track,
    backup_db,
    delete_playlist,
    export_analysis_bundle,
    get_playlist,
    get_playlist_track_paths,
    get_stats,
    import_analysis_bundle,
    list_playlists,
    load_tracks,
    open_db,
    query_play_logs,
    rename_playlist,
    save_playlist,
    sync_library,
    update_playlist_export,
)
from .engine import (
    MOODS,
    CustomCriteria,
    generate_custom_playlist,
    generate_mood_playlist,
    generate_similar_playlist,
    order_tracks,
    search_artists,
    search_tracks,
)
from .m3u import ImportReport, import_m3u_path, write_m3u8
from .subsonic_migrate import migrate_from_subsonic_mysql
from .web import serve_web

USE_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def _c(text: str, code: str) -> str:
    if not USE_COLOR:
        return text
    return f"\033[{code}m{text}\033[0m"


def bold(s: str) -> str:
    return _c(s, "1")


def cyan(s: str) -> str:
    return _c(s, "36")


def green(s: str) -> str:
    return _c(s, "32")


def yellow(s: str) -> str:
    return _c(s, "33")


def red(s: str) -> str:
    return _c(s, "31")


def dim(s: str) -> str:
    return _c(s, "2")


def fmt_duration(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h > 0:
        return f"{h}h{m:02d}m{sec:02d}s"
    return f"{m:d}:{sec:02d}"


def fmt_date(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def fmt_size_mb(size_bytes: int | float) -> str:
    mb = max(0.0, float(size_bytes)) / (1024.0 * 1024.0)
    return f"{mb:.1f} Mo"


def energy_bar(val: float, width: int = 5) -> str:
    filled = max(0, min(width, int(round(val * width))))
    return "█" * filled + "░" * (width - filled)


def trunc(s: str, width: int) -> str:
    if len(s) <= width:
        return s
    return s[: max(1, width - 1)] + "…"


def slugify(text: str) -> str:
    s = re.sub(r"[^\w\s-]", "", text, flags=re.U).strip().lower()
    s = re.sub(r"[-\s]+", "_", s)
    return s or "playlist"


def ask(prompt: str, default: Optional[str] = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    try:
        ans = input(f"{prompt}{suffix} : ").strip()
    except EOFError:
        return default or ""
    return ans if ans else (default or "")


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    hint = "O/n" if default else "o/N"
    while True:
        ans = ask(f"{prompt} ({hint})").lower()
        if not ans:
            return default
        if ans in ("o", "oui", "y", "yes"):
            return True
        if ans in ("n", "non", "no"):
            return False
        print(yellow("Répondez par o (oui) ou n (non)."))


def ask_int(
    prompt: str,
    default: Optional[int] = None,
    min_v: Optional[int] = None,
    max_v: Optional[int] = None,
) -> Optional[int]:
    while True:
        raw = ask(prompt, str(default) if default is not None else None)
        if raw == "":
            return None
        try:
            v = int(raw)
        except ValueError:
            print(yellow("Veuillez entrer un nombre entier."))
            continue
        if min_v is not None and v < min_v:
            print(yellow(f"Minimum autorisé : {min_v}."))
            continue
        if max_v is not None and v > max_v:
            print(yellow(f"Maximum autorisé : {max_v}."))
            continue
        return v


def ask_float(
    prompt: str,
    default: Optional[float] = None,
    min_v: Optional[float] = None,
    max_v: Optional[float] = None,
) -> Optional[float]:
    while True:
        raw = ask(prompt, str(default) if default is not None else None)
        if raw == "":
            return None
        try:
            v = float(raw.replace(",", "."))
        except ValueError:
            print(yellow("Veuillez entrer un nombre valide."))
            continue
        if min_v is not None and v < min_v:
            print(yellow(f"Minimum autorisé : {min_v}."))
            continue
        if max_v is not None and v > max_v:
            print(yellow(f"Maximum autorisé : {max_v}."))
            continue
        return v


def print_progress(phase: str, done: int, total: int, elapsed: float) -> None:
    if total <= 0:
        return
    pct = done * 100.0 / total
    rate = done / elapsed if elapsed > 0.1 else 0.0
    eta = (total - done) / rate if rate > 0 else 0.0
    label = "Tags ID3" if phase == "tags" else "Analyse audio"
    bar_w = 24
    filled = int(round(bar_w * done / total))
    bar = "█" * filled + "░" * (bar_w - filled)
    msg = (
        f"\r  {label:14} [{bar}] {done}/{total} ({pct:5.1f}%) "
        f"| {rate:4.1f}/s | reste ~{fmt_duration(eta)}   "
    )
    sys.stdout.write(msg)
    sys.stdout.flush()
    if done >= total:
        sys.stdout.write("\n")
        sys.stdout.flush()


def run_index(
    conn: sqlite3.Connection,
    library_dir: str,
    workers: Optional[int] = None,
    tags_only: bool = False,
    upgrade: bool = False,
    playlists_first: bool = False,
    playlists_only: bool = False,
    limit: Optional[int] = None,
) -> None:
    print()
    if playlists_only:
        label = "Analyse audio des playlists enregistrées uniquement"
    elif playlists_first:
        label = "Indexation (playlists en priorité) de"
    elif upgrade:
        label = "Indexation + mise à niveau audio v2 de"
    else:
        label = "Indexation incrémentale de"
    print(bold(f"{label} : {library_dir}" if not playlists_only else label))
    print(dim("(Vous pouvez interrompre avec Ctrl+C à tout moment ; la progression est sauvegardée.)"))
    try:
        res = sync_library(
            conn,
            library_dir=library_dir,
            workers=workers,
            tags_only=tags_only,
            upgrade=upgrade,
            playlists_first=playlists_first,
            playlists_only=playlists_only,
            limit=limit,
            progress_cb=print_progress,
        )
    except FileNotFoundError as exc:
        print(red(f"\nErreur : {exc}"))
        return

    print()
    if res["interrupted"]:
        print(yellow("Indexation interrompue proprement (progression enregistrée dans SQLite)."))
    print(
        green(
            f"Terminé : {res['on_disk']} MP3 détectés, {res['tagged']} tags mis à jour, "
            f"{res['analyzed']} analyses audio ajoutées, {res['removed']} supprimés"
            + (f", {res['errors']} erreurs." if res["errors"] else ".")
        )
    )
    bad_paths = res.get("bad_paths") or []
    if bad_paths:
        print(
            yellow(
                f"Attention : {len(bad_paths)} fichier(s) ignoré(s) car leur chemin contient des octets non UTF-8 (probablement Latin-1) :"
            )
        )
        for bp in bad_paths[:10]:
            print(yellow(f"  - {bp}"))
        if len(bad_paths) > 10:
            print(yellow(f"  ... et {len(bad_paths) - 10} autre(s)."))


def _pct_bar(count: int, total: int, width: int = 16) -> str:
    ratio = (count / total) if total > 0 else 0.0
    filled = max(0, min(width, int(round(ratio * width))))
    return f"{'█' * filled}{'░' * (width - filled)} {ratio * 100:4.1f}% ({count})"


def print_stats(conn: sqlite3.Connection, library_dir: str, db_path: str) -> None:
    st = get_stats(conn)
    pls = list_playlists(conn)
    print()
    print(bold("=== Statistiques de la bibliothèque ==="))
    actual_db = conn.execute("PRAGMA database_list").fetchone()["file"] or db_path
    print(f"  Dossier source   : {library_dir}")
    print(f"  Base SQLite      : {actual_db}")
    print(f"  Titres indexés   : {st['total']} (analysés audio : {st['analyzed']}, v2 enrichi : {st['analyzed_v2']})")
    print(f"  Artistes / Albums: {st['artists']} artistes / {st['albums']} albums")
    print(f"  Durée totale     : {fmt_duration(st['total_duration'])}")
    print(f"  Taille totale    : {fmt_size_mb(st['total_size'])}")

    if st["analyzed"]:
        print()
        print(bold("=== Profil acoustique moyen ==="))
        bpm_range = f" (min {st['min_bpm']:.0f} / max {st['max_bpm']:.0f})" if st["max_bpm"] > 0 else ""
        print(f"  Tempo (BPM)      : {st['avg_bpm']:.1f} BPM{bpm_range}")
        print(f"  Énergie          : {st['avg_energy']:.2f} {energy_bar(st['avg_energy'])}")
        print(f"  Brillance        : {st['avg_brightness']:.2f} {energy_bar(st['avg_brightness'])}")
        print(f"  Groove           : {st['avg_groove']:.2f} {energy_bar(st['avg_groove'])}")
        print(f"  Loudness / Dyn.  : {st['avg_lufs']:.1f} LUFS  |  LRA {st['avg_lra']:.1f} LU")
        print(
            f"  Spectre          : Basses {st['avg_bass'] * 100:4.1f}%  |  "
            f"Médiums {st['avg_mid'] * 100:4.1f}%  |  Aigus {st['avg_treble'] * 100:4.1f}%"
        )
        if st["analyzed_v2"]:
            print(
                f"  Texture (v2)     : Acoustique {st['avg_acoustic']:.2f} {energy_bar(st['avg_acoustic'])}  |  "
                f"Vocal {st['avg_vocal']:.2f} {energy_bar(st['avg_vocal'])}"
            )
            print(
                f"  Dynamique (v2)   : Crête {st['avg_crest']:.1f} dB  |  "
                f"Densité {st['avg_onset']:.2f} att./s  |  Variance {st['avg_dyn_var']:.2f}"
            )

        n_an = st["analyzed"]
        c_calm, c_mid_e, c_high_e = st["energy_dist"]
        print()
        print(bold("=== Répartition par énergie & tempo ==="))
        print(f"  Calme (<0.35)    : {_pct_bar(c_calm, n_an)}")
        print(f"  Modéré (0.35-65) : {_pct_bar(c_mid_e, n_an)}")
        print(f"  Énergique (>0.65): {_pct_bar(c_high_e, n_an)}")
        c_slow, c_mid_b, c_fast = st["bpm_dist"]
        n_bpm = c_slow + c_mid_b + c_fast
        if n_bpm > 0:
            print(f"  Lent (<95 BPM)   : {_pct_bar(c_slow, n_bpm)}")
            print(f"  Moyen (95-125)   : {_pct_bar(c_mid_b, n_bpm)}")
            print(f"  Rapide (>125 BPM): {_pct_bar(c_fast, n_bpm)}")

        c_maj, c_min = st["mode_dist"]
        n_mode = c_maj + c_min
        if n_mode > 0:
            print()
            print(bold("=== Tonalités & modes (v2) ==="))
            print(f"  Majeur           : {_pct_bar(c_maj, n_mode)}")
            print(f"  Mineur           : {_pct_bar(c_min, n_mode)}")
            if st["top_keys"]:
                top_k_str = ", ".join(f"{kn} ({cam}): {cnt}" for kn, cam, cnt in st["top_keys"])
                print(f"  Top tonalités    : {top_k_str}")

    if pls:
        tot_pl_tracks = sum(p.track_count for p in pls)
        tot_pl_size = sum(p.total_size for p in pls)
        print()
        print(bold(f"=== Playlists en base ({len(pls)} — {tot_pl_tracks} titres, {fmt_size_mb(tot_pl_size)}) ==="))
        for pl in pls[:10]:
            audio_info = ""
            if pl.analyzed_count > 0:
                bpm_txt = f"{pl.avg_bpm:.0f} BPM" if pl.avg_bpm > 0 else "- BPM"
                audio_info = f", {bpm_txt}, énerg {pl.avg_energy:.2f} {energy_bar(pl.avg_energy)}"
            print(
                f"  - {pl.name:24} ({pl.track_count} titres, "
                f"{fmt_duration(pl.total_duration)}, {fmt_size_mb(pl.total_size)}{audio_info})"
            )
        if len(pls) > 10:
            print(dim(f"  ... et {len(pls) - 10} autre(s) — lancez « smartpl playlists » pour la liste complète."))

    if st["top_genres"]:
        print()
        print(bold("=== Genres principaux ==="))
        for g, cnt in st["top_genres"]:
            print(f"  - {g:24} ({cnt} titres)")


def print_playlist_table(tracks: Sequence[Track], title: str) -> None:
    print()
    total_dur = sum(t.duration for t in tracks)
    total_size = sum(t.size for t in tracks)
    analyzed = [t for t in tracks if t.analyzed]
    summary_parts = [f"{len(tracks)} titres", fmt_duration(total_dur), fmt_size_mb(total_size)]
    if analyzed:
        bpms = [t.bpm for t in analyzed if t.bpm > 0]
        if bpms:
            summary_parts.append(f"moy. {sum(bpms) / len(bpms):.0f} BPM")
        avg_e = sum(t.energy for t in analyzed) / len(analyzed)
        summary_parts.append(f"énerg {avg_e:.2f} {energy_bar(avg_e)}")
    print(bold(f"=== {title} ({' — '.join(summary_parts)}) ==="))
    header = f"{'#':>3}  {'Artiste':20}  {'Titre':26}  {'Genre':13}  {'BPM':>5}  {'Tonalité':10}  {'Énerg':5}  {'Durée':>5}"
    print(cyan(header))
    print(dim("-" * len(header)))
    for i, t in enumerate(tracks, 1):
        bpm_s = f"{t.bpm:5.0f}" if t.analyzed and t.bpm > 0 else "   - "
        ener_s = energy_bar(t.energy) if t.analyzed else "  -  "
        if t.analyzed and t.key_name and t.camelot:
            key_s = f"{t.key_name} ({t.camelot})"
        elif t.analyzed and t.key_name:
            key_s = t.key_name
        else:
            key_s = "-"
        print(
            f"{i:>3}  {trunc(t.artist or '?', 20):20}  {trunc(t.title or '?', 26):26}  "
            f"{trunc(t.genre or '-', 13):13}  {bpm_s}  {trunc(key_s, 10):10}  {ener_s}  {fmt_duration(t.duration):>5}"
        )


def print_saved_playlists(playlists: Sequence[SavedPlaylist]) -> None:
    print()
    if not playlists:
        print(yellow("Aucune playlist enregistrée en base pour le moment."))
        return
    print(bold(f"=== Mes playlists en base ({len(playlists)}) ==="))
    header = (
        f"{'#':>3}  {'Nom':24}  {'Type':8}  {'Titres':>6}  {'Durée':>8}  {'Taille':>9}  "
        f"{'BPM':>5}  {'Énergie':10}  {'Mise à jour':16}"
    )
    print(cyan(header))
    print(dim("-" * len(header)))
    for i, pl in enumerate(playlists, 1):
        bpm_s = f"{pl.avg_bpm:5.0f}" if pl.analyzed_count > 0 and pl.avg_bpm > 0 else "   - "
        ener_s = f"{pl.avg_energy:4.2f} {energy_bar(pl.avg_energy)}" if pl.analyzed_count > 0 else "     -    "
        print(
            f"{i:>3}  {trunc(pl.name, 24):24}  {trunc(pl.kind, 8):8}  {pl.track_count:>6}  "
            f"{fmt_duration(pl.total_duration):>8}  {fmt_size_mb(pl.total_size):>9}  "
            f"{bpm_s}  {ener_s:10}  {fmt_date(pl.updated_at):16}"
        )


def ask_target_and_mix(conn: Optional[sqlite3.Connection] = None) -> Tuple[Optional[float], Optional[int], Optional[float], int, bool]:
    print()
    mode = ask("Objectif : (1) Durée en minutes  (2) Nombre de titres  (3) Taille en Mo", "1")
    target_minutes: Optional[float] = None
    target_count: Optional[int] = None
    target_mb: Optional[float] = None
    if mode == "2":
        target_count = ask_int("Nombre de titres souhaité", 20, min_v=1, max_v=500)
    elif mode == "3":
        target_mb = ask_float("Taille cible en Mo (ex. 700)", 700, min_v=10, max_v=50000)
    else:
        target_minutes = ask_float("Durée cible en minutes", 60, min_v=5, max_v=600)
    max_artist = ask_int("Maximum de titres par artiste (0 = illimité)", 2, min_v=0, max_v=50)
    exclude_used = False
    if conn is not None and list_playlists(conn):
        exclude_used = ask_yes_no(
            "Exclure les titres déjà présents dans vos playlists enregistrées ?",
            default=False,
        )
    return target_minutes, target_count, target_mb, max_artist if max_artist is not None else 2, exclude_used


def default_playlist_dir(library_dir: str) -> str:
    sibling = os.path.join(os.path.dirname(os.path.abspath(library_dir.rstrip("/"))), "playlists")
    if os.path.isdir(sibling) and os.access(sibling, os.W_OK):
        return sibling
    cand = os.path.join(library_dir, "playlists")
    if os.path.isdir(cand) and os.access(cand, os.W_OK):
        return cand
    if os.path.isdir(library_dir) and os.access(library_dir, os.W_OK):
        return cand
    return os.getcwd()


def prompt_export_m3u8(
    tracks: Sequence[Track],
    default_slug: str,
    library_dir: str,
    default_export_path: str = "",
) -> Optional[str]:
    if default_export_path:
        default_dir = os.path.dirname(default_export_path)
        default_name = os.path.basename(default_export_path)
    else:
        default_dir = default_playlist_dir(library_dir)
        today = datetime.date.today().isoformat()
        default_name = f"{slugify(default_slug)}_{today}.m3u8"

    out_dir = ask("Dossier de destination", default_dir)
    fname = ask("Nom du fichier (.m3u8)", default_name)
    if not fname.lower().endswith((".m3u8", ".m3u")):
        fname += ".m3u8"
    rel = ask_yes_no("Utiliser des chemins relatifs (recommandé pour Navidrome/MPD/NAS) ?", default=True)
    out_path = os.path.join(os.path.expanduser(out_dir), fname)
    try:
        written = write_m3u8(tracks, out_path, relative_paths=rel)
        print(green(f"\nFichier M3U8 enregistré : {written}"))
        return written
    except OSError as exc:
        print(red(f"\nErreur d'écriture : {exc}"))
        return None


def preview_and_save_loop(
    conn: sqlite3.Connection,
    playlist: List[Track],
    title: str,
    default_name: str,
    kind: str,
    params: Dict[str, Any],
    order_mode: str,
    library_dir: str,
    regenerate_fn: Callable[[], List[Track]],
    anchor_first: bool = False,
) -> None:
    current = playlist
    cur_order = order_mode
    while True:
        if not current:
            print(yellow("\nAucun titre ne correspond à ces critères."))
            return
        print_playlist_table(current, title)
        print()
        print("Actions :")
        print("  1) Enregistrer en base SQLite + exporter en .m3u8")
        print("  2) Enregistrer uniquement en base SQLite")
        print("  3) Exporter uniquement en .m3u8")
        print("  4) Régénérer (nouveau tirage)")
        print("  5) Changer l'ordre (fluide / montée / descente / pertinence)")
        print("  0) Retour au menu")
        choice = ask("Votre choix", "1")
        if choice in ("1", "2"):
            pl_name = ask("Nom de la playlist en base", default_name)
            exported_path = ""
            if choice == "1":
                exported_path = prompt_export_m3u8(current, pl_name, library_dir) or ""
            try:
                saved = save_playlist(
                    conn,
                    name=pl_name,
                    tracks=current,
                    kind=kind,
                    params=params,
                    order_mode=cur_order,
                    last_export_path=exported_path,
                )
                print(green(f"Playlist enregistrée en base : « {saved.name} » ({saved.track_count} titres)."))
            except ValueError as exc:
                print(red(f"Erreur : {exc}"))
            return
        elif choice == "3":
            prompt_export_m3u8(current, default_name, library_dir)
            return
        elif choice == "4":
            current = regenerate_fn()
        elif choice == "5":
            print("  a) Enchaînement fluide (transitions douces BPM/énergie)")
            print("  b) Montée en puissance (du plus calme au plus énergique)")
            print("  c) Descente calme (du plus énergique au plus doux)")
            print("  d) Ordre de pertinence")
            ord_c = ask("Ordre", "a").lower()
            order_map = {"a": "flow", "b": "ramp_up", "c": "ramp_down", "d": "relevance"}
            cur_order = order_map.get(ord_c, "flow")
            current = order_tracks(current, mode=cur_order, anchor_first=anchor_first and cur_order == "flow")
        elif choice == "0":
            return


def regenerate_from_saved(
    conn: sqlite3.Connection,
    saved: SavedPlaylist,
    all_tracks: Sequence[Track],
    saved_tracks: Sequence[Track],
) -> Optional[List[Track]]:
    """Re-run generation from stored params of a saved playlist."""
    p = saved.params or {}
    exclude_paths = get_playlist_track_paths(conn, exclude_playlist_ids=[saved.id]) if p.get("exclude_used") else None
    if saved.kind == "mood" and p.get("mood") in MOODS:
        return generate_mood_playlist(
            all_tracks,
            p["mood"],
            target_minutes=p.get("target_minutes"),
            target_count=p.get("target_count"),
            target_mb=p.get("target_mb"),
            max_per_artist=p.get("max_per_artist", 2),
            genres=p.get("genres"),
            year_min=p.get("year_min"),
            year_max=p.get("year_max"),
            exclude_paths=exclude_paths,
            order_mode=saved.order_mode if saved.order_mode in ("flow", "ramp_up", "ramp_down", "relevance") else None,
        )
    if saved.kind == "custom":
        crit = CustomCriteria(
            bpm_min=p.get("bpm_min"),
            bpm_max=p.get("bpm_max"),
            energy_min=p.get("energy_min"),
            energy_max=p.get("energy_max"),
            brightness_min=p.get("brightness_min"),
            brightness_max=p.get("brightness_max"),
            vocal_min=p.get("vocal_min"),
            vocal_max=p.get("vocal_max"),
            acoustic_min=p.get("acoustic_min"),
            acoustic_max=p.get("acoustic_max"),
            key_mode=p.get("key_mode"),
            genres=p.get("genres"),
            year_min=p.get("year_min"),
            year_max=p.get("year_max"),
        )
        return generate_custom_playlist(
            all_tracks,
            crit,
            target_minutes=p.get("target_minutes"),
            target_count=p.get("target_count"),
            target_mb=p.get("target_mb"),
            max_per_artist=p.get("max_per_artist", 2),
            exclude_paths=exclude_paths,
            order_mode=saved.order_mode if saved.order_mode in ("flow", "ramp_up", "ramp_down", "relevance") else "flow",
        )
    if saved.kind == "similar":
        by_path = {t.path: t for t in all_tracks}
        seed_paths = p.get("seed_paths") or []
        seeds = [by_path[sp] for sp in seed_paths if sp in by_path]
        if not seeds:
            seeds = [t for t in saved_tracks if t.analyzed]
        if not seeds:
            return None
        return generate_similar_playlist(
            all_tracks,
            seeds,
            target_minutes=p.get("target_minutes"),
            target_count=p.get("target_count"),
            target_mb=p.get("target_mb"),
            max_per_artist=p.get("max_per_artist", 2),
            include_seeds=bool(p.get("include_seeds", True)),
            exclude_paths=exclude_paths,
            order_mode=saved.order_mode if saved.order_mode in ("flow", "ramp_up", "ramp_down", "relevance") else "flow",
        )
    return None


def flow_mood(conn: sqlite3.Connection, tracks: Sequence[Track], library_dir: str) -> None:
    print()
    print(bold("=== Choisissez une ambiance ==="))
    mood_list = list(MOODS.values())
    for i, m in enumerate(mood_list, 1):
        print(f"  {i}) {bold(m.label)} — {dim(m.description)}")
    idx = ask_int("Ambiance", 1, min_v=1, max_v=len(mood_list))
    if idx is None:
        return
    mood = mood_list[idx - 1]

    genres_raw = ask("Filtrer par genre(s) (séparés par virgule, Entrée = tous)", "")
    genres = [g.strip() for g in genres_raw.split(",") if g.strip()] or None

    years_raw = ask("Filtrer par années (ex. 1990-1999 ou 2010-, Entrée = toutes)", "")
    y_min, y_max = parse_year_range(years_raw)

    target_min, target_cnt, target_mb, max_artist, exclude_used = ask_target_and_mix(conn)
    exclude_paths = get_playlist_track_paths(conn) if exclude_used else None
    params = {
        "mood": mood.key,
        "genres": genres,
        "year_min": y_min,
        "year_max": y_max,
        "target_minutes": target_min,
        "target_count": target_cnt,
        "target_mb": target_mb,
        "max_per_artist": max_artist,
        "exclude_used": exclude_used,
    }

    def _gen() -> List[Track]:
        return generate_mood_playlist(
            tracks,
            mood.key,
            target_minutes=target_min,
            target_count=target_cnt,
            target_mb=target_mb,
            max_per_artist=max_artist,
            genres=genres,
            year_min=y_min,
            year_max=y_max,
            exclude_paths=exclude_paths,
        )

    preview_and_save_loop(
        conn,
        _gen(),
        f"Ambiance : {mood.label}",
        mood.label,
        "mood",
        params,
        mood.default_order,
        library_dir,
        _gen,
    )


def flow_similar(conn: sqlite3.Connection, tracks: Sequence[Track], library_dir: str) -> None:
    print()
    print(bold("=== Mode Radio : similarité acoustique ==="))
    kind = ask(
        "Partir d'un : (1) Titre  (2) Artiste  (3) Une playlist  (4) Toutes mes playlists",
        "1",
    )
    seeds: List[Track] = []
    default_name = "Radio"
    include_seed = True
    title = "Radio"

    if kind == "4":
        used_paths = get_playlist_track_paths(conn)
        seeds = [t for t in tracks if t.path in used_paths and t.analyzed]
        if not seeds:
            print(yellow("Aucun titre analysé dans vos playlists enregistrées (lancez smartpl index --playlists-only)."))
            return
        default_name = "Nouvelle compilation"
        include_seed = False
        title = f"Radio dans l'esprit de vos playlists ({len(seeds)} titres de référence)"
    elif kind == "3":
        pls = list_playlists(conn)
        if not pls:
            print(yellow("Aucune playlist enregistrée en base."))
            return
        print_saved_playlists(pls)
        idx = ask_int("Choisissez une playlist source", 1, min_v=1, max_v=len(pls))
        if idx is None:
            return
        pl_meta, pl_tracks = get_playlist(conn, pls[idx - 1].id)
        if not pl_meta:
            return
        seeds = [t for t in pl_tracks if t.analyzed]
        if not seeds:
            print(yellow("Aucun titre de cette playlist n'a encore été analysé audio (lancez l'indexation)."))
            return
        default_name = f"Similaire à {pl_meta.name}"
        include_seed = False
        title = f"Radio similaire à la playlist « {pl_meta.name} »"
    elif kind == "2":
        q = ask("Nom de l'artiste (ou partie du nom)")
        matches = search_artists(tracks, q)
        if not matches:
            print(yellow("Aucun artiste trouvé dans les titres analysés."))
            return
        for i, (art, trs) in enumerate(matches, 1):
            print(f"  {i}) {art} ({len(trs)} titres)")
        idx = ask_int("Choisissez un artiste", 1, min_v=1, max_v=len(matches))
        if idx is None:
            return
        art_name, art_tracks = matches[idx - 1]
        seeds = art_tracks
        default_name = f"Radio {art_name}"
        include_seed = False
        title = f"Radio similaire à {art_name}"
    else:
        q = ask("Titre ou artiste à rechercher")
        matches = search_tracks(tracks, q)
        if not matches:
            print(yellow("Aucun titre trouvé dans les titres analysés."))
            return
        for i, t in enumerate(matches, 1):
            bpm_s = f"{t.bpm:.0f} BPM" if t.bpm > 0 else "-"
            print(f"  {i}) {t.artist} — {t.title} [{t.genre or '-'}, {bpm_s}, énerg {energy_bar(t.energy)}]")
        idx = ask_int("Choisissez le titre de référence", 1, min_v=1, max_v=len(matches))
        if idx is None:
            return
        seed = matches[idx - 1]
        seeds = [seed]
        default_name = f"Radio {seed.artist} - {seed.title}"
        include_seed = True
        title = f"Radio : {seed.artist} — {seed.title}"

    target_min, target_cnt, target_mb, max_artist, exclude_used = ask_target_and_mix(conn)
    exclude_paths = get_playlist_track_paths(conn) if exclude_used else None
    params = {
        "seed_paths": [s.path for s in seeds],
        "include_seeds": include_seed,
        "target_minutes": target_min,
        "target_count": target_cnt,
        "target_mb": target_mb,
        "max_per_artist": max_artist,
        "exclude_used": exclude_used,
    }

    def _gen() -> List[Track]:
        return generate_similar_playlist(
            tracks,
            seeds,
            target_minutes=target_min,
            target_count=target_cnt,
            target_mb=target_mb,
            max_per_artist=max_artist,
            include_seeds=include_seed,
            exclude_paths=exclude_paths,
        )

    preview_and_save_loop(
        conn,
        _gen(),
        title,
        default_name,
        "similar",
        params,
        "flow",
        library_dir,
        _gen,
        anchor_first=include_seed,
    )


def flow_custom(conn: sqlite3.Connection, tracks: Sequence[Track], library_dir: str) -> None:
    print()
    print(bold("=== Playlist sur-mesure ==="))
    print(dim("(Appuyez sur Entrée pour ignorer un critère.)"))
    bpm_min = ask_float("BPM minimum (ex. 90)", None, min_v=40, max_v=220)
    bpm_max = ask_float("BPM maximum (ex. 130)", None, min_v=40, max_v=220)

    e_choice = ask("Énergie : (1) Calme  (2) Moyenne  (3) Énergique  (Entrée = toutes)", "")
    e_map = {"1": (0.0, 0.42), "2": (0.35, 0.70), "3": (0.62, 1.0)}
    e_min, e_max = e_map.get(e_choice, (None, None))

    b_choice = ask("Timbre : (1) Sombre/chaud  (2) Équilibré  (3) Brillant  (Entrée = tous)", "")
    b_map = {"1": (0.0, 0.35), "2": (0.28, 0.65), "3": (0.55, 1.0)}
    b_min, b_max = b_map.get(b_choice, (None, None))

    v_choice = ask("Voix : (1) Plutôt instrumental  (2) Plutôt vocal  (Entrée = tous)", "")
    v_map = {"1": (0.0, 0.42), "2": (0.50, 1.0)}
    v_min, v_max = v_map.get(v_choice, (None, None))

    a_choice = ask("Texture : (1) Acoustique/organique  (2) Électronique/compressé  (Entrée = tous)", "")
    a_map = {"1": (0.52, 1.0), "2": (0.0, 0.48)}
    a_min, a_max = a_map.get(a_choice, (None, None))

    m_choice = ask("Mode tonal : (1) Majeur  (2) Mineur  (Entrée = tous)", "")
    key_mode = {"1": "major", "2": "minor"}.get(m_choice)

    genres_raw = ask("Genre(s) (séparés par virgule)", "")
    genres = [g.strip() for g in genres_raw.split(",") if g.strip()] or None
    years_raw = ask("Années (ex. 1980-1989 ou 2000-)", "")
    y_min, y_max = parse_year_range(years_raw)

    target_min, target_cnt, target_mb, max_artist, exclude_used = ask_target_and_mix(conn)
    exclude_paths = get_playlist_track_paths(conn) if exclude_used else None

    criteria = CustomCriteria(
        bpm_min=bpm_min,
        bpm_max=bpm_max,
        energy_min=e_min,
        energy_max=e_max,
        brightness_min=b_min,
        brightness_max=b_max,
        vocal_min=v_min,
        vocal_max=v_max,
        acoustic_min=a_min,
        acoustic_max=a_max,
        key_mode=key_mode,
        genres=genres,
        year_min=y_min,
        year_max=y_max,
    )
    params = {
        "bpm_min": bpm_min,
        "bpm_max": bpm_max,
        "energy_min": e_min,
        "energy_max": e_max,
        "brightness_min": b_min,
        "brightness_max": b_max,
        "vocal_min": v_min,
        "vocal_max": v_max,
        "acoustic_min": a_min,
        "acoustic_max": a_max,
        "key_mode": key_mode,
        "genres": genres,
        "year_min": y_min,
        "year_max": y_max,
        "target_minutes": target_min,
        "target_count": target_cnt,
        "target_mb": target_mb,
        "max_per_artist": max_artist,
        "exclude_used": exclude_used,
    }

    def _gen() -> List[Track]:
        return generate_custom_playlist(
            tracks,
            criteria,
            target_minutes=target_min,
            target_count=target_cnt,
            target_mb=target_mb,
            max_per_artist=max_artist,
            exclude_paths=exclude_paths,
        )

    preview_and_save_loop(
        conn,
        _gen(),
        "Playlist sur-mesure",
        "Sur-mesure",
        "custom",
        params,
        "flow",
        library_dir,
        _gen,
    )


def print_import_reports(reports: Sequence[ImportReport]) -> None:
    if not reports:
        print(yellow("Aucun fichier .m3u / .m3u8 trouvé."))
        return
    for rep in reports:
        fname = os.path.basename(rep.source_path)
        if rep.playlist:
            print(
                green(
                    f"  ✓ « {rep.playlist.name} » ({fname}) : "
                    f"{rep.matched}/{rep.total_entries} titres importés"
                )
            )
            if rep.unanalyzed > 0:
                print(
                    dim(
                        f"    ({rep.unanalyzed} titres pas encore analysés audio — "
                        "lancez « Indexer » pour calculer leurs BPM/énergie)"
                    )
                )
        else:
            print(red(f"  ✗ {fname} : 0/{rep.total_entries} titres reconnus (non enregistrée)"))
        if rep.missing:
            print(yellow(f"    {len(rep.missing)} chemin(s) introuvable(s), ex. : {rep.missing[0]}"))


def flow_import(conn: sqlite3.Connection, library_dir: str) -> None:
    print()
    print(bold("=== Importer des playlists existantes (.m3u / .m3u8) ==="))
    path_raw = ask("Chemin d'un fichier .m3u/.m3u8 ou d'un dossier de playlists")
    if not path_raw:
        return
    custom_name: Optional[str] = None
    if os.path.isfile(os.path.expanduser(path_raw)):
        ans = ask("Nom en base (Entrée = nom du fichier)", "")
        custom_name = ans or None
    try:
        reports = import_m3u_path(conn, path_raw, library_dir=library_dir, name=custom_name)
    except FileNotFoundError as exc:
        print(red(f"Erreur : {exc}"))
        return
    print()
    print_import_reports(reports)


def flow_manage_playlists(conn: sqlite3.Connection, library_dir: str) -> None:
    while True:
        playlists = list_playlists(conn)
        print_saved_playlists(playlists)
        if not playlists:
            return
        idx = ask_int("Numéro de la playlist à ouvrir (0 = retour)", 0, min_v=0, max_v=len(playlists))
        if not idx:
            return
        pl, pl_tracks = get_playlist(conn, playlists[idx - 1].id)
        if not pl:
            continue

        while True:
            print_playlist_table(pl_tracks, f"Playlist : {pl.name} [{pl.kind}]")
            if pl.source_path:
                print(dim(f"  Importée depuis  : {pl.source_path}"))
            if pl.last_export_path:
                print(dim(f"  Dernier export   : {pl.last_export_path}"))
            print()
            print("Actions :")
            print("  1) Exporter en .m3u8")
            print("  2) Générer une nouvelle playlist similaire (mode Radio)")
            if pl.kind in ("mood", "similar", "custom"):
                print("  3) Rafraîchir (régénérer avec les mêmes critères)")
            print("  4) Renommer")
            print("  5) Supprimer de la base")
            print("  0) Retour à la liste")

            act = ask("Votre choix", "1")
            if act == "1":
                written = prompt_export_m3u8(pl_tracks, pl.name, library_dir, pl.last_export_path)
                if written:
                    update_playlist_export(conn, pl.id, written)
                    pl, pl_tracks = get_playlist(conn, pl.id)
                    assert pl is not None
            elif act == "2":
                analyzed_all = load_tracks(conn, analyzed_only=True)
                seeds = [t for t in pl_tracks if t.analyzed]
                if not seeds:
                    print(yellow("Aucun titre de cette playlist n'est encore analysé audio. Lancez d'abord l'indexation."))
                    continue
                target_min, target_cnt, target_mb, max_artist, exclude_used = ask_target_and_mix(conn)
                exclude_paths = get_playlist_track_paths(conn) if exclude_used else None
                params = {
                    "seed_paths": [s.path for s in seeds],
                    "include_seeds": False,
                    "target_minutes": target_min,
                    "target_count": target_cnt,
                    "target_mb": target_mb,
                    "max_per_artist": max_artist,
                    "exclude_used": exclude_used,
                }

                def _gen() -> List[Track]:
                    return generate_similar_playlist(
                        analyzed_all,
                        seeds,
                        target_minutes=target_min,
                        target_count=target_cnt,
                        target_mb=target_mb,
                        max_per_artist=max_artist,
                        include_seeds=False,
                        exclude_paths=exclude_paths,
                    )

                preview_and_save_loop(
                    conn,
                    _gen(),
                    f"Radio similaire à « {pl.name} »",
                    f"Similaire à {pl.name}",
                    "similar",
                    params,
                    "flow",
                    library_dir,
                    _gen,
                )
            elif act == "3" and pl.kind in ("mood", "similar", "custom"):
                analyzed_all = load_tracks(conn, analyzed_only=True)
                refreshed = regenerate_from_saved(conn, pl, analyzed_all, pl_tracks)
                if not refreshed:
                    print(yellow("Impossible de rafraîchir cette playlist (critères ou titres analysés insuffisants)."))
                    continue
                print_playlist_table(refreshed, f"Nouveau tirage : {pl.name}")
                if ask_yes_no(f"Remplacer le contenu de « {pl.name} » en base ?", default=True):
                    save_playlist(
                        conn,
                        name=pl.name,
                        tracks=refreshed,
                        kind=pl.kind,
                        params=pl.params,
                        order_mode=pl.order_mode,
                        source_path=pl.source_path,
                        last_export_path=pl.last_export_path,
                    )
                    pl, pl_tracks = get_playlist(conn, pl.id)
                    assert pl is not None
                    print(green("Playlist rafraîchie en base."))
            elif act == "4":
                new_name = ask("Nouveau nom", pl.name)
                if new_name and new_name != pl.name:
                    try:
                        rename_playlist(conn, pl.id, new_name)
                        pl, pl_tracks = get_playlist(conn, pl.id)
                        assert pl is not None
                        print(green(f"Playlist renommée en « {pl.name} »."))
                    except sqlite3.IntegrityError:
                        print(red("Une playlist porte déjà ce nom."))
            elif act == "5":
                if ask_yes_no(f"Supprimer « {pl.name} » de la base (les fichiers MP3 ne sont pas touchés) ?", default=False):
                    delete_playlist(conn, pl.id)
                    print(green("Playlist supprimée de la base."))
                    break
            elif act == "0":
                break


def parse_year_range(raw: str) -> Tuple[Optional[int], Optional[int]]:
    raw = raw.strip()
    if not raw:
        return None, None
    m = re.match(r"^(\d{4})?\s*-\s*(\d{4})?$", raw)
    if m:
        y1 = int(m.group(1)) if m.group(1) else None
        y2 = int(m.group(2)) if m.group(2) else None
        return y1, y2
    if raw.isdigit() and len(raw) == 4:
        y = int(raw)
        return y, y
    return None, None


def interactive_loop(conn: sqlite3.Connection, library_dir: str, db_path: str, workers: Optional[int]) -> int:
    print()
    print(bold(cyan(f"♪ smart-playlist v{__version__} — Playlists intelligentes par analyse audio ♪")))

    st = get_stats(conn)
    if st["analyzed"] == 0:
        print(yellow(f"\nAucun titre encore analysé dans le cache ({db_path})."))
        if os.path.isdir(library_dir) and ask_yes_no(
            f"Lancer l'indexation de {library_dir} maintenant ?", default=True
        ):
            run_index(conn, library_dir, workers=workers)

    while True:
        st = get_stats(conn)
        print()
        print(
            dim(
                f"Bibliothèque : {st['analyzed']}/{st['total']} titres analysés "
                f"({st['artists']} artistes, {st['playlists']} playlists en base) — {library_dir}"
            )
        )
        print(bold("Menu principal :"))
        print("  1) Créer une playlist par ambiance")
        print("  2) Mode Radio : titres similaires à un morceau, un artiste ou une playlist")
        print("  3) Créer une playlist sur-mesure (BPM, énergie, timbre, genre, années)")
        print("  4) Mes playlists enregistrées (consulter, exporter, rafraîchir)")
        print("  5) Importer des playlists existantes (.m3u / .m3u8)")
        print("  6) Indexer / mettre à jour la bibliothèque")
        print("  7) Statistiques de la bibliothèque")
        print("  8) Sauvegarder la base SQLite (backup)")
        print("  9) Ouvrir l'interface web locale (http://127.0.0.1:8765)")
        print("  0) Quitter")

        choice = ask("Votre choix", "1")
        if choice in ("1", "2", "3"):
            tracks = load_tracks(conn, analyzed_only=True)
            if not tracks:
                print(yellow("Aucun titre analysé disponible. Lancez d'abord l'option 6 (Indexer)."))
                continue
            if choice == "1":
                flow_mood(conn, tracks, library_dir)
            elif choice == "2":
                flow_similar(conn, tracks, library_dir)
            elif choice == "3":
                flow_custom(conn, tracks, library_dir)
        elif choice == "4":
            flow_manage_playlists(conn, library_dir)
        elif choice == "5":
            flow_import(conn, library_dir)
        elif choice == "6":
            playlists_only = False
            playlists_first = False
            if st["playlists"] > 0:
                idx_mode = ask(
                    "Mode : (1) Playlists en priorité puis bibliothèque  (2) Uniquement les playlists  (3) Standard",
                    "1",
                )
                playlists_first = idx_mode == "1"
                playlists_only = idx_mode == "2"
            upgrade = False
            if st["analyzed"] > st["analyzed_v2"]:
                upgrade = ask_yes_no(
                    f"Mettre aussi à niveau vers l'analyse v2 (MFCC, tonalité, voix…) "
                    f"les {st['analyzed'] - st['analyzed_v2']} titres déjà en v1 ?",
                    default=False,
                )
            run_index(
                conn,
                library_dir,
                workers=workers,
                upgrade=upgrade,
                playlists_first=playlists_first,
                playlists_only=playlists_only,
            )
        elif choice == "7":
            print_stats(conn, library_dir, db_path)
        elif choice == "8":
            today = datetime.date.today().isoformat()
            default_bak = os.path.join(os.path.dirname(os.path.abspath(db_path)), f"library_backup_{today}.db")
            dest = ask("Chemin ou dossier de sauvegarde (.db)", default_bak)
            try:
                written = backup_db(conn, dest)
                size_b = os.path.getsize(written)
                print(green(f"\nSauvegarde effectuée : {written} ({fmt_size_mb(size_b)})"))
            except OSError as exc:
                print(red(f"\nErreur de sauvegarde : {exc}"))
        elif choice == "9":
            actual_db = conn.execute("PRAGMA database_list").fetchone()["file"] or db_path
            serve_web(db_path=actual_db, library_dir=library_dir, open_browser=True)
        elif choice in ("0", "q", "quit", "exit"):
            print("À bientôt !")
            return 0
        else:
            print(yellow("Choix invalide."))


def _prompt_new_password(username: str) -> str:
    pw1 = getpass.getpass(f"Mot de passe pour « {username} » : ")
    pw2 = getpass.getpass("Confirmez le mot de passe : ")
    if pw1 != pw2:
        raise ValueError("Les mots de passe ne correspondent pas.")
    return pw1


def handle_user_command(conn: sqlite3.Connection, actual_db: str, args: argparse.Namespace) -> int:
    ucmd = args.user_cmd
    if ucmd == "list":
        users = list_users(conn)
        if not users:
            print(yellow("Aucun utilisateur enregistré en base (mode solo sans authentification)."))
            return 0
        print(bold(f"=== Utilisateurs ({len(users)}) ==="))
        header = f"{'ID':>3}  {'Identifiant':18}  {'Nom affiché':18}  {'Rôle':6}  {'Statut':9}  {'Dernière connexion':16}"
        print(cyan(header))
        print(dim("-" * len(header)))
        for u in users:
            last_s = fmt_date(u.last_login_at) if u.last_login_at else "Jamais"
            stat_s = green("actif") if u.is_active else red("désactivé")
            print(
                f"{u.id:>3}  {trunc(u.username, 18):18}  {trunc(u.display_name or '-', 18):18}  "
                f"{u.role:6}  {stat_s:9}  {last_s:16}"
            )
        return 0

    try:
        if ucmd == "add":
            pw = args.password if args.password is not None else _prompt_new_password(args.username)
            role = "admin" if args.admin else "user"
            u = create_user(conn, actual_db, args.username, pw, role=role, display_name=args.name)
            print(green(f"Utilisateur « {u.username} » créé (rôle : {u.role}, Web + DSub prêts)."))
            return 0
        if ucmd == "passwd":
            pw = args.password if args.password is not None else _prompt_new_password(args.username)
            u = set_user_password(conn, actual_db, args.username, pw)
            print(green(f"Mot de passe mis à jour pour « {u.username} » (sessions existantes révoquées)."))
            return 0
        if ucmd == "role":
            u = set_user_role(conn, args.username, args.role)
            print(green(f"Rôle de « {u.username} » changé en : {u.role}."))
            return 0
        if ucmd == "enable":
            u = set_user_active(conn, args.username, True)
            print(green(f"Compte « {u.username} » réactivé."))
            return 0
        if ucmd == "disable":
            u = set_user_active(conn, args.username, False)
            print(green(f"Compte « {u.username} » désactivé et sessions révoquées."))
            return 0
        if ucmd == "delete":
            if not delete_user(conn, args.username):
                print(red(f"Utilisateur introuvable : {args.username}"), file=sys.stderr)
                return 1
            print(green(f"Utilisateur « {args.username} » supprimé."))
            return 0
    except ValueError as exc:
        print(red(f"Erreur : {exc}"), file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="smartpl",
        description="Créateur de playlists intelligentes par analyse audio locale (SQLite + ffmpeg + M3U8).",
    )
    p.add_argument(
        "--library",
        default=os.environ.get("SMARTPL_LIBRARY_DIR", DEFAULT_LIBRARY_DIR),
        help=f"Dossier racine des MP3 (défaut : {DEFAULT_LIBRARY_DIR})",
    )
    p.add_argument(
        "--db",
        default=os.environ.get("SMARTPL_DB", DEFAULT_DB_PATH),
        help=f"Chemin de la base SQLite (défaut : {DEFAULT_DB_PATH})",
    )
    p.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Nombre de threads parallèles pour l'analyse audio",
    )

    sub = p.add_subparsers(dest="cmd")

    p_idx = sub.add_parser("index", help="Indexer/mettre à jour la bibliothèque dans SQLite")
    p_idx.add_argument("--tags-only", action="store_true", help="Lire uniquement les tags ID3 sans analyse audio")
    p_idx.add_argument("--upgrade", action="store_true", help="Ré-analyser les anciens titres v1 vers l'analyse enrichie v2 (MFCC, tonalité, voix…)")
    p_idx.add_argument("--playlists-first", action="store_true", help="Analyser en priorité les titres présents dans vos playlists enregistrées")
    p_idx.add_argument("--playlists-only", action="store_true", help="Analyser uniquement les titres présents dans vos playlists enregistrées")
    p_idx.add_argument("--limit", type=int, default=None, help="Limiter le nombre de fichiers analysés (utile pour tester)")
    p_idx.add_argument("--workers", type=int, default=argparse.SUPPRESS, help="Nombre de threads parallèles pour l'analyse audio")

    sub.add_parser("status", help="Afficher les statistiques de la base SQLite")
    sub.add_parser("playlists", help="Lister les playlists enregistrées en base")

    p_plays = sub.add_parser("plays", help="Afficher le journal des écoutes (qui a écouté quoi)")
    p_plays.add_argument("--user", default="", help="Filtrer par nom d'utilisateur")
    p_plays.add_argument("--search", default="", help="Filtrer par artiste, titre ou album")
    p_plays.add_argument("--limit", type=int, default=40, help="Nombre d'entrées affichées (défaut : 40)")

    p_bak = sub.add_parser("backup", help="Créer une sauvegarde à chaud de la base SQLite (fichier ou dossier)")
    p_bak.add_argument("destination", help="Fichier .db ou dossier de destination (ex. /stock/backups)")

    p_sync = sub.add_parser(
        "sync-analysis",
        help="Synchroniser uniquement les analyses acoustiques (sans toucher aux comptes, favoris, playlists ni historiques)",
    )
    sync_sub = p_sync.add_subparsers(dest="sync_cmd", required=True)

    p_sexp = sync_sub.add_parser("export", help="Exporter les analyses acoustiques en archive .jsonl.gz (ou '-' pour stdout)")
    p_sexp.add_argument("-o", "--output", required=True, help="Fichier .jsonl.gz de sortie (ou '-' pour stdout)")
    p_sexp.add_argument("--min-version", type=int, default=1, help="Version minimale d'analyse à exporter (défaut : 1)")

    p_simp = sync_sub.add_parser("import", help="Importer des analyses acoustiques dans la base locale (sans toucher aux données utilisateurs)")
    p_simp.add_argument("source", help="Fichier .jsonl.gz (ou '-' pour stdin)")
    p_simp.add_argument("--from-prefix", default="", help="Préfixe de chemin source à remplacer (ex. /mnt/mp3)")
    p_simp.add_argument("--to-prefix", default="", help="Préfixe de chemin cible (ex. /oeuf/mp3)")
    p_simp.add_argument("--force", action="store_true", help="Écraser même les pistes déjà analysées à version égale")

    p_spush = sync_sub.add_parser("push", help="Pousser les analyses acoustiques locales vers un serveur distant via SSH (ex. peher)")
    p_spush.add_argument("host", help="Hôte SSH cible (ex. peher ou Pat@music.peher.fr)")
    p_spush.add_argument("--remote-smartpl", default="/home/Pat/bin/smartpl", help="Chemin du binaire smartpl distant (défaut : /home/Pat/bin/smartpl)")
    p_spush.add_argument("--remote-db", default="", help="Chemin explicite de la base SQLite distante (optionnel)")
    p_spush.add_argument("--from-prefix", default="", help="Préfixe de chemin local à réécrire")
    p_spush.add_argument("--to-prefix", default="", help="Préfixe de chemin distant")
    p_spush.add_argument("--min-version", type=int, default=1, help="Version minimale d'analyse à pousser (défaut : 1)")
    p_spush.add_argument("--force", action="store_true", help="Écraser même les pistes déjà analysées à version égale")

    p_web = sub.add_parser("web", help="Lancer l'interface web graphique locale (tableau de bord, explorateur, playlists)")
    p_web.add_argument("--host", default="127.0.0.1", help="Adresse d'écoute (défaut : 127.0.0.1)")
    p_web.add_argument("--port", type=int, default=8765, help="Port HTTP (défaut : 8765)")
    p_web.add_argument("--no-open", action="store_true", help="Ne pas ouvrir le navigateur automatiquement")
    p_web.add_argument("--require-auth", action="store_true", help="Forcer l'authentification même si aucun utilisateur n'existe encore")
    p_web.add_argument("--no-auth", action="store_true", help="Désactiver l'authentification web (debug local uniquement)")

    p_usr = sub.add_parser("user", help="Gérer les comptes utilisateurs (Web & API Subsonic/DSub)")
    usr_sub = p_usr.add_subparsers(dest="user_cmd", required=True)
    usr_sub.add_parser("list", help="Lister les utilisateurs enregistrés")

    p_uadd = usr_sub.add_parser("add", help="Créer un compte utilisateur")
    p_uadd.add_argument("username", help="Identifiant de connexion (ex. pat)")
    p_uadd.add_argument("--admin", action="store_true", help="Accorder le rôle administrateur")
    p_uadd.add_argument("--name", default="", help="Nom affiché (optionnel)")
    p_uadd.add_argument("--password", default=None, help="Mot de passe (demandé de façon masquée si omis)")

    p_upw = usr_sub.add_parser("passwd", help="Changer le mot de passe d'un utilisateur")
    p_upw.add_argument("username", help="Identifiant de l'utilisateur")
    p_upw.add_argument("--password", default=None, help="Nouveau mot de passe (demandé de façon masquée si omis)")

    p_urole = usr_sub.add_parser("role", help="Changer le rôle d'un utilisateur")
    p_urole.add_argument("username", help="Identifiant de l'utilisateur")
    p_urole.add_argument("role", choices=["admin", "user"], help="Nouveau rôle")

    p_uen = usr_sub.add_parser("enable", help="Réactiver un compte utilisateur")
    p_uen.add_argument("username", help="Identifiant de l'utilisateur")

    p_udis = usr_sub.add_parser("disable", help="Désactiver un compte utilisateur")
    p_udis.add_argument("username", help="Identifiant de l'utilisateur")

    p_udel = usr_sub.add_parser("delete", help="Supprimer définitivement un compte utilisateur")
    p_udel.add_argument("username", help="Identifiant de l'utilisateur")

    p_mig = sub.add_parser("migrate-subsonic", help="Migrer utilisateurs, favoris et playlists depuis une base MySQL Subsonic")
    p_mig.add_argument("--mysql-host", default="localhost", help="Hôte MySQL (défaut : localhost)")
    p_mig.add_argument("--mysql-db", default="subsonic", help="Nom de la base MySQL (défaut : subsonic)")
    p_mig.add_argument("--mysql-user", default="subsonic", help="Utilisateur MySQL (défaut : subsonic)")
    p_mig.add_argument("--mysql-password", default=None, help="Mot de passe MySQL (ou variable MYSQL_PWD)")
    p_mig.add_argument("--exclude-user", action="append", default=[], help="Utilisateur Subsonic à exclure (répétable, ex. --exclude-user guest)")
    p_mig.add_argument("--no-stars", action="store_true", help="Ne pas migrer les favoris")
    p_mig.add_argument("--no-playlists", action="store_true", help="Ne pas migrer les playlists")
    p_mig.add_argument("--default-owner", default="Pat", help="Propriétaire attribué aux playlists déjà présentes sans propriétaire (défaut : Pat)")

    p_imp = sub.add_parser("import", help="Importer un fichier .m3u/.m3u8 ou un dossier de playlists en base")
    p_imp.add_argument("path", help="Fichier .m3u/.m3u8 ou dossier contenant des playlists")
    p_imp.add_argument("--name", default=None, help="Nom personnalisé en base (uniquement pour un fichier seul)")

    p_exp = sub.add_parser("export", help="Exporter une playlist enregistrée en base vers un fichier .m3u8")
    p_exp.add_argument("name", help="Nom de la playlist en base")
    p_exp.add_argument("-o", "--output", required=True, help="Fichier .m3u8 de sortie")
    p_exp.add_argument("--relative", action="store_true", help="Écrire des chemins relatifs")

    p_mood = sub.add_parser("mood", help="Générer directement une playlist d'ambiance")
    p_mood.add_argument("mood", choices=list(MOODS.keys()), help="Ambiance cible")
    p_mood.add_argument("-o", "--output", default=None, help="Fichier .m3u8 de sortie")
    p_mood.add_argument("--save", default=None, help="Enregistrer la playlist en base sous ce nom")
    p_mood.add_argument("--minutes", type=float, default=60.0, help="Durée cible en minutes (défaut : 60)")
    p_mood.add_argument("--count", type=int, default=None, help="Nombre de titres (prioritaire sur --minutes)")
    p_mood.add_argument("--mb", type=float, default=None, help="Taille cible en Mo (ex. 700, prioritaire sur --minutes)")
    p_mood.add_argument("--max-artist", type=int, default=2, help="Max titres par artiste (défaut : 2)")
    p_mood.add_argument("--exclude-used", action="store_true", help="Exclure les titres déjà présents dans vos playlists enregistrées")
    p_mood.add_argument("--genre", action="append", default=None, help="Filtrer par genre (répétable)")
    p_mood.add_argument("--years", default="", help="Plage d'années (ex. 1990-1999)")
    p_mood.add_argument("--order", choices=["flow", "ramp_up", "ramp_down", "relevance"], default=None)
    p_mood.add_argument("--relative", action="store_true", help="Écrire des chemins relatifs dans le .m3u8")

    p_sim = sub.add_parser("similar", help="Générer une playlist similaire à un titre ou à des playlists en base")
    p_sim.add_argument("query", nargs="?", default="", help="Titre de référence (ou nom de playlist avec --from-playlist)")
    p_sim.add_argument("--from-playlist", action="store_true", help="Utiliser une playlist enregistrée comme référence")
    p_sim.add_argument("--from-all-playlists", action="store_true", help="Utiliser l'ensemble de vos playlists enregistrées comme référence")
    p_sim.add_argument("-o", "--output", default=None, help="Fichier .m3u8 de sortie")
    p_sim.add_argument("--save", default=None, help="Enregistrer la playlist en base sous ce nom")
    p_sim.add_argument("--minutes", type=float, default=60.0)
    p_sim.add_argument("--count", type=int, default=None)
    p_sim.add_argument("--mb", type=float, default=None, help="Taille cible en Mo (ex. 700)")
    p_sim.add_argument("--max-artist", type=int, default=2)
    p_sim.add_argument("--exclude-used", action="store_true", help="Exclure les titres déjà présents dans vos playlists enregistrées")
    p_sim.add_argument("--relative", action="store_true")

    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    conn = open_db(args.db)
    try:
        if args.cmd is None:
            return interactive_loop(conn, args.library, args.db, args.workers)
        if args.cmd == "index":
            run_index(
                conn,
                args.library,
                workers=args.workers,
                tags_only=args.tags_only,
                upgrade=args.upgrade,
                playlists_first=args.playlists_first,
                playlists_only=args.playlists_only,
                limit=args.limit,
            )
            return 0
        if args.cmd == "status":
            print_stats(conn, args.library, args.db)
            return 0
        if args.cmd == "playlists":
            print_saved_playlists(list_playlists(conn))
            return 0
        if args.cmd == "plays":
            res = query_play_logs(conn, username=args.user, q=args.search, page=1, per_page=max(10, min(200, args.limit)))
            if res["per_user"]:
                print(bold("\n=== Résumé des écoutes par utilisateur ==="))
                for u in res["per_user"]:
                    last_s = fmt_date(u["last_played_at"]) if u["last_played_at"] else "-"
                    print(f"  - {u['username']:16} : {u['total_plays']:>5} écoute(s) ({u['plays_7d']} sur 7j) — dernière : {last_s}")
            print(bold(f"\n=== Journal des écoutes ({len(res['entries'])}/{res['total']}) ==="))
            if not res["entries"]:
                print(yellow("Aucune écoute enregistrée."))
                return 0
            header = f"{'Date':16}  {'Utilisateur':14}  {'Source':8}  {'Artiste':20}  {'Titre':28}  {'Album':20}"
            print(cyan(header))
            print(dim("-" * len(header)))
            for e in res["entries"]:
                t = e["track"]
                print(
                    f"{fmt_date(e['played_at']):16}  {trunc(e['username'], 14):14}  "
                    f"{trunc(e['client'] or 'Web', 8):8}  {trunc(t.artist or '?', 20):20}  "
                    f"{trunc(t.title or '?', 28):28}  {trunc(t.album or '-', 20):20}"
                )
            return 0
        if args.cmd == "backup":
            try:
                written = backup_db(conn, args.destination)
                size_b = os.path.getsize(written)
                print(green(f"Sauvegarde effectuée : {written} ({fmt_size_mb(size_b)})"))
            except OSError as exc:
                print(red(f"Erreur de sauvegarde : {exc}"), file=sys.stderr)
                return 1
            return 0
        if args.cmd == "sync-analysis":
            if args.sync_cmd == "export":
                if args.output == "-":
                    cnt = export_analysis_bundle(conn, sys.stdout.buffer, min_version=args.min_version)
                    print(green(f"Exporté {cnt} analyse(s) vers stdout."), file=sys.stderr)
                else:
                    cnt = export_analysis_bundle(conn, args.output, min_version=args.min_version)
                    sz = os.path.getsize(args.output)
                    print(green(f"Exporté {cnt} analyse(s) vers {args.output} ({fmt_size_mb(sz)})"))
                return 0
            if args.sync_cmd == "import":
                src: Any = sys.stdin.buffer if args.source == "-" else args.source
                rep = import_analysis_bundle(
                    conn,
                    src,
                    from_prefix=args.from_prefix,
                    to_prefix=args.to_prefix,
                    force=args.force,
                )
                print(
                    green(
                        f"Synchronisation acoustique terminée : {rep['updated']} mise(s) à jour, "
                        f"{rep['skipped_up_to_date']} déjà à jour, {rep['unmatched']} absente(s) en base "
                        f"({rep['read']} lues)."
                    )
                )
                return 0
            if args.sync_cmd == "push":
                remote_parts = [args.remote_smartpl]
                if args.remote_db:
                    remote_parts.extend(["--db", args.remote_db])
                remote_parts.extend(["sync-analysis", "import", "-"])
                if args.from_prefix:
                    remote_parts.extend(["--from-prefix", args.from_prefix])
                if args.to_prefix:
                    remote_parts.extend(["--to-prefix", args.to_prefix])
                if args.force:
                    remote_parts.append("--force")
                remote_cmd = " ".join(shlex.quote(x) for x in remote_parts)
                ssh_cmd = ["ssh", "-x", args.host, remote_cmd]
                print(cyan(f"Envoi des analyses acoustiques vers {args.host}…"))
                proc = subprocess.Popen(ssh_cmd, stdin=subprocess.PIPE)
                assert proc.stdin is not None
                try:
                    cnt = export_analysis_bundle(conn, proc.stdin, min_version=args.min_version)
                finally:
                    proc.stdin.close()
                rc = proc.wait()
                if rc != 0:
                    print(red(f"Échec du push SSH (code {rc})."), file=sys.stderr)
                    return rc
                print(green(f"Flux de {cnt} analyse(s) transmis à {args.host} sans toucher aux données utilisateurs."))
                return 0
            return 1
        if args.cmd == "web":
            actual_db = conn.execute("PRAGMA database_list").fetchone()["file"] or args.db
            conn.close()
            req_auth: Optional[bool] = None
            if args.require_auth:
                req_auth = True
            elif args.no_auth:
                req_auth = False
            return serve_web(
                db_path=actual_db,
                library_dir=args.library,
                host=args.host,
                port=args.port,
                open_browser=not args.no_open,
                require_auth=req_auth,
            )
        if args.cmd == "user":
            actual_db = conn.execute("PRAGMA database_list").fetchone()["file"] or args.db
            return handle_user_command(conn, actual_db, args)
        if args.cmd == "migrate-subsonic":
            actual_db = conn.execute("PRAGMA database_list").fetchone()["file"] or args.db
            mysql_pw = args.mysql_password
            if mysql_pw is None:
                mysql_pw = os.environ.get("MYSQL_PWD") or getpass.getpass(f"Mot de passe MySQL ({args.mysql_user}@{args.mysql_host}/{args.mysql_db}) : ")
            try:
                rep = migrate_from_subsonic_mysql(
                    conn,
                    db_path=actual_db,
                    mysql_user=args.mysql_user,
                    mysql_password=mysql_pw,
                    mysql_db=args.mysql_db,
                    mysql_host=args.mysql_host,
                    exclude_users=args.exclude_user,
                    migrate_stars=not args.no_stars,
                    migrate_playlists=not args.no_playlists,
                    default_existing_owner=args.default_owner,
                )
            except Exception as exc:
                print(red(f"Erreur lors de la migration Subsonic : {exc}"), file=sys.stderr)
                return 1
            print(bold("\n=== Migration Subsonic terminée ==="))
            print(green(f"  Utilisateurs créés    : {len(rep['users_created'])} — {', '.join(rep['users_created']) or 'aucun'}"))
            if rep["users_skipped"]:
                print(dim(f"  Utilisateurs ignorés  : {', '.join(rep['users_skipped'])}"))
            print(
                green(
                    f"  Favoris importés      : {rep['stars_tracks']} titres, "
                    f"{rep['stars_albums']} albums, {rep['stars_artists']} artistes"
                    + (f" ({rep['stars_unmatched']} chemin(s) absents)" if rep["stars_unmatched"] else "")
                )
            )
            print(green(f"  Playlists importées   : {len(rep['playlists_imported'])}"))
            for item in rep["playlists_imported"]:
                print(f"    + {item}")
            if rep["playlists_skipped"]:
                print(dim(f"  Playlists déjà en base / ignorées : {len(rep['playlists_skipped'])}"))
            return 0
        if args.cmd == "import":
            try:
                reports = import_m3u_path(conn, args.path, library_dir=args.library, name=args.name)
            except FileNotFoundError as exc:
                print(red(f"Erreur : {exc}"), file=sys.stderr)
                return 1
            print_import_reports(reports)
            return 0 if any(r.playlist for r in reports) else 1
        if args.cmd == "export":
            pl, pl_tracks = get_playlist(conn, args.name)
            if not pl:
                print(red(f"Playlist introuvable en base : {args.name}"), file=sys.stderr)
                return 1
            out = write_m3u8(pl_tracks, args.output, relative_paths=args.relative)
            update_playlist_export(conn, pl.id, out)
            print(green(f"Playlist « {pl.name} » ({len(pl_tracks)} titres) exportée : {out}"))
            return 0
        if args.cmd == "mood":
            if not args.output and not args.save:
                print(red("Précisez au moins -o <fichier.m3u8> ou --save <nom>."), file=sys.stderr)
                return 2
            tracks = load_tracks(conn, analyzed_only=True)
            y_min, y_max = parse_year_range(args.years)
            exclude_paths = get_playlist_track_paths(conn) if args.exclude_used else None
            use_minutes = None if (args.count or args.mb) else args.minutes
            pl = generate_mood_playlist(
                tracks,
                args.mood,
                target_minutes=use_minutes,
                target_count=args.count,
                target_mb=args.mb,
                max_per_artist=args.max_artist,
                genres=args.genre,
                year_min=y_min,
                year_max=y_max,
                exclude_paths=exclude_paths,
                order_mode=args.order,
            )
            if not pl:
                print(yellow("Aucun titre trouvé pour ces critères."), file=sys.stderr)
                return 1
            print_playlist_table(pl, f"Ambiance : {MOODS[args.mood].label}")
            exported = ""
            if args.output:
                exported = write_m3u8(pl, args.output, relative_paths=args.relative)
                print(green(f"\nFichier M3U8 enregistré : {exported}"))
            if args.save:
                save_playlist(
                    conn,
                    name=args.save,
                    tracks=pl,
                    kind="mood",
                    params={
                        "mood": args.mood,
                        "genres": args.genre,
                        "year_min": y_min,
                        "year_max": y_max,
                        "target_minutes": use_minutes,
                        "target_count": args.count,
                        "target_mb": args.mb,
                        "max_per_artist": args.max_artist,
                        "exclude_used": args.exclude_used,
                    },
                    order_mode=args.order or MOODS[args.mood].default_order,
                    last_export_path=exported,
                )
                print(green(f"Playlist enregistrée en base : « {args.save} »"))
            return 0
        if args.cmd == "similar":
            if not args.output and not args.save:
                print(red("Précisez au moins -o <fichier.m3u8> ou --save <nom>."), file=sys.stderr)
                return 2
            tracks = load_tracks(conn, analyzed_only=True)
            exclude_paths = get_playlist_track_paths(conn) if args.exclude_used else None
            use_minutes = None if (args.count or args.mb) else args.minutes
            if args.from_all_playlists:
                used_paths = get_playlist_track_paths(conn)
                seeds = [t for t in tracks if t.path in used_paths and t.analyzed]
                if not seeds:
                    print(red("Aucun titre analysé dans vos playlists enregistrées."), file=sys.stderr)
                    return 1
                include_seeds = False
                title = f"Radio dans l'esprit de vos playlists ({len(seeds)} réf.)"
            elif args.from_playlist:
                if not args.query:
                    print(red("Précisez le nom de la playlist source."), file=sys.stderr)
                    return 2
                src_pl, src_tracks = get_playlist(conn, args.query)
                if not src_pl:
                    print(red(f"Playlist introuvable en base : {args.query}"), file=sys.stderr)
                    return 1
                seeds = [t for t in src_tracks if t.analyzed]
                if not seeds:
                    print(red("Aucun titre analysé dans cette playlist."), file=sys.stderr)
                    return 1
                include_seeds = False
                title = f"Radio similaire à « {src_pl.name} »"
            else:
                if not args.query:
                    print(red("Précisez un titre de référence (ou --from-all-playlists)."), file=sys.stderr)
                    return 2
                matches = search_tracks(tracks, args.query, limit=1)
                if not matches:
                    print(red(f"Aucun titre trouvé pour : {args.query}"), file=sys.stderr)
                    return 1
                seeds = [matches[0]]
                include_seeds = True
                title = f"Radio : {seeds[0].artist} — {seeds[0].title}"

            pl = generate_similar_playlist(
                tracks,
                seeds,
                target_minutes=use_minutes,
                target_count=args.count,
                target_mb=args.mb,
                max_per_artist=args.max_artist,
                include_seeds=include_seeds,
                exclude_paths=exclude_paths,
            )
            if not pl:
                print(yellow("Aucun titre disponible avec ces critères."), file=sys.stderr)
                return 1
            print_playlist_table(pl, title)
            exported = ""
            if args.output:
                exported = write_m3u8(pl, args.output, relative_paths=args.relative)
                print(green(f"\nFichier M3U8 enregistré : {exported}"))
            if args.save:
                save_playlist(
                    conn,
                    name=args.save,
                    tracks=pl,
                    kind="similar",
                    params={
                        "seed_paths": [s.path for s in seeds],
                        "include_seeds": include_seeds,
                        "target_minutes": use_minutes,
                        "target_count": args.count,
                        "target_mb": args.mb,
                        "max_per_artist": args.max_artist,
                        "exclude_used": args.exclude_used,
                    },
                    order_mode="flow",
                    last_export_path=exported,
                )
                print(green(f"Playlist enregistrée en base : « {args.save} »"))
            return 0
        return 0
    finally:
        conn.close()

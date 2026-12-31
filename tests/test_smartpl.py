#!/usr/bin/env python3
"""End-to-end test suite for smart-playlist (analyzer, SQLite cache, playlists DB, M3U import/export, CLI)."""

import os
import shutil
import subprocess
import sys
import tempfile

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

from smartpl_lib.db import (
    delete_playlist,
    get_playlist,
    get_stats,
    list_playlists,
    load_tracks,
    open_db,
    rename_playlist,
    save_playlist,
    sync_library,
)
from smartpl_lib.engine import (
    CustomCriteria,
    generate_custom_playlist,
    generate_mood_playlist,
    generate_similar_playlist,
    search_artists,
    search_tracks,
)
from smartpl_lib.m3u import import_m3u_file, import_m3u_path, write_m3u8


def synth_mp3(path: str, expr: str, artist: str, album: str, title: str, genre: str, year: str, mono: bool = False) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=44100:d=20",
    ]
    if mono:
        cmd += ["-ac", "1"]
    cmd += ["-b:a", "128k", path]
    subprocess.run(cmd, check=True)
    subprocess.run(
        ["eyeD3", "-a", artist, "-A", album, "-t", title, "-G", genre, "--recording-date", year, "--to-v2.3", path],
        capture_output=True,
        check=True,
    )


def main() -> None:
    tmp = tempfile.mkdtemp(prefix="smartpl_e2e_")
    try:
        lib = os.path.join(tmp, "mp3")
        db_path = os.path.join(tmp, "cache", "library.db")
        pl_dir = os.path.join(lib, "playlists")

        specs = [
            ("Érik Satie", "Gymnopédies", "Douceur Matinale", "Ambient", "1998", True,
             "0.09*sin(2*PI*220*t)+0.04*sin(2*PI*330*t)"),
            ("Brian Eno", "Apollo", "Floating Clouds", "Ambient", "1983", False,
             "0.10*sin(2*PI*196*t)+0.05*sin(2*PI*293*t)"),
            ("The Durutti Column", "Renascent", "Nocturne Sombre", "Post-Rock", "2026", False,
             "0.18*sin(2*PI*110*t)*(0.7+0.3*sin(2*PI*1.3*t))+0.06*sin(2*PI*165*t)"),
            ("Portishead", "Dummy", "Midnight Rain", "Trip-Hop", "1994", False,
             "0.22*sin(2*PI*95*t)*exp(-4*mod(t,60/82))+0.07*sin(2*PI*240*t)"),
            ("Daft Punk", "Discovery", "Groove Machine", "Electronic", "2001", False,
             "0.55*sin(2*PI*75*t)*exp(-10*mod(t,0.5))+0.18*sin(2*PI*1200*t)*exp(-20*mod(t+0.25,0.5))"),
            ("Justice", "Cross", "Bass Pulse", "Electronic", "2007", False,
             "0.58*sin(2*PI*70*t)*exp(-10*mod(t,60/122))+0.20*sin(2*PI*1400*t)*exp(-22*mod(t+30/122,60/122))"),
            ("Noir Désir", "Tostaky", "Énergie Pure", "Rock français", "1992", False,
             "0.60*sin(2*PI*100*t)*exp(-14*mod(t,60/145))+0.35*sin(2*PI*2400*t)*exp(-25*mod(t+30/145,60/145))+0.25*sin(2*PI*4800*t)*exp(-28*mod(t,30/145))"),
            ("Noir Désir", "Tostaky", "Rage Rapide", "Rock français", "1992", False,
             "0.62*sin(2*PI*110*t)*exp(-14*mod(t,60/150))+0.38*sin(2*PI*2600*t)*exp(-25*mod(t+30/150,60/150))+0.28*sin(2*PI*5000*t)*exp(-28*mod(t,30/150))"),
        ]

        for i, (art, alb, tit, gen, yr, mono, expr) in enumerate(specs, 1):
            p = os.path.join(lib, art, alb, f"{art} - {i:02d} - {tit}.mp3")
            synth_mp3(p, expr, art, alb, tit, gen, yr, mono=mono)

        # Also add a non-UTF-8 (raw Latin-1 0xe9) filename AND a 0-byte empty MP3 to verify graceful skip
        bad_dir = os.path.join(lib, "BadEncoding").encode("utf-8")
        os.makedirs(bad_dir, exist_ok=True)
        bad_mp3 = os.path.join(bad_dir, b"Chanson_\xe9t\xe9.mp3")
        with open(bad_mp3, "wb") as fh:
            fh.write(b"")
        empty_mp3 = os.path.join(lib, "Daft Punk", "Discovery", "Ghost - 00 - Empty\\Zero.mp3")
        with open(empty_mp3, "wb") as fh:
            fh.write(b"")

        # 1. Incremental index
        conn = open_db(db_path)
        r1 = sync_library(conn, library_dir=lib, workers=4)
        assert r1["on_disk"] == 8 and r1["tagged"] == 8 and r1["analyzed"] == 8 and r1["errors"] == 0, r1
        assert r1["bad_encoding"] == 1 and "Chanson_été.mp3" in r1["bad_paths"][0], r1

        # Verify analyze_audio refuses 0-byte MP3 instead of returning fake calm features
        from smartpl_lib.analyzer import analyze_audio as _analyze_audio
        try:
            _analyze_audio(empty_mp3, duration=0.0)
            assert False, "Expected RuntimeError on 0-byte MP3"
        except RuntimeError:
            pass

        r2 = sync_library(conn, library_dir=lib, workers=4)
        assert r2["tagged"] == 0 and r2["analyzed"] == 0 and r2["removed"] == 0, r2

        st = get_stats(conn)
        assert st["total"] == 8 and st["analyzed"] == 8 and st["artists"] == 7, st

        tracks = load_tracks(conn, analyzed_only=True)
        by_title = {t.title: t for t in tracks}

        # 2. Acoustic accuracy (v2 enriched metrics: BPM, MFCC, Key/Camelot, Vocalness, Crest, Onset, 3x10s)
        assert by_title["Énergie Pure"].energy > by_title["Douceur Matinale"].energy + 0.3
        assert by_title["Énergie Pure"].brightness > by_title["Nocturne Sombre"].brightness + 0.25
        assert 115 <= by_title["Groove Machine"].bpm <= 125, by_title["Groove Machine"].bpm
        assert 140 <= by_title["Énergie Pure"].bpm <= 152, by_title["Énergie Pure"].bpm
        assert by_title["Énergie Pure"].onset_density > by_title["Douceur Matinale"].onset_density
        for t in tracks:
            s = t.bass_ratio + t.mid_ratio + t.treble_ratio
            assert 0.98 <= s <= 1.02, f"band ratios sum={s} for {t.title}"
            assert t.analysis_version == 2, f"expected v2 for {t.title}"
            assert len(t.mfcc) == 12, f"expected 12 MFCCs for {t.title}"
            assert t.key_name and t.camelot and t.key_mode in ("major", "minor"), f"missing key for {t.title}"
            assert 0.0 <= t.vocalness <= 1.0 and 0.0 <= t.acousticness <= 1.0 and 0.0 <= t.dynamic_variance <= 1.0

        # Verify A-minor chord track detection + v1->v2 schema migration & upgrade
        from smartpl_lib.analyzer import analyze_audio
        amin_mp3 = os.path.join(tmp, "amin.mp3")
        synth_mp3(
            amin_mp3,
            "0.30*sin(2*PI*220*t)+0.25*sin(2*PI*261.63*t)+0.25*sin(2*PI*329.63*t)+0.15*sin(2*PI*440*t)",
            "TestKey", "TestAlb", "A Minor Chord", "Classical", "2020",
        )
        feat_am = analyze_audio(amin_mp3, duration=20.0)
        assert feat_am.key_name == "A min" and feat_am.camelot == "8A" and feat_am.key_mode == "minor", feat_am

        # Verify v1->v2 upgrade path
        conn.execute("UPDATE tracks SET analysis_version = 1 WHERE title = 'Douceur Matinale'")
        conn.commit()
        assert get_stats(conn)["analyzed_v2"] == 7
        r_up = sync_library(conn, library_dir=lib, upgrade=True, workers=2)
        assert r_up["analyzed"] == 1 and get_stats(conn)["analyzed_v2"] == 8, r_up

        # Simulate 3m30s durations in SQLite + in-memory so CLI commands also pass 45s filter
        conn.execute("UPDATE tracks SET duration = 210.0")
        conn.commit()
        tracks = load_tracks(conn, analyzed_only=True)
        by_title = {t.title: t for t in tracks}

        # 3. Mood, Radio & Custom playlist generation
        calm_pl = generate_mood_playlist(tracks, "calme", target_count=3, max_per_artist=1)
        assert len(calm_pl) == 3
        assert {"Douceur Matinale", "Floating Clouds"} & {t.title for t in calm_pl}

        ener_pl = generate_mood_playlist(tracks, "energique", target_count=3, max_per_artist=1)
        assert len({t.artist for t in ener_pl}) == len(ener_pl)
        assert any(t.artist == "Noir Désir" for t in ener_pl)

        sim_pl = generate_similar_playlist(tracks, [by_title["Groove Machine"]], target_count=3, max_per_artist=1)
        assert sim_pl[0].title == "Groove Machine"
        assert "Bass Pulse" in [t.title for t in sim_pl]

        cust_pl = generate_custom_playlist(
            tracks,
            CustomCriteria(genres=["Rock français"], year_min=1990, year_max=1995),
            target_count=5,
            max_per_artist=2,
        )
        assert len(cust_pl) == 2 and all(t.artist == "Noir Désir" for t in cust_pl)

        assert len(search_tracks(tracks, "erik satie")) == 1
        assert len(search_artists(tracks, "noir desir")) == 1

        # 4. Save, list, rename, delete playlists in SQLite
        saved = save_playlist(conn, "Soirée Électro", ener_pl, kind="mood", params={"mood": "energique"})
        assert saved.track_count == 3 and saved.name == "Soirée Électro"
        rename_playlist(conn, saved.id, "Rock & Électro")
        got_pl, got_tracks = get_playlist(conn, "rock & electro")  # accent/case-insensitive lookup
        assert got_pl is not None and got_pl.name == "Rock & Électro" and len(got_tracks) == 3

        # 5. Export M3U8 (relative & absolute)
        out_rel = os.path.join(pl_dir, "test_rel.m3u8")
        out_abs = os.path.join(pl_dir, "test_abs.m3u8")
        write_m3u8(ener_pl, out_rel, relative_paths=True)
        write_m3u8(ener_pl, out_abs, relative_paths=False)
        rel_txt = open(out_rel, encoding="utf-8").read()
        abs_txt = open(out_abs, encoding="utf-8").read()
        assert rel_txt.startswith("#EXTM3U\n#EXTINF:210,")
        assert "../" in rel_txt and lib not in rel_txt
        assert lib in abs_txt

        # 6. Import existing M3U / M3U8 playlists (relative, Windows remapped, Latin-1, missing track, folder)
        legacy_dir = os.path.join(tmp, "legacy_playlists")
        os.makedirs(legacy_dir, exist_ok=True)
        # Playlist A: Latin-1 with Windows drive letter + backslashes + 1 missing file
        win_m3u = os.path.join(legacy_dir, "Mes Electro.m3u")
        win_content = (
            "#EXTM3U\r\n"
            "#EXTINF:210,Daft Punk - Groove Machine\r\n"
            "Z:\\musique\\Daft Punk\\Discovery\\Daft Punk - 05 - Groove Machine.mp3\r\n"
            "#EXTINF:210,Noir Désir - Énergie Pure\r\n"
            "file:///mnt/oldnas/mp3/Noir%20D%C3%A9sir/Tostaky/Noir%20D%C3%A9sir%20-%2007%20-%20%C3%89nergie%20Pure.mp3\r\n"
            "Z:\\musique\\Introuvable\\Album\\absent.mp3\r\n"
        )
        with open(win_m3u, "wb") as fh:
            fh.write(win_content.encode("latin-1"))

        rep_rel = import_m3u_file(conn, out_rel, library_dir=lib, name="Import Relatif")
        assert rep_rel.matched == 3 and not rep_rel.missing and rep_rel.playlist is not None

        reps_dir = import_m3u_path(conn, legacy_dir, library_dir=lib)
        assert len(reps_dir) == 1
        assert reps_dir[0].matched == 2 and len(reps_dir[0].missing) == 1
        assert reps_dir[0].playlist is not None and reps_dir[0].playlist.name == "Mes Electro"

        # Regression: alias mount (e.g. /oeuf/mp3 symlinked to /stock/mp3) MUST resolve to library_dir, not alias!
        alias_mp3 = os.path.join(tmp, "alias_mount")
        os.symlink(lib, alias_mp3)
        alias_m3u = os.path.join(tmp, "alias.m3u")
        with open(alias_m3u, "w", encoding="utf-8") as fh:
            fh.write(f"{alias_mp3}/Daft Punk/Discovery/Daft Punk - 05 - Groove Machine.mp3\n")
        rep_alias = import_m3u_file(conn, alias_m3u, library_dir=lib, name="Alias Test")
        assert rep_alias.matched == 1 and rep_alias.unanalyzed == 0, rep_alias
        _, alias_trs = get_playlist(conn, "Alias Test")
        assert alias_trs[0].path.startswith(lib), f"Expected library_dir path, got {alias_trs[0].path}"
        delete_playlist(conn, rep_alias.playlist.id)

        # 7. CLI subcommands (playlists, import, export, mood --save, similar --from-playlist, interactive)
        smartpl_bin = os.path.join(ROOT_DIR, "smartpl")
        base_cmd = [smartpl_bin, "--library", lib, "--db", db_path]

        p_list = subprocess.run(base_cmd + ["playlists"], capture_output=True, text=True, check=True)
        assert "Mes Electro" in p_list.stdout and "Import Relatif" in p_list.stdout
        assert "Taille" in p_list.stdout and " Mo" in p_list.stdout
        assert "BPM" in p_list.stdout and "Énergie" in p_list.stdout

        p_stat = subprocess.run(base_cmd + ["status"], capture_output=True, text=True, check=True)
        assert "Taille totale" in p_stat.stdout and "Mes Electro" in p_stat.stdout and " Mo" in p_stat.stdout
        assert "BPM, énerg" in p_stat.stdout
        assert "Profil acoustique moyen" in p_stat.stdout
        assert "Répartition par énergie & tempo" in p_stat.stdout
        assert "Tonalités & modes (v2)" in p_stat.stdout

        reexp = os.path.join(tmp, "reexport.m3u8")
        subprocess.run(base_cmd + ["export", "Mes Electro", "-o", reexp, "--relative"], capture_output=True, text=True, check=True)
        assert os.path.isfile(reexp) and "Groove Machine.mp3" in open(reexp, encoding="utf-8").read()

        sim_out = os.path.join(tmp, "sim_from_pl.m3u8")
        subprocess.run(
            base_cmd + ["similar", "Mes Electro", "--from-playlist", "--save", "Radio Mes Electro", "-o", sim_out, "--count", "3"],
            capture_output=True, text=True, check=True,
        )
        assert os.path.isfile(sim_out)
        rad_pl, rad_tr = get_playlist(conn, "Radio Mes Electro")
        assert rad_pl is not None and len(rad_tr) == 3

        # Test --exclude-used, --from-all-playlists, --mb, and --playlists-only
        from smartpl_lib.db import get_playlist_track_paths
        used_before = get_playlist_track_paths(conn)
        assert len(used_before) >= 3
        excl_out = os.path.join(tmp, "excl.m3u8")
        subprocess.run(
            base_cmd + ["similar", "--from-all-playlists", "--exclude-used", "--mb", "5", "--save", "Inedits", "-o", excl_out],
            capture_output=True, text=True, check=True,
        )
        ined_pl, ined_tr = get_playlist(conn, "Inedits")
        assert ined_pl is not None and len(ined_tr) >= 1
        assert all(t.path not in used_before for t in ined_tr), "Excluded tracks leaked into playlist!"

        # Test --playlists-only indexes ONLY playlist tracks
        conn.execute("UPDATE tracks SET analyzed = 0")
        conn.commit()
        r_po = sync_library(conn, library_dir=lib, playlists_only=True, workers=2)
        used_all = get_playlist_track_paths(conn)
        assert r_po["analyzed"] == len(used_all), (r_po, len(used_all))
        assert get_stats(conn)["analyzed"] == len(used_all)
        # Test --playlists-first finishes remaining tracks cleanly
        r_pf = sync_library(conn, library_dir=lib, playlists_first=True, workers=2)
        assert get_stats(conn)["analyzed"] == 8, r_pf

        # Test hot backup CLI and legacy DB migration
        bak_dir = os.path.join(tmp, "backups")
        os.makedirs(bak_dir, exist_ok=True)
        p_bak = subprocess.run(base_cmd + ["backup", bak_dir], capture_output=True, text=True, check=True)
        assert "Sauvegarde effectuée" in p_bak.stdout
        bak_files = [f for f in os.listdir(bak_dir) if f.endswith(".db")]
        assert len(bak_files) == 1
        bak_conn = open_db(os.path.join(bak_dir, bak_files[0]))
        assert get_stats(bak_conn)["total"] == 8 and len(list_playlists(bak_conn)) == 5
        bak_conn.close()

        from smartpl_lib.db import _maybe_migrate_legacy_db
        mig_old = os.path.join(tmp, "old_cache", "library.db")
        mig_new = os.path.join(tmp, "new_share", "library.db")
        os.makedirs(os.path.dirname(mig_old), exist_ok=True)
        shutil.copy2(os.path.join(bak_dir, bak_files[0]), mig_old)
        res_path = _maybe_migrate_legacy_db(mig_new, legacy_path=mig_old)
        assert res_path == os.path.abspath(mig_new) and os.path.isfile(mig_new) and not os.path.exists(mig_old)

        # Test path prefix rewrite (e.g. /stock/mp3 -> /oeuf/mp3)
        from smartpl_lib.db import rewrite_path_prefix
        rw_conn = open_db(mig_new)
        rw_res = rewrite_path_prefix(rw_conn, lib, "/oeuf/mp3")
        assert rw_res["tracks"] == 8 and rw_res["playlist_tracks"] >= 3, rw_res
        assert all(t.path.startswith("/oeuf/mp3/") for t in load_tracks(rw_conn, analyzed_only=False))
        rw_conn.close()

        # Test local web dashboard & REST API (ephemeral port)
        import json, threading, urllib.request
        from smartpl_lib.web import create_server

        srv = create_server(db_path=db_path, library_dir=lib, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t_srv = threading.Thread(target=srv.serve_forever, daemon=True)
        t_srv.start()
        try:
            base_url = f"http://127.0.0.1:{port}"
            html_body = urllib.request.urlopen(f"{base_url}/").read().decode("utf-8")
            assert "zikPR" in html_body and "scatterCanvas" in html_body

            ov = json.loads(urllib.request.urlopen(f"{base_url}/api/overview").read().decode("utf-8"))
            assert ov["stats"]["total"] == 8 and ov["stats"]["analyzed_v2"] == 8 and len(ov["moods"]) == 7

            sc = json.loads(urllib.request.urlopen(f"{base_url}/api/scatter").read().decode("utf-8"))
            assert sc["sampled"] == 8

            tr_res = json.loads(urllib.request.urlopen(f"{base_url}/api/tracks?q=noir").read().decode("utf-8"))
            assert tr_res["total"] == 2
            assert any(len(t.get("playlists") or []) >= 1 for t in tr_res["tracks"]), tr_res["tracks"]

            # Test new acoustic filters on /api/tracks (energy, year, vocal/acoustic)
            tr_ef = json.loads(urllib.request.urlopen(f"{base_url}/api/tracks?e_min=0.3&e_max=1.0&year_min=1990&year_max=2010").read().decode("utf-8"))
            assert tr_ef["total"] >= 1 and all(0.3 <= t["energy"] <= 1.0 and 1990 <= t["year"] <= 2010 for t in tr_ef["tracks"]), tr_ef

            sim_res = json.loads(
                urllib.request.urlopen(
                    f"{base_url}/api/similar?path={urllib.request.quote(by_title['Groove Machine'].path)}"
                ).read().decode("utf-8")
            )
            assert len(sim_res["similar"]) >= 5

            pls_res = json.loads(urllib.request.urlopen(f"{base_url}/api/playlists").read().decode("utf-8"))
            assert len(pls_res["playlists"]) >= 3
            first_pid = pls_res["playlists"][0]["id"]
            pl_det = json.loads(urllib.request.urlopen(f"{base_url}/api/playlists/{first_pid}").read().decode("utf-8"))
            assert len(pl_det["tracks"]) == pls_res["playlists"][0]["track_count"]

            m3u_dl = urllib.request.urlopen(f"{base_url}/api/playlists/{first_pid}/m3u8?relative=1").read().decode("utf-8")
            assert m3u_dl.startswith("#EXTM3U\n")

            # Test audio streaming (200 + 206 Range), path security, and cover art
            gm_path = by_title["Groove Machine"].path
            audio_url = f"{base_url}/api/audio?path={urllib.request.quote(gm_path)}"
            with urllib.request.urlopen(audio_url) as r_full:
                assert r_full.status == 200 and r_full.headers["Content-Type"] == "audio/mpeg"
                assert r_full.headers["Accept-Ranges"] == "bytes"
                full_bytes = r_full.read()
                assert len(full_bytes) == os.path.getsize(gm_path)

            req_rng = urllib.request.Request(audio_url, headers={"Range": "bytes=0-1023"})
            with urllib.request.urlopen(req_rng) as r_rng:
                assert r_rng.status == 206 and r_rng.headers["Content-Range"].startswith("bytes 0-1023/")
                assert len(r_rng.read()) == 1024

            # Non-DB file must be rejected (404)
            try:
                urllib.request.urlopen(f"{base_url}/api/audio?path=/etc/passwd")
                assert False, "Should have rejected non-library path"
            except urllib.error.HTTPError as he:
                assert he.code == 404

            # Embed a JPEG cover on Groove Machine and verify /api/cover returns it
            cov_jpg = os.path.join(tmp, "cov.jpg")
            subprocess.run(["magick", "-size", "64x64", "xc:teal", cov_jpg], check=True)
            subprocess.run(["eyeD3", f"--add-image={cov_jpg}:FRONT_COVER", gm_path], capture_output=True, check=True)
            with urllib.request.urlopen(f"{base_url}/api/cover?path={urllib.request.quote(gm_path)}") as r_cov:
                assert r_cov.status == 200 and r_cov.headers["Content-Type"] == "image/jpeg"
                assert len(r_cov.read()) > 100

            req_gen = urllib.request.Request(
                f"{base_url}/api/generate",
                data=json.dumps({"mode": "mood", "mood": "energique", "goal_type": "count", "goal_value": 3, "max_artist": 1}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            gen_res = json.loads(urllib.request.urlopen(req_gen).read().decode("utf-8"))
            assert gen_res["summary"]["count"] == 3

            req_save = urllib.request.Request(
                f"{base_url}/api/playlists/save",
                data=json.dumps({
                    "name": "Web Test PL",
                    "kind": "mood",
                    "order_mode": "flow",
                    "params": gen_res["params"],
                    "track_paths": [t["path"] for t in gen_res["tracks"]],
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            saved_web = json.loads(urllib.request.urlopen(req_save).read().decode("utf-8"))
            assert saved_web["track_count"] == 3

            req_del = urllib.request.Request(f"{base_url}/api/playlists/{saved_web['id']}", method="DELETE")
            del_res = json.loads(urllib.request.urlopen(req_del).read().decode("utf-8"))
            assert del_res["deleted"] == saved_web["id"]

            # Solo mode auth check: no users yet => auth_required is False
            me_solo = json.loads(urllib.request.urlopen(f"{base_url}/api/auth/me").read().decode("utf-8"))
            assert me_solo["auth_required"] is False and me_solo["authenticated"] is True

            # Library visual browser APIs (/api/albums, /api/album, /api/artists, /api/artist, /api/meta, /api/search, gzip, ETag 304)
            import gzip as _gzip
            meta_res = json.loads(urllib.request.urlopen(f"{base_url}/api/meta").read().decode("utf-8"))
            assert meta_res["stats"]["total"] == 8 and len(meta_res["genres"]) >= 4

            srch_res = json.loads(urllib.request.urlopen(f"{base_url}/api/search?q=noir").read().decode("utf-8"))
            assert len(srch_res["artists"]) == 1 and len(srch_res["albums"]) == 1 and len(srch_res["tracks"]) == 2

            req_gz = urllib.request.Request(f"{base_url}/", headers={"Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req_gz) as r_gz:
                assert r_gz.headers.get("Content-Encoding") == "gzip"
                raw_html = _gzip.decompress(r_gz.read()).decode("utf-8")
                assert "globalSearchInput" in raw_html

            with urllib.request.urlopen(f"{base_url}/api/cover?path={urllib.request.quote(gm_path)}&size=120") as r_cov1:
                etag_v = r_cov1.headers.get("ETag")
                assert etag_v
            req_304 = urllib.request.Request(
                f"{base_url}/api/cover?path={urllib.request.quote(gm_path)}&size=120",
                headers={"If-None-Match": etag_v},
            )
            try:
                urllib.request.urlopen(req_304)
                assert False, "Expected 304 Not Modified for matching ETag"
            except urllib.error.HTTPError as he:
                assert he.code == 304

            albs_res = json.loads(urllib.request.urlopen(f"{base_url}/api/albums?sort=artist").read().decode("utf-8"))
            assert albs_res["total"] == 7 and len(albs_res["albums"]) == 7, albs_res
            alb_idx = json.loads(urllib.request.urlopen(f"{base_url}/api/albums/index").read().decode("utf-8"))
            assert alb_idx["total"] == 7 and any(g["letter"] == "T" for g in alb_idx["groups"]), alb_idx
            albs_t = json.loads(urllib.request.urlopen(f"{base_url}/api/albums?letter=T&per_page=500").read().decode("utf-8"))
            assert albs_t["total"] >= 1 and all(a["album"].upper().startswith("T") for a in albs_t["albums"]), albs_t
            alb_det = json.loads(
                urllib.request.urlopen(
                    f"{base_url}/api/album?artist={urllib.request.quote('Noir Désir')}&album=Tostaky"
                ).read().decode("utf-8")
            )
            assert alb_det["song_count"] == 2 and len(alb_det["tracks"]) == 2
            ars_res = json.loads(urllib.request.urlopen(f"{base_url}/api/artists?letter=N").read().decode("utf-8"))
            assert ars_res["total"] == 1 and ars_res["artists"][0]["artist"] == "Noir Désir"
            ar_det = json.loads(
                urllib.request.urlopen(
                    f"{base_url}/api/artist?artist={urllib.request.quote('Noir Désir')}"
                ).read().decode("utf-8")
            )
            assert ar_det["album_count"] == 1 and ar_det["track_count"] == 2

            # Downloads: single track (MP3), album (ZIP with UTF-8 filename & cover), unknown -> 404
            import io as _io, zipfile as _zipfile
            with urllib.request.urlopen(f"{base_url}/api/download/track?path={urllib.request.quote(gm_path)}") as r_dt:
                assert r_dt.status == 200
                cd_t = r_dt.headers.get("Content-Disposition") or ""
                assert "attachment" in cd_t and "Groove Machine.mp3" in cd_t, cd_t
                assert len(r_dt.read()) == os.path.getsize(gm_path)

            with urllib.request.urlopen(
                f"{base_url}/api/download/album?artist={urllib.request.quote('Noir Désir')}&album=Tostaky"
            ) as r_da:
                assert r_da.status == 200 and r_da.headers.get("Content-Type") == "application/zip"
                cd_a = r_da.headers.get("Content-Disposition") or ""
                assert "attachment" in cd_a and "filename*=UTF-8''" in cd_a, cd_a
                raw_zip = r_da.read()
            with _zipfile.ZipFile(_io.BytesIO(raw_zip), "r") as zf:
                assert zf.testzip() is None
                names = zf.namelist()
                mp3s = [n for n in names if n.endswith(".mp3")]
                assert len(mp3s) == 2, names

            with urllib.request.urlopen(
                f"{base_url}/api/download/album?artist={urllib.request.quote('Daft Punk')}&album=Discovery"
            ) as r_dd:
                raw_zip_cov = r_dd.read()
            with _zipfile.ZipFile(_io.BytesIO(raw_zip_cov), "r") as zf:
                assert zf.testzip() is None
                names_cov = zf.namelist()
                assert any(n.endswith("cover.jpg") for n in names_cov), names_cov
                assert any(n.endswith(".mp3") for n in names_cov), names_cov

            # Special characters in filename/path (backslash, %, #, &, +, ?, ;, ', ", accents) stream & download cleanly
            spec_dir = os.path.join(lib, "Röyksopp & Co", "100% #1 + ? ; 'Test'")
            os.makedirs(spec_dir, exist_ok=True)
            spec_mp3 = os.path.join(spec_dir, 'Röyksopp - 01 - Back\\Come (7" #1 & + ? ;).mp3')
            shutil.copy2(gm_path, spec_mp3)
            sync_library(conn, library_dir=lib, tags_only=True)
            try:
                enc_spec = urllib.request.quote(spec_mp3, safe="-_.!~*'()")
                req_sp = urllib.request.Request(
                    f"{base_url}/api/audio?path={enc_spec}",
                    headers={"Range": "bytes=0-1023"},
                )
                with urllib.request.urlopen(req_sp) as r_sp:
                    assert r_sp.status == 206 and len(r_sp.read()) == 1024
                with urllib.request.urlopen(f"{base_url}/api/download/track?path={enc_spec}") as r_sp_dl:
                    assert r_sp_dl.status == 200 and len(r_sp_dl.read()) == os.path.getsize(spec_mp3)
            finally:
                os.remove(spec_mp3)
                sync_library(conn, library_dir=lib, tags_only=True)
        finally:
            srv.shutdown()
            srv.server_close()

        # 8. Multi-user accounts, Subsonic/DSub auth, Web sessions, playlist ACLs, stars & play history
        import hashlib, http.cookiejar
        from smartpl_lib.auth import authenticate_subsonic, _secret_key_path

        subprocess.run(base_cmd + ["user", "add", "pat", "--admin", "--name", "Patrick", "--password", "secret123"], capture_output=True, text=True, check=True)
        subprocess.run(base_cmd + ["user", "add", "alice", "--password", "alicepass"], capture_output=True, text=True, check=True)
        subprocess.run(base_cmd + ["user", "add", "bob", "--password", "bobpass"], capture_output=True, text=True, check=True)
        p_ulist = subprocess.run(base_cmd + ["user", "list"], capture_output=True, text=True, check=True)
        assert "pat" in p_ulist.stdout and "alice" in p_ulist.stdout and "admin" in p_ulist.stdout

        # Verify .secret_key file permissions (0600)
        sk_path = _secret_key_path(db_path)
        assert os.path.isfile(sk_path) and (os.stat(sk_path).st_mode & 0o777) == 0o600

        # Verify Subsonic/DSub auth (MD5 token+salt, enc:hex, plaintext, error codes)
        salt = "dsub99"
        tok_ok = hashlib.md5(("secret123" + salt).encode("utf-8")).hexdigest()
        u_sub, code_sub, _ = authenticate_subsonic(conn, db_path, {"u": ["pat"], "t": [tok_ok], "s": [salt]})
        assert u_sub is not None and u_sub.username == "pat" and code_sub == 0
        u_bad, code_bad, _ = authenticate_subsonic(conn, db_path, {"u": ["pat"], "t": ["deadbeef"], "s": [salt]})
        assert u_bad is None and code_bad == 40
        u_enc, code_enc, _ = authenticate_subsonic(conn, db_path, {"u": ["alice"], "p": ["enc:" + "alicepass".encode("utf-8").hex()]})
        assert u_enc is not None and u_enc.username == "alice" and code_enc == 0
        u_miss, code_miss, _ = authenticate_subsonic(conn, db_path, {"u": ["pat"]})
        assert u_miss is None and code_miss == 10

        # Test password update updates Subsonic secret too
        subprocess.run(base_cmd + ["user", "passwd", "alice", "--password", "newalice42"], capture_output=True, text=True, check=True)
        tok_alice_new = hashlib.md5(("newalice42" + "xyz").encode("utf-8")).hexdigest()
        u_an, code_an, _ = authenticate_subsonic(conn, db_path, {"u": ["alice"], "t": [tok_alice_new], "s": ["xyz"]})
        assert u_an is not None and code_an == 0

        # Multi-user Web server checks (auto-enables auth when users exist)
        srv_auth = create_server(db_path=db_path, library_dir=lib, host="127.0.0.1", port=0)
        port_a = srv_auth.server_address[1]
        t_srv_a = threading.Thread(target=srv_auth.serve_forever, daemon=True)
        t_srv_a.start()
        try:
            burl = f"http://127.0.0.1:{port_a}"
            me_anon = json.loads(urllib.request.urlopen(f"{burl}/api/auth/me").read().decode("utf-8"))
            assert me_anon["auth_required"] is True and me_anon["authenticated"] is False

            # Unauthenticated access to /api/overview must return 401
            try:
                urllib.request.urlopen(f"{burl}/api/overview")
                assert False, "Expected 401 for unauthenticated /api/overview"
            except urllib.error.HTTPError as he:
                assert he.code == 401

            def make_client(username: str, password: str):
                cj = http.cookiejar.CookieJar()
                opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
                req = urllib.request.Request(
                    f"{burl}/api/auth/login",
                    data=json.dumps({"username": username, "password": password}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with opener.open(req) as resp:
                    assert resp.status == 200
                    body_u = json.loads(resp.read().decode("utf-8"))
                    assert body_u["user"]["username"] == username
                return opener

            op_pat = make_client("pat", "secret123")
            op_alice = make_client("alice", "newalice42")
            op_bob = make_client("bob", "bobpass")

            # Admin can list users, regular user gets 403
            u_list_web = json.loads(op_pat.open(f"{burl}/api/users").read().decode("utf-8"))
            assert len(u_list_web["users"]) == 3
            try:
                op_alice.open(f"{burl}/api/users")
                assert False, "Regular user should get 403 on /api/users"
            except urllib.error.HTTPError as he:
                assert he.code == 403

            # Admin-only library scan (/api/scan/start -> 403 for alice, 202 for pat)
            try:
                op_alice.open(urllib.request.Request(
                    f"{burl}/api/scan/start",
                    data=json.dumps({"tags_only": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                ))
                assert False, "Regular user should get 403 on /api/scan/start"
            except urllib.error.HTTPError as he:
                assert he.code == 403

            scan_res = json.loads(op_pat.open(urllib.request.Request(
                f"{burl}/api/scan/start",
                data=json.dumps({"tags_only": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert scan_res["started"] is True
            import time as _time
            for _ in range(40):
                st_scan = json.loads(op_pat.open(f"{burl}/api/scan/status").read().decode("utf-8"))
                if not st_scan["running"]:
                    break
                _time.sleep(0.1)
            assert st_scan["phase"] == "done" and st_scan["last_result"]["on_disk"] == 8, st_scan

            # Alice creates a private playlist -> Alice & Pat see it, Bob gets 403 and does not list it
            req_priv = urllib.request.Request(
                f"{burl}/api/playlists/save",
                data=json.dumps({
                    "name": "Alice Privée",
                    "is_public": False,
                    "track_paths": [by_title["Groove Machine"].path],
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            priv_pl = json.loads(op_alice.open(req_priv).read().decode("utf-8"))
            assert priv_pl["is_public"] is False and priv_pl["owner_name"] == "alice"

            alice_pls = json.loads(op_alice.open(f"{burl}/api/playlists").read().decode("utf-8"))["playlists"]
            bob_pls = json.loads(op_bob.open(f"{burl}/api/playlists").read().decode("utf-8"))["playlists"]
            pat_pls = json.loads(op_pat.open(f"{burl}/api/playlists").read().decode("utf-8"))["playlists"]
            assert any(p["id"] == priv_pl["id"] for p in alice_pls)
            assert any(p["id"] == priv_pl["id"] for p in pat_pls)
            assert not any(p["id"] == priv_pl["id"] for p in bob_pls)

            try:
                op_bob.open(f"{burl}/api/playlists/{priv_pl['id']}")
                assert False, "Bob should get 403 on Alice private playlist"
            except urllib.error.HTTPError as he:
                assert he.code == 403

            # Playlist editing APIs (add track, remove track, rename + ACL 403 for Bob)
            bp_path = by_title["Bass Pulse"].path
            add_r = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/playlists/{priv_pl['id']}/tracks/add",
                data=json.dumps({"track_paths": [bp_path]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert add_r["added"] == 1 and add_r["track_count"] == 2
            ren_r = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/playlists/{priv_pl['id']}/rename",
                data=json.dumps({"name": "Alice Privée 2"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert ren_r["name"] == "Alice Privée 2"
            rem_r = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/playlists/{priv_pl['id']}/tracks/remove",
                data=json.dumps({"position": 2}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert rem_r["track_count"] == 1

            # Bob cannot delete or edit Alice's playlist (403), nor download it (403)
            try:
                op_bob.open(urllib.request.Request(f"{burl}/api/playlists/{priv_pl['id']}", method="DELETE"))
                assert False, "Bob should get 403 deleting Alice playlist"
            except urllib.error.HTTPError as he:
                assert he.code == 403
            try:
                op_bob.open(f"{burl}/api/playlists/{priv_pl['id']}/download")
                assert False, "Bob should get 403 downloading Alice private playlist"
            except urllib.error.HTTPError as he:
                assert he.code == 403

            # Alice downloads her private playlist as a ZIP (MP3 + relative M3U8)
            with op_alice.open(f"{burl}/api/playlists/{priv_pl['id']}/download") as r_dp:
                assert r_dp.status == 200 and r_dp.headers.get("Content-Type") == "application/zip"
                pl_zip_raw = r_dp.read()
            with _zipfile.ZipFile(_io.BytesIO(pl_zip_raw), "r") as zf:
                assert zf.testzip() is None
                pnames = zf.namelist()
                assert len([n for n in pnames if n.endswith(".mp3")]) == 1, pnames
                m3u_entries = [n for n in pnames if n.endswith(".m3u8")]
                assert len(m3u_entries) == 1, pnames
                m3u_content = zf.read(m3u_entries[0]).decode("utf-8")
                assert "#EXTM3U" in m3u_content and "Groove Machine.mp3" in m3u_content, m3u_content

            # Stars & play history isolated per user
            gm_path = by_title["Groove Machine"].path
            op_alice.open(urllib.request.Request(
                f"{burl}/api/star",
                data=json.dumps({"item_type": "track", "item_key": gm_path}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            ))
            st_alice = json.loads(op_alice.open(f"{burl}/api/starred").read().decode("utf-8"))
            st_bob = json.loads(op_bob.open(f"{burl}/api/starred").read().decode("utf-8"))
            assert gm_path in st_alice["track_paths"] and gm_path not in st_bob["track_paths"]

            tr_alice = json.loads(op_alice.open(f"{burl}/api/tracks?q=Groove").read().decode("utf-8"))
            assert tr_alice["tracks"][0]["starred"] is True

            op_alice.open(urllib.request.Request(
                f"{burl}/api/play",
                data=json.dumps({"path": gm_path}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            ))
            rec_alice = json.loads(op_alice.open(f"{burl}/api/recent").read().decode("utf-8"))
            rec_bob = json.loads(op_bob.open(f"{burl}/api/recent").read().decode("utf-8"))
            assert len(rec_alice["tracks"]) == 1 and len(rec_bob["tracks"]) == 0

            # Now playing visible across users (Bob sees Alice listening via Web)
            np_bob = json.loads(op_bob.open(f"{burl}/api/now-playing").read().decode("utf-8"))
            assert any(e["username"] == "alice" and e["client"] == "Web" and e["track"]["path"] == gm_path for e in np_bob["entries"]), np_bob
            op_alice.open(urllib.request.Request(
                f"{burl}/api/now-playing/stop",
                data=b"{}",
                headers={"Content-Type": "application/json"},
                method="POST",
            ))
            np_bob_after = json.loads(op_bob.open(f"{burl}/api/now-playing").read().decode("utf-8"))
            assert not any(e["username"] == "alice" for e in np_bob_after["entries"])

            # Logout invalidates session
            op_bob.open(urllib.request.Request(f"{burl}/api/auth/logout", method="POST"))
            try:
                op_bob.open(f"{burl}/api/overview")
                assert False, "Logged out session should return 401"
            except urllib.error.HTTPError as he:
                assert he.code == 401

            # 8b. New features: PWA, Auto-DJ Radio, Quick Mix, Smart Playlists, Collaborative Playlists,
            #     Lyrics (embedded USLT), Personal Stats (Wrapped), and Admin Library Audit
            with urllib.request.urlopen(f"{burl}/manifest.json") as r_man:
                assert r_man.status == 200
                man = json.loads(r_man.read().decode("utf-8"))
                assert man["display"] == "standalone" and any(i["src"] == "/icon-192.png" for i in man["icons"])
            with urllib.request.urlopen(f"{burl}/sw.js") as r_sw:
                assert r_sw.status == 200 and b"smartpl-static" in r_sw.read()
            with urllib.request.urlopen(f"{burl}/icon-192.png") as r_ic:
                assert r_ic.status == 200 and len(r_ic.read()) > 100

            # Auto-DJ / Radio infinie
            rad_res = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/radio/next",
                data=json.dumps({"path": gm_path, "exclude_paths": [gm_path], "limit": 2}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert len(rad_res["tracks"]) == 2 and all(t["path"] != gm_path for t in rad_res["tracks"]), rad_res

            # 1-Click Quick Mixes
            for mk in ("random", "calme", "energique", "favorites", "forgotten", "recent_added"):
                qm = json.loads(op_alice.open(f"{burl}/api/quick-mix?kind={mk}&count=5").read().decode("utf-8"))
                assert "tracks" in qm and len(qm["tracks"]) >= 1, (mk, qm)
            qm_rnd50 = json.loads(op_alice.open(f"{burl}/api/quick-mix?kind=random&count=50").read().decode("utf-8"))
            assert qm_rnd50["kind"] == "random" and len(qm_rnd50["tracks"]) >= 1, qm_rnd50

            # Smart Playlist (dynamic rules + live evaluation + ZIP download + reject static add)
            sm_pl = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/playlists/smart",
                data=json.dumps({
                    "name": "Alice Smart Favoris",
                    "is_public": True,
                    "rules": {"source": "starred", "order": "flow", "limit": 20},
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert sm_pl["is_smart"] is True and sm_pl["track_count"] == 1
            sm_det = json.loads(op_alice.open(f"{burl}/api/playlists/{sm_pl['id']}").read().decode("utf-8"))
            assert sm_det["playlist"]["is_smart"] is True and sm_det["tracks"][0]["path"] == gm_path
            with op_alice.open(f"{burl}/api/playlists/{sm_pl['id']}/download") as r_smzip:
                assert r_smzip.status == 200 and r_smzip.headers.get("Content-Type") == "application/zip"
                with _zipfile.ZipFile(_io.BytesIO(r_smzip.read()), "r") as zf:
                    assert zf.testzip() is None and any(n.endswith(".mp3") for n in zf.namelist())
            try:
                op_alice.open(urllib.request.Request(
                    f"{burl}/api/playlists/{sm_pl['id']}/tracks/add",
                    data=json.dumps({"track_paths": [gm_path]}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                ))
                assert False, "Adding static tracks to smart playlist should return 400"
            except urllib.error.HTTPError as he:
                assert he.code == 400
            op_alice.open(urllib.request.Request(f"{burl}/api/playlists/{sm_pl['id']}", method="DELETE"))

            # Collaborative Playlists: re-login Bob, verify 403 before collab -> 200 after collab -> 403 on delete
            op_bob = make_client("bob", "bobpass")
            op_alice.open(urllib.request.Request(
                f"{burl}/api/playlists/{priv_pl['id']}/collaborative",
                data=json.dumps({"is_collaborative": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            ))
            bob_add = json.loads(op_bob.open(urllib.request.Request(
                f"{burl}/api/playlists/{priv_pl['id']}/tracks/add",
                data=json.dumps({"track_paths": [by_title["Bass Pulse"].path]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert bob_add["added"] == 1 and bob_add["track_count"] == 2
            try:
                op_bob.open(urllib.request.Request(f"{burl}/api/playlists/{priv_pl['id']}", method="DELETE"))
                assert False, "Bob must still get 403 deleting collaborative playlist owned by Alice"
            except urllib.error.HTTPError as he:
                assert he.code == 403

            # Embedded Lyrics (USLT tag)
            from mutagen.id3 import ID3 as _ID3, USLT as _USLT
            _id3 = _ID3(gm_path)
            _id3.add(_USLT(encoding=3, lang="eng", desc="", text="Around the world\nGroove Machine tonight"))
            _id3.save(gm_path)
            lyr = json.loads(op_alice.open(f"{burl}/api/lyrics?path={urllib.parse.quote(gm_path)}").read().decode("utf-8"))
            assert lyr["found"] is True and lyr["source"] == "tags" and "Groove Machine tonight" in lyr["plain"], lyr

            # Personal Stats ("Wrapped")
            pstats = json.loads(op_alice.open(f"{burl}/api/stats/personal?period=all").read().decode("utf-8"))
            assert pstats["total_plays"] >= 1 and pstats["top_artists"][0]["artist"] == "Daft Punk", pstats
            assert pstats["top_tracks"][0]["title"] == "Groove Machine" and pstats["profile"]["avg_bpm"] > 0

            # Admin Audit (403 for user, 200 for admin)
            try:
                op_alice.open(f"{burl}/api/admin/audit")
                assert False, "Non-admin should get 403 on /api/admin/audit"
            except urllib.error.HTTPError as he:
                assert he.code == 403
            audit = json.loads(op_pat.open(f"{burl}/api/admin/audit").read().decode("utf-8"))
            assert audit["total_tracks"] == 8 and "duplicates" in audit and "missing_covers" in audit and "tag_issues" in audit

            # Clean up private playlist
            op_alice.open(urllib.request.Request(f"{burl}/api/playlists/{priv_pl['id']}", method="DELETE"))

            # 8c. Synchronized Listening Rooms, Pat-only Auto Personal Broadcast & Lightweight Chat
            bp_path = by_title["Bass Pulse"].path
            me_pat = json.loads(op_pat.open(f"{burl}/api/auth/me").read().decode("utf-8"))
            me_alice = json.loads(op_alice.open(f"{burl}/api/auth/me").read().decode("utf-8"))
            assert me_pat["can_personal_broadcast"] is True and me_pat["auto_broadcast"] is True, me_pat
            assert me_alice["can_personal_broadcast"] is False and me_alice["auto_broadcast"] is False, me_alice

            # Non-Pat users cannot open a personal broadcast room (403)
            try:
                op_alice.open(urllib.request.Request(
                    f"{burl}/api/rooms/broadcast",
                    data=json.dumps({"track_paths": [gm_path], "is_playing": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                ))
                assert False, "Non-Pat user must get 403 on /api/rooms/broadcast"
            except urllib.error.HTTPError as he:
                assert he.code == 403

            bc_room = json.loads(op_pat.open(urllib.request.Request(
                f"{burl}/api/rooms/broadcast",
                data=json.dumps({
                    "track_paths": [gm_path, bp_path],
                    "current_index": 0,
                    "position": 12.5,
                    "is_playing": True,
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert bc_room["id"] == "live-pat" and bc_room["is_personal"] is True and bc_room["mode"] == "broadcast"
            assert bc_room["permissions"]["can_control"] is True and len(bc_room["queue"]) == 2

            # Visible in /api/rooms and /api/now-playing
            rooms_list = json.loads(op_bob.open(f"{burl}/api/rooms").read().decode("utf-8"))
            assert any(r["id"] == "live-pat" and r["is_personal"] is True for r in rooms_list["rooms"]), rooms_list
            np_with_rooms = json.loads(op_bob.open(f"{burl}/api/now-playing").read().decode("utf-8"))
            assert any(r["id"] == "live-pat" for r in np_with_rooms.get("rooms", [])), np_with_rooms

            # Bob joins Pat's personal broadcast: read-only (cannot control or add to queue), CAN chat & react
            bob_bc = json.loads(op_bob.open(urllib.request.Request(
                f"{burl}/api/rooms/live-pat/join",
                data=b"{}",
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert bob_bc["listener_count"] == 2
            assert bob_bc["permissions"]["can_control"] is False and bob_bc["permissions"]["can_add_queue"] is False
            for bad_url, bad_body in (
                (f"{burl}/api/rooms/live-pat/state", {"action": "pause"}),
                (f"{burl}/api/rooms/live-pat/queue", {"action": "add", "track_paths": [gm_path]}),
            ):
                try:
                    op_bob.open(urllib.request.Request(
                        bad_url,
                        data=json.dumps(bad_body).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    ))
                    assert False, f"Bob must get 403 on {bad_url} in broadcast room"
                except urllib.error.HTTPError as he:
                    assert he.code == 403

            # Chat + Emoji reaction
            chat_res = json.loads(op_bob.open(urllib.request.Request(
                f"{burl}/api/rooms/live-pat/chat",
                data=json.dumps({"text": "Super morceau Pat !"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert chat_res["message"]["kind"] == "chat" and chat_res["message"]["text"] == "Super morceau Pat !"
            react_res = json.loads(op_bob.open(urllib.request.Request(
                f"{burl}/api/rooms/live-pat/chat",
                data=json.dumps({"emoji": "🔥"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert react_res["message"]["kind"] == "react" and react_res["message"]["emoji"] == "🔥"

            # Pat pauses & closes his personal broadcast
            pat_pause = json.loads(op_pat.open(urllib.request.Request(
                f"{burl}/api/rooms/live-pat/state",
                data=json.dumps({"action": "pause", "position": 20.0}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert pat_pause["is_playing"] is False and abs(pat_pause["position"] - 20.0) < 0.5
            op_pat.open(urllib.request.Request(
                f"{burl}/api/rooms/live-pat/leave",
                data=json.dumps({"close_if_host": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            ))
            try:
                op_bob.open(f"{burl}/api/rooms/live-pat")
                assert False, "Closed personal broadcast should return 404"
            except urllib.error.HTTPError as he:
                assert he.code == 404

            # Custom room in DJ mode -> Bob can add tracks, cannot control -> long-poll wakes up -> switch to open
            dj_room = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/rooms",
                data=json.dumps({"name": "Soirée DJ", "mode": "dj", "track_paths": [gm_path], "is_playing": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            dj_id = dj_room["id"]
            bob_dj = json.loads(op_bob.open(urllib.request.Request(
                f"{burl}/api/rooms/{dj_id}/join",
                data=b"{}",
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert bob_dj["permissions"]["can_add_queue"] is True and bob_dj["permissions"]["can_control"] is False
            bob_add_q = json.loads(op_bob.open(urllib.request.Request(
                f"{burl}/api/rooms/{dj_id}/queue",
                data=json.dumps({"action": "add", "track_paths": [bp_path]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert len(bob_add_q["queue"]) == 2
            try:
                op_bob.open(urllib.request.Request(
                    f"{burl}/api/rooms/{dj_id}/state",
                    data=json.dumps({"action": "next"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                ))
                assert False, "Bob must get 403 controlling playback in DJ mode"
            except urllib.error.HTTPError as he:
                assert he.code == 403

            # Long-polling instant wakeup check
            import time as _lp_time
            lp_result = {}
            def _bob_long_poll():
                t0_lp = _lp_time.monotonic()
                resp_lp = json.loads(op_bob.open(
                    f"{burl}/api/rooms/{dj_id}?since_version={bob_add_q['version']}&wait=5&heartbeat=1"
                ).read().decode("utf-8"))
                lp_result["elapsed"] = _lp_time.monotonic() - t0_lp
                lp_result["data"] = resp_lp

            lp_thread = threading.Thread(target=_bob_long_poll, daemon=True)
            lp_thread.start()
            _lp_time.sleep(0.15)
            op_alice.open(urllib.request.Request(
                f"{burl}/api/rooms/{dj_id}/chat",
                data=json.dumps({"text": "Réveil instantané !"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            ))
            lp_thread.join(timeout=3.0)
            assert not lp_thread.is_alive() and lp_result.get("elapsed", 99) < 2.0, lp_result
            assert any(m.get("text") == "Réveil instantané !" for m in lp_result["data"]["messages"])

            # Alice switches mode to open -> Bob can now skip to next track, still 403 on delete
            op_alice.open(urllib.request.Request(
                f"{burl}/api/rooms/{dj_id}/settings",
                data=json.dumps({"mode": "open"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            ))
            bob_next = json.loads(op_bob.open(urllib.request.Request(
                f"{burl}/api/rooms/{dj_id}/state",
                data=json.dumps({"action": "next"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert bob_next["current_index"] == 1
            try:
                op_bob.open(urllib.request.Request(f"{burl}/api/rooms/{dj_id}", method="DELETE"))
                assert False, "Bob must get 403 deleting Alice's room"
            except urllib.error.HTTPError as he:
                assert he.code == 403
            op_alice.open(urllib.request.Request(f"{burl}/api/rooms/{dj_id}", method="DELETE"))

            # 8d. Expansion Pack II: Journey A->B, Random Album, Time Machine, Blend, Gems, Guest Shares, Blind Test
            # Musical Journey A -> B
            calm_path = by_title["Douceur Matinale"].path
            jr_res = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/journey",
                data=json.dumps({"start_path": calm_path, "end_path": gm_path, "steps": 5, "max_per_artist": 0}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert jr_res["kind"] == "journey" and len(jr_res["tracks"]) == 5, jr_res
            assert jr_res["tracks"][0]["path"] == calm_path and jr_res["tracks"][-1]["path"] == gm_path

            # Random Surprise Album
            rand_alb = json.loads(op_alice.open(f"{burl}/api/random-album?genre=Electronic").read().decode("utf-8"))
            assert rand_alb["artist"] in ("Daft Punk", "Justice") and len(rand_alb["tracks"]) == 1, rand_alb

            # Sidebar Artist Index (/api/artists/index)
            ar_idx = json.loads(op_alice.open(f"{burl}/api/artists/index").read().decode("utf-8"))
            assert ar_idx["total"] >= 7 and any(g["letter"] == "D" for g in ar_idx["groups"]), ar_idx

            # Time Machine
            tm = json.loads(op_alice.open(f"{burl}/api/time-machine").read().decode("utf-8"))
            assert tm["years"] and tm["selected_year"] is not None and len(tm["albums"]) >= 1, tm

            # Mix Duo (Blend)
            b_users = json.loads(op_alice.open(f"{burl}/api/blend/users").read().decode("utf-8"))["users"]
            pat_u = next(u for u in b_users if u["username"] == "pat")
            blend = json.loads(op_alice.open(f"{burl}/api/blend?other_user_id={pat_u['id']}").read().decode("utf-8"))
            assert 0 <= blend["compatibility"] <= 100 and len(blend["blend_tracks"]) >= 1, blend

            # Recommendations Wall ("Mur des pépites")
            rec_created = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/recommendations",
                data=json.dumps({"item_type": "track", "item_key": gm_path, "note": "Un classique absolu !"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))["recommendation"]
            rec_id = rec_created["id"]
            rec_like = json.loads(op_bob.open(urllib.request.Request(
                f"{burl}/api/recommendations/{rec_id}/like",
                data=b"{}",
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert rec_like["liked"] is True and rec_like["like_count"] == 1
            recs_all = json.loads(op_bob.open(f"{burl}/api/recommendations").read().decode("utf-8"))["recommendations"]
            assert any(r["id"] == rec_id and r["note"] == "Un classique absolu !" for r in recs_all)
            try:
                op_bob.open(urllib.request.Request(f"{burl}/api/recommendations/{rec_id}", method="DELETE"))
                assert False, "Bob must get 403 deleting Alice's recommendation"
            except urllib.error.HTTPError as he:
                assert he.code == 403
            op_alice.open(urllib.request.Request(f"{burl}/api/recommendations/{rec_id}", method="DELETE"))

            # Guest Share Link (unauthenticated guest player + 206 audio stream + revocation)
            sh_created = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/shares",
                data=json.dumps({"item_type": "album", "item_key": "Noir Désir|||Tostaky", "expires_days": 7}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))["share"]
            sh_tok = sh_created["token"]
            guest_html = urllib.request.urlopen(f"{burl}/s/{sh_tok}").read().decode("utf-8")
            assert "zikPR" in guest_html and sh_tok in guest_html
            guest_meta = json.loads(urllib.request.urlopen(f"{burl}/api/public/share/{sh_tok}").read().decode("utf-8"))
            assert len(guest_meta["tracks"]) == 2 and guest_meta["views"] == 1
            assert all("path" not in t for t in guest_meta["tracks"]), "Guest API must not leak filesystem paths"
            req_g_aud = urllib.request.Request(f"{burl}/api/public/share/{sh_tok}/audio/0", headers={"Range": "bytes=0-255"})
            with urllib.request.urlopen(req_g_aud) as r_ga:
                assert r_ga.status == 206 and len(r_ga.read()) == 256
            try:
                op_bob.open(urllib.request.Request(f"{burl}/api/shares/{sh_tok}", method="DELETE"))
                assert False, "Bob must get 403 revoking Alice's share link"
            except urllib.error.HTTPError as he:
                assert he.code == 403
            op_alice.open(urllib.request.Request(f"{burl}/api/shares/{sh_tok}", method="DELETE"))
            try:
                urllib.request.urlopen(f"{burl}/api/public/share/{sh_tok}")
                assert False, "Revoked share link must return 404"
            except urllib.error.HTTPError as he:
                assert he.code == 404

            # Blind Test Musical (anti-spoiler, anti-peek, fuzzy matching, scoring, finish)
            # Note: test MP3s are ~1.5s long, wait — quiz requires duration >= 20s unless we have a track >= 20s;
            # let's test fuzzy matcher directly + check quiz start validation + test with synthetic duration update!
            from smartpl_lib.quiz import fuzzy_match_answer as _fuzzy_match
            assert _fuzzy_match("Noir Desir", "Noir Désir") is True
            assert _fuzzy_match("Daft Punk Groove Machine", "Daft Punk") is True
            assert _fuzzy_match("Daft Punk Groove Machine", "Groove Machine (Remastered 2021)") is True
            assert _fuzzy_match("Wrong Artist", "Daft Punk") is False
            # Temporarily set duration=180 on tracks in DB? No, keep DB pristine: test QuizManager directly + HTTP endpoints!
            conn_q = open_db(db_path)
            conn_q.execute("UPDATE tracks SET duration = 180.0 WHERE duration < 20.0")
            conn_q.commit()
            conn_q.close()
            qz = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/quiz/start",
                data=json.dumps({"source": "all", "rounds": 2, "clip_sec": 20}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            qid = qz["id"]
            assert qz["phase"] == "playing" and qz["round"]["answer"] is None, "Quiz must not spoil answer while playing"
            # Anti-peek: round 1 audio must be blocked (404) while on round 0
            try:
                op_alice.open(f"{burl}/api/quiz/{qid}/audio/1")
                assert False, "Peeking ahead at round 1 audio must return 404"
            except urllib.error.HTTPError as he:
                assert he.code == 404
            # Current round 0 audio streams cleanly
            req_qz_a = urllib.request.Request(f"{burl}/api/quiz/{qid}/audio/0", headers={"Range": "bytes=0-255"})
            with op_alice.open(req_qz_a) as r_qza:
                assert r_qza.status == 206 and len(r_qza.read()) == 256
            # Reveal round 0 -> advance to round 1 -> reveal -> finish
            qz_rev = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/quiz/{qid}/next",
                data=json.dumps({"action": "reveal"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert qz_rev["phase"] == "reveal" and qz_rev["round"]["answer"] is not None
            qz_r2 = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/quiz/{qid}/next",
                data=json.dumps({"action": "next"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert qz_r2["current_round"] == 1 and qz_r2["phase"] == "playing"
            qz_fin = json.loads(op_alice.open(urllib.request.Request(
                f"{burl}/api/quiz/{qid}/next",
                data=json.dumps({"action": "next"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            assert qz_fin["phase"] == "finished" and len(qz_fin["leaderboard"]) >= 1

            # 8e. Alexa AudioPlayer Skill (signature guard, intents, signed audio/cover, ENQUEUE, Pat account)
            alexa_model = json.loads(open(os.path.join(ROOT_DIR, "alexa", "interaction_model_fr.json"), encoding="utf-8").read())
            assert alexa_model["interactionModel"]["languageModel"]["invocationName"] == "ma platine"

            # Without signature headers and without SMARTPL_ALEXA_SKIP_VERIFY=1, /api/alexa must reject (400)
            try:
                urllib.request.urlopen(urllib.request.Request(
                    f"{burl}/api/alexa",
                    data=json.dumps({"request": {"type": "LaunchRequest"}}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                ))
                assert False, "Unsigned /api/alexa request must return 400"
            except urllib.error.HTTPError as he:
                assert he.code == 400

            os.environ["SMARTPL_ALEXA_SKIP_VERIFY"] = "1"
            try:
                def call_alexa(req_obj: dict, audio_ctx: dict | None = None) -> dict:
                    payload = {
                        "version": "1.0",
                        "context": {
                            "System": {"device": {"deviceId": "echo-salon"}},
                            "AudioPlayer": audio_ctx or {},
                        },
                        "request": req_obj,
                    }
                    r = urllib.request.urlopen(urllib.request.Request(
                        f"{burl}/api/alexa",
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    ))
                    return json.loads(r.read().decode("utf-8"))

                al_launch = call_alexa({"type": "LaunchRequest"})
                assert al_launch["response"]["shouldEndSession"] is False
                assert "zikPR" in al_launch["response"]["outputSpeech"]["text"]

                al_art = call_alexa({
                    "type": "IntentRequest",
                    "intent": {"name": "PlayArtistIntent", "slots": {"artist": {"name": "artist", "value": "Justice"}}},
                })
                dirs = al_art["response"]["directives"]
                assert dirs and dirs[0]["type"] == "AudioPlayer.Play" and dirs[0]["playBehavior"] == "REPLACE_ALL"
                st_info = dirs[0]["audioItem"]["stream"]
                audio_url = st_info["url"]
                cover_url = dirs[0]["audioItem"]["metadata"]["art"]["sources"][0]["url"]
                play_tok = st_info["token"]

                # HEAD + Range 206 GET on signed Alexa audio URL (unauthenticated Echo stream) + cover
                with urllib.request.urlopen(urllib.request.Request(audio_url, method="HEAD")) as r_hd:
                    assert r_hd.status == 200 and r_hd.headers.get("Content-Type") == "audio/mpeg"
                with urllib.request.urlopen(urllib.request.Request(audio_url, headers={"Range": "bytes=0-255"})) as r_ax:
                    assert r_ax.status == 206 and len(r_ax.read()) == 256
                with urllib.request.urlopen(cover_url) as r_axc:
                    assert r_axc.status == 200 and r_axc.headers.get("Content-Type", "").startswith("image/")

                # PlaybackStarted triggers Pat play log + live-pat broadcast
                call_alexa({"type": "AudioPlayer.PlaybackStarted", "token": play_tok, "offsetInMilliseconds": 0})
                ax_rooms = json.loads(op_bob.open(f"{burl}/api/rooms").read().decode("utf-8"))["rooms"]
                assert any(r["id"] == "live-pat" and r["is_playing"] is True for r in ax_rooms), ax_rooms

                # WhatsPlayingIntent + Pause + Resume + PlaybackNearlyFinished (ENQUEUE via Auto-DJ)
                al_wp = call_alexa({"type": "IntentRequest", "intent": {"name": "WhatsPlayingIntent"}})
                assert "Justice" in al_wp["response"]["outputSpeech"]["text"]
                al_enq = call_alexa({"type": "AudioPlayer.PlaybackNearlyFinished", "token": play_tok})
                assert al_enq["response"]["directives"][0]["playBehavior"] == "ENQUEUE"
                assert al_enq["response"]["directives"][0]["audioItem"]["stream"]["expectedPreviousToken"] == play_tok
                al_pause = call_alexa(
                    {"type": "IntentRequest", "intent": {"name": "AMAZON.PauseIntent"}},
                    audio_ctx={"offsetInMilliseconds": 42000},
                )
                assert al_pause["response"]["directives"][0]["type"] == "AudioPlayer.Stop"
                al_res = call_alexa({"type": "IntentRequest", "intent": {"name": "AMAZON.ResumeIntent"}})
                assert al_res["response"]["directives"][0]["audioItem"]["stream"]["offsetInMilliseconds"] == 42000

                # Album + Mood + Surprise Album intents
                al_alb = call_alexa({
                    "type": "IntentRequest",
                    "intent": {"name": "PlayAlbumIntent", "slots": {"album": {"name": "album", "value": "Tostaky"}}},
                })
                assert "Tostaky" in al_alb["response"]["outputSpeech"]["text"]
                al_mood = call_alexa({
                    "type": "IntentRequest",
                    "intent": {"name": "PlayMoodIntent", "slots": {"mood": {"name": "mood", "value": "calme"}}},
                })
                assert al_mood["response"]["directives"][0]["type"] == "AudioPlayer.Play"
                al_surp = call_alexa({"type": "IntentRequest", "intent": {"name": "SurpriseAlbumIntent"}})
                assert al_surp["response"]["directives"][0]["type"] == "AudioPlayer.Play"

                # 8f. Alexa Remote Cast (web -> Echo staged queue + speaker webhook + security)
                # Regular user Alice cannot send to Pat's Alexa or manage speakers
                alice_rem = json.loads(op_alice.open(f"{burl}/api/alexa/remote").read().decode("utf-8"))
                assert alice_rem["can_control"] is False
                try:
                    op_alice.open(urllib.request.Request(
                        f"{burl}/api/alexa/remote/send",
                        data=json.dumps({"album": "Tostaky"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    ))
                    assert False, "Non-admin user must get 403 on /api/alexa/remote/send"
                except urllib.error.HTTPError as he:
                    assert he.code == 403

                # Local mock webhook server (simulating Voice Monkey / Home Assistant)
                from http.server import BaseHTTPRequestHandler, HTTPServer
                wh_hits = []
                class _MockWH(BaseHTTPRequestHandler):
                    def do_GET(self):
                        wh_hits.append(("GET", self.path))
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b'{"ok":true}')
                    def log_message(self, *args):
                        pass
                wh_srv = HTTPServer(("127.0.0.1", 0), _MockWH)
                wh_port = wh_srv.server_address[1]
                wh_t = threading.Thread(target=wh_srv.serve_forever, daemon=True)
                wh_t.start()
                try:
                    # Pat creates an Echo speaker webhook
                    sp_add = json.loads(op_pat.open(urllib.request.Request(
                        f"{burl}/api/alexa/speakers",
                        data=json.dumps({
                            "name": "Echo Salon",
                            "method": "GET",
                            "webhook_url": f"http://127.0.0.1:{wh_port}/trigger/salon",
                        }).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )).read().decode("utf-8"))
                    sp_id = sp_add["speaker"]["id"]
                    assert len(sp_add["speakers"]) == 1

                    # Pat sends album Tostaky directly to Echo Salon -> stages queue & fires webhook!
                    send_res = json.loads(op_pat.open(urllib.request.Request(
                        f"{burl}/api/alexa/remote/send",
                        data=json.dumps({"album": "Tostaky", "artist": "Noir Désir", "speaker_id": sp_id}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )).read().decode("utf-8"))
                    assert send_res["ok"] is True and send_res["staged"]["track_count"] == 2
                    assert send_res["webhook_triggered"] is True and send_res["webhook_ok"] is True
                    assert ("GET", "/trigger/salon") in wh_hits

                    # Fresh LaunchRequest immediately auto-plays the staged selection!
                    al_auto = call_alexa({"type": "LaunchRequest"})
                    assert al_auto["response"]["directives"][0]["type"] == "AudioPlayer.Play"
                    assert "Tostaky" in al_auto["response"]["outputSpeech"]["text"]

                    # PlayQueueIntent also replays staged selection on demand
                    al_pq = call_alexa({"type": "IntentRequest", "intent": {"name": "PlayQueueIntent"}})
                    assert al_pq["response"]["directives"][0]["type"] == "AudioPlayer.Play"

                    # Cleanup speaker
                    sp_del = json.loads(op_pat.open(urllib.request.Request(
                        f"{burl}/api/alexa/speakers/{sp_id}", method="DELETE"
                    )).read().decode("utf-8"))
                    assert sp_del["deleted"] == sp_id and len(sp_del["speakers"]) == 0
                finally:
                    wh_srv.shutdown()
                    wh_srv.server_close()
            finally:
                os.environ.pop("SMARTPL_ALEXA_SKIP_VERIFY", None)

            # 8g. Multilingual UI (/i18n.js + header selector + guest share /s/<token>)
            r_i18n = urllib.request.urlopen(f"{burl}/i18n.js")
            assert r_i18n.status == 200
            i18n_body = r_i18n.read().decode("utf-8")
            for code in ("fr-FR", "en-US", "es-ES", "de-DE", "fil-PH"):
                assert code in i18n_body, f"Missing locale {code} in /i18n.js"
            index_html = urllib.request.urlopen(f"{burl}/").read().decode("utf-8")
            assert '<script src="/i18n.js"></script>' in index_html
            assert "data-lang-select" in index_html
            t0_path = json.loads(op_pat.open(f"{burl}/api/tracks?per_page=1").read().decode("utf-8"))["tracks"][0]["path"]
            sh_tr = json.loads(op_pat.open(urllib.request.Request(
                f"{burl}/api/shares",
                data=json.dumps({"item_type": "track", "item_key": t0_path, "title": "Test Track", "expires_days": 1}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))["share"]
            guest_html = urllib.request.urlopen(f"{burl}/s/{sh_tr['token']}").read().decode("utf-8")
            for code in ("fr-FR", "en-US", "es-ES", "de-DE", "fil-PH", "setGuestLang"):
                assert code in guest_html, f"Missing {code} in guest share page"

            # 8h. Community activity & user stats page + New albums subnav
            assert 'data-tab="activity"' in index_html
            assert 'data-libview="new_albums"' in index_html
            assert 'id="randomPlayBtn"' not in index_html
            act_alice = json.loads(op_alice.open(f"{burl}/api/activity?period=all").read().decode("utf-8"))
            assert act_alice["summary"]["total_plays"] >= 1, act_alice
            assert any(u["username"] == "alice" and u["total_plays"] >= 1 for u in act_alice["users_stats"]), act_alice
            assert len(act_alice["entries"]) >= 1
            act_pat_only = json.loads(op_alice.open(f"{burl}/api/activity?period=all&user=alice").read().decode("utf-8"))
            assert all(e["username"] == "alice" for e in act_pat_only["entries"])
            st_other = json.loads(op_pat.open(f"{burl}/api/stats/personal?user=alice&period=all").read().decode("utf-8"))
            assert st_other["user"]["username"] == "alice" and st_other["total_plays"] >= 1, st_other

            # 8i. Mobile Bearer token authentication & custom client play logging
            mob_login = json.loads(urllib.request.urlopen(urllib.request.Request(
                f"{burl}/api/auth/login",
                data=json.dumps({"username": "alice", "password": "newalice42"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )).read().decode("utf-8"))
            mob_tok = mob_login.get("token") or ""
            assert len(mob_tok) >= 16, mob_login
            mob_me = json.loads(urllib.request.urlopen(urllib.request.Request(
                f"{burl}/api/auth/me",
                headers={"Authorization": f"Bearer {mob_tok}"},
            )).read().decode("utf-8"))
            assert mob_me["authenticated"] is True and mob_me["user"]["username"] == "alice", mob_me
            mob_alb = json.loads(urllib.request.urlopen(urllib.request.Request(
                f"{burl}/api/albums?sort=recent&per_page=5",
                headers={"Authorization": f"Bearer {mob_tok}"},
            )).read().decode("utf-8"))
            assert mob_alb["total"] >= 1, mob_alb
            urllib.request.urlopen(urllib.request.Request(
                f"{burl}/api/play",
                data=json.dumps({"path": bp_path, "client": "Android Auto"}).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {mob_tok}"},
                method="POST",
            ))
            np_mob = json.loads(op_pat.open(f"{burl}/api/now-playing").read().decode("utf-8"))
            assert any(e.get("client") == "Android Auto" and e.get("username") == "alice" for e in np_mob["entries"]), np_mob

            # 8j. Android APK hosting, versioning, admin upload, and download
            ver0 = json.loads(urllib.request.urlopen(urllib.request.Request(
                f"{burl}/api/app/version",
                headers={"Authorization": f"Bearer {mob_tok}"},
            )).read().decode("utf-8"))
            assert ver0["available"] is False and ver0["version_code"] == 0, ver0
            try:
                op_alice.open(f"{burl}/api/app/apk")
                assert False, "APK not uploaded yet should return 404"
            except urllib.error.HTTPError as he:
                assert he.code == 404
            try:
                op_alice.open(urllib.request.Request(
                    f"{burl}/api/admin/app/apk?version_code=2&version_name=1.1.0",
                    data=b"notanapk",
                    headers={"Content-Type": "application/vnd.android.package-archive"},
                    method="POST",
                ))
                assert False, "Non-admin should get 403 uploading APK"
            except urllib.error.HTTPError as he:
                assert he.code == 403
            try:
                op_pat.open(urllib.request.Request(
                    f"{burl}/api/admin/app/apk?version_code=2&version_name=1.1.0",
                    data=b"badbytes",
                    headers={"Content-Type": "application/vnd.android.package-archive"},
                    method="POST",
                ))
                assert False, "Invalid APK bytes should return 400"
            except urllib.error.HTTPError as he:
                assert he.code == 400

            apk_buf = _io.BytesIO()
            with _zipfile.ZipFile(apk_buf, "w") as zf:
                zf.writestr("AndroidManifest.xml", b"fake-manifest")
                zf.writestr("classes.dex", b"fake-dex-payload")
            fake_apk_bytes = apk_buf.getvalue()

            up_res = json.loads(op_pat.open(urllib.request.Request(
                f"{burl}/api/admin/app/apk?version_code=2&version_name=1.1.0&notes=Release+test",
                data=fake_apk_bytes,
                headers={"Content-Type": "application/vnd.android.package-archive"},
                method="POST",
            )).read().decode("utf-8"))
            assert up_res["ok"] is True and up_res["available"] is True and up_res["version_code"] == 2, up_res

            ver1 = json.loads(urllib.request.urlopen(urllib.request.Request(
                f"{burl}/api/app/version",
                headers={"Authorization": f"Bearer {mob_tok}"},
            )).read().decode("utf-8"))
            assert ver1["available"] is True and ver1["version_code"] == 2 and ver1["version_name"] == "1.1.0" and ver1["size"] == len(fake_apk_bytes), ver1

            with urllib.request.urlopen(urllib.request.Request(
                f"{burl}/api/app/apk",
                headers={"Authorization": f"Bearer {mob_tok}"},
            )) as r_apk:
                assert r_apk.status == 200
                assert r_apk.headers.get("Content-Type") == "application/vnd.android.package-archive"
                assert r_apk.read() == fake_apk_bytes

            # 9. Subsonic / OpenSubsonic REST API for DSub (XML, JSON, POST, browsing, radio, playlists, stars, stream, cover)
            import xml.etree.ElementTree as ET

            sub_salt = "t3st"
            sub_tok = hashlib.md5(("secret123" + sub_salt).encode("utf-8")).hexdigest()
            auth_q = f"u=pat&t={sub_tok}&s={sub_salt}&v=1.16.1&c=DSub"

            def sub_json(action: str, extra: str = "") -> dict:
                url = f"{burl}/rest/{action}.view?{auth_q}&f=json" + (f"&{extra}" if extra else "")
                return json.loads(urllib.request.urlopen(url).read().decode("utf-8"))["subsonic-response"]

            # XML default response (DSub standard)
            xml_ping = urllib.request.urlopen(f"{burl}/rest/ping.view?{auth_q}").read()
            root_xml = ET.fromstring(xml_ping)
            assert root_xml.attrib["status"] == "ok" and root_xml.attrib["openSubsonic"] == "true"

            # Auth error must still return HTTP 200 with status="failed" and code=40
            bad_sub = json.loads(
                urllib.request.urlopen(f"{burl}/rest/ping.view?u=pat&t=0000&s=abc&f=json").read().decode("utf-8")
            )["subsonic-response"]
            assert bad_sub["status"] == "failed" and bad_sub["error"]["code"] == 40

            assert sub_json("getLicense")["license"]["valid"] is True
            assert sub_json("getUser")["user"]["adminRole"] is True
            assert len(sub_json("getMusicFolders")["musicFolders"]["musicFolder"]) == 1
            assert sub_json("getScanStatus")["scanStatus"]["count"] == 8

            # Folder browsing (getIndexes -> getMusicDirectory)
            idxs = sub_json("getIndexes")["indexes"]["index"]
            all_dir_artists = [a for grp in idxs for a in grp["artist"]]
            daft_dir = next(a for a in all_dir_artists if a["name"] == "Daft Punk")
            dir_daft = sub_json("getMusicDirectory", f"id={daft_dir['id']}")["directory"]
            disc_dir = next(c for c in dir_daft["child"] if c["isDir"] and c["title"] == "Discovery")
            dir_disc = sub_json("getMusicDirectory", f"id={disc_dir['id']}")["directory"]
            gm_sub_song = next(c for c in dir_disc["child"] if not c["isDir"] and c["title"] == "Groove Machine")
            gm_id = gm_sub_song["id"]

            # ID3 browsing (getArtists -> getArtist -> getAlbum -> getSong -> getGenres)
            id3_idxs = sub_json("getArtists")["artists"]["index"]
            id3_artists = [a for grp in id3_idxs for a in grp["artist"]]
            nd_ar = next(a for a in id3_artists if a["name"] == "Noir Désir")
            nd_det = sub_json("getArtist", f"id={nd_ar['id']}")["artist"]
            assert nd_det["albumCount"] == 1
            tostaky_id = nd_det["album"][0]["id"]
            tostaky_alb = sub_json("getAlbum", f"id={tostaky_id}")["album"]
            assert len(tostaky_alb["song"]) == 2
            assert sub_json("getSong", f"id={gm_id}")["song"]["title"] == "Groove Machine"

            genres_sub = sub_json("getGenres")["genres"]["genre"]
            assert any(g["value"] == "Electronic" and g["songCount"] == 2 for g in genres_sub), genres_sub
            by_gen = sub_json("getSongsByGenre", "genre=Electronic")["songsByGenre"]["song"]
            assert len(by_gen) == 2

            # Search3 (accent-insensitive) & form-POST
            s3 = sub_json("search3", "query=noir+desir")["searchResult3"]
            assert len(s3["artist"]) == 1 and len(s3["album"]) == 1 and len(s3["song"]) == 2
            req_post_s3 = urllib.request.Request(
                f"{burl}/rest/search3.view",
                data=f"{auth_q}&f=json&query=groove".encode("utf-8"),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            )
            s3_post = json.loads(urllib.request.urlopen(req_post_s3).read().decode("utf-8"))["subsonic-response"]["searchResult3"]
            assert len(s3_post["song"]) == 1 and s3_post["song"][0]["title"] == "Groove Machine"

            # SmartPL Acoustic Radio in Subsonic API (getSimilarSongs2 & getArtistInfo2)
            sim2 = sub_json("getSimilarSongs2", f"id={gm_id}&count=5")["similarSongs2"]["song"]
            assert len(sim2) >= 3 and "Bass Pulse" in [s["title"] for s in sim2[:2]], sim2
            ar_info2 = sub_json("getArtistInfo2", f"id={nd_ar['id']}&count=3")["artistInfo2"]
            assert len(ar_info2["similarArtist"]) >= 2

            # Streaming (HTTP 206 Range), download, and cover art via Subsonic API
            req_sub_rng = urllib.request.Request(
                f"{burl}/rest/stream.view?{auth_q}&id={gm_id}",
                headers={"Range": "bytes=0-511"},
            )
            with urllib.request.urlopen(req_sub_rng) as r_sr:
                assert r_sr.status == 206 and len(r_sr.read()) == 512
            # Pat streaming via Subsonic/DSub must automatically open Pat's live broadcast room
            auto_rooms = json.loads(op_bob.open(f"{burl}/api/rooms").read().decode("utf-8"))["rooms"]
            pat_auto = next((r for r in auto_rooms if r["id"] == "live-pat"), None)
            assert pat_auto is not None and pat_auto["is_playing"] is True and pat_auto["mode"] == "broadcast", auto_rooms
            assert pat_auto["current_track"]["path"] == gm_path, pat_auto
            with urllib.request.urlopen(f"{burl}/rest/download.view?{auth_q}&id={gm_id}") as r_dl:
                assert r_dl.status == 200 and "attachment" in (r_dl.headers.get("Content-Disposition") or "")
                assert len(r_dl.read()) == os.path.getsize(gm_path)
            with urllib.request.urlopen(f"{burl}/rest/getCoverArt.view?{auth_q}&id={gm_id}&size=300") as r_scov:
                assert r_scov.status == 200 and r_scov.headers["Content-Type"].startswith("image/")
                assert len(r_scov.read()) > 100

            # NowPlaying + Scrobble + Star/Unstar + AlbumList2
            np_entries = sub_json("getNowPlaying")["nowPlaying"]["entry"]
            assert any(e["id"] == gm_id and e["username"] == "pat" for e in np_entries)
            assert sub_json("scrobble", f"id={gm_id}")["status"] == "ok"
            rec_albs = sub_json("getAlbumList2", "type=recent&size=5")["albumList2"]["album"]
            assert rec_albs and rec_albs[0]["name"] == "Discovery"

            # Admin play logs (/api/admin/plays: 403 for user, 200 for admin with Web + DSub & dedupe)
            try:
                op_alice.open(f"{burl}/api/admin/plays")
                assert False, "Regular user should get 403 on /api/admin/plays"
            except urllib.error.HTTPError as he:
                assert he.code == 403
            admin_logs = json.loads(op_pat.open(f"{burl}/api/admin/plays").read().decode("utf-8"))
            pat_dsub = [e for e in admin_logs["entries"] if e["username"] == "pat" and e["client"] == "DSub"]
            alice_web = [e for e in admin_logs["entries"] if e["username"] == "alice" and e["client"] == "Web"]
            assert len(pat_dsub) == 1, f"Expected deduplicated 1 DSub play for pat, got {pat_dsub}"
            assert len(alice_web) == 1, alice_web

            assert sub_json("star", f"id={gm_id}&albumId={tostaky_id}&artistId={nd_ar['id']}")["status"] == "ok"
            st2 = sub_json("getStarred2")["starred2"]
            assert any(s["id"] == gm_id for s in st2["song"])
            assert any(a["id"] == tostaky_id for a in st2["album"])
            assert any(a["id"] == nd_ar["id"] for a in st2["artist"])
            assert sub_json("unstar", f"id={gm_id}")["status"] == "ok"

            # Subsonic Playlists CRUD (create, get, update add/remove, delete)
            c_pl = sub_json("createPlaylist", f"name=DSub+Test&songId={gm_id}")["playlist"]
            dsub_pl_id = c_pl["id"]
            assert c_pl["songCount"] == 1
            nd_song_id = tostaky_alb["song"][0]["id"]
            assert sub_json("updatePlaylist", f"playlistId={dsub_pl_id}&songIdToAdd={nd_song_id}&public=false")["status"] == "ok"
            g_pl = sub_json("getPlaylist", f"id={dsub_pl_id}")["playlist"]
            assert g_pl["songCount"] == 2 and g_pl["public"] is False
            assert sub_json("updatePlaylist", f"playlistId={dsub_pl_id}&songIndexToRemove=0")["status"] == "ok"
            assert sub_json("getPlaylist", f"id={dsub_pl_id}")["playlist"]["songCount"] == 1
            assert sub_json("deletePlaylist", f"id={dsub_pl_id}")["status"] == "ok"
        finally:
            srv_auth.shutdown()
            srv_auth.server_close()

        # CLI play logs check
        p_plays = subprocess.run(base_cmd + ["plays", "--limit", "10"], capture_output=True, text=True, check=True)
        assert "Journal des écoutes" in p_plays.stdout and "Groove Machine" in p_plays.stdout and "DSub" in p_plays.stdout

        # CLI sync-analysis export -> import into a second DB preserving users/stars/playlists
        from smartpl_lib.auth import list_users as _list_users
        sync_bundle = os.path.join(tmp, "analysis_sync.jsonl.gz")
        subprocess.run(base_cmd + ["sync-analysis", "export", "-o", sync_bundle], capture_output=True, text=True, check=True)
        assert os.path.isfile(sync_bundle) and os.path.getsize(sync_bundle) > 100
        db2_path = os.path.join(tmp, "remote_sim.db")
        base_cmd2 = [sys.executable, os.path.join(ROOT_DIR, "smartpl"), "--library", lib, "--db", db2_path]
        subprocess.run(base_cmd2 + ["index", "--tags-only"], capture_output=True, text=True, check=True)
        subprocess.run(base_cmd2 + ["user", "add", "remoteuser", "--password", "remotepw"], capture_output=True, text=True, check=True)
        c2 = open_db(db2_path)
        assert get_stats(c2)["analyzed"] == 0
        c2.close()
        p_imp = subprocess.run(base_cmd2 + ["sync-analysis", "import", sync_bundle], capture_output=True, text=True, check=True)
        assert "mise(s) à jour" in p_imp.stdout
        c2 = open_db(db2_path)
        assert get_stats(c2)["analyzed"] == 8 and get_stats(c2)["analyzed_v2"] == 8
        assert len(_list_users(c2)) == 1 and _list_users(c2)[0].username == "remoteuser"
        c2.close()

        # Disable/delete user CLI check
        subprocess.run(base_cmd + ["user", "disable", "bob"], capture_output=True, text=True, check=True)
        u_dis, code_dis, _ = authenticate_subsonic(conn, db_path, {"u": ["bob"], "p": ["bobpass"]})
        assert u_dis is None and code_dis == 40
        subprocess.run(base_cmd + ["user", "delete", "bob"], capture_output=True, text=True, check=True)
        subprocess.run(base_cmd + ["user", "delete", "alice"], capture_output=True, text=True, check=True)
        subprocess.run(base_cmd + ["user", "delete", "pat"], capture_output=True, text=True, check=True)

        # Interactive smoke test (status + quit)
        p_int = subprocess.run(base_cmd, input="7\n0\n", capture_output=True, text=True, check=True)
        assert "Statistiques de la bibliothèque" in p_int.stdout
        assert "Playlists en base" in p_int.stdout
        assert "À bientôt" in p_int.stdout

        delete_playlist(conn, saved.id)
        assert len(list_playlists(conn)) == 4

        # Ignored leading articles for navigation sorting & A-Z bucketing
        from smartpl_lib.db import sort_key_ignore_articles
        from smartpl_lib.subsonic import _index_letter
        from smartpl_lib.web import _build_artists_base, _build_albums_base
        assert sort_key_ignore_articles("The Beatles") == "beatles"
        assert sort_key_ignore_articles("Les Rita Mitsouko") == "rita mitsouko"
        assert sort_key_ignore_articles("L'Impératrice") == "imperatrice"
        assert sort_key_ignore_articles("L’Atelier") == "atelier"
        assert sort_key_ignore_articles("Le Roi Arthur") == "roi arthur"
        assert sort_key_ignore_articles("La Femme") == "femme"
        assert sort_key_ignore_articles("El Matador") == "matador"
        assert sort_key_ignore_articles("Los Lobos") == "lobos"
        assert sort_key_ignore_articles("Las Ketchup") == "ketchup"
        assert sort_key_ignore_articles("The The") == "the"
        assert sort_key_ignore_articles("La") == "la"
        assert sort_key_ignore_articles("Lemon Jelly") == "lemon jelly"
        assert _index_letter("The Beatles") == "B"
        assert _index_letter("L'Impératrice") == "I"
        assert _index_letter("La") == "L"
        assert _index_letter("The The") == "T"
        art_rows = [
            {"art": n, "track_count": 1, "album_count": 1, "cover_path": "/m/x.mp3", "genre": "Rock"}
            for n in ("The Beatles", "Alpha", "L'Impératrice", "Les Rita Mitsouko", "La", "The The")
        ]
        art_base = _build_artists_base(art_rows)
        assert [x["artist"] for x in art_base] == [
            "Alpha",
            "The Beatles",
            "L'Impératrice",
            "La",
            "Les Rita Mitsouko",
            "The The",
        ]
        assert {x["artist"]: x["letter"] for x in art_base} == {
            "Alpha": "A",
            "The Beatles": "B",
            "L'Impératrice": "I",
            "La": "L",
            "Les Rita Mitsouko": "R",
            "The The": "T",
        }
        alb_rows = [
            {
                "art": "Pink Floyd", "alb": "The Wall", "song_count": 1, "total_duration": 180.0,
                "total_size": 1000, "year": 1979, "genre": "Rock", "max_mtime": 1.0,
                "cover_path": "/m/w.mp3", "avg_bpm": 100.0, "avg_energy": 0.5,
            }
        ]
        alb_base = _build_albums_base(alb_rows)
        assert alb_base[0]["letter"] == "W"
        assert alb_base[0]["data"]["album"] == "The Wall"
        assert "the wall" in alb_base[0]["hay"]

        conn.close()
        print("ALL_SMARTPL_TESTS_PASSED")
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()

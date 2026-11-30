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

        # Also add a non-UTF-8 (raw Latin-1 0xe9) filename to verify graceful skip without crash
        bad_dir = os.path.join(lib, "BadEncoding").encode("utf-8")
        os.makedirs(bad_dir, exist_ok=True)
        bad_mp3 = os.path.join(bad_dir, b"Chanson_\xe9t\xe9.mp3")
        with open(bad_mp3, "wb") as fh:
            fh.write(b"")

        # 1. Incremental index
        conn = open_db(db_path)
        r1 = sync_library(conn, library_dir=lib, workers=4)
        assert r1["on_disk"] == 8 and r1["tagged"] == 8 and r1["analyzed"] == 8 and r1["errors"] == 0, r1
        assert r1["bad_encoding"] == 1 and "Chanson_été.mp3" in r1["bad_paths"][0], r1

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
            assert "smart-playlist" in html_body and "scatterCanvas" in html_body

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
        finally:
            srv.shutdown()
            srv.server_close()

        # Interactive smoke test (status + quit)
        p_int = subprocess.run(base_cmd, input="7\n0\n", capture_output=True, text=True, check=True)
        assert "Statistiques de la bibliothèque" in p_int.stdout
        assert "Playlists en base" in p_int.stdout
        assert "À bientôt" in p_int.stdout

        delete_playlist(conn, saved.id)
        assert len(list_playlists(conn)) == 4

        conn.close()
        print("ALL_SMARTPL_TESTS_PASSED")
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()

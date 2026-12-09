"""Smart playlist generation: mood matching, MFCC/acoustic similarity (Radio),
Camelot harmonic transitions, mixing & flow ordering.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .db import Track, normalize_search


@dataclass(frozen=True)
class MoodPreset:
    key: str
    label: str
    description: str
    default_order: str
    # Target (ideal, tolerance) pairs for psychoacoustic features
    energy: Tuple[float, float]
    brightness: Tuple[float, float]
    groove: Tuple[float, float]
    bpm: Tuple[float, float]
    lra_max: Optional[float] = None
    bass_min: Optional[float] = None
    prefer_mode: Optional[str] = None          # "major" or "minor"
    prefer_instrumental: bool = False
    prefer_acoustic: bool = False
    prefer_steady: bool = False
    onset_max: Optional[float] = None
    onset_min: Optional[float] = None


MOODS: Dict[str, MoodPreset] = {
    "calme": MoodPreset(
        key="calme",
        label="Calme / Détente",
        description="Faible énergie, tempo posé, timbre doux et peu dense",
        default_order="flow",
        energy=(0.25, 0.22),
        brightness=(0.28, 0.25),
        groove=(0.35, 0.35),
        bpm=(82.0, 28.0),
        onset_max=2.5,
    ),
    "energique": MoodPreset(
        key="energique",
        label="Énergique / Dynamique / Sport",
        description="Forte énergie, attaques denses, rythme marqué et tempo rapide",
        default_order="flow",
        energy=(0.82, 0.20),
        brightness=(0.62, 0.28),
        groove=(0.68, 0.28),
        bpm=(136.0, 32.0),
        onset_min=2.0,
    ),
    "focus": MoodPreset(
        key="focus",
        label="Focus / Travail",
        description="Énergie modérée, dynamique stable, plutôt instrumental et peu agressif",
        default_order="flow",
        energy=(0.45, 0.20),
        brightness=(0.40, 0.22),
        groove=(0.45, 0.28),
        bpm=(102.0, 26.0),
        lra_max=10.0,
        prefer_instrumental=True,
        prefer_steady=True,
    ),
    "soiree": MoodPreset(
        key="soiree",
        label="Soirée / Groovy / Dansant",
        description="Tempo entraînant (100-135 BPM), basses présentes et pulsation régulière",
        default_order="ramp_up",
        energy=(0.72, 0.22),
        brightness=(0.55, 0.28),
        groove=(0.82, 0.22),
        bpm=(118.0, 20.0),
        bass_min=0.25,
        prefer_steady=True,
    ),
    "nocturne": MoodPreset(
        key="nocturne",
        label="Nocturne / Mélancolique",
        description="Atmosphère sombre, tonalités mineures, énergie douce à moyenne",
        default_order="ramp_down",
        energy=(0.36, 0.22),
        brightness=(0.20, 0.18),
        groove=(0.42, 0.30),
        bpm=(88.0, 26.0),
        prefer_mode="minor",
    ),
    "reveil": MoodPreset(
        key="reveil",
        label="Réveil en douceur (progressif)",
        description="Démarre calme puis monte progressivement, tonalités lumineuses",
        default_order="ramp_up",
        energy=(0.48, 0.32),
        brightness=(0.48, 0.28),
        groove=(0.55, 0.30),
        bpm=(106.0, 32.0),
        prefer_mode="major",
    ),
    "acoustique": MoodPreset(
        key="acoustique",
        label="Acoustique / Organique",
        description="Dynamique naturelle (fort facteur de crête), timbres chauds et non compressés",
        default_order="flow",
        energy=(0.38, 0.26),
        brightness=(0.38, 0.24),
        groove=(0.42, 0.32),
        bpm=(96.0, 30.0),
        prefer_acoustic=True,
    ),
}


@dataclass
class CustomCriteria:
    bpm_min: Optional[float] = None
    bpm_max: Optional[float] = None
    energy_min: Optional[float] = None
    energy_max: Optional[float] = None
    brightness_min: Optional[float] = None
    brightness_max: Optional[float] = None
    vocal_min: Optional[float] = None
    vocal_max: Optional[float] = None
    acoustic_min: Optional[float] = None
    acoustic_max: Optional[float] = None
    key_mode: Optional[str] = None  # "major" or "minor"
    genres: Optional[List[str]] = None
    year_min: Optional[int] = None
    year_max: Optional[int] = None


def _gauss_affinity(value: float, target: float, sigma: float) -> float:
    if sigma <= 0:
        return 1.0
    z = (value - target) / sigma
    return math.exp(-0.5 * z * z)


def _parse_camelot(code: str) -> Optional[Tuple[int, str]]:
    if not code or len(code) < 2:
        return None
    letter = code[-1].upper()
    if letter not in ("A", "B"):
        return None
    try:
        num = int(code[:-1])
    except ValueError:
        return None
    if 1 <= num <= 12:
        return num, letter
    return None


def camelot_transition_cost(t1: Track, t2: Track) -> float:
    """Return harmonic transition delta (negative = bonus, positive = clash) via Camelot wheel."""
    c1 = _parse_camelot(t1.camelot)
    c2 = _parse_camelot(t2.camelot)
    if not c1 or not c2:
        return 0.0
    conf = min(t1.key_strength, t2.key_strength)
    if conf < 0.25:
        return 0.0

    n1, l1 = c1
    n2, l2 = c2
    wheel_dist = min((n1 - n2) % 12, (n2 - n1) % 12)

    if n1 == n2 and l1 == l2:
        delta = -0.45  # exact same key
    elif (wheel_dist == 1 and l1 == l2) or (n1 == n2 and l1 != l2):
        delta = -0.35  # Camelot adjacent or relative major/minor
    elif wheel_dist == 2 and l1 == l2:
        delta = -0.12  # +2 energy-boost shift
    elif wheel_dist >= 5:
        delta = 0.18   # distant / clashing keys
    else:
        delta = 0.0

    return delta * conf


def _core_vector(t: Track) -> Tuple[float, ...]:
    """Normalized 11D psychoacoustic feature vector (v1 + v2 compatible)."""
    log_bpm = math.log(max(50.0, min(200.0, t.bpm or 105.0)) / 105.0) / 0.55
    flat_norm = min(1.0, math.sqrt(max(0.0, t.flatness)) * 3.0)
    onset_norm = min(1.0, max(0.0, t.onset_density) / 5.5) if t.analysis_version >= 2 else t.energy
    return (
        t.energy * 1.35,
        t.brightness * 1.15,
        t.groove * 0.95,
        t.beat_clarity * 0.75,
        log_bpm * 0.85,
        t.bass_ratio * 0.85,
        t.treble_ratio * 0.65,
        flat_norm * 0.55,
        t.acousticness * 0.90,
        t.vocalness * 0.80,
        onset_norm * 0.70,
    )


def _mfcc_distance(m1: Sequence[float], m2: Sequence[float]) -> float:
    if not m1 or not m2 or len(m1) != len(m2):
        return 0.0
    mse = sum((a - b) ** 2 for a, b in zip(m1, m2)) / len(m1)
    return math.sqrt(mse) / 5.5


def track_acoustic_distance(t1: Track, t2: Track) -> float:
    v1 = _core_vector(t1)
    v2 = _core_vector(t2)
    d_core = math.sqrt(sum((x - y) ** 2 for x, y in zip(v1, v2)))
    if t1.mfcc and t2.mfcc and len(t1.mfcc) == len(t2.mfcc):
        d_mfcc = _mfcc_distance(t1.mfcc, t2.mfcc)
        return math.sqrt(d_core * d_core + (1.15 * d_mfcc) ** 2)
    return d_core


def score_mood(track: Track, mood: MoodPreset) -> float:
    s_energy = _gauss_affinity(track.energy, mood.energy[0], mood.energy[1])
    s_bright = _gauss_affinity(track.brightness, mood.brightness[0], mood.brightness[1])
    s_groove = _gauss_affinity(track.groove, mood.groove[0], mood.groove[1])
    bpm_val = track.bpm if track.bpm > 0 else mood.bpm[0]
    s_bpm = _gauss_affinity(bpm_val, mood.bpm[0], mood.bpm[1])

    score = 0.40 * s_energy + 0.22 * s_bright + 0.20 * s_groove + 0.18 * s_bpm

    if mood.lra_max is not None and track.lra > mood.lra_max:
        score *= max(0.55, 1.0 - (track.lra - mood.lra_max) / 20.0)
    if mood.bass_min is not None and track.bass_ratio < mood.bass_min:
        score *= max(0.60, track.bass_ratio / mood.bass_min)

    # v2 enriched refinements (gracefully neutral on v1 tracks)
    if track.analysis_version >= 2:
        if mood.prefer_mode and track.key_mode and track.key_strength >= 0.30:
            if track.key_mode == mood.prefer_mode:
                score *= 1.0 + 0.14 * track.key_strength
            else:
                score *= 1.0 - 0.08 * track.key_strength

        if mood.prefer_instrumental:
            instr = 1.0 - track.vocalness
            score *= 0.80 + 0.35 * instr

        if mood.prefer_acoustic:
            score *= 0.65 + 0.65 * track.acousticness

        if mood.prefer_steady:
            score *= 1.08 - 0.20 * track.dynamic_variance

        if mood.onset_max is not None and track.onset_density > mood.onset_max:
            score *= max(0.65, 1.0 - (track.onset_density - mood.onset_max) / 6.0)
        if mood.onset_min is not None and track.onset_density < mood.onset_min:
            score *= max(0.70, 0.70 + 0.30 * (track.onset_density / max(0.1, mood.onset_min)))

    return score


def filter_common(
    tracks: Sequence[Track],
    genres: Optional[List[str]] = None,
    year_min: Optional[int] = None,
    year_max: Optional[int] = None,
    min_duration: float = 45.0,
    exclude_paths: Optional[set[str]] = None,
) -> List[Track]:
    genre_keys = [normalize_search(g) for g in genres if g.strip()] if genres else []
    out: List[Track] = []
    for t in tracks:
        if exclude_paths and t.path in exclude_paths:
            continue
        if t.duration > 0 and t.duration < min_duration:
            continue
        if genre_keys:
            tg = normalize_search(t.genre)
            if not any(gk in tg for gk in genre_keys):
                continue
        if year_min is not None:
            if t.year is None or t.year < year_min:
                continue
        if year_max is not None:
            if t.year is None or t.year > year_max:
                continue
        out.append(t)
    return out


def select_mixed_tracks(
    scored: List[Tuple[float, Track]],
    target_minutes: Optional[float] = 60.0,
    target_count: Optional[int] = None,
    target_mb: Optional[float] = None,
    max_per_artist: int = 2,
    variety: float = 0.15,
    rng: Optional[random.Random] = None,
    seed_tracks: Optional[Sequence[Track]] = None,
) -> List[Track]:
    """Select tracks matching scores while enforcing artist diversity and target duration/count/size."""
    if rng is None:
        rng = random.Random()

    jittered: List[Tuple[float, Track]] = []
    for sc, tr in scored:
        noise = rng.uniform(-variety, variety) if variety > 0 else 0.0
        jittered.append((sc * (1.0 + noise), tr))
    jittered.sort(key=lambda pair: pair[0], reverse=True)

    selected: List[Track] = []
    selected_paths = set()
    artist_counts: Dict[str, int] = {}
    total_sec = 0.0
    total_bytes = 0
    target_sec = (target_minutes * 60.0) if target_minutes else None
    target_bytes = int(target_mb * 1024 * 1024) if target_mb else None

    def _est_bytes(tr: Track) -> int:
        if tr.size and tr.size > 0:
            return tr.size
        return int((tr.duration or 210.0) * 32000)

    if seed_tracks:
        for st in seed_tracks:
            selected.append(st)
            selected_paths.add(st.path)
            ak = normalize_search(st.artist) or st.path
            artist_counts[ak] = artist_counts.get(ak, 0) + 1
            total_sec += st.duration or 210.0
            total_bytes += _est_bytes(st)

    def _reached_goal() -> bool:
        if target_count is not None and len(selected) >= target_count:
            return True
        if target_bytes is not None and total_bytes >= target_bytes:
            return True
        if target_sec is not None and total_sec >= target_sec:
            return True
        return False

    for _sc, tr in jittered:
        if _reached_goal():
            break
        if tr.path in selected_paths:
            continue
        ak = normalize_search(tr.artist) or tr.path
        if max_per_artist > 0 and artist_counts.get(ak, 0) >= max_per_artist:
            continue
        tr_bytes = _est_bytes(tr)
        if target_bytes is not None and selected and (total_bytes + tr_bytes) > target_bytes * 1.03:
            continue
        selected.append(tr)
        selected_paths.add(tr.path)
        artist_counts[ak] = artist_counts.get(ak, 0) + 1
        total_sec += tr.duration or 210.0
        total_bytes += tr_bytes

    if not _reached_goal() and max_per_artist > 0:
        for _sc, tr in jittered:
            if _reached_goal():
                break
            if tr.path in selected_paths:
                continue
            tr_bytes = _est_bytes(tr)
            if target_bytes is not None and selected and (total_bytes + tr_bytes) > target_bytes * 1.03:
                continue
            selected.append(tr)
            selected_paths.add(tr.path)
            total_sec += tr.duration or 210.0
            total_bytes += tr_bytes

    return selected


def order_tracks(
    tracks: List[Track],
    mode: str = "flow",
    anchor_first: bool = False,
) -> List[Track]:
    """Order tracks for smooth transitions (acoustic + Camelot harmonic flow, ramp_up, ramp_down, relevance)
    while avoiding back-to-back tracks by the same artist whenever possible.
    """
    if len(tracks) <= 2:
        return list(tracks)

    if mode == "relevance":
        return _separate_adjacent_artists(tracks, keep_first=anchor_first)

    if mode == "ramp_up":
        ordered = sorted(tracks, key=lambda t: (t.energy * 0.75 + (t.bpm / 200.0) * 0.25))
        return _separate_adjacent_artists(ordered, keep_first=False)

    if mode == "ramp_down":
        ordered = sorted(
            tracks,
            key=lambda t: (t.energy * 0.75 + (t.bpm / 200.0) * 0.25),
            reverse=True,
        )
        return _separate_adjacent_artists(ordered, keep_first=False)

    # Default: "flow" -> greedy nearest-neighbor in acoustic + MFCC space with Camelot harmonic bonus
    remaining = list(tracks)
    if anchor_first:
        first = remaining.pop(0)
    else:
        by_energy = sorted(remaining, key=lambda t: t.energy)
        first = by_energy[len(by_energy) // 3]
        remaining.remove(first)

    chain = [first]
    while remaining:
        cur = chain[-1]
        cur_artist = normalize_search(cur.artist)
        recent_artists = {normalize_search(t.artist) for t in chain[-2:]}

        best_idx = 0
        best_cost = float("inf")
        for idx, cand in enumerate(remaining):
            d = track_acoustic_distance(cur, cand) + camelot_transition_cost(cur, cand)
            ca = normalize_search(cand.artist)
            if ca and ca == cur_artist:
                d += 4.0
            elif ca and ca in recent_artists:
                d += 1.2
            if d < best_cost:
                best_cost = d
                best_idx = idx
        chain.append(remaining.pop(best_idx))

    return chain


def _separate_adjacent_artists(tracks: List[Track], keep_first: bool = False) -> List[Track]:
    out = list(tracks)
    start = 1 if keep_first else 0
    for i in range(max(1, start), len(out)):
        prev_a = normalize_search(out[i - 1].artist)
        cur_a = normalize_search(out[i].artist)
        if prev_a and cur_a == prev_a:
            for j in range(i + 1, len(out)):
                if normalize_search(out[j].artist) != prev_a:
                    out[i], out[j] = out[j], out[i]
                    break
    return out


def generate_mood_playlist(
    tracks: Sequence[Track],
    mood_key: str,
    target_minutes: Optional[float] = 60.0,
    target_count: Optional[int] = None,
    target_mb: Optional[float] = None,
    max_per_artist: int = 2,
    genres: Optional[List[str]] = None,
    year_min: Optional[int] = None,
    year_max: Optional[int] = None,
    exclude_paths: Optional[set[str]] = None,
    order_mode: Optional[str] = None,
    rng: Optional[random.Random] = None,
) -> List[Track]:
    mood = MOODS[mood_key]
    pool = filter_common(
        tracks,
        genres=genres,
        year_min=year_min,
        year_max=year_max,
        exclude_paths=exclude_paths,
    )
    if not pool:
        return []
    scored = [(score_mood(t, mood), t) for t in pool]
    picked = select_mixed_tracks(
        scored,
        target_minutes=target_minutes,
        target_count=target_count,
        target_mb=target_mb,
        max_per_artist=max_per_artist,
        variety=0.14,
        rng=rng,
    )
    return order_tracks(picked, mode=order_mode or mood.default_order)


def generate_custom_playlist(
    tracks: Sequence[Track],
    criteria: CustomCriteria,
    target_minutes: Optional[float] = 60.0,
    target_count: Optional[int] = None,
    target_mb: Optional[float] = None,
    max_per_artist: int = 2,
    exclude_paths: Optional[set[str]] = None,
    order_mode: str = "flow",
    rng: Optional[random.Random] = None,
) -> List[Track]:
    pool = filter_common(
        tracks,
        genres=criteria.genres,
        year_min=criteria.year_min,
        year_max=criteria.year_max,
        exclude_paths=exclude_paths,
    )
    matched: List[Tuple[float, Track]] = []
    for t in pool:
        if criteria.bpm_min is not None and (t.bpm <= 0 or t.bpm < criteria.bpm_min):
            continue
        if criteria.bpm_max is not None and (t.bpm <= 0 or t.bpm > criteria.bpm_max):
            continue
        if criteria.energy_min is not None and t.energy < criteria.energy_min:
            continue
        if criteria.energy_max is not None and t.energy > criteria.energy_max:
            continue
        if criteria.brightness_min is not None and t.brightness < criteria.brightness_min:
            continue
        if criteria.brightness_max is not None and t.brightness > criteria.brightness_max:
            continue
        if criteria.vocal_min is not None and t.vocalness < criteria.vocal_min:
            continue
        if criteria.vocal_max is not None and t.vocalness > criteria.vocal_max:
            continue
        if criteria.acoustic_min is not None and t.acousticness < criteria.acoustic_min:
            continue
        if criteria.acoustic_max is not None and t.acousticness > criteria.acoustic_max:
            continue
        if criteria.key_mode and t.key_mode != criteria.key_mode:
            continue
        matched.append((1.0, t))

    if not matched:
        return []

    picked = select_mixed_tracks(
        matched,
        target_minutes=target_minutes,
        target_count=target_count,
        target_mb=target_mb,
        max_per_artist=max_per_artist,
        variety=0.50,
        rng=rng,
    )
    return order_tracks(picked, mode=order_mode)


def generate_similar_playlist(
    tracks: Sequence[Track],
    seed_tracks: Sequence[Track],
    target_minutes: Optional[float] = 60.0,
    target_count: Optional[int] = None,
    target_mb: Optional[float] = None,
    max_per_artist: int = 2,
    include_seeds: bool = True,
    exclude_paths: Optional[set[str]] = None,
    genre_bonus: float = 0.12,
    order_mode: str = "flow",
    rng: Optional[random.Random] = None,
) -> List[Track]:
    if not seed_tracks:
        return []

    seed_core = [_core_vector(t) for t in seed_tracks]
    dim = len(seed_core[0])
    centroid_core = tuple(sum(v[i] for v in seed_core) / len(seed_core) for i in range(dim))

    seed_mfccs = [t.mfcc for t in seed_tracks if t.mfcc]
    centroid_mfcc: Tuple[float, ...] = ()
    if seed_mfccs and len({len(m) for m in seed_mfccs}) == 1:
        mdim = len(seed_mfccs[0])
        centroid_mfcc = tuple(sum(m[i] for m in seed_mfccs) / len(seed_mfccs) for i in range(mdim))

    seed_genres = {normalize_search(t.genre) for t in seed_tracks if t.genre}
    seed_years = [t.year for t in seed_tracks if t.year]
    avg_year = (sum(seed_years) / len(seed_years)) if seed_years else None
    seed_paths = {t.path for t in seed_tracks}

    pool = filter_common(tracks, exclude_paths=exclude_paths)
    scored: List[Tuple[float, Track]] = []
    for t in pool:
        if t.path in seed_paths:
            continue
        tv = _core_vector(t)
        d_core = math.sqrt(sum((x - y) ** 2 for x, y in zip(tv, centroid_core)))
        if centroid_mfcc and t.mfcc and len(t.mfcc) == len(centroid_mfcc):
            d_mfcc = _mfcc_distance(t.mfcc, centroid_mfcc)
            dist = math.sqrt(d_core * d_core + (1.15 * d_mfcc) ** 2)
        else:
            dist = d_core

        sim = math.exp(-0.52 * dist)
        if genre_bonus > 0 and t.genre and normalize_search(t.genre) in seed_genres:
            sim *= 1.0 + genre_bonus
        if avg_year is not None and t.year is not None and abs(t.year - avg_year) <= 10:
            sim *= 1.05
        scored.append((sim, t))

    first_seeds = list(seed_tracks[:1]) if include_seeds else None
    picked = select_mixed_tracks(
        scored,
        target_minutes=target_minutes,
        target_count=target_count,
        target_mb=target_mb,
        max_per_artist=max_per_artist,
        variety=0.08,
        rng=rng,
        seed_tracks=first_seeds,
    )
    return order_tracks(picked, mode=order_mode, anchor_first=bool(first_seeds))


def search_tracks(tracks: Sequence[Track], query: str, limit: int = 20) -> List[Track]:
    q = normalize_search(query)
    if not q:
        return []
    tokens = q.split()
    scored: List[Tuple[int, Track]] = []
    for t in tracks:
        hay = normalize_search(f"{t.artist} {t.title} {t.album}")
        if all(tok in hay for tok in tokens):
            rank = 0
            if normalize_search(t.title).startswith(q):
                rank += 4
            if normalize_search(t.artist).startswith(q):
                rank += 3
            scored.append((rank, t))
    scored.sort(key=lambda pair: (-pair[0], pair[1].artist.casefold(), pair[1].title.casefold()))
    return [t for _, t in scored[:limit]]


def search_artists(tracks: Sequence[Track], query: str, limit: int = 20) -> List[Tuple[str, List[Track]]]:
    q = normalize_search(query)
    if not q:
        return []
    by_artist: Dict[str, List[Track]] = {}
    display_name: Dict[str, str] = {}
    for t in tracks:
        if not t.artist:
            continue
        ak = normalize_search(t.artist)
        if q in ak:
            by_artist.setdefault(ak, []).append(t)
            display_name.setdefault(ak, t.artist)
    ranked = sorted(
        by_artist.items(),
        key=lambda kv: (0 if kv[0].startswith(q) else 1, -len(kv[1]), kv[0]),
    )
    return [(display_name[ak], trs) for ak, trs in ranked[:limit]]


def generate_journey_playlist(
    tracks: Sequence[Track],
    start_track: Track,
    end_track: Track,
    steps: int = 12,
    max_per_artist: int = 1,
    exclude_paths: Optional[set[str]] = None,
) -> List[Track]:
    """Build a smooth acoustic bridge from `start_track` (A) to `end_track` (B).

    Each intermediate step interpolates BPM, energy, brightness, groove, acousticness,
    vocalness, onset density and spectral balance along t in (0, 1) while minimizing
    step-to-step acoustic & Camelot harmonic transition costs.
    """
    steps = max(3, min(30, int(steps)))
    if start_track.path == end_track.path:
        return [start_track]

    def _feat_vec(tr: Track) -> Tuple[float, ...]:
        bpm_norm = (tr.bpm / 180.0) if tr.bpm > 0 else 0.55
        return (
            bpm_norm,
            float(tr.energy or 0.0),
            float(tr.brightness or 0.0),
            float(tr.groove or 0.0),
            float(tr.acousticness or 0.5),
            float(tr.vocalness or 0.5),
            min(1.0, float(tr.onset_density or 0.0) / 5.5),
            float(tr.bass_ratio or 0.33),
            float(tr.treble_ratio or 0.33),
        )

    weights = (1.6, 2.0, 1.2, 1.3, 1.5, 1.1, 1.0, 0.8, 0.8)
    va = _feat_vec(start_track)
    vb = _feat_vec(end_track)

    base_pool = [
        t
        for t in tracks
        if t.analyzed
        and t.path != start_track.path
        and t.path != end_track.path
        and (not exclude_paths or t.path not in exclude_paths)
    ]
    long_pool = [t for t in base_pool if t.duration <= 0 or t.duration >= 45.0]
    pool = long_pool if len(long_pool) >= max(2, steps - 2) else base_pool
    if not pool:
        return [start_track, end_track]

    pool_vecs = [(t, _feat_vec(t)) for t in pool]
    used_paths = {start_track.path, end_track.path}
    artist_counts: Dict[str, int] = {}
    for anchor in (start_track, end_track):
        ak = normalize_search(anchor.artist) or anchor.path
        artist_counts[ak] = artist_counts.get(ak, 0) + 1

    journey: List[Track] = [start_track]
    inner_steps = steps - 2

    for k in range(1, inner_steps + 1):
        t_frac = k / float(steps - 1)
        target = tuple(va[i] * (1.0 - t_frac) + vb[i] * t_frac for i in range(len(va)))
        prev = journey[-1]

        best_tr: Optional[Track] = None
        best_cost = float("inf")
        for cand, cv in pool_vecs:
            if cand.path in used_paths:
                continue
            ak = normalize_search(cand.artist) or cand.path
            if max_per_artist > 0 and artist_counts.get(ak, 0) >= max_per_artist:
                continue
            interp_dist = math.sqrt(sum(weights[i] * (cv[i] - target[i]) ** 2 for i in range(len(va))))
            step_cost = track_acoustic_distance(prev, cand) * 0.45 + camelot_transition_cost(prev, cand) * 0.25
            # Last intermediate step should also transition smoothly into end_track
            end_bonus = (
                track_acoustic_distance(cand, end_track) * 0.35
                + camelot_transition_cost(cand, end_track) * 0.20
            ) if k == inner_steps else 0.0
            total = interp_dist + step_cost + end_bonus
            if total < best_cost:
                best_cost = total
                best_tr = cand

        # Relax artist cap if no candidate matched
        if best_tr is None and max_per_artist > 0:
            for cand, cv in pool_vecs:
                if cand.path in used_paths:
                    continue
                interp_dist = math.sqrt(sum(weights[i] * (cv[i] - target[i]) ** 2 for i in range(len(va))))
                step_cost = track_acoustic_distance(prev, cand) * 0.45
                if interp_dist + step_cost < best_cost:
                    best_cost = interp_dist + step_cost
                    best_tr = cand

        if best_tr is None:
            break
        journey.append(best_tr)
        used_paths.add(best_tr.path)
        ak = normalize_search(best_tr.artist) or best_tr.path
        artist_counts[ak] = artist_counts.get(ak, 0) + 1

    journey.append(end_track)
    return journey

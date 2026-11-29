"""Smart playlist generation: mood matching, acoustic similarity (Radio), mixing & flow ordering."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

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


MOODS: Dict[str, MoodPreset] = {
    "calme": MoodPreset(
        key="calme",
        label="Calme / Détente",
        description="Faible énergie, tempo posé, timbre doux et chaleureux",
        default_order="flow",
        energy=(0.25, 0.22),
        brightness=(0.28, 0.25),
        groove=(0.35, 0.35),
        bpm=(82.0, 28.0),
    ),
    "energique": MoodPreset(
        key="energique",
        label="Énergique / Dynamique / Sport",
        description="Forte énergie, rythme marqué et tempo rapide",
        default_order="flow",
        energy=(0.82, 0.20),
        brightness=(0.62, 0.28),
        groove=(0.68, 0.28),
        bpm=(136.0, 32.0),
    ),
    "focus": MoodPreset(
        key="focus",
        label="Focus / Travail",
        description="Énergie modérée, dynamique régulière et peu agressive",
        default_order="flow",
        energy=(0.45, 0.20),
        brightness=(0.40, 0.22),
        groove=(0.45, 0.28),
        bpm=(102.0, 26.0),
        lra_max=10.0,
    ),
    "soiree": MoodPreset(
        key="soiree",
        label="Soirée / Groovy / Dansant",
        description="Tempo entraînant (100-135 BPM), basses présentes et pulsation marquée",
        default_order="ramp_up",
        energy=(0.72, 0.22),
        brightness=(0.55, 0.28),
        groove=(0.82, 0.22),
        bpm=(118.0, 20.0),
        bass_min=0.25,
    ),
    "nocturne": MoodPreset(
        key="nocturne",
        label="Nocturne / Mélancolique",
        description="Atmosphère sombre/grave, énergie douce à moyenne, tempo lent",
        default_order="ramp_down",
        energy=(0.36, 0.22),
        brightness=(0.20, 0.18),
        groove=(0.42, 0.30),
        bpm=(88.0, 26.0),
    ),
    "reveil": MoodPreset(
        key="reveil",
        label="Réveil en douceur (progressif)",
        description="Démarre calme puis monte progressivement en énergie et en tempo",
        default_order="ramp_up",
        energy=(0.48, 0.32),
        brightness=(0.48, 0.28),
        groove=(0.55, 0.30),
        bpm=(106.0, 32.0),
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
    genres: Optional[List[str]] = None
    year_min: Optional[int] = None
    year_max: Optional[int] = None


def _gauss_affinity(value: float, target: float, sigma: float) -> float:
    if sigma <= 0:
        return 1.0
    z = (value - target) / sigma
    return math.exp(-0.5 * z * z)


def _track_vector(t: Track) -> Tuple[float, ...]:
    """Normalized 8D acoustic feature vector for similarity & smooth transitions."""
    log_bpm = math.log(max(50.0, min(200.0, t.bpm or 105.0)) / 105.0) / 0.55
    flat_norm = min(1.0, math.sqrt(max(0.0, t.flatness)) * 3.0)
    return (
        t.energy * 1.4,
        t.brightness * 1.2,
        t.groove * 1.0,
        t.beat_clarity * 0.8,
        log_bpm * 0.9,
        t.bass_ratio * 0.9,
        t.treble_ratio * 0.7,
        flat_norm * 0.6,
    )


def acoustic_distance(a: Tuple[float, ...], b: Tuple[float, ...]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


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

    return score


def filter_common(
    tracks: Sequence[Track],
    genres: Optional[List[str]] = None,
    year_min: Optional[int] = None,
    year_max: Optional[int] = None,
    min_duration: float = 45.0,
) -> List[Track]:
    genre_keys = [normalize_search(g) for g in genres if g.strip()] if genres else []
    out: List[Track] = []
    for t in tracks:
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
    max_per_artist: int = 2,
    variety: float = 0.15,
    rng: Optional[random.Random] = None,
    seed_tracks: Optional[Sequence[Track]] = None,
) -> List[Track]:
    """Select tracks matching scores while enforcing artist diversity and target duration/count."""
    if rng is None:
        rng = random.Random()

    # Add controlled jitter so regenerating with the same mood gives a fresh playlist
    jittered: List[Tuple[float, Track]] = []
    for sc, tr in scored:
        noise = rng.uniform(-variety, variety) if variety > 0 else 0.0
        jittered.append((sc * (1.0 + noise), tr))
    jittered.sort(key=lambda pair: pair[0], reverse=True)

    selected: List[Track] = []
    selected_paths = set()
    artist_counts: Dict[str, int] = {}
    total_sec = 0.0
    target_sec = (target_minutes * 60.0) if target_minutes else None

    if seed_tracks:
        for st in seed_tracks:
            selected.append(st)
            selected_paths.add(st.path)
            ak = normalize_search(st.artist) or st.path
            artist_counts[ak] = artist_counts.get(ak, 0) + 1
            total_sec += st.duration or 210.0

    def _reached_goal() -> bool:
        if target_count is not None and len(selected) >= target_count:
            return True
        if target_sec is not None and total_sec >= target_sec:
            return True
        return False

    # Pass 1: respect max_per_artist
    for _sc, tr in jittered:
        if _reached_goal():
            break
        if tr.path in selected_paths:
            continue
        ak = normalize_search(tr.artist) or tr.path
        if max_per_artist > 0 and artist_counts.get(ak, 0) >= max_per_artist:
            continue
        selected.append(tr)
        selected_paths.add(tr.path)
        artist_counts[ak] = artist_counts.get(ak, 0) + 1
        total_sec += tr.duration or 210.0

    # Pass 2: if library is small and goal wasn't reached, relax max_per_artist gradually
    if not _reached_goal() and max_per_artist > 0:
        for _sc, tr in jittered:
            if _reached_goal():
                break
            if tr.path in selected_paths:
                continue
            selected.append(tr)
            selected_paths.add(tr.path)
            total_sec += tr.duration or 210.0

    return selected


def order_tracks(
    tracks: List[Track],
    mode: str = "flow",
    anchor_first: bool = False,
) -> List[Track]:
    """Order tracks for smooth transitions (flow, ramp_up, ramp_down, relevance)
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

    # Default: "flow" -> greedy nearest-neighbor path in acoustic space with artist-repeat penalty
    vecs = {t.path: _track_vector(t) for t in tracks}
    remaining = list(tracks)
    if anchor_first:
        first = remaining.pop(0)
    else:
        # Start near median energy for a natural opening
        by_energy = sorted(remaining, key=lambda t: t.energy)
        first = by_energy[len(by_energy) // 3]
        remaining.remove(first)

    chain = [first]
    while remaining:
        cur = chain[-1]
        cur_v = vecs[cur.path]
        cur_artist = normalize_search(cur.artist)
        recent_artists = {normalize_search(t.artist) for t in chain[-2:]}

        best_idx = 0
        best_cost = float("inf")
        for idx, cand in enumerate(remaining):
            d = acoustic_distance(cur_v, vecs[cand.path])
            ca = normalize_search(cand.artist)
            if ca and ca == cur_artist:
                d += 4.0  # strong penalty against consecutive same artist
            elif ca and ca in recent_artists:
                d += 1.2
            if d < best_cost:
                best_cost = d
                best_idx = idx
        chain.append(remaining.pop(best_idx))

    return chain


def _separate_adjacent_artists(tracks: List[Track], keep_first: bool = False) -> List[Track]:
    """Minimal-swap pass to avoid consecutive tracks by the same artist."""
    out = list(tracks)
    start = 1 if keep_first else 0
    for i in range(max(1, start), len(out)):
        prev_a = normalize_search(out[i - 1].artist)
        cur_a = normalize_search(out[i].artist)
        if prev_a and cur_a == prev_a:
            # Find nearest subsequent track with a different artist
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
    max_per_artist: int = 2,
    genres: Optional[List[str]] = None,
    year_min: Optional[int] = None,
    year_max: Optional[int] = None,
    order_mode: Optional[str] = None,
    rng: Optional[random.Random] = None,
) -> List[Track]:
    mood = MOODS[mood_key]
    pool = filter_common(tracks, genres=genres, year_min=year_min, year_max=year_max)
    if not pool:
        return []
    scored = [(score_mood(t, mood), t) for t in pool]
    picked = select_mixed_tracks(
        scored,
        target_minutes=target_minutes,
        target_count=target_count,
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
    max_per_artist: int = 2,
    order_mode: str = "flow",
    rng: Optional[random.Random] = None,
) -> List[Track]:
    pool = filter_common(
        tracks,
        genres=criteria.genres,
        year_min=criteria.year_min,
        year_max=criteria.year_max,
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
        matched.append((1.0, t))

    if not matched:
        return []

    picked = select_mixed_tracks(
        matched,
        target_minutes=target_minutes,
        target_count=target_count,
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
    max_per_artist: int = 2,
    include_seeds: bool = True,
    genre_bonus: float = 0.12,
    order_mode: str = "flow",
    rng: Optional[random.Random] = None,
) -> List[Track]:
    if not seed_tracks:
        return []

    seed_vecs = [_track_vector(t) for t in seed_tracks]
    dim = len(seed_vecs[0])
    centroid_vec = tuple(
        sum(v[i] for v in seed_vecs) / len(seed_vecs) for i in range(dim)
    )
    seed_genres = {normalize_search(t.genre) for t in seed_tracks if t.genre}
    seed_years = [t.year for t in seed_tracks if t.year]
    avg_year = (sum(seed_years) / len(seed_years)) if seed_years else None
    seed_paths = {t.path for t in seed_tracks}

    pool = filter_common(tracks)
    scored: List[Tuple[float, Track]] = []
    for t in pool:
        if t.path in seed_paths:
            continue
        dist = acoustic_distance(_track_vector(t), centroid_vec)
        sim = math.exp(-0.55 * dist)
        if genre_bonus > 0 and t.genre and normalize_search(t.genre) in seed_genres:
            sim *= 1.0 + genre_bonus
        if avg_year is not None and t.year is not None:
            era_diff = abs(t.year - avg_year)
            if era_diff <= 10:
                sim *= 1.05
        scored.append((sim, t))

    first_seeds = list(seed_tracks[:1]) if include_seeds else None
    picked = select_mixed_tracks(
        scored,
        target_minutes=target_minutes,
        target_count=target_count,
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
            # Rank exact title/artist prefix higher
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

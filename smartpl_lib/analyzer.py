"""Single-pass ffmpeg acoustic feature extractor & BPM estimator (zero external Python deps)."""

from __future__ import annotations

import math
import re
import subprocess
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class AudioFeatures:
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


_LUFS_RE = re.compile(r"^\s*I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", re.M)
_LRA_RE = re.compile(r"^\s*LRA:\s*(-?\d+(?:\.\d+)?)\s*LU", re.M)
_ASTATS_RMS_RE = re.compile(
    r"\[Parsed_astats_(\d+)\s+@[^\]]+\]\s+RMS level dB:\s*(-?\d+(?:\.\d+)?|-inf)"
)


def _clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if val < lo else (hi if val > hi else val)


def estimate_bpm(flux_series: List[float], hop_sec: float) -> Tuple[float, float]:
    """Estimate tempo (55..190 BPM) and rhythmic clarity (0..1) from spectral flux."""
    n = len(flux_series)
    if n < 80:
        return 0.0, 0.0

    # Local mean subtraction (half-wave rectified onset strength envelope)
    win = max(3, int(round(0.35 / hop_sec)))
    ps = [0.0] * (n + 1)
    acc = 0.0
    for i, v in enumerate(flux_series):
        acc += v
        ps[i + 1] = acc

    env: List[float] = []
    for i in range(n):
        a = 0 if i < win else i - win
        b = n if i + win + 1 > n else i + win + 1
        ma = (ps[b] - ps[a]) / (b - a)
        diff = flux_series[i] - ma
        env.append(diff if diff > 0.0 else 0.0)

    ac0 = sum(x * x for x in env) / n
    if ac0 <= 1e-12:
        return 0.0, 0.0

    min_lag = max(1, int(round((60.0 / 190.0) / hop_sec)))
    max_lag = min(n // 2, int(round((60.0 / 55.0) / hop_sec)))
    if min_lag >= max_lag:
        return 0.0, 0.0

    ac: Dict[int, float] = {}
    for lag in range(min_lag, max_lag + 1):
        limit = n - lag
        s = 0.0
        for i in range(limit):
            s += env[i] * env[i + lag]
        ac[lag] = s / limit

    def _peak_near(target_lag: int) -> float:
        return max(
            ac.get(target_lag - 1, 0.0),
            ac.get(target_lag, 0.0),
            ac.get(target_lag + 1, 0.0),
        )

    best_lag = min_lag
    best_score = -1.0
    for lag, val in ac.items():
        bpm = 60.0 / (lag * hop_sec)
        h2 = _peak_near(lag * 2)
        h_half = _peak_near(lag // 2) if (lag // 2) >= min_lag else 0.0
        # Perceptual tempo prior centered around 118 BPM (Ellis 2007) to resolve octave ambiguity
        prior = math.exp(-0.5 * ((math.log(bpm / 118.0)) / 0.50) ** 2)
        score = (val + 0.35 * h2 + 0.15 * h_half) * (0.55 + 0.45 * prior)
        if score > best_score:
            best_score = score
            best_lag = lag

    # Resolve half-tempo octave error: if double-tempo (<= 170 BPM) is almost as strong, prefer it
    half_lag = int(round(best_lag / 2.0))
    if half_lag >= min_lag and (60.0 / (half_lag * hop_sec)) <= 170.0:
        if _peak_near(half_lag) >= 0.85 * ac[best_lag]:
            best_lag = max(
                (l for l in (half_lag - 1, half_lag, half_lag + 1) if l in ac),
                key=lambda l: ac[l],
            )

    # Parabolic peak refinement
    y0 = ac.get(best_lag - 1, ac[best_lag])
    y1 = ac[best_lag]
    y2 = ac.get(best_lag + 1, ac[best_lag])
    denom = y0 - 2.0 * y1 + y2
    delta = 0.5 * (y0 - y2) / denom if abs(denom) > 1e-12 else 0.0
    delta = _clamp(delta, -0.5, 0.5)
    refined_lag = best_lag + delta
    bpm = 60.0 / (refined_lag * hop_sec)

    clarity = _clamp((ac[best_lag] / ac0) * 2.5, 0.0, 1.0)
    return round(bpm, 1), round(clarity, 3)


def _db_to_power(db: float) -> float:
    if db <= -120.0:
        return 0.0
    return 10.0 ** (db / 10.0)


def analyze_audio(path: str, duration: Optional[float] = None, sample_sec: int = 30) -> AudioFeatures:
    """Extract acoustic features from an audio file in a single ffmpeg pass."""
    start_sec = 0.0
    if duration and duration > sample_sec + 15:
        start_sec = round(max(0.0, (duration - sample_sec) * 0.35), 1)

    # Filter indices in this filter_complex:
    # 0: aresample, 1: aformat, 2: asplit
    # 3: aspectralstats, 4: ametadata
    # 5: ebur128
    # 6: lowpass, 7: astats (bass)
    # 8: bandpass, 9: astats (mid)
    # 10: highpass, 11: astats (treble)
    fc = (
        "[0:a]aresample=22050,aformat=channel_layouts=mono,asplit=5[s_spec][s_lufs][s_bass][s_mid][s_high];"
        "[s_spec]aspectralstats=win_size=1024:overlap=0.5:measure=centroid+flatness+flux+rolloff,ametadata=mode=print:file=-[o0];"
        "[s_lufs]ebur128=framelog=quiet[o1];"
        "[s_bass]lowpass=f=250,astats=metadata=0:reset=0[o2];"
        "[s_mid]bandpass=f=900:t=q:w=0.6,astats=metadata=0:reset=0[o3];"
        "[s_high]highpass=f=2800,astats=metadata=0:reset=0[o4]"
    )

    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-vn"]
    if start_sec > 0:
        cmd += ["-ss", str(start_sec)]
    cmd += [
        "-t", str(sample_sec),
        "-i", path,
        "-filter_complex", fc,
        "-map", "[o0]", "-f", "null", "-",
        "-map", "[o1]", "-f", "null", "-",
        "-map", "[o2]", "-f", "null", "-",
        "-map", "[o3]", "-f", "null", "-",
        "-map", "[o4]", "-f", "null", "-",
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {proc.stderr[-300:].strip()}")

    centroids: List[float] = []
    flatnesses: List[float] = []
    fluxes: List[float] = []
    rolloffs: List[float] = []

    for line in proc.stdout.splitlines():
        if not line.startswith("lavfi.aspectralstats.1."):
            continue
        k, _, v = line.partition("=")
        try:
            fv = float(v)
        except ValueError:
            continue
        if math.isnan(fv) or math.isinf(fv):
            continue
        if k.endswith(".centroid"):
            centroids.append(fv)
        elif k.endswith(".flatness"):
            flatnesses.append(fv)
        elif k.endswith(".flux"):
            fluxes.append(fv)
        elif k.endswith(".rolloff"):
            rolloffs.append(fv)

    lufs = -23.0
    lra = 6.0
    m = _LUFS_RE.search(proc.stderr)
    if m:
        lufs = float(m.group(1))
    m = _LRA_RE.search(proc.stderr)
    if m:
        lra = float(m.group(1))

    # Map Parsed_astats_<idx> in ascending filter index order -> bass, mid, treble
    astats_by_idx: Dict[int, float] = {}
    for idx_s, val_s in _ASTATS_RMS_RE.findall(proc.stderr):
        idx = int(idx_s)
        val = -120.0 if val_s == "-inf" else float(val_s)
        astats_by_idx[idx] = val

    ordered_indices = sorted(astats_by_idx.keys())
    if len(ordered_indices) >= 3:
        bass_db = astats_by_idx[ordered_indices[0]]
        mid_db = astats_by_idx[ordered_indices[1]]
        treble_db = astats_by_idx[ordered_indices[2]]
    else:
        bass_db = mid_db = treble_db = -30.0

    p_bass = _db_to_power(bass_db)
    p_mid = _db_to_power(mid_db)
    p_treble = _db_to_power(treble_db)
    p_tot = p_bass + p_mid + p_treble
    if p_tot > 0.0:
        bass_ratio = p_bass / p_tot
        mid_ratio = p_mid / p_tot
        treble_ratio = p_treble / p_tot
    else:
        bass_ratio = mid_ratio = treble_ratio = 1.0 / 3.0

    centroid = (sum(centroids) / len(centroids)) if centroids else 1000.0
    rolloff = (sum(rolloffs) / len(rolloffs)) if rolloffs else 2500.0
    flatness = (sum(flatnesses) / len(flatnesses)) if flatnesses else 0.02
    flux_mean = (sum(fluxes) / len(fluxes)) if fluxes else 0.005

    hop_sec = 512.0 / 22050.0
    bpm, beat_clarity = estimate_bpm(fluxes, hop_sec)

    # Derived psychoacoustic indices (0..1)
    # Loudness score: -30 LUFS -> 0.0, -7 LUFS -> 1.0
    loud_score = _clamp((lufs + 30.0) / 23.0)
    # Flux score: log-scaled onset activity
    flux_score = _clamp(math.log1p(flux_mean * 180.0) / math.log1p(12.0))
    # Brightness score: combines centroid (300..3800 Hz) and rolloff (600..7500 Hz)
    c_norm = _clamp((centroid - 300.0) / 3500.0)
    r_norm = _clamp((rolloff - 600.0) / 6900.0)
    brightness = round(_clamp(0.6 * c_norm + 0.4 * r_norm), 3)

    # Energy: loudness + onset drive + rhythmic punch + slight brightness lift
    bpm_drive = _clamp((bpm - 65.0) / 95.0) if bpm > 0 else 0.4
    energy = round(
        _clamp(0.45 * loud_score + 0.30 * flux_score + 0.15 * bpm_drive + 0.10 * brightness),
        3,
    )

    # Groove / danceability: steady beat + bass presence + danceable tempo band (~116 BPM)
    if bpm > 0:
        tempo_groove = math.exp(-0.5 * ((bpm - 116.0) / 24.0) ** 2)
    else:
        tempo_groove = 0.2
    groove = round(
        _clamp(0.45 * beat_clarity + 0.30 * tempo_groove + 0.25 * _clamp(bass_ratio * 1.8)),
        3,
    )

    return AudioFeatures(
        bpm=bpm,
        beat_clarity=beat_clarity,
        lufs=round(lufs, 2),
        lra=round(lra, 2),
        centroid=round(centroid, 1),
        rolloff=round(rolloff, 1),
        flatness=round(flatness, 5),
        flux_mean=round(flux_mean, 5),
        bass_ratio=round(bass_ratio, 3),
        mid_ratio=round(mid_ratio, 3),
        treble_ratio=round(treble_ratio, 3),
        energy=energy,
        brightness=brightness,
        groove=groove,
    )

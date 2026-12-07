"""Pure-Python + ffmpeg acoustic feature extractor (v2, zero external DSP dependencies).

Computes rich psychoacoustic features in a single multi-segment ffmpeg pass (3x10s):
  - Tempo (BPM), beat clarity, and onset density (attacks/sec) per segment
  - Perceived loudness (LUFS) & dynamic range (LRA) via ITU-R BS.1770 (ebur128)
  - Spectral timbre: centroid, rolloff, flatness, flux, bass/mid/treble ratios
  - 12 MFCCs (Mel-Frequency Cepstral Coefficients c1..c12) for fine timbre similarity
  - Musical Key, Mode (major/minor), Camelot wheel code & confidence (Krumhansl-Schmuckler)
  - Vocal vs Instrumental score (vocal-band ratio + Mid/Side center focus + 3-6 Hz syllabic mod)
  - Crest factor (dB), acousticness, and multi-segment dynamic variance (crescendo/contrast)
  - Composite perceptual scores: energy, brightness, groove (all in [0, 1])
"""

from __future__ import annotations

import array
import math
import re
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

ANALYSIS_VERSION = 2

_FLOAT_RE = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
_META_RE = re.compile(
    rf"lavfi\.aspectralstats\.1\.(centroid|rolloff|flatness|flux)=({_FLOAT_RE})"
)
_LUFS_RE = re.compile(rf"^\s*I:\s*({_FLOAT_RE})\s*LUFS", re.M)
_LRA_RE = re.compile(rf"^\s*LRA:\s*({_FLOAT_RE})\s*LU", re.M)

_NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

# Camelot wheel codes indexed by pitch class (0=C .. 11=B)
_CAMELOT_MAJOR = ("8B", "3B", "10B", "5B", "12B", "7B", "2B", "9B", "4B", "11B", "6B", "1B")
_CAMELOT_MINOR = ("5A", "12A", "7A", "2A", "9A", "4A", "11A", "6A", "1A", "8A", "3A", "10A")

# Krumhansl-Schmuckler key profiles (major and minor)
_KS_MAJOR = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
_KS_MINOR = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)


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
    # v2 enriched descriptors
    onset_density: float = 0.0
    crest_factor: float = 12.0
    acousticness: float = 0.5
    vocalness: float = 0.5
    dynamic_variance: float = 0.2
    key_name: str = ""
    key_mode: str = ""
    camelot: str = ""
    key_strength: float = 0.0
    mfcc: List[float] = field(default_factory=list)
    analysis_version: int = ANALYSIS_VERSION


def _clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if val < lo else (hi if val > hi else val)


def _mean(vals: Sequence[float], default: float = 0.0) -> float:
    return sum(vals) / len(vals) if vals else default


def _make_radix2_power_fft(n: int):
    """Build a fast precomputed iterative radix-2 power spectrum function (|FFT|^2)."""
    bits = n.bit_length() - 1
    rev = [0] * n
    for i in range(n):
        r = 0
        x = i
        for _ in range(bits):
            r = (r << 1) | (x & 1)
            x >>= 1
        rev[i] = r

    twiddles = []
    size = 2
    while size <= n:
        half = size // 2
        step = -2.0 * math.pi / size
        twiddles.append([complex(math.cos(step * k), math.sin(step * k)) for k in range(half)])
        size <<= 1

    win = [0.5 - 0.5 * math.cos(2.0 * math.pi * i / (n - 1)) for i in range(n)]
    half_out = n // 2 + 1

    def power_spectrum(samples: Sequence[float]) -> List[float]:
        a = [complex(samples[rev[i]] * win[rev[i]], 0.0) for i in range(n)]
        sz = 2
        lvl = 0
        while sz <= n:
            h = sz >> 1
            tw = twiddles[lvl]
            for start in range(0, n, sz):
                for k in range(h):
                    u = a[start + k]
                    v = a[start + k + h] * tw[k]
                    a[start + k] = u + v
                    a[start + k + h] = u - v
            sz <<= 1
            lvl += 1
        return [z.real * z.real + z.imag * z.imag for z in a[:half_out]]

    return power_spectrum


_FFT512 = _make_radix2_power_fft(512)
_FFT1024 = _make_radix2_power_fft(1024)


def _hz_to_mel(hz: float) -> float:
    return 2595.0 * math.log10(1.0 + hz / 700.0)


def _mel_to_hz(mel: float) -> float:
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def _build_mel_bank(n_fft: int = 512, sr: int = 16000, n_mels: int = 26, fmin: float = 60.0, fmax: float = 7800.0):
    mel_min = _hz_to_mel(fmin)
    mel_max = _hz_to_mel(fmax)
    mel_pts = [mel_min + (mel_max - mel_min) * i / (n_mels + 1) for i in range(n_mels + 2)]
    bins = [int(math.floor((n_fft + 1) * _mel_to_hz(m) / sr)) for m in mel_pts]
    n_bins = n_fft // 2 + 1
    bank: List[List[Tuple[int, float]]] = []
    for m in range(1, n_mels + 1):
        left, center, right = bins[m - 1], bins[m], bins[m + 1]
        if center <= left:
            center = left + 1
        if right <= center:
            right = center + 1
        weights: List[Tuple[int, float]] = []
        for k in range(max(0, left), min(n_bins, right + 1)):
            if k <= center:
                w = (k - left) / float(center - left)
            else:
                w = (right - k) / float(right - center)
            if w > 0.0:
                weights.append((k, w))
        bank.append(weights)
    return bank


_MEL_BANK = _build_mel_bank()
_N_MELS = len(_MEL_BANK)
_N_MFCC = 12
_DCT_MATRIX = [
    [
        math.sqrt(2.0 / _N_MELS) * math.cos(math.pi * c * (m + 0.5) / _N_MELS)
        for m in range(_N_MELS)
    ]
    for c in range(1, _N_MFCC + 1)
]

# Precompute bin -> pitch class mapping for 1024-pt FFT @ 8000 Hz (bin resolution 7.8125 Hz)
_CHROMA_BINS: List[Tuple[int, int]] = []
for _k in range(1, 513):
    _freq = _k * (8000.0 / 1024.0)
    if 65.0 <= _freq <= 2093.0:
        _midi = int(round(12.0 * math.log2(_freq / 440.0) + 69.0))
        _CHROMA_BINS.append((_k, _midi % 12))


def _estimate_bpm_and_onsets(
    flux: Sequence[float],
    hop_sec: float = 512.0 / 22050.0,
    n_segments: int = 1,
) -> Tuple[float, float, float]:
    """Estimate BPM, beat clarity [0, 1], and onset density (peaks/sec) cleanly across segments."""
    n = len(flux)
    if n < 40:
        return 0.0, 0.0, 0.0

    # Split into equal segments so concatenation splices never pollute autocorrelation or onsets
    seg_len = n // max(1, n_segments)
    segments = [
        list(flux[i * seg_len : (i + 1) * seg_len if i < n_segments - 1 else n])
        for i in range(max(1, n_segments))
    ]
    # Trim 2 frames at internal splice edges
    cleaned_segs: List[List[float]] = []
    for idx, seg in enumerate(segments):
        s = seg[2:] if idx > 0 and len(seg) > 6 else seg
        s = s[:-2] if idx < len(segments) - 1 and len(s) > 6 else s
        if len(s) >= 40:
            cleaned_segs.append(s)
    if not cleaned_segs:
        cleaned_segs = [list(flux)]

    min_lag = max(1, int(round((60.0 / 190.0) / hop_sec)))
    max_lag_global = int(round((60.0 / 55.0) / hop_sec))

    ac_sum: Dict[int, float] = {}
    ac_wt: Dict[int, float] = {}
    total_peaks = 0
    total_dur = 0.0
    min_peak_gap = max(1, int(round(0.090 / hop_sec)))  # 90 ms refractory period

    for seg in cleaned_segs:
        m = len(seg)
        total_dur += m * hop_sec
        avg = sum(seg) / m
        var = sum((x - avg) ** 2 for x in seg) / m
        if var < 1e-12:
            continue
        std = math.sqrt(var)

        # Onset peak counting (adaptive local mean over +/- 10 frames)
        last_peak = -min_peak_gap
        half_w = 10
        for i in range(1, m - 1):
            val = seg[i]
            if val <= seg[i - 1] or val < seg[i + 1]:
                continue
            lo = max(0, i - half_w)
            hi = min(m, i + half_w + 1)
            loc_mean = sum(seg[lo:hi]) / (hi - lo)
            thresh = max(loc_mean * 1.55 + 0.0015, avg + 0.45 * std)
            if val > thresh and (i - last_peak) >= min_peak_gap:
                total_peaks += 1
                last_peak = i

        # Half-wave rectified centered onset envelope for autocorrelation
        env = [max(0.0, x - avg) for x in seg]
        energy0 = sum(x * x for x in env) / m
        if energy0 < 1e-12:
            continue
        max_lag = min(m // 2, max_lag_global)
        if max_lag <= min_lag + 2:
            continue
        for lag in range(min_lag, max_lag + 1):
            s = 0.0
            limit = m - lag
            for i in range(limit):
                s += env[i] * env[i + lag]
            r = (s / limit) / energy0
            ac_sum[lag] = ac_sum.get(lag, 0.0) + r
            ac_wt[lag] = ac_wt.get(lag, 0.0) + 1.0

    onset_density = round(total_peaks / total_dur, 2) if total_dur > 0 else 0.0
    if not ac_sum:
        return 0.0, 0.0, onset_density

    ac = {lag: ac_sum[lag] / ac_wt[lag] for lag in ac_sum}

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
        # Perceptual tempo prior centered around 118 BPM (Ellis 2007)
        prior = math.exp(-0.5 * ((math.log(bpm / 118.0)) / 0.50) ** 2)
        score = (val + 0.35 * h2 + 0.15 * h_half) * (0.55 + 0.45 * prior)
        if score > best_score:
            best_score = score
            best_lag = lag

    # Resolve half-tempo octave error when double-tempo (<= 170 BPM) is almost as strong
    half_lag = int(round(best_lag / 2.0))
    if half_lag >= min_lag and (60.0 / (half_lag * hop_sec)) <= 170.0:
        if _peak_near(half_lag) >= 0.85 * ac[best_lag]:
            best_lag = max(
                (l for l in (half_lag - 1, half_lag, half_lag + 1) if l in ac),
                key=lambda l: ac[l],
            )

    # Parabolic interpolation around best_lag for sub-frame BPM precision
    y0 = ac.get(best_lag - 1, ac[best_lag])
    y1 = ac[best_lag]
    y2 = ac.get(best_lag + 1, ac[best_lag])
    denom = y0 - 2.0 * y1 + y2
    delta = 0.5 * (y0 - y2) / denom if abs(denom) > 1e-9 else 0.0
    delta = _clamp(delta, -0.5, 0.5)
    refined_lag = best_lag + delta
    bpm = 60.0 / (refined_lag * hop_sec)

    mean_ac = sum(ac.values()) / len(ac)
    clarity = _clamp((y1 - mean_ac) / max(0.25, 1.0 - mean_ac))
    return round(bpm, 1), round(clarity, 3), onset_density


def _pearson(a: Sequence[float], b: Sequence[float]) -> float:
    n = len(a)
    ma = sum(a) / n
    mb = sum(b) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    da = math.sqrt(sum((x - ma) ** 2 for x in a))
    db = math.sqrt(sum((y - mb) ** 2 for y in b))
    if da < 1e-12 or db < 1e-12:
        return 0.0
    return num / (da * db)


def _estimate_key(chroma: Sequence[float]) -> Tuple[str, str, str, float]:
    """Identify musical key, mode, Camelot code, and confidence via Krumhansl-Schmuckler."""
    if sum(chroma) < 1e-9:
        return "", "", "", 0.0

    best_corr = -2.0
    second_corr = -2.0
    best_pc = 0
    best_mode = "major"

    for pc in range(12):
        rot = [chroma[(pc + i) % 12] for i in range(12)]
        for mode, prof in (("major", _KS_MAJOR), ("minor", _KS_MINOR)):
            c = _pearson(rot, prof)
            if c > best_corr:
                second_corr = best_corr
                best_corr = c
                best_pc = pc
                best_mode = mode
            elif c > second_corr:
                second_corr = c

    key_name = f"{_NOTE_NAMES[best_pc]} {'maj' if best_mode == 'major' else 'min'}"
    camelot = _CAMELOT_MAJOR[best_pc] if best_mode == "major" else _CAMELOT_MINOR[best_pc]
    # Combine absolute correlation and margin over 2nd-best key into [0, 1] confidence
    strength = _clamp(0.65 * max(0.0, best_corr) + 0.35 * _clamp((best_corr - second_corr) * 4.0))
    return key_name, best_mode, camelot, round(strength, 3)


def _analyze_pcm_16k_stereo(pcm_bytes: bytes, n_segments: int) -> Dict[str, object]:
    """Extract MFCCs, Key/Camelot, Vocalness, Band ratios, Crest factor, and Dynamic variance."""
    samples = array.array("h")
    samples.frombytes(pcm_bytes[: (len(pcm_bytes) // 4) * 4])
    n_frames = len(samples) // 2
    if n_frames < 2048:
        return {
            "bass_ratio": 0.333,
            "mid_ratio": 0.333,
            "treble_ratio": 0.334,
            "crest_factor": 12.0,
            "dynamic_variance": 0.2,
            "vocalness": 0.5,
            "key_name": "",
            "key_mode": "",
            "camelot": "",
            "key_strength": 0.0,
            "mfcc": [0.0] * _N_MFCC,
        }

    scale = 1.0 / 32768.0
    # Compute mono (Mid) and Side arrays in Python lists (16kHz * 30s = 480k samples -> very fast)
    # To stay blazing fast (~20ms), compute 1-second RMS/peak/Mid-Side stats on strided 1/4 windows
    # and exact slices for FFT frames!
    sr = 16000

    # 1. Crest factor, multi-segment dynamic variance, and Mid/Side stereo width
    # Compute RMS and peak per 0.5s block (60 blocks for 30s) using stride-2 subsampling (~240k ops)
    block_frames = sr // 2  # 8000 stereo frames = 0.5s
    n_blocks = n_frames // block_frames
    block_rms: List[float] = []
    block_crests: List[float] = []
    mid_energy_total = 0.0
    side_energy_total = 0.0

    for b in range(n_blocks):
        base = b * block_frames * 2
        end = base + block_frames * 2
        sq_sum = 0.0
        peak = 0.0
        m_sq = 0.0
        s_sq = 0.0
        cnt = 0
        # stride by 4 stereo frames (= 8 shorts) -> 2000 samples/block -> fast & accurate RMS/peak
        for i in range(base, end, 8):
            l_val = samples[i] * scale
            r_val = samples[i + 1] * scale
            mid = 0.5 * (l_val + r_val)
            side = 0.5 * (l_val - r_val)
            am = abs(mid)
            if am > peak:
                peak = am
            sq_sum += mid * mid
            m_sq += mid * mid
            s_sq += side * side
            cnt += 1
        rms = math.sqrt(sq_sum / max(1, cnt))
        if rms > 1e-4:
            block_rms.append(rms)
            block_crests.append(20.0 * math.log10(max(peak, rms) / rms))
        mid_energy_total += m_sq
        side_energy_total += s_sq

    if block_crests:
        block_crests.sort()
        crest_factor = round(block_crests[len(block_crests) // 2], 2)
    else:
        crest_factor = 12.0

    # Dynamic variance across segments & blocks (coefficient of variation of block RMS)
    if len(block_rms) >= 4:
        rms_mean = sum(block_rms) / len(block_rms)
        rms_std = math.sqrt(sum((x - rms_mean) ** 2 for x in block_rms) / len(block_rms))
        cv = rms_std / max(rms_mean, 1e-6)
        if n_segments >= 3 and len(block_rms) >= 6:
            seg_sz = len(block_rms) // n_segments
            seg_means = [
                _mean(block_rms[i * seg_sz : (i + 1) * seg_sz])
                for i in range(n_segments)
            ]
            seg_span = (max(seg_means) - min(seg_means)) / max(rms_mean, 1e-6)
            dynamic_variance = round(_clamp(0.55 * (cv / 0.65) + 0.45 * (seg_span / 0.85)), 3)
        else:
            dynamic_variance = round(_clamp(cv / 0.65), 3)
    else:
        dynamic_variance = 0.2

    is_stereo = side_energy_total > 1e-5 * max(mid_energy_total, 1e-9)
    center_focus = mid_energy_total / max(mid_energy_total + side_energy_total, 1e-12) if is_stereo else 0.5

    # 2. 45 evenly-spaced 512-pt FFTs @ 16 kHz -> 12 MFCCs + bass/mid/treble + vocal-band energy
    # 512-pt @ 16kHz -> bin spacing 31.25 Hz:
    #   bass: 20-250 Hz (bins 1..8), mid: 250-2500 Hz (bins 8..80), treble: 2500-8000 Hz (bins 80..256)
    #   vocal band: 300-3400 Hz (bins 10..109)
    n_mfcc_frames = 45
    mfcc_acc = [0.0] * _N_MFCC
    mfcc_used = 0
    bass_acc = 0.0
    mid_acc = 0.0
    treble_acc = 0.0
    vocal_mid_acc = 0.0
    vocal_side_acc = 0.0
    total_spec_acc = 0.0

    step512 = max(512, (n_frames - 512) // n_mfcc_frames)
    for f_idx in range(n_mfcc_frames):
        pos = min(n_frames - 512, f_idx * step512)
        base = pos * 2
        mono_win = [(samples[base + 2 * j] + samples[base + 2 * j + 1]) * (0.5 * scale) for j in range(512)]
        frame_e = sum(x * x for x in mono_win) / 512.0
        if frame_e < 1e-7:
            continue
        pwr = _FFT512(mono_win)
        b_e = sum(pwr[1:8])
        m_e = sum(pwr[8:80])
        t_e = sum(pwr[80:257])
        v_e = sum(pwr[10:109])
        bass_acc += b_e
        mid_acc += m_e
        treble_acc += t_e
        vocal_mid_acc += v_e
        total_spec_acc += b_e + m_e + t_e

        if is_stereo:
            side_win = [(samples[base + 2 * j] - samples[base + 2 * j + 1]) * (0.5 * scale) for j in range(512)]
            spwr = _FFT512(side_win)
            vocal_side_acc += sum(spwr[10:109])

        mel_logs = []
        for weights in _MEL_BANK:
            me = 0.0
            for k, w in weights:
                me += pwr[k] * w
            mel_logs.append(math.log(max(me, 1e-12)))
        for c in range(_N_MFCC):
            row = _DCT_MATRIX[c]
            mfcc_acc[c] += sum(row[m] * mel_logs[m] for m in range(_N_MELS))
        mfcc_used += 1

    if mfcc_used > 0:
        mfcc = [round(v / mfcc_used, 3) for v in mfcc_acc]
    else:
        mfcc = [0.0] * _N_MFCC

    band_sum = bass_acc + mid_acc + treble_acc
    if band_sum > 1e-12:
        bass_ratio = round(bass_acc / band_sum, 3)
        mid_ratio = round(mid_acc / band_sum, 3)
        treble_ratio = round(max(0.0, 1.0 - bass_ratio - mid_ratio), 3)
    else:
        bass_ratio, mid_ratio, treble_ratio = 0.333, 0.333, 0.334

    # 3. Syllabic modulation (3-6 Hz) on mid-band envelope (~20 Hz envelope rate over 10s middle slice)
    # Using simple 1-pole band-difference proxy for vocal-band amplitude modulation
    env_hop = 800  # 16000 / 800 = 20 Hz envelope sampling rate -> Nyquist 10 Hz, covers 3-6 Hz cleanly
    env_len = min(200, n_frames // env_hop)  # up to 10 seconds
    mid_offset = max(0, (n_frames - env_len * env_hop) // 2)
    syll_env: List[float] = []
    for k in range(env_len):
        base = (mid_offset + k * env_hop) * 2
        # High-passed mono difference approximates mid/high vocal energy quickly
        sq = 0.0
        prev = 0.0
        cnt = 0
        for j in range(0, env_hop * 2, 8):
            cur = (samples[base + j] + samples[base + j + 1]) * (0.5 * scale)
            hp = cur - 0.85 * prev
            prev = cur
            sq += hp * hp
            cnt += 1
        syll_env.append(math.sqrt(sq / max(1, cnt)))

    syllabic_mod = 0.0
    if len(syll_env) >= 40:
        em = sum(syll_env) / len(syll_env)
        centered = [x - em for x in syll_env]
        tot_p = sum(x * x for x in centered)
        if tot_p > 1e-10:
            # DFT power specifically in 3..6 Hz (syllable rate) vs total 0.5..9.5 Hz modulation
            n_e = len(centered)
            syl_p = 0.0
            for hz_x2 in range(6, 13):  # 3.0, 3.5, ..., 6.0 Hz
                freq = hz_x2 * 0.5
                w = 2.0 * math.pi * freq / 20.0
                re_v = sum(centered[i] * math.cos(w * i) for i in range(n_e))
                im_v = sum(centered[i] * math.sin(w * i) for i in range(n_e))
                syl_p += (re_v * re_v + im_v * im_v) * (2.0 / (n_e * n_e))
            syllabic_mod = _clamp((syl_p / (tot_p / n_e)) * 1.8)

    vocal_band_ratio = vocal_mid_acc / max(total_spec_acc, 1e-12)
    if is_stereo and (vocal_mid_acc + vocal_side_acc) > 1e-12:
        vocal_center = vocal_mid_acc / (vocal_mid_acc + vocal_side_acc)
        # Vocals typically concentrate more in center (Mid) than overall stereo mix
        vocal_focus_score = _clamp((vocal_center - 0.55) / 0.40)
        vocalness = _clamp(
            0.45 * _clamp((vocal_band_ratio - 0.20) / 0.55)
            + 0.30 * vocal_focus_score
            + 0.25 * syllabic_mod
        )
    else:
        vocalness = _clamp(
            0.60 * _clamp((vocal_band_ratio - 0.20) / 0.55)
            + 0.40 * syllabic_mod
        )

    # 4. 30 evenly-spaced 1024-pt FFTs @ 8 kHz (decimated 2:1) -> 12-bin Chromagram -> Key & Camelot
    n_chroma_frames = 30
    chroma = [0.0] * 12
    need_frames = 2048  # 1024 samples at 8 kHz = 2048 stereo frames at 16 kHz
    step_ch = max(need_frames, (n_frames - need_frames) // n_chroma_frames)
    for f_idx in range(n_chroma_frames):
        pos = min(n_frames - need_frames, f_idx * step_ch)
        base = pos * 2
        # Decimate 2:1 with simple 2-sample boxcar anti-aliasing -> 8 kHz mono
        buf8k = [
            (
                samples[base + 4 * j]
                + samples[base + 4 * j + 1]
                + samples[base + 4 * j + 2]
                + samples[base + 4 * j + 3]
            )
            * (0.25 * scale)
            for j in range(1024)
        ]
        if sum(x * x for x in buf8k) / 1024.0 < 1e-7:
            continue
        pwr8k = _FFT1024(buf8k)
        for k, pc in _CHROMA_BINS:
            chroma[pc] += pwr8k[k]

    key_name, key_mode, camelot, key_strength = _estimate_key(chroma)

    return {
        "bass_ratio": bass_ratio,
        "mid_ratio": mid_ratio,
        "treble_ratio": treble_ratio,
        "crest_factor": crest_factor,
        "dynamic_variance": dynamic_variance,
        "vocalness": round(vocalness, 3),
        "key_name": key_name,
        "key_mode": key_mode,
        "camelot": camelot,
        "key_strength": key_strength,
        "mfcc": mfcc,
        "center_focus": round(center_focus, 3),
    }


def analyze_audio(path: str, duration: Optional[float] = None, sample_sec: int = 30) -> AudioFeatures:
    """Run a single multi-segment ffmpeg pass (3x10s) and extract all v2 acoustic features."""
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-loglevel", "info"]

    if duration and duration >= 40.0 and sample_sec >= 24:
        seg_sec = max(8, sample_sec // 3)
        t1 = max(0.0, duration * 0.22)
        t2 = max(t1 + seg_sec, duration * 0.48)
        t3 = min(max(t2 + seg_sec, duration * 0.72), max(0.0, duration - seg_sec))
        n_segments = 3
        cmd += [
            "-ss", f"{t1:.1f}", "-t", str(seg_sec), "-i", path,
            "-ss", f"{t2:.1f}", "-t", str(seg_sec), "-i", path,
            "-ss", f"{t3:.1f}", "-t", str(seg_sec), "-i", path,
        ]
        concat_prefix = "[0:a][1:a][2:a]concat=n=3:v=0:a=1,"
    else:
        n_segments = 1
        start_sec = 0.0
        if duration and duration > sample_sec + 10.0:
            start_sec = max(0.0, min(duration * 0.25, duration - sample_sec))
        if start_sec > 0.5:
            cmd += ["-ss", f"{start_sec:.1f}"]
        cmd += ["-t", str(sample_sec), "-i", path]
        concat_prefix = "[0:a]"

    filter_complex = (
        f"{concat_prefix}asplit=3[a_pcm][a_l][a_s];"
        "[a_pcm]aresample=16000,aformat=sample_fmts=s16:channel_layouts=stereo[out];"
        "[a_l]ebur128=framelog=quiet,anullsink;"
        "[a_s]aformat=channel_layouts=mono,aresample=22050,"
        "aspectralstats=win_size=1024:overlap=0.5:measure=centroid+rolloff+flatness+flux,"
        "ametadata=mode=print:file=/dev/stderr,anullsink"
    )
    cmd += ["-filter_complex", filter_complex, "-map", "[out]", "-f", "s16le", "pipe:1"]

    proc = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=45,
        check=False,
    )
    stderr_text = proc.stderr.decode("utf-8", errors="replace")
    # Fallback to start-of-file single pass if VBR duration header lied and multi-segment seek hit EOF
    if n_segments == 3 and len(proc.stdout) < 4000:
        return analyze_audio(path, duration=None, sample_sec=sample_sec)
    if (proc.returncode != 0 and not proc.stdout) or len(proc.stdout) < 256:
        raise RuntimeError(f"ffmpeg failed or empty audio on {path} (rc={proc.returncode})")

    centroids: List[float] = []
    rolloffs: List[float] = []
    flatnesses: List[float] = []
    fluxes: List[float] = []

    for m in _META_RE.finditer(stderr_text):
        key = m.group(1)
        val = float(m.group(2))
        if not math.isfinite(val):
            continue
        if key == "centroid":
            centroids.append(val)
        elif key == "rolloff":
            rolloffs.append(val)
        elif key == "flatness":
            flatnesses.append(val)
        elif key == "flux":
            fluxes.append(val)

    lufs_matches = _LUFS_RE.findall(stderr_text)
    lra_matches = _LRA_RE.findall(stderr_text)
    lufs = float(lufs_matches[-1]) if lufs_matches else -23.0
    lra = float(lra_matches[-1]) if lra_matches else 6.0

    centroid = _mean(centroids, 1000.0)
    rolloff = _mean(rolloffs, 2500.0)
    flatness = _mean(flatnesses, 0.02)
    flux_mean = _mean(fluxes, 0.005)

    bpm, beat_clarity, onset_density = _estimate_bpm_and_onsets(fluxes, n_segments=n_segments)
    pcm_info = _analyze_pcm_16k_stereo(proc.stdout, n_segments=n_segments)

    bass_ratio = float(pcm_info["bass_ratio"])
    mid_ratio = float(pcm_info["mid_ratio"])
    treble_ratio = float(pcm_info["treble_ratio"])
    crest_factor = float(pcm_info["crest_factor"])
    dynamic_variance = float(pcm_info["dynamic_variance"])
    vocalness = float(pcm_info["vocalness"])

    # Composite psychoacoustic indices in [0, 1]
    lufs_norm = _clamp((lufs + 30.0) / 24.0)  # -30 LUFS -> 0.0, -6 LUFS -> 1.0
    flux_norm = _clamp(math.log1p(flux_mean * 300.0) / math.log1p(12.0))
    onset_norm = _clamp(onset_density / 5.5)
    bright_c = _clamp((centroid - 350.0) / 3200.0)
    bright_r = _clamp((rolloff - 900.0) / 5500.0)

    brightness = _clamp(0.55 * bright_c + 0.30 * bright_r + 0.15 * treble_ratio)
    energy = _clamp(0.45 * lufs_norm + 0.25 * flux_norm + 0.15 * onset_norm + 0.15 * brightness)

    bpm_dance_fit = (
        math.exp(-0.5 * ((bpm - 118.0) / 24.0) ** 2) if bpm > 0 else 0.3
    )
    groove = _clamp(0.45 * beat_clarity + 0.30 * bpm_dance_fit + 0.25 * _clamp(bass_ratio * 2.0))

    # Acousticness: natural dynamics (high crest + LRA), low flatness (harmonic), less synthetic compression
    crest_norm = _clamp((crest_factor - 7.0) / 11.0)
    lra_norm = _clamp((lra - 3.0) / 10.0)
    tonal_norm = _clamp(1.0 - math.sqrt(max(0.0, flatness)) * 2.5)
    acousticness = _clamp(0.45 * crest_norm + 0.25 * tonal_norm + 0.20 * lra_norm + 0.10 * (1.0 - energy))

    return AudioFeatures(
        bpm=bpm,
        beat_clarity=beat_clarity,
        lufs=round(lufs, 2),
        lra=round(lra, 2),
        centroid=round(centroid, 1),
        rolloff=round(rolloff, 1),
        flatness=round(flatness, 5),
        flux_mean=round(flux_mean, 5),
        bass_ratio=bass_ratio,
        mid_ratio=mid_ratio,
        treble_ratio=treble_ratio,
        energy=round(energy, 3),
        brightness=round(brightness, 3),
        groove=round(groove, 3),
        onset_density=onset_density,
        crest_factor=crest_factor,
        acousticness=round(acousticness, 3),
        vocalness=vocalness,
        dynamic_variance=dynamic_variance,
        key_name=str(pcm_info["key_name"]),
        key_mode=str(pcm_info["key_mode"]),
        camelot=str(pcm_info["camelot"]),
        key_strength=float(pcm_info["key_strength"]),
        mfcc=list(pcm_info["mfcc"]),
        analysis_version=ANALYSIS_VERSION,
    )

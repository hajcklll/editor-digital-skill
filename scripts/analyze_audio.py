#!/usr/bin/env python3
"""Estimate tempo, beat phase and an onset envelope from an audio file.

Pipeline: ffmpeg -> mono 22.05 kHz PCM -> high-passed (first difference)
frame energy -> log flux (onset strength) -> autocorrelation (period) ->
coarse phase search -> weighted least-squares phase refinement.

Output JSON (everything the planner and verifier need):

    duration  seconds
    period    seconds per beat
    bpm       beats per minute
    phase     absolute time of beat 0 (seconds)
    sigma     std-dev of real onsets around the grid (seconds)
    onset     onset strength per frame (50 fps)
    rms       loudness per frame (50 fps)
    peaks     [[time, strength], ...] strong transients
    rate      frames per second of onset/rms

Usage:
    python3 analyze_audio.py music.m4a analysis.json
    python3 analyze_audio.py music.m4a analysis.json --min-bpm 70 --max-bpm 160
    python3 analyze_audio.py music.m4a analysis.json --bpm 92.5   # phase only
"""
from __future__ import annotations

import array
import math
import sys

from common import FFMPEG, die, require_tools, write_json

SR = 22050
HOP = 441                 # 20 ms
RATE = SR / HOP           # 50 frames / second
# A flux frame measures the rise *into* frame i, so the attack sits in the
# middle of the frame. Without this half-frame shift every detected beat would
# be reported 10 ms late and every cut would land 10 ms after the transient.
LATENCY = 0.5


# ---------------------------------------------------------------- decoding
def decode(path: str) -> array.array:
    require_tools()
    import subprocess
    raw = subprocess.check_output(
        [FFMPEG, "-v", "error", "-i", path, "-ac", "1",
         "-ar", str(SR), "-f", "s16le", "-"],
        stderr=subprocess.DEVNULL,
    )
    pcm = array.array("h")
    pcm.frombytes(raw)
    if sys.byteorder == "big":
        pcm.byteswap()
    return pcm


# ---------------------------------------------------------------- envelopes
def hpf_env(pcm: array.array) -> list:
    """High-passed frame energy: isolates note attacks, rejects bass rumble."""
    env = []
    prev = 0
    for i in range(0, len(pcm) - HOP, HOP):
        acc = 0.0
        for v in pcm[i:i + HOP:2]:
            d = v - prev
            prev = v
            acc += d * d
        env.append(math.sqrt(acc / (HOP / 2)) / 32768.0)
    return env


def rms_env(pcm: array.array) -> list:
    env = []
    for i in range(0, len(pcm) - HOP, HOP):
        acc = 0.0
        for v in pcm[i:i + HOP:4]:
            acc += v * v
        env.append(math.sqrt(acc / (HOP / 4)) / 32768.0)
    return env


def log_flux(env: list, k: float = 40.0) -> list:
    le = [math.log1p(e * k) for e in env]
    on = [0.0]
    for i in range(1, len(le)):
        on.append(max(0.0, le[i] - le[i - 1]))
    # 3-frame box smooth: keeps attacks, kills single-sample noise
    sm = []
    for i in range(len(on)):
        lo, hi = max(0, i - 1), min(len(on), i + 2)
        sm.append(sum(on[lo:hi]) / (hi - lo))
    return sm


# ---------------------------------------------------------------- tempo
def autocorrelation(env: list, min_period: float, max_period: float):
    n = len(env)
    lo = max(2, int(min_period * RATE))
    hi = min(n - 2, int(max_period * RATE))
    scores = {}
    for lag in range(lo, hi + 1):
        acc = 0.0
        for j in range(0, n - lag, 2):
            acc += env[j] * env[j + lag]
        scores[lag] = acc / max(1, n - lag)
    return scores


def parabolic_period(scores: dict) -> float:
    lag, best = max(scores.items(), key=lambda kv: kv[1])
    a = scores.get(lag - 1, best)
    c = scores.get(lag + 1, best)
    denom = a - 2 * best + c
    delta = 0.0 if abs(denom) < 1e-12 else 0.5 * (a - c) / denom
    return (lag + max(-0.5, min(0.5, delta))) / RATE


# ---------------------------------------------------------------- phase
def phase_score(onset: list, period_frames: float, offset_frames: float) -> float:
    """Mean onset strength at offset + k*period, all arguments in frames."""
    n = len(onset)
    total = 0.0
    count = 0
    t = offset_frames
    while t < n - 1:
        i = int(t)
        f = t - i
        total += onset[i] * (1 - f) + onset[i + 1] * f
        count += 1
        t += period_frames
    return total / max(1, count)


def coarse_phase(onset: list, period: float) -> float:
    """Brute-force the phase, then refine it parabolically to sub-frame precision.

    The onset curve is a smooth bump around each attack, so the maximum of the
    score is interpolatable; without this step the phase is quantised to 20 ms.
    """
    pf = period * RATE
    steps = max(200, int(8 * pf))
    best_k, best = 0, -1.0
    for k in range(steps):
        sc = phase_score(onset, pf, pf * k / steps)
        if sc > best:
            best, best_k = sc, k
    step = pf / steps
    a = phase_score(onset, pf, best_k * step - step)
    c = phase_score(onset, pf, best_k * step + step)
    denom = a - 2.0 * best + c
    delta = 0.0 if abs(denom) < 1e-12 else 0.5 * (a - c) / denom
    off = best_k * step + max(-1.0, min(1.0, delta)) * step
    return off % pf


def find_peaks(onset: list, min_sep: float = 0.12) -> list:
    """Strong transients as [time_seconds, strength].

    Each peak time is the energy-weighted centroid of the onset bump around the
    local maximum: the bump is symmetric, so the centroid is unbiased while the
    raw argmax would snap to the first sample of a plateau (a few ms early).
    """
    peaks = []
    span = 2
    for i in range(1, len(onset) - 1):
        if not (onset[i] > 0 and onset[i] >= onset[i - 1] and onset[i] >= onset[i + 1]):
            continue
        lo, hi = max(0, i - span), min(len(onset), i + span + 1)
        w = onset[lo:hi]
        sw = sum(w)
        if sw > 0:
            centre = lo + sum(j * v for j, v in enumerate(w)) / sw
        else:
            centre = i
        peaks.append([(centre + LATENCY) / RATE, onset[i]])
    # enforce a minimum separation, keeping the stronger of close pairs
    peaks.sort(key=lambda p: p[0])
    out = []
    for p in peaks:
        if out and p[0] - out[-1][0] < min_sep:
            if p[1] > out[-1][1]:
                out[-1] = p
            continue
        out.append(p)
    return out


def refine_phase(phase: float, period: float, peaks: list):
    """Weighted mean offset of real peaks near the grid lines, iterated."""
    sigma = 0.0
    for _ in range(3):
        num = 0.0
        den = 0.0
        errs = []
        for t, s in peaks:
            k = round((t - phase) / period)
            d = t - (phase + k * period)
            if abs(d) > 0.12 * period:
                continue
            num += d * s
            den += s
            errs.append((d, s))
        if den <= 0:
            break
        shift = num / den
        phase += shift
        var = sum(s * (d - shift) ** 2 for d, s in errs) / den
        sigma = math.sqrt(max(0.0, var))
    return phase, sigma


def main(argv):
    if len(argv) < 3:
        die("usage: analyze_audio.py <audio> <out.json> [--min-bpm N] [--max-bpm N] [--bpm N]")
    path, out = argv[1], argv[2]
    args = argv[3:]
    min_bpm, max_bpm, forced = 60.0, 180.0, None
    i = 0
    while i < len(args):
        if args[i] == "--min-bpm":
            min_bpm = float(args[i + 1]); i += 2
        elif args[i] == "--max-bpm":
            max_bpm = float(args[i + 1]); i += 2
        elif args[i] == "--bpm":
            forced = float(args[i + 1]); i += 2
        else:
            die(f"unknown argument {args[i]}")
    if min_bpm <= 0 or max_bpm <= min_bpm:
        die("need 0 < --min-bpm < --max-bpm")

    pcm = decode(path)
    if not pcm:
        die(f"could not decode any audio from {path}")
    hp = hpf_env(pcm)
    rms = rms_env(pcm)
    onset = log_flux(hp)

    if forced:
        period = 60.0 / forced
    else:
        scores = autocorrelation(onset, 60.0 / max_bpm, 60.0 / min_bpm)
        if not scores:
            die("audio too short for tempo estimation")
        period = parabolic_period(scores)

    phase = coarse_phase(onset, period)               # frames
    phase_t = (phase + LATENCY) / RATE                 # seconds
    peaks = find_peaks(onset)
    if peaks:
        phase_t, sigma = refine_phase(phase_t, period, peaks)
    else:
        sigma = 0.0
    mean = sum(onset) / max(1, len(onset))
    grid = (phase_score(onset, period * RATE, phase_t * RATE - LATENCY) / mean
            if mean > 0 else 0.0)

    data = {
        "duration": round(len(pcm) / SR, 3),
        "period": round(period, 6),
        "bpm": round(60.0 / period, 2),
        "phase": round(phase_t % period, 4),
        "sigma": round(sigma, 4),
        "rate": RATE,
        "onset": [round(x, 5) for x in onset],
        "rms": [round(x, 5) for x in rms],
        "peaks": peaks,
    }
    write_json(out, data)
    print(f"duration={data['duration']:.1f}s  bpm={data['bpm']:.2f}  "
          f"period={period:.4f}s  phase={data['phase']:.3f}s  "
          f"sigma={sigma * 1000:.0f}ms")
    print(f"grid alignment={grid:.2f}x global mean  peaks={len(peaks)}")


if __name__ == "__main__":
    main(sys.argv)

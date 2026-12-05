#!/usr/bin/env python3
"""Turn a config + beat analysis into a renderable plan.json.

The planner is where the editorial decisions become numbers:
  * the music in-point is derived from the beat grid (so cut #1 lands on a beat)
  * every shot length is an integer number of beats
  * every shot gets a motion (default: exponential dolly-in)
  * frame count is rounded once, so audio and video end together

Usage:
    python3 build_plan.py config.json analysis.json plan.json
"""
from __future__ import annotations

import os
import sys

from common import die, read_json, write_json

KNOWN_FX = {"flash", "shake", "rgb", "whip", "ghost", "leak", "punch"}

DEFAULT_PUSH = {"1": [1.030, 1.135], "2": [1.030, 1.175], "3": [1.035, 1.165]}


def resolve_path(base: str, p: str) -> str:
    p = os.path.expanduser(p)
    if not os.path.isabs(p):
        p = os.path.join(base, p)
    return os.path.abspath(p)


def cut_strength(onset: list, rate: float, t: float, half: int = 3) -> float:
    i = int(round(t * rate))
    lo, hi = max(0, i - half), min(len(onset), i + half + 1)
    return max(onset[lo:hi]) if lo < hi else 0.0


def snap(t: float, period: float, phase: float) -> float:
    return phase + round((t - phase) / period) * period


def fit_local_grid(peaks: list, t0: float, t1: float, period: float, phase: float):
    """Least-squares refit of period+phase against the peaks inside a section.

    A tempo estimated over a whole track is an average: on a piano piece with
    rubato, 0.13% of period error is ~50 ms of drift by the end of a 47 s
    chorus. Fitting to the peaks that actually play during the section removes
    that drift and keeps every cut near a real attack.

    Returns (period, phase, n_peaks) or None when the section is too short or
    the fit is implausible.
    """
    if not peaks:
        return None
    sel = [(float(t), float(s)) for t, s in peaks
           if t0 - period <= t <= t1 + period]
    if len(sel) < 6:
        return None

    p, ph = period, phase
    for _ in range(4):
        pts = []
        for t, s in sel:
            k = round((t - ph) / p)
            if abs(t - (ph + k * p)) <= 0.15 * p:
                pts.append((k, t, s))
        if len(pts) < 6:
            return None
        if max(k for k, _, _ in pts) - min(k for k, _, _ in pts) < 6:
            return None
        sw = sum(s for _, _, s in pts)
        if sw <= 0:
            return None
        mk = sum(k * s for k, _, s in pts) / sw
        mt = sum(t * s for _, t, s in pts) / sw
        var = sum(s * (k - mk) ** 2 for k, _, s in pts) / sw
        if var <= 0:
            return None
        cov = sum(s * (k - mk) * (t - mt) for k, t, s in pts) / sw
        new_p = cov / var
        if not (0.97 * period < new_p < 1.03 * period):
            return None
        p, ph = new_p, mt - new_p * mk

    return p, ph, len(sel)


def main(argv):
    if len(argv) != 4:
        die("usage: build_plan.py <config.json> <analysis.json> <plan.json>")
    cfg_path, ana_path, out_path = argv[1], argv[2], argv[3]
    base = os.path.dirname(os.path.abspath(cfg_path))
    cfg = read_json(cfg_path)
    ana = read_json(ana_path)

    period = float(ana["period"])
    phase = float(ana["phase"])
    fps = int(cfg.get("video", {}).get("fps", 30))

    intro_cfg = (cfg.get("timeline") or {}).get("intro") or None
    intro_d = float(intro_cfg.get("duration", 0)) if intro_cfg else 0.0
    if intro_cfg and intro_cfg.get("type", "terminal") != "terminal":
        die(f"unsupported intro type: {intro_cfg.get('type')!r}")

    # ---- shot lengths (needed to know how long the section is) ------------
    shots_cfg = cfg.get("shots") or []
    if not shots_cfg:
        die("config has no shots")
    total_beats = 0
    for i, s in enumerate(shots_cfg):
        beats = int(s.get("beats", 1))
        if beats < 1:
            die(f"shot {i}: beats must be >= 1")
        total_beats += beats

    # ---- align the music in-point to the beat grid -------------------------
    anchor_cfg = (cfg.get("timeline") or {}).get("anchor")
    audio_start = (cfg.get("audio") or {}).get("start")
    if anchor_cfg is None and audio_start is None:
        die("config needs timeline.anchor (music time of the first cut) "
            "or audio.start (music in-point)")
    period_global, phase_global = period, phase
    if anchor_cfg is not None:
        anchor = snap(float(anchor_cfg), period, phase)
        audio_start = anchor - intro_d

        # Refit the grid to the peaks inside this section: a tempo averaged
        # over a whole track drifts tens of ms across a chorus.
        fit = fit_local_grid(ana.get("peaks") or [], audio_start,
                             audio_start + total_beats * period, period, phase)
        if fit:
            period, phase, n_peaks = fit
            anchor = snap(float(anchor_cfg), period, phase)
            audio_start = anchor - intro_d
            print(f"local grid: {1.0 / period * 60.0:.2f} BPM  period={period:.5f}s "
                  f"(global {period_global:.5f})  phase={phase:.3f}s  "
                  f"fitted on {n_peaks} peaks")
        if (cfg.get("audio") or {}).get("start") is not None:
            if abs(float(cfg["audio"]["start"]) + intro_d - anchor) > 0.05:
                print(f"warning: audio.start implies first cut at "
                      f"{float(cfg['audio']['start']) + intro_d:.3f}s, "
                      f"anchor is {anchor:.3f}s; using the anchor")
    else:
        audio_start = float(audio_start)
        anchor = audio_start + intro_d
        nearest = snap(anchor, period, phase)
        off = anchor - nearest
        if abs(off) > 0.03:
            print(f"warning: first cut lands {off * 1000:+.0f} ms from the beat grid "
                  f"(audio.start is not beat-aligned)")
    if audio_start < 0:
        die(f"audio.start would be {audio_start:.3f}s (negative): "
            f"move the anchor later or shorten the intro")

    # ---- shots -------------------------------------------------------------
    motion = cfg.get("motion") or {}
    mode = motion.get("mode", "push")
    table = {int(k): tuple(v) for k, v in (motion.get("push") or DEFAULT_PUSH).items()}
    jitter = bool(motion.get("jitter", True))
    image_dir = resolve_path(base, cfg.get("image_dir", "."))

    shots = []
    t = intro_d
    for i, s in enumerate(shots_cfg):
        if "image" not in s:
            die(f"shot {i}: missing 'image'")
        path = resolve_path(image_dir, s["image"])
        if not os.path.exists(path):
            die(f"shot {i}: image not found: {path}")
        beats = int(s.get("beats", 1))
        fx = list(s.get("fx") or [])
        bad = set(fx) - KNOWN_FX
        if bad:
            die(f"shot {i}: unknown fx {sorted(bad)}; known: {sorted(KNOWN_FX)}")

        if "zoom" in s:
            z0, z1 = (float(x) for x in s["zoom"])
        elif mode == "none":
            z0, z1 = 1.0, 1.0
        elif mode == "pull":
            z0, z1 = 1.12, 1.0
        else:
            z0, z1 = table.get(beats, (1.035, 1.165 + 0.01 * max(0, beats - 3)))
            if jitter:
                z0 += ((i * 5) % 4) * 0.003
                z1 += ((i * 3) % 3) * 0.004
        focus = s.get("focus") or [0.5, 0.5]
        pan = s.get("pan") or [0.0, 0.0]
        start, end = t, t + beats * period
        shots.append({
            "index": i,
            "name": s.get("name") or os.path.basename(path),
            "image": path,
            "beats": beats,
            "start": round(start, 4),
            "end": round(end, 4),
            "z0": round(z0, 4),
            "z1": round(z1, 4),
            "cx0": round(focus[0], 4),
            "cy0": round(focus[1], 4),
            "cx1": round(focus[0] + pan[0], 4),
            "cy1": round(focus[1] + pan[1], 4),
            "fx": fx,
        })
        t = end

    frames = int(round(t * fps))
    duration = frames / fps
    shots[-1]["end"] = round(duration, 4)

    fade_out = float((cfg.get("timeline") or {}).get("fade_out", 0.0))
    if fade_out > duration:
        die("timeline.fade_out is longer than the video")

    # ---- audio -------------------------------------------------------------
    acfg = cfg.get("audio") or {}
    if not acfg.get("source"):
        die("config needs audio.source")
    audio_src = resolve_path(base, acfg["source"])
    if not os.path.exists(audio_src):
        die(f"audio not found: {audio_src}")
    if audio_start + duration > float(ana["duration"]) + 0.05:
        die(f"audio excerpt runs past the end of the track "
            f"({audio_start + duration:.2f}s > {ana['duration']:.2f}s)")
    audio = {
        "source": audio_src,
        "start": round(audio_start, 4),
        "duration": round(duration, 4),
        "fade_in": float(acfg.get("fade_in", 0.0)),
        "fade_out": float(acfg.get("fade_out", fade_out)),
        "lufs": float(acfg.get("lufs", -14.0)),
        "tp": float(acfg.get("tp", -1.5)),
        "bitrate": str(acfg.get("bitrate", "256k")),
    }

    plan = {
        "name": cfg.get("name", "video-editing"),
        "width": int(cfg.get("video", {}).get("width", 1920)),
        "height": int(cfg.get("video", {}).get("height", 1080)),
        "fps": fps,
        "crf": int(cfg.get("video", {}).get("crf", 15)),
        "preset": cfg.get("video", {}).get("preset", "medium"),
        "frames": frames,
        "duration": round(duration, 4),
        "fade_in": float((cfg.get("timeline") or {}).get("fade_in",
                                                         0.0 if intro_cfg else 0.6)),
        "fade_out": fade_out,
        "beat": {
            "bpm": round(60.0 / period, 2),
            "period": round(period, 6),
            "phase": round(phase, 4),
            "anchor": round(anchor, 4),
            "period_global": round(period_global, 6),
            "phase_global": round(phase_global, 4),
        },
        "intro": None,
        "audio": audio,
        "style": cfg.get("style") or {},
        "meta": cfg.get("meta") or {},
        "shots": shots,
    }
    if intro_cfg:
        plan["intro"] = {
            "type": "terminal",
            "duration": round(intro_d, 4),
            "spec": intro_cfg.get("spec") or {},
        }

    write_json(out_path, plan)

    # ---- report ------------------------------------------------------------
    rate = float(ana["rate"])
    lo, hi = max(0, int(audio_start * rate)), min(len(ana["onset"]),
                                                  int((audio_start + duration) * rate))
    seg = ana["onset"][lo:hi]
    mean_on = sum(seg) / max(1, len(seg))   # the excerpt's mean, not the whole track's
    cuts = [s["start"] for s in shots[1:]]
    strengths = [cut_strength(ana["onset"], rate, audio_start + c) for c in cuts]
    ratio = (sum(strengths) / len(strengths) / mean_on) if strengths and mean_on else 0.0

    print(f"beat {plan['beat']['bpm']:.2f} BPM  period={period:.4f}s  "
          f"phase={phase:.3f}s  anchor={anchor:.3f}s")
    print(f"audio {audio_start:.2f}s -> {audio_start + duration:.2f}s  "
          f"({duration:.2f}s, {len(shots)} shots, {frames} frames)")
    if intro_cfg:
        print(f"intro {intro_d:.2f}s terminal")
    print(f"predicted cut-onset {ratio:.2f}x the excerpt mean "
          f"({'ok' if ratio >= 2.0 else 'LOW - check the beat grid'})")
    for s in shots[:4]:
        print(f"  {s['start']:6.2f}-{s['end']:6.2f}  {s['name'][:28]:28s} "
              f"z {s['z0']:.3f}->{s['z1']:.3f}  {'/'.join(s['fx'])}")
    if len(shots) > 8:
        print("  ...")
    for s in shots[-2:]:
        print(f"  {s['start']:6.2f}-{s['end']:6.2f}  {s['name'][:28]:28s} "
              f"z {s['z0']:.3f}->{s['z1']:.3f}  {'/'.join(s['fx'])}")


if __name__ == "__main__":
    main(sys.argv)

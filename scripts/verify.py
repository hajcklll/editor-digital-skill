#!/usr/bin/env python3
"""Quality gate for a finished montage.

Checks, in order:
  1. streams / resolution / fps / frame count / duration match the plan
  2. the whole file decodes without errors
  3. cuts actually land on transients (timing of each cut vs the nearest one)
  4. integrated loudness is close to the target
  5. optional: contact sheet of one frame per shot, for eyeballing

Usage:
    python3 verify.py plan.json final.mp4 [--max-offset 30] [--sheet sheet.jpg]
"""
from __future__ import annotations

import io
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw

from analyze_audio import decode, hpf_env, log_flux
from common import FFMPEG, die, ffprobe_json, read_json, require_tools


def check_streams(plan: dict, path: str):
    info = ffprobe_json(path)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    problems = []
    if not v:
        problems.append("no video stream")
    else:
        if v.get("width") != plan["width"] or v.get("height") != plan["height"]:
            problems.append(f"resolution {v.get('width')}x{v.get('height')} != "
                            f"{plan['width']}x{plan['height']}")
        num, den = (v.get("avg_frame_rate") or "0/1").split("/")
        fps = float(num) / float(den or 1)
        if abs(fps - plan["fps"]) > 0.01:
            problems.append(f"fps {fps:g} != {plan['fps']}")
    if not a:
        problems.append("no audio stream")
    dur = float(info["format"]["duration"])
    if abs(dur - plan["duration"]) > 0.15:
        problems.append(f"duration {dur:.2f}s != planned {plan['duration']:.2f}s")
    return problems, v, a, dur


def count_frames(path: str) -> int:
    out = subprocess.check_output(
        [require_tools()[1], "-v", "error", "-select_streams", "v:0", "-count_frames",
         "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", path])
    try:
        return int(out.decode().strip().split(",")[0])
    except ValueError:
        return 0


def decode_check(path: str):
    proc = subprocess.run([FFMPEG, "-v", "error", "-i", path, "-f", "null", "-"],
                          capture_output=True, text=True)
    errs = [ln for ln in proc.stderr.splitlines() if ln.strip()]
    return proc.returncode == 0 and not errs, errs[-5:]


def onset_ratio(plan: dict, path: str):
    pcm = decode(path)
    onset = log_flux(hpf_env(pcm))
    rate = 50.0
    mean = sum(onset) / max(1, len(onset))
    cuts = [s["start"] for s in plan["shots"][1:]]
    vals = []
    for t in cuts:
        i = int(round(t * rate))
        lo, hi = max(0, i - 1), min(len(onset), i + 2)
        vals.append(max(onset[lo:hi]) if lo < hi else 0.0)
    if not vals or mean <= 0:
        return 0.0, 0.0, 0.0
    avg = sum(vals) / len(vals)
    return avg / mean, avg, mean


def cut_timing(plan: dict, path: str, window: float = 0.09):
    """How far each cut is from the nearest real transient.

    This is the honest "is it on the beat" measurement: the onset-energy ratio
    rises even when every cut is 50 ms late, because a nearby attack still
    counts. Timing error cannot be faked that way.
    """
    from analyze_audio import find_peaks

    pcm = decode(path)
    peaks = find_peaks(log_flux(hpf_env(pcm)))
    cuts = [s["start"] for s in plan["shots"][1:]]
    if not cuts:
        return None
    offsets, missed = [], 0
    for t in cuts:
        best = min(peaks, key=lambda p: abs(p[0] - t), default=None)
        if best is None or abs(best[0] - t) > window:
            missed += 1
        else:
            offsets.append(best[0] - t)
    offsets.sort()
    n = len(offsets)
    median = offsets[n // 2] if n else None
    p90 = offsets[min(n - 1, int(0.9 * n))] if n else None
    return {
        "cuts": len(cuts),
        "matched": n,
        "missed": missed,
        "median_ms": (median or 0.0) * 1000.0,
        "p90_ms": (p90 or 0.0) * 1000.0,
        "max_ms": (max(abs(o) for o in offsets) if offsets else 0.0) * 1000.0,
    }


def loudness(path: str):
    proc = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", path,
                           "-map", "0:a", "-af", "ebur128", "-f", "null", "-"],
                          capture_output=True, text=True)
    hits = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", proc.stderr)
    return float(hits[-1]) if hits else None


def contact_sheet(plan: dict, path: str, out: str, thumb=(320, 180)):
    tw, th = thumb
    cells = []
    for sh in plan["shots"]:
        t = (sh["start"] + sh["end"]) / 2.0
        raw = subprocess.check_output(
            [FFMPEG, "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1",
             "-f", "image2pipe", "-vcodec", "png", "-"])
        cells.append((sh["name"], Image.open(io.BytesIO(raw)).convert("RGB").resize((tw, th))))
    cols = 7
    rows = (len(cells) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (th + 14)), "black")
    d = ImageDraw.Draw(sheet)
    for i, (name, im) in enumerate(cells):
        x, y = (i % cols) * tw, (i // cols) * (th + 14)
        sheet.paste(im, (x, y))
        d.text((x + 3, y + th + 1), f"{i:02d} {name[:20]}", fill=(170, 170, 170))
    sheet.save(out, quality=88)
    return out


def main(argv):
    if len(argv) < 3:
        die("usage: verify.py plan.json final.mp4 [--max-offset MS] [--sheet sheet.jpg]")
    plan_path, path = argv[1], argv[2]
    args = argv[3:]
    max_ms = 30.0
    sheet = None
    i = 0
    while i < len(args):
        if args[i] == "--max-offset":
            max_ms = float(args[i + 1]); i += 2
        elif args[i] == "--sheet":
            sheet = args[i + 1]; i += 2
        else:
            die(f"unknown argument {args[i]}")
    require_tools()
    if not os.path.exists(path):
        die(f"not found: {path}")
    plan = read_json(plan_path)

    failures = []
    problems, v, a, dur = check_streams(plan, path)
    failures += problems
    print(f"duration {dur:.2f}s   planned {plan['duration']:.2f}s")

    frames = count_frames(path)
    print(f"frames   {frames}   planned {plan['frames']}")
    if abs(frames - plan["frames"]) > 1:
        failures.append(f"frame count {frames} != {plan['frames']}")

    ok, errs = decode_check(path)
    print(f"decode   {'clean' if ok else 'ERRORS'}")
    if not ok:
        failures.append("decode errors")
        for line in errs:
            print("   ", line)

    ratio, avg, mean = onset_ratio(plan, path)
    print(f"cut energy {ratio:.2f}x global mean (cuts {avg:.3f} vs {mean:.3f})")
    if ratio < 1.3:
        failures.append(f"cuts carry almost no onset energy ({ratio:.2f}x)")

    timing = cut_timing(plan, path)
    if timing is None:
        failures.append("plan has no cuts to check")
    else:
        print(f"cut timing {timing['median_ms']:+.0f} ms median, "
              f"{timing['p90_ms']:+.0f} ms p90, {timing['max_ms']:.0f} ms worst "
              f"({timing['matched']}/{timing['cuts']} cuts on a transient)")
        if timing["matched"] < 0.7 * timing["cuts"]:
            failures.append(
                f"only {timing['matched']}/{timing['cuts']} cuts have a transient "
                f"within 90 ms")
        elif abs(timing["median_ms"]) > max_ms:
            failures.append(f"cuts are {timing['median_ms']:+.0f} ms off the beat "
                            f"(limit {max_ms:.0f} ms)")
        elif abs(timing["p90_ms"]) > max_ms * 2:
            failures.append(f"cut timing is unstable (p90 {timing['p90_ms']:+.0f} ms)")

    lufs = loudness(path)
    if lufs is not None:
        target = float((plan.get("audio") or {}).get("lufs", -14.0))
        print(f"loudness {lufs:.1f} LUFS   target {target:.1f}")
        if abs(lufs - target) > 1.5:
            failures.append(f"loudness {lufs:.1f} LUFS is off target {target:.1f}")

    if sheet:
        contact_sheet(plan, path, sheet)
        print(f"sheet    {sheet}")

    if failures:
        print("\nFAIL")
        for f in failures:
            print(" -", f)
        raise SystemExit(1)
    print("\nPASS")


if __name__ == "__main__":
    main(sys.argv)

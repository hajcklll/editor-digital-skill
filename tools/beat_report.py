#!/usr/bin/env python3
"""Print an ASCII energy/beat map of a track, so a section can be chosen in a
terminal (or by an agent without plotting libraries).

Shows two envelopes over the requested window — loudness and onset strength —
with beat ticks underneath, then the strongest transients and the per-bar
onset energy. Use it to find a section that is both *full* (high RMS) and
*rhythmic* (evenly spaced strong onsets).

Usage:
    python3 tools/beat_report.py analysis.json
    python3 tools/beat_report.py analysis.json --start 220 --end 290
    python3 tools/beat_report.py analysis.json --start 229.5 --end 276.2 --width 100
"""
from __future__ import annotations

import json
import sys

BLOCKS = " ▁▂▃▄▅▆▇█"


def _spark(values: list, width: int) -> str:
    if not values:
        return ""
    # bucket-resample to `width` columns by max (peaks must survive)
    out = []
    n = len(values)
    for c in range(width):
        lo, hi = c * n // width, max(c * n // width + 1, (c + 1) * n // width)
        out.append(max(values[lo:hi]))
    top = max(out) or 1.0
    return "".join(BLOCKS[min(8, max(0, round(v / top * 8)))] for v in out)


def _beat_line(t0, t1, period, phase, width) -> str:
    row = [" "] * width
    if period <= 0:
        return "".join(row)
    k = max(0, int((t0 - phase) // period))
    while True:
        t = phase + k * period
        if t > t1:
            break
        if t >= t0:
            col = int((t - t0) / max(1e-9, t1 - t0) * (width - 1))
            bar = (k % 4 == 0)
            row[col] = "│" if bar else "·"
        k += 1
    return "".join(row)


def main(argv):
    if len(argv) < 2:
        print("usage: beat_report.py <analysis.json> "
              "[--start S] [--end S] [--width N]")
        raise SystemExit(2)
    path = argv[1]
    args = argv[2:]
    width, start, end = 110, None, None
    i = 0
    while i < len(args):
        if args[i] == "--width":
            width = max(40, int(args[i + 1])); i += 2
        elif args[i] == "--start":
            start = float(args[i + 1]); i += 2
        elif args[i] == "--end":
            end = float(args[i + 1]); i += 2
        else:
            raise SystemExit(f"unknown argument {args[i]}")

    with open(path) as fh:
        ana = json.load(fh)
    rate = float(ana["rate"])
    dur = float(ana["duration"])
    period = float(ana["period"])
    phase = float(ana["phase"])
    t0 = 0.0 if start is None else max(0.0, start)
    t1 = dur if end is None else min(dur, end)

    def window(env):
        lo, hi = int(t0 * rate), min(len(env), int(t1 * rate))
        return env[lo:hi] or [0.0]

    rms = window(ana["rms"])
    onset = window(ana["onset"])

    print(f"{path}")
    print(f"{t0:.1f}s .. {t1:.1f}s   {60.0 / period:.2f} BPM   "
          f"beat {period:.4f}s   phase {phase:.3f}s")
    print()
    print("loud " + _spark(rms, width))
    print("beat " + _spark(onset, width))
    print("     " + _beat_line(t0, t1, period, phase, width))
    print("     " + f"{t0:<10.0f}" + " " * max(0, width - 20) + f"{t1:.0f}s")

    # strongest transients in the window
    peaks = [(float(t), float(s)) for t, s in (ana.get("peaks") or [])
             if t0 <= t <= t1]
    peaks.sort(key=lambda p: -p[1])
    if peaks:
        print("\nstrongest transients:")
        line = []
        for t, s in peaks[:12]:
            line.append(f"{t:7.2f}s ({s:.2f})")
        for row in range(0, len(line), 3):
            print("  " + "   ".join(line[row:row + 3]))

    # per-bar onset energy: find where the arrangement is dense
    if period > 0:
        bar = period * 4
        print("\nper-bar onset energy (bars from the start of the window):")
        k = 0
        vals = []
        while t0 + k * bar < t1:
            a, b = int((t0 + k * bar) * rate), min(len(ana["onset"]),
                                                   int((t0 + (k + 1) * bar) * rate))
            if b > a:
                vals.append((k, sum(ana["onset"][a:b]) / (b - a)))
            k += 1
        if vals:
            top = max(v for _, v in vals) or 1.0
            for k, v in vals:
                cells = int(round(v / top * 28))
                print(f"  bar {k:3d}  {t0 + k * bar:7.1f}s  "
                      f"{'█' * cells}{'·' * (28 - cells)}  {v:.3f}")


if __name__ == "__main__":
    main(sys.argv)

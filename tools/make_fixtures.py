#!/usr/bin/env python3
"""Generate the demo fixtures: six synthetic stills + a 120 BPM click track.

These are committed under examples/assets/ so `make demo` works on a fresh
clone. Re-run this script to regenerate them (deterministic output).

Usage:
    python3 tools/make_fixtures.py examples/assets
"""
from __future__ import annotations

import math
import os
import struct
import sys
import wave

from PIL import Image, ImageDraw, ImageFont

W, H = 960, 540
PALETTE = [
    ((24, 42, 66), (232, 168, 92)),
    ((20, 33, 28), (120, 200, 150)),
    ((52, 26, 40), (230, 120, 170)),
    ((40, 38, 18), (226, 210, 110)),
    ((18, 30, 48), (120, 170, 230)),
    ((46, 28, 20), (240, 140, 90)),
]

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "C:/Windows/Fonts/arialbd.ttf",
]


def load_font(size):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def make_image(index: int, path: str):
    top, accent = PALETTE[index % len(PALETTE)]
    img = Image.new("RGB", (W, H), top)
    d = ImageDraw.Draw(img)
    # vertical gradient
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)],
               fill=tuple(int(a + (b - a) * (0.35 + 0.5 * k)) for a, b in zip(top, accent)))
    # perspective bands, so a dolly move is obvious
    for i in range(9):
        y = int(H * (0.35 + 0.05 * i))
        w = int(W * (0.18 + 0.035 * i))
        d.rectangle([W // 2 - w // 2, y, W // 2 + w // 2, y + int(H * 0.035)],
                    outline=accent, width=2)
    # fake sun
    d.ellipse([W * 0.66, H * 0.12, W * 0.82, H * 0.34], fill=tuple(min(255, v + 40) for v in accent))
    # big index + ticks
    font = load_font(int(H * 0.30))
    d.text((W * 0.08, H * 0.52), f"{index:02d}", font=font, fill=(245, 245, 240))
    d.text((W * 0.62, H * 0.78), "BEAT MONTAGE", font=load_font(20), fill=accent)
    img.save(path, optimize=True)


def make_click(path: str, bpm: float = 120.0, seconds: float = 9.0, rate: int = 22050):
    n = int(seconds * rate)
    buf = [0.0] * n
    period = 60.0 / bpm
    # A soft pad underneath the clicks: without sustained energy an impulse-only
    # track cannot reach a normal loudness target, and the demo would fail the
    # loudness gate for reasons that have nothing to do with the montage.
    roots = [110.0, 146.83, 130.81]
    bar = period * 4
    for i in range(n):
        t = i / rate
        k = int(t / bar) % len(roots)
        f0 = roots[k]
        env = 0.55 + 0.45 * math.sin(math.pi * ((t % bar) / bar))
        pad = (1.00 * math.sin(2 * math.pi * f0 * t)
               + 0.55 * math.sin(2 * math.pi * f0 * 2 * t)
               + 0.30 * math.sin(2 * math.pi * f0 * 3 * t)
               + 0.15 * math.sin(2 * math.pi * f0 * 5 * t))
        buf[i] += 0.055 * env * pad
    k = 0
    while k * period < seconds - 0.1:
        start = int(k * period * rate)
        # 1.8 kHz transient + 120 Hz thump
        for j in range(int(0.06 * rate)):
            env = math.exp(-j / (0.012 * rate))
            v = 0.5 * env * math.sin(2 * math.pi * 1800 * j / rate)
            v += 0.35 * math.exp(-j / (0.03 * rate)) * math.sin(2 * math.pi * 120 * j / rate)
            if start + j < n:
                buf[start + j] += v
        if start < n:
            buf[start] += 0.7
        k += 1
    frames = bytearray()
    for v in buf:
        s = int(max(-1.0, min(1.0, v)) * 32767)
        frames += struct.pack("<h", s)
    with wave.open(path, "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        fh.writeframes(bytes(frames))


def main(argv):
    out = argv[1] if len(argv) > 1 else "examples/assets"
    os.makedirs(out, exist_ok=True)
    for i in range(6):
        make_image(i, os.path.join(out, f"shot_{i:02d}.png"))
    make_click(os.path.join(out, "click.wav"))
    total = sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out))
    print(f"wrote 6 images + click.wav to {out} ({total / 1024:.0f} KB)")


if __name__ == "__main__":
    main(sys.argv)

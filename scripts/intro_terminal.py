#!/usr/bin/env python3
"""A fake terminal boot animation, drawn frame by frame with Pillow.

The intro is fully data driven so an agent can retheme it without touching
code: prompt, command, log lines and the launch banner live in `spec`.
All timings are *fractions* of the intro duration, so the same spec works
for a 4 s sting or a 12 s cold open.

Rendered at the target resolution, then optionally pushed in (zoom) so the
last second rushes toward the camera and lands on the first cut.
"""
from __future__ import annotations

import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

DEFAULT_SPEC = {
    "title": "project  —  shell",
    "badge": "1920×1080   ·   80×24",
    "prompt": "~/project $ ",
    "command": "./launch --scene demo --quality high",
    "subtitle": "launcher: resolved 42 assets, 4 presets",
    "logs": [
        ["INFO", "launcher 1.2.3  ·  runtime 21.0.2 (64-bit)", 0.3615],
        ["INFO", "Scene: demo-a  ·  preset: high", 0.4077],
        ["INFO", "Allocating 4096 MB", 0.4538],
        ["INFO", "Loading 42 modules ............... ok", 0.5000],
        ["INFO", "Renderer: standard v8.2", 0.5462],
        ["WARN", "Optional module 'legacy' not found", 0.5923],
        ["INFO", "Reading assets: 2,841 files", 0.6385],
        ["INFO", "__BAR__", 0.7000],
        ["INFO", "Preparing scene: 100%", 0.8385],
        ["INFO", 'Ready (6.421s)! Type "help" for commands', 0.8769],
    ],
    "sched": {
        "type_start": 0.04,
        "type_end": 0.35,
        "log_start": 0.36,
        "log_end": 0.88,
        "launch": 0.915,
        "flash": 0.94,
        "fade_in": 0.07,
    },
    "bar_label": "Loading assets",
    "bar_width": 34,
    "bar_frac": 0.115,
    "launch_text": "Launching scene 01",
    "push": {"base": 0.03, "rush": 0.115, "rush_span": 0.20},
    "colors": {
        "bg": [10, 13, 19],
        "fg": [200, 210, 222],
        "green": [86, 200, 120],
        "dim": [110, 120, 135],
        "cyan": [96, 190, 220],
        "yellow": [214, 170, 80],
    },
}

_MONO_CANDIDATES = [
    "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMonoNL-Regular.ttf",
    "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/truetype/ubuntu/UbuntuMono-R.ttf",
    "/Library/Fonts/JetBrainsMono-Regular.ttf",
    "/System/Library/Fonts/Menlo.ttc",
    "/System/Library/Fonts/SFNSMono.ttf",
    "C:/Windows/Fonts/consola.ttf",
    "C:/Windows/Fonts/consola.ttf",
]


def find_mono_font(explicit=None) -> str:
    if explicit:
        if not os.path.exists(explicit):
            raise SystemExit(f"font not found: {explicit}")
        return explicit
    for path in _MONO_CANDIDATES:
        if os.path.exists(path):
            return path
    raise SystemExit(
        "no monospace font found. Install one (e.g. `fonts-jetbrains-mono` or "
        "`fonts-dejavu-core`) or set intro.spec.font to a .ttf path."
    )


def _blend(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


class TerminalIntro:
    def __init__(self, spec: dict, duration: float, width: int, height: int):
        self.spec = {**DEFAULT_SPEC, **(spec or {})}
        self.duration = float(duration)
        self.w = int(width)
        self.h = int(height)
        self.s = self.h / 1080.0
        self.font_path = find_mono_font(self.spec.get("font"))
        self._fonts = {}
        self._bg = None
        self._bar = None
        sched = {**DEFAULT_SPEC["sched"], **self.spec.get("sched", {})}
        self.sched = sched
        self.colors = {**DEFAULT_SPEC["colors"], **self.spec.get("colors", {})}
        self._logs = self._schedule_logs()

    # ------------------------------------------------------------ helpers
    def _font(self, px: float, bold: bool = False):
        key = (int(px), bold)
        if key not in self._fonts:
            path = self.font_path
            if bold:
                guess = path.replace("Regular", "Bold").replace("NL-", "NL-")
                if os.path.exists(guess):
                    path = guess
            self._fonts[key] = ImageFont.truetype(path, max(8, int(px)))
        return self._fonts[key]

    def _schedule_logs(self):
        logs = self.spec["logs"]
        sched = self.sched
        has_at = any(len(row) > 2 for row in logs)
        n = len(logs)
        out = []
        for i, row in enumerate(logs):
            level, text = row[0], row[1]
            if len(row) > 2:
                at = float(row[2])
            elif has_at:
                at = sched["log_start"] + (sched["log_end"] - sched["log_start"]) * i / max(1, n)
            else:
                at = sched["log_start"] + (sched["log_end"] - sched["log_start"]) * i / max(1, n - 1)
            out.append((level, text, at))
        return out

    def _background(self):
        if self._bg is not None:
            return self._bg
        w, h, s = self.w, self.h, self.s
        bg = tuple(self.colors["bg"])
        img = Image.new("RGB", (w, h), bg)
        d = ImageDraw.Draw(img)
        step = max(2, int(4 * s))
        for y in range(0, h, step):
            a = 1.0 - y / h
            d.rectangle([0, y, w, y + step],
                        fill=tuple(int(v + 6 * a * (1 - v / 255)) for v in bg))
        for y in range(0, h, max(2, int(3 * s))):
            d.line([(0, y), (w, y)], fill=(0, 0, 0), width=1)
        self._bg = img
        return img

    # ------------------------------------------------------------ frame
    def render(self, t: float) -> Image.Image:
        w, h, s = self.w, self.h, self.s
        img = self._background().copy()
        d = ImageDraw.Draw(img)
        c = self.colors
        D = self.duration
        sc = self.sched

        f_cmd = self._font(31 * s)
        f_log = self._font(26 * s)
        f_meta = self._font(22 * s)
        lh = 51 * s
        x = 118 * s
        y = 144 * s

        # window chrome
        d.text((x, 70 * s), self.spec["title"], font=f_meta, fill=tuple(c["dim"]))
        badge = self.spec.get("badge")
        if badge:
            tw = d.textlength(badge, font=f_meta)
            d.text((w - x - tw, 70 * s), badge, font=f_meta, fill=(70, 78, 90))
        d.line([(x, 106 * s), (w - x, 106 * s)], fill=(32, 38, 48), width=max(1, int(2 * s)))

        # typed command
        full = self.spec["prompt"] + self.spec["command"]
        t0, t1 = sc["type_start"] * D, sc["type_end"] * D
        typed = ""
        if t > t0:
            k = min(1.0, (t - t0) / max(1e-6, t1 - t0))
            typed = full[: int(len(full) * k)]
        d.text((x, y), typed, font=f_cmd, fill=tuple(c["cyan"]))
        if typed and t < t1 + 0.25 and int(t * 4) % 2 == 0:
            tw = d.textlength(typed, font=f_cmd)
            d.rectangle([x + tw + 4 * s, y + 4 * s, x + tw + 15 * s, y + 36 * s],
                        fill=tuple(c["fg"]))
        y += lh

        if t >= t1 and self.spec.get("subtitle"):
            d.text((x, y), self.spec["subtitle"], font=f_log, fill=tuple(c["dim"]))
            y += lh

        # log lines
        bar_w = int(self.spec.get("bar_width", 34))
        prev_at = None
        for i, (level, text, at) in enumerate(self._logs):
            at_s = at * D
            if t < at_s:
                break
            age = t - at_s
            fade = min(1.0, age / max(1e-6, 0.10 * D / 6.5))
            if text == "__BAR__":
                nxt = self._next_at(i) * D
                span = max(0.15, min(self.spec.get("bar_frac", 0.115) * D,
                                      (nxt - at_s) * 0.92 if nxt > at_s else 0.6))
                p = max(0.0, min(1.0, age / span))
                fill = int(p * bar_w)
                bar = "#" * fill + "-" * (bar_w - fill)
                line = (f"[{level}] {self.spec.get('bar_label', 'Loading')}  "
                        f"[{bar}] {int(p * 100):3d}%")
                col = c["green"] if p >= 0.999 else c["fg"]
            else:
                line = f"[{level}] {text}" if level else text
                if level == "INFO":
                    col = c["green"]
                elif level in ("WARN", "WARNING"):
                    col = c["yellow"]
                elif level == "ERROR":
                    col = (220, 110, 110)
                else:
                    col = c["fg"]
            if age < 0.10 * D / 6.5 and len(line) > 4:
                line = line[: int(len(line) * fade)]
            d.text((x, y), line, font=f_log, fill=tuple(col))
            y += lh
            prev_at = at

        # launch banner
        if t >= sc["launch"] * D:
            y += 6 * s
            txt = self.spec.get("launch_text", "Launching")
            d.text((x, y), txt, font=f_cmd, fill=(240, 245, 250))
            tw = d.textlength(txt, font=f_cmd)
            dots = "." * (1 + int((t - sc["launch"] * D) * 6) % 3)
            d.text((x + tw, y), dots, font=f_cmd, fill=(240, 245, 250))
            if int(t * 5) % 2 == 0:
                d.rectangle([x + tw + 44 * s, y + 6 * s, x + tw + 58 * s, y + 34 * s],
                            fill=(240, 245, 250))

        # soft phosphor glow
        glow = img.filter(ImageFilter.GaussianBlur(max(1.0, 6 * s)))
        img = ImageChops.screen(img, Image.eval(glow, lambda v: int(v * 0.35)))

        # fade in from black
        if t < sc["fade_in"] * D:
            img = Image.blend(Image.new("RGB", (w, h), (0, 0, 0)), img,
                              t / max(1e-6, sc["fade_in"] * D))

        # push in, accelerating into the cut
        push = self.spec.get("push") or {}
        if push:
            u = t / max(1e-6, D)
            z = 1.0 + push.get("base", 0.03) * u * u
            rush_at = (1.0 - push.get("rush_span", 0.2)) * D
            if t > rush_at:
                v = (t - rush_at) / max(1e-6, D - rush_at)
                z += push.get("rush", 0.115) * v * v
            if z > 1.0005:
                cw, ch = w / z, h / z
                img = img.transform(
                    (w, h), Image.EXTENT,
                    ((w - cw) / 2, (h - ch) / 2, (w + cw) / 2, (h + ch) / 2),
                    Image.BICUBIC,
                )

        # flash out into the first shot
        flash_at = sc["flash"] * D
        if t > flash_at:
            a = min(1.0, (t - flash_at) / max(1e-6, D - flash_at)) ** 1.4
            img = Image.blend(img, Image.new("RGB", (w, h), (255, 255, 255)), a)
        return img

    def _next_at(self, index: int):
        for j in range(index + 1, len(self._logs)):
            if self._logs[j][2] > self._logs[index][2]:
                return self._logs[j][2]
        return min(0.99, self._logs[index][2] + 0.12)

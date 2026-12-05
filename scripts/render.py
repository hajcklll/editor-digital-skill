#!/usr/bin/env python3
"""Render a plan.json timeline to a silent H.264 video.

Frames are produced with Pillow (crop -> dolly move -> grade -> effects) and
piped as raw RGB into x264. The timeline is split into contiguous chunks that
render in parallel processes; each chunk is finalized independently so an
interrupted run can resume (a part counts only if its duration is complete).

Usage:
    python3 render.py plan.json out/ [workers]
    python3 render.py plan.json out/ 4 --force
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
from multiprocessing import Pool

from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps

from common import FFMPEG, FFPROBE, die, ensure_dir, ffprobe_json, read_json, require_tools

try:
    RESAMPLE_BICUBIC = Image.Resampling.BICUBIC
except AttributeError:  # Pillow < 9.1
    RESAMPLE_BICUBIC = Image.BICUBIC

STYLE = {
    "lut": True,
    "vignette": 0.34,
    "vignette_start": 0.32,
    "sharpen": 55.0,
    "saturation": 1.05,
    "flash": 0.72,
    "shake": 0.013,
    "rgb": 9,
    "ghost": 0.26,
    "leak": 0.50,
    "punch": 0.032,
}

_CACHE = {}


# ---------------------------------------------------------------- assets
def base_image(path: str, aspect: float) -> Image.Image:
    key = (path, round(aspect, 4))
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    try:
        im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    except FileNotFoundError:
        die(f"image not found: {path}")
    except Exception as exc:
        die(f"cannot read image {path}: {exc}")
    sw, sh = im.size
    if sw / sh > aspect:
        cw, ch = int(round(sh * aspect)), sh
    else:
        cw, ch = sw, int(round(sw / aspect))
    left, top = (sw - cw) // 2, (sh - ch) // 2
    im = im.crop((left, top, left + cw, top + ch))
    _CACHE[key] = im
    while len(_CACHE) > 7:
        _CACHE.pop(next(iter(_CACHE)))
    return im


def build_lut():
    out = []
    for lift, gain, gamma in ((0.010, 1.03, 0.97),
                              (0.008, 1.02, 0.98),
                              (0.006, 0.995, 1.005)):
        lut = []
        for i in range(256):
            x = i / 255.0
            x = (x ** gamma) * gain + lift
            x += 0.12 * (x - 0.5) * (1 - abs(2 * x - 1))
            lut.append(max(0, min(255, int(round(x * 255)))))
        out.append(lut)
    return out[0] + out[1] + out[2]


def vignette(w: int, h: int, strength: float, start: float) -> Image.Image:
    key = ("vig", w, h, strength, start)
    if key in _CACHE:
        return _CACHE[key]
    sw, sh = max(2, w // 4), max(2, h // 4)
    mask = Image.new("L", (sw, sh), 0)
    px = mask.load()
    cx, cy = sw / 2.0, sh / 2.0
    maxd = math.hypot(cx, cy)
    for y in range(sh):
        for x in range(sw):
            d = math.hypot((x - cx) / maxd, (y - cy) / maxd)
            px[x, y] = int((1.0 - strength * max(0.0, d - start) ** 1.6) * 255)
    mask = mask.resize((w, h), Image.BILINEAR)
    _CACHE[key] = mask
    return mask


def leak_image(w: int, h: int, side: int) -> Image.Image:
    key = ("leak", w, h, side)
    if key in _CACHE:
        return _CACHE[key]
    sw, sh = max(2, w // 6), max(2, h // 6)
    small = Image.new("RGB", (sw, sh), (0, 0, 0))
    px = small.load()
    cx = 0 if side < 0 else sw
    cy = sh // 2
    for y in range(sh):
        for x in range(sw):
            d = math.hypot((x - cx) / (sw * 0.55), (y - cy) / (sh * 0.6))
            v = max(0.0, 1.0 - d) ** 2.2
            px[x, y] = (int(255 * v), int(190 * v * 0.85), int(120 * v * 0.6))
    img = small.resize((w, h), RESAMPLE_BICUBIC)
    _CACHE[key] = img
    return img


# ---------------------------------------------------------------- frame
def render_segment(job):
    plan_path, f0, f1, out_path = job
    plan = read_json(plan_path)
    style = {**STYLE, **plan.get("style", {})}
    W, H = int(plan["width"]), int(plan["height"])
    fps = int(plan["fps"])
    aspect = W / H
    # transform() only accepts NEAREST/BILINEAR/BICUBIC (Pillow >= 11 rejects
    # LANCZOS), and every shot is a magnification of a crop, where BICUBIC is
    # the right filter anyway.
    resample = RESAMPLE_BICUBIC

    shots = plan["shots"]
    intro_cfg = plan.get("intro") or {}
    intro_d = float(intro_cfg.get("duration") or 0.0)
    intro = None
    if intro_d > 0:
        if intro_cfg.get("type") != "terminal":
            die(f"unknown intro type: {intro_cfg.get('type')!r}")
        from intro_terminal import TerminalIntro
        intro = TerminalIntro(intro_cfg.get("spec") or {}, intro_d, W, H)

    LUT = build_lut() if style.get("lut") else None
    vig = vignette(W, H, float(style["vignette"]), float(style["vignette_start"]))
    leak_l = leak_image(W, H, -1)
    leak_r = leak_image(W, H, 1)
    black = Image.new("RGB", (W, H), (0, 0, 0))

    ffmpeg_cmd = [
        FFMPEG, "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", plan.get("preset", "medium"),
        "-crf", str(plan.get("crf", 15)), "-pix_fmt", "yuv420p", "-g", str(fps * 2),
        out_path,
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    prev = None
    fade_out = float(plan.get("fade_out") or 0.0)
    fade_in = float(plan.get("fade_in") or 0.0)
    duration = float(plan["duration"])
    written = 0

    def emit(frame):
        nonlocal written
        proc.stdin.write(frame.tobytes())
        written += 1

    try:
        for f in range(f0, f1):
            t = f / fps

            if intro is not None and t < intro_d:
                emit(intro.render(t))
                continue

            frame = None
            fx = []
            dt = 99.0
            for sh in shots:
                if not (sh["start"] - 1e-6 <= t < sh["end"]):
                    continue
                fx = sh.get("fx") or []
                dur = max(1e-6, sh["end"] - sh["start"])
                dt = t - sh["start"]
                p = min(1.0, max(0.0, dt / dur))

                # exponential interpolation == constant perceived forward speed
                z = sh["z0"] * (sh["z1"] / sh["z0"]) ** p
                if "punch" in fx or "flash" in fx:
                    z *= 1.0 + float(style["punch"]) * math.exp(-dt * 14.0)

                img = base_image(sh["image"], aspect)
                bw, bh = img.size
                cw, ch = bw / z, bh / z
                cx = (sh["cx0"] + (sh["cx1"] - sh["cx0"]) * p) * bw
                cy = (sh["cy0"] + (sh["cy1"] - sh["cy0"]) * p) * bh
                if "shake" in fx and dt < 0.5:
                    amp = float(style["shake"]) * math.exp(-dt * 11.0) * bw
                    cx += amp * math.sin(dt * 78.0)
                    cy += amp * 0.6 * math.cos(dt * 61.0)
                x0 = min(max(0.0, cx - cw / 2), bw - cw)
                y0 = min(max(0.0, cy - ch / 2), bh - ch)
                frame = img.transform(
                    (W, H), Image.EXTENT,
                    (x0, y0, x0 + cw, y0 + ch), resample,
                )

                if "whip" in fx and dt < 0.16:
                    k = 1.0 - dt / 0.16
                    zs = 1.10
                    W2, H2 = int(W * zs), int(H * zs)
                    blurred = frame.resize((W2, H2), RESAMPLE_BICUBIC).crop(
                        ((W2 - W) // 2, (H2 - H) // 2,
                         (W2 - W) // 2 + W, (H2 - H) // 2 + H))
                    frame = Image.blend(frame, blurred, 0.55 * k)
                break

            if frame is None:
                frame = black.copy()

            if "ghost" in fx and prev is not None:
                frame = Image.blend(frame, prev, float(style["ghost"]))

            if "flash" in fx and dt < 0.34:
                a = float(style["flash"]) * math.exp(-dt * 9.0)
                frame = Image.blend(frame, Image.new("RGB", (W, H), (255, 255, 255)), a)

            if "leak" in fx and dt < 0.6:
                a = math.sin(math.pi * min(1.0, dt / 0.6)) * float(style["leak"])
                leak = leak_l if int(t * 10) % 2 else leak_r
                frame = Image.blend(frame, ImageChops.screen(frame, leak), a)

            if LUT is not None:
                frame = frame.point(LUT)
            if style.get("sharpen"):
                frame = frame.filter(ImageFilter.UnsharpMask(
                    radius=1.5, percent=int(style["sharpen"]), threshold=2))
            if style.get("saturation") and abs(float(style["saturation"]) - 1.0) > 1e-3:
                frame = ImageEnhance.Color(frame).enhance(float(style["saturation"]))

            if "rgb" in fx and dt < 0.30:
                d = int(float(style["rgb"]) * math.exp(-dt * 12.0))
                if d > 0:
                    r, g, b = frame.split()
                    r = ImageChops.offset(r, d, 0)
                    b = ImageChops.offset(b, -d, 0)
                    frame = Image.merge("RGB", (r, g, b))

            frame = ImageChops.multiply(frame, Image.merge("RGB", (vig, vig, vig)))

            if fade_in and t < fade_in:
                frame = Image.blend(black, frame, t / fade_in)
            if fade_out and t > duration - fade_out:
                a = min(1.0, (t - (duration - fade_out)) / fade_out)
                frame = Image.blend(frame, black, a)

            prev = frame
            emit(frame)
    finally:
        proc.stdin.close()
        code = proc.wait()
    if code != 0:
        die(f"x264 failed for {out_path} (exit {code})")
    expected = f1 - f0
    if written != expected:
        die(f"wrote {written} frames, expected {expected} ({out_path})")
    return out_path


# ---------------------------------------------------------------- driver
def part_ok(path: str, frames: int, fps: int) -> bool:
    if not os.path.exists(path):
        return False
    try:
        info = ffprobe_json(path)
        dur = float(info["format"]["duration"])
        has_video = any(s.get("codec_type") == "video" for s in info.get("streams", []))
        return has_video and abs(dur - frames / fps) <= max(0.2, 2.0 / fps)
    except Exception:
        return False


def concat_list(path: str, parts: list) -> str:
    def quote(p):
        return "file '" + p.replace("'", "'\\''") + "'"

    with open(path, "w", encoding="utf-8") as fh:
        for p in parts:
            fh.write(quote(os.path.abspath(p)) + "\n")
    return path


def main(argv):
    if len(argv) < 3:
        die("usage: render.py <plan.json> <outdir> [workers] [--force]")
    plan_path, outdir = argv[1], argv[2]
    force = "--force" in argv
    rest = [a for a in argv[3:] if a != "--force"]
    workers = int(rest[0]) if rest else min(4, os.cpu_count() or 1)
    require_tools()

    plan = read_json(plan_path)
    fps = int(plan["fps"])
    total = int(plan.get("frames") or round(float(plan["duration"]) * fps))
    ensure_dir(outdir)

    step = math.ceil(total / workers)
    jobs = []
    for i in range(workers):
        f0, f1 = i * step, min(total, (i + 1) * step)
        if f0 < f1:
            jobs.append((plan_path, f0, f1, os.path.join(outdir, f"part_{i:02d}.mp4")))

    if force:
        for job in jobs:
            if os.path.exists(job[3]):
                os.remove(job[3])
    todo = [j for j in jobs if not part_ok(j[3], j[2] - j[1], fps)]
    print(f"{total} frames @ {fps}fps, {len(todo)}/{len(jobs)} chunks to render "
          f"({workers} workers)", flush=True)

    started = time.time()
    if todo:
        with Pool(min(workers, len(todo))) as pool:
            for path in pool.imap_unordered(render_segment, todo):
                print(f"  done {path}  ({time.time() - started:.0f}s)", flush=True)

    lst = concat_list(os.path.join(outdir, "parts.txt"), [j[3] for j in jobs])
    out = os.path.join(outdir, "video_silent.mp4")
    proc = subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0",
                           "-i", lst, "-c", "copy", out],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        die("concat failed (delete the bad part and re-run; parts are resumable)")
    info = ffprobe_json(out)
    dur = float(info["format"]["duration"])
    print(f"concat ok: {out}  {dur:.2f}s  {os.path.getsize(out) / 1e6:.1f} MB")
    if abs(dur - total / fps) > 0.2:
        die(f"concatenated duration {dur:.2f}s != expected {total / fps:.2f}s")


if __name__ == "__main__":
    main(sys.argv)

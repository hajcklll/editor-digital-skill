#!/usr/bin/env python3
"""Assemble a picture edit from real footage, stills, or both.

`render.py` draws every frame from a still. This is its counterpart for
material you did not generate: each timeline item is trimmed out of a source
clip (or held from a still), conformed to one size / frame rate / pixel format,
encoded once, and concatenated with `-c copy`. Audio is added afterwards by
`mux_video.py`, so picture decisions and loudness decisions stay separate.

The edit is a JSON file, not a GUI project:

    {
      "video": {"width": 1920, "height": 1080, "fps": 30, "crf": 15},
      "clips": [
        {"source": "a.mp4", "in": 12.5, "out": 15.2, "focus": [0.5, 0.45]},
        {"source": "b.jpg", "duration": 2.4, "zoom": [1.0, 1.12]},
        {"source": "c.mp4", "in": 0, "out": 3.0, "speed": 0.5}
      ],
      "audio": {"source": "music.m4a", "start": 30.0},
      "meta": {"title": "My edit"}
    }

Times are seconds in the source. `focus` is the crop anchor (0..1, default
centred). `speed` retimes a clip (0.5 = half speed); stills take a `zoom`
range for a slow push instead. Output goes to `out/video_silent.mp4`, plus
`out/final.mp4` when an `audio` block is present.

Usage:
    python3 cut_clips.py edl.json out/ [workers] [--force]
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
from multiprocessing import Pool

from common import (FFMPEG, die, duration, ensure_dir, ffprobe_json,
                    human_size, read_json, require_tools, video_frame_count,
                    write_json)

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".ts", ".mts",
             ".m2ts", ".mpg", ".mpeg", ".3gp", ".flv", ".wmv"}
STILL_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic"}


def is_video(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in VIDEO_EXT


def _fail(msg: str):
    """Worker-safe failure: SystemExit inside a Pool worker can hang the pool."""
    print(f"error: {msg}", file=sys.stderr)
    raise RuntimeError(msg)


def _check_source(path: str):
    if not os.path.exists(path):
        die(f"source not found: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext not in VIDEO_EXT and ext not in STILL_EXT:
        die(f"unsupported source type {ext or '(none)'}: {path}")


def item_duration(item: dict) -> float:
    """Picture duration after trimming and retiming."""
    if is_video(item["source"]):
        a = float(item.get("in", 0.0))
        b = item.get("out")
        if b is None:
            dur = duration(item["source"]) - a
        else:
            dur = float(b) - a
        speed = float(item.get("speed", 1.0))
        if not (0.2 <= speed <= 5.0):
            die(f"speed {speed} out of range 0.2..5.0 ({item['source']})")
        return dur / speed
    return float(item.get("duration") or 0.0)


def _conform(W: int, H: int, fps: int, focus) -> str:
    fx, fy = (focus or [0.5, 0.5])[:2]
    fx = min(1.0, max(0.0, float(fx)))
    fy = min(1.0, max(0.0, float(fy)))
    return (
        f"scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H}:(iw-{W})*{fx}:(ih-{H})*{fy},"
        f"setsar=1,format=yuv420p"
    )


def _still_filter(W: int, H: int, fps: int, item: dict) -> str:
    dur = item_duration(item)
    frames = max(1, int(round(dur * fps)))
    zoom = item.get("zoom") or [1.0, 1.0]
    if isinstance(zoom, (int, float)):
        zoom = [1.0, float(zoom)]
    z0, z1 = float(zoom[0]), float(zoom[1])
    # 2x oversample, then zoompan: integer-pixel cropping at 1x visibly
    # stair-steps on a slow push (see docs/recipes.md).
    return (
        f"scale={2 * W}:{2 * H}:force_original_aspect_ratio=increase,"
        f"crop={2 * W}:{2 * H},"
        f"zoompan=z='{z0}+({z1}-{z0})*on/{max(1, frames - 1)}':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d=1:s={W}x{H}:fps={fps},"
        f"setsar=1,format=yuv420p"
    )


def _encode_args(cfg: dict, fps: int) -> list:
    return [
        "-an",
        "-c:v", "libx264",
        "-preset", str(cfg.get("preset", "medium")),
        "-crf", str(cfg.get("crf", 15)),
        "-pix_fmt", "yuv420p",
        "-g", str(fps * 2),
        "-movflags", "+faststart",
    ]


def render_clip(job: dict) -> str:
    """Encode one timeline item to an intermediate MP4."""
    item, cfg, out = job["item"], job["video"], job["out"]
    W, H = int(cfg.get("width", 1920)), int(cfg.get("height", 1080))
    fps = int(cfg.get("fps", 30))
    src = item["source"]
    expected = item_duration(item)
    if expected <= 0.02:
        _fail(f"clip has no duration: {src}")

    if is_video(src):
        a = float(item.get("in", 0.0))
        b = float(item.get("out", a + expected))
        speed = float(item.get("speed", 1.0))
        # trim in the filter graph, not with an output -t: -t would truncate
        # the retimed picture too (a 0.5x clip would stay source-length).
        vf = (f"trim=duration={b - a},setpts=PTS-STARTPTS," +
              _conform(W, H, fps, item.get("focus")))
        if abs(speed - 1.0) > 1e-6:
            vf += f",setpts=PTS/{speed}"
        vf += f",fps={fps}"
        cmd = [FFMPEG, "-y", "-v", "error",
               "-ss", f"{a}", "-i", src,
               "-vf", vf, *_encode_args(cfg, fps), out]
    else:
        # -framerate on the input keeps the loop at a known rate before zoompan
        cmd = [FFMPEG, "-y", "-v", "error",
               "-loop", "1", "-framerate", str(fps), "-t", f"{expected}",
               "-i", src,
               "-vf", _still_filter(W, H, fps, item),
               *_encode_args(cfg, fps), out]

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr[-3000:], file=sys.stderr)
        _fail(f"failed to render {os.path.basename(out)} ({src})")
    got = duration(out)
    if abs(got - expected) > max(0.2, 2.5 / fps):
        _fail(f"{os.path.basename(out)} is {got:.2f}s, expected {expected:.2f}s")
    return out


def _part_ok(path: str, expected: float, fps: int) -> bool:
    if not os.path.exists(path):
        return False
    try:
        info = ffprobe_json(path)
        has_video = any(s.get("codec_type") == "video"
                        for s in info.get("streams", []))
        dur = float(info["format"]["duration"])
        return (has_video and abs(dur - expected) <= max(0.2, 2.5 / fps)
                and video_frame_count(path) > 0)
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
        die("usage: cut_clips.py edl.json out/ [workers] [--force]")
    edl_path, outdir = argv[1], argv[2]
    force = "--force" in argv
    rest = [a for a in argv[3:] if a != "--force"]
    workers = int(rest[0]) if rest else min(4, os.cpu_count() or 1)
    require_tools()

    edl = read_json(edl_path)
    clips = edl.get("clips") or []
    if not clips:
        die("edl has no clips[]")
    cfg = edl.get("video") or {}
    fps = int(cfg.get("fps", 30))
    base = os.path.dirname(os.path.abspath(edl_path))

    for item in clips:
        src = item.get("source")
        if not src:
            die("every clip needs a source")
        _check_source(os.path.join(base, src) if not os.path.isabs(src) else src)
        # normalise to an absolute path next to the edl, like a project file
        item["source"] = src if os.path.isabs(src) else os.path.join(base, src)

    ensure_dir(outdir)
    jobs, total = [], 0.0
    for i, item in enumerate(clips):
        expected = item_duration(item)
        total += expected
        jobs.append({"item": item, "video": cfg,
                     "out": os.path.join(outdir, f"part_{i:03d}.mp4"),
                     "expected": expected})

    if force:
        for j in jobs:
            if os.path.exists(j["out"]):
                os.remove(j["out"])
    todo = [j for j in jobs
            if not _part_ok(j["out"], j["expected"], fps)]
    print(f"{len(clips)} clips, {total:.2f}s @ {fps}fps, "
          f"{len(todo)}/{len(jobs)} to render ({workers} workers)", flush=True)

    started = time.time()
    if todo:
        pool_n = max(1, min(workers, len(todo)))
        if pool_n == 1:
            for j in todo:
                render_clip(j)
                print(f"  done {j['out']}  ({time.time() - started:.0f}s)",
                      flush=True)
        else:
            with Pool(pool_n) as pool:
                for path in pool.imap_unordered(render_clip, todo):
                    print(f"  done {path}  ({time.time() - started:.0f}s)",
                          flush=True)

    parts = [j["out"] for j in jobs]
    lst = concat_list(os.path.join(outdir, "parts.txt"), parts)
    silent = os.path.join(outdir, "video_silent.mp4")
    proc = subprocess.run([FFMPEG, "-y", "-v", "error",
                           "-f", "concat", "-safe", "0", "-i", lst,
                           "-c", "copy", silent],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        die("concat failed (fix the offending part and re-run)")
    got = duration(silent)
    print(f"concat ok: {silent}  {got:.2f}s  "
          f"{human_size(os.path.getsize(silent))}", flush=True)
    if abs(got - total) > max(0.25, 3.0 / fps):
        die(f"concatenated duration {got:.2f}s != planned {total:.2f}s")

    # ---- audio, if the edl asks for it -----------------------------------
    audio = edl.get("audio") or {}
    if audio.get("source"):
        src = audio["source"]
        if not os.path.isabs(src):
            src = os.path.join(base, src)
        if not os.path.exists(src):
            die(f"audio source not found: {src}")
        start = float(audio.get("start", 0.0))
        plan = {
            "audio": {
                "source": src,
                "start": start,
                "duration": got,
                "fade_in": float(audio.get("fade_in", 0.0)),
                "fade_out": float(audio.get("fade_out", 0.0)),
                "lufs": float(audio.get("lufs", -14.0)),
                "tp": float(audio.get("tp", -1.5)),
                "bitrate": str(audio.get("bitrate", "256k")),
            },
            "meta": edl.get("meta") or {},
        }
        plan_path = os.path.join(outdir, "clip_plan.json")
        write_json(plan_path, plan)
        final = os.path.join(outdir, "final.mp4")
        mux = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "mux_video.py")
        proc = subprocess.run([sys.executable, mux, plan_path, silent, final])
        if proc.returncode != 0:
            die("mux failed")
        print(f"deliverable: {final}", flush=True)
    else:
        print("no audio block: output is silent (mux later with mux_video.py)",
              flush=True)


if __name__ == "__main__":
    main(sys.argv)

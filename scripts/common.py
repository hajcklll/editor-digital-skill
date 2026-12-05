#!/usr/bin/env python3
"""Shared helpers for the video-editing pipeline.

Everything is stdlib + Pillow + ffmpeg. Tool paths can be forced with the
FFMPEG / FFPROBE environment variables (useful when ffmpeg is not on PATH,
e.g. a static build dropped in /opt/ffmpeg/bin).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys


def _resolve(env_var: str, binary: str):
    for cand in (os.environ.get(env_var), shutil.which(binary)):
        if not cand:
            continue
        if os.path.sep in cand:
            if os.path.exists(cand):
                return cand
        else:
            found = shutil.which(cand)
            if found:
                return found
    return None


FFMPEG = _resolve("FFMPEG", "ffmpeg")
FFPROBE = _resolve("FFPROBE", "ffprobe")


def die(msg: str, code: int = 1):
    print(f"error: {msg}", file=sys.stderr)
    raise SystemExit(code)


def require_tools():
    missing = [n for n, p in (("ffmpeg", FFMPEG), ("ffprobe", FFPROBE)) if not p]
    if missing:
        die(
            "missing " + " and ".join(missing) + ".\n"
            "  Install ffmpeg (https://ffmpeg.org/download.html) or point the\n"
            "  FFMPEG / FFPROBE environment variables at a static build."
        )
    return FFMPEG, FFPROBE


def run(cmd, **kwargs):
    """Run a command, raising a readable error on failure."""
    try:
        return subprocess.run(cmd, check=True, **kwargs)
    except FileNotFoundError:
        die(f"cannot execute {cmd[0]!r}")
    except subprocess.CalledProcessError as exc:
        print(f"command failed ({exc.returncode}): {' '.join(map(str, cmd))}",
              file=sys.stderr)
        raise


def ffmpeg(*args, **kwargs):
    ff, _ = require_tools()
    return run([ff, *map(str, args)], **kwargs)


def ffprobe_json(path: str) -> dict:
    _, fp = require_tools()
    out = subprocess.check_output(
        [fp, "-v", "error", "-show_format", "-show_streams", "-of", "json", path]
    )
    return json.loads(out.decode("utf-8", "replace"))


def duration(path: str) -> float:
    info = ffprobe_json(path)
    try:
        return float(info["format"]["duration"])
    except (KeyError, TypeError, ValueError):
        return 0.0


def video_frame_count(path: str) -> int:
    _, fp = require_tools()
    out = subprocess.check_output(
        [fp, "-v", "error", "-select_streams", "v:0", "-count_frames",
         "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", path]
    )
    try:
        return int(out.decode().strip().split(",")[0])
    except ValueError:
        return 0


def read_json(path: str):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: str, data):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)
    return path


def human_size(num_bytes: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(num_bytes) < 1024 or unit == "GB":
            return f"{num_bytes:.0f} {unit}" if unit == "B" else f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.1f} GB"

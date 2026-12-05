#!/usr/bin/env python3
"""Environment check: python, Pillow, ffmpeg, libx264, monospace font, disk.

Run this first on a new machine. Exit code is non-zero when something that
the pipeline needs is missing.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

from common import FFMPEG, FFPROBE, require_tools
from intro_terminal import find_mono_font

MIN_PYTHON = (3, 9)


def main():
    print("video-editing doctor")
    print("=" * 48)
    fails = []

    py = sys.version_info
    ok = py >= MIN_PYTHON
    print(f"python      {py.major}.{py.minor}.{py.micro} {'ok' if ok else 'NEED >= 3.9'}")
    if not ok:
        fails.append("python >= 3.9")

    try:
        import PIL
        print(f"pillow      {PIL.__version__} ok")
    except Exception as exc:
        print(f"pillow      MISSING ({exc})")
        fails.append("pillow")

    try:
        require_tools()
        ver = subprocess.check_output([FFMPEG, "-version"], text=True).splitlines()[0]
        print(f"ffmpeg      {FFMPEG}")
        print(f"            {ver[:70]}")
        enc = subprocess.check_output([FFMPEG, "-hide_banner", "-encoders"], text=True)
        if "libx264" in enc:
            print("libx264     ok")
        else:
            print("libx264     MISSING (need an ffmpeg build with H.264)")
            fails.append("libx264")
    except SystemExit:
        print("ffmpeg      MISSING")
        fails.append("ffmpeg")
    except Exception as exc:
        print(f"ffmpeg      error: {exc}")
        fails.append("ffmpeg")

    try:
        print(f"mono font   {find_mono_font()}")
    except SystemExit as exc:
        print(f"mono font   MISSING ({exc})")
        fails.append("monospace font")

    cores = os.cpu_count() or 1
    print(f"cpu cores   {cores} (use {min(4, cores)} render workers)")
    try:
        st = os.statvfs(".")
        free_gb = st.f_bavail * st.f_frsize / 1e9
        print(f"free disk   {free_gb:.1f} GB")
        if free_gb < 2:
            fails.append("at least 2 GB free disk")
    except Exception:
        pass

    print("=" * 48)
    if fails:
        print("MISSING: " + ", ".join(fails))
        print("See docs/troubleshooting.md")
        raise SystemExit(1)
    print("all good")


if __name__ == "__main__":
    main()

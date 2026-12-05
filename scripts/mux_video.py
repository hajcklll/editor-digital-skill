#!/usr/bin/env python3
"""Mux the silent render with a beat-aligned music excerpt.

Two-pass loudness normalisation: measure the excerpt, then apply the measured
values linearly (no pumping). Fades are placed in the excerpt's own timeline.

Usage:
    python3 mux_video.py plan.json out/video_silent.mp4 final.mp4
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

from common import FFMPEG, die, duration, ffprobe_json, read_json, require_tools


def _json_block(stderr: str):
    matches = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.S)
    if not matches:
        return None
    try:
        return json.loads(matches[-1])
    except json.JSONDecodeError:
        return None


def measure(src: str, start: float, dur: float, lufs: float, tp: float):
    cmd = [FFMPEG, "-hide_banner", "-nostats",
           "-ss", f"{start}", "-t", f"{dur}", "-i", src,
           "-af", f"loudnorm=I={lufs}:TP={tp}:LRA=11:print_format=json",
           "-f", "null", "-"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr[-2000:], file=sys.stderr)
        return None
    return _json_block(proc.stderr)


def main(argv):
    if len(argv) != 4:
        die("usage: mux_video.py <plan.json> <video_silent.mp4> <out.mp4>")
    plan_path, video, out = argv[1], argv[2], argv[3]
    require_tools()
    plan = read_json(plan_path)
    audio = plan.get("audio") or {}
    if not audio.get("source"):
        die("plan has no audio.source (run build_plan.py)")
    if not os.path.exists(video):
        die(f"video not found: {video}")

    src = audio["source"]
    start = float(audio["start"])
    dur = float(audio["duration"])
    fade_in = float(audio.get("fade_in", 0.0))
    fade_out = float(audio.get("fade_out", 0.0))
    lufs = float(audio.get("lufs", -14.0))
    tp = float(audio.get("tp", -1.5))
    bitrate = str(audio.get("bitrate", "256k"))

    m = measure(src, start, dur, lufs, tp)
    chain = []
    if fade_in > 0:
        chain.append(f"afade=t=in:st=0:d={fade_in}")
    if fade_out > 0:
        chain.append(f"afade=t=out:st={max(0.0, dur - fade_out)}:d={fade_out}")
    if m:
        chain.append(
            "loudnorm=I={i}:TP={tp}:LRA=11:measured_I={mi}:measured_LRA={ml}:"
            "measured_TP={mt}:measured_thresh={mth}:offset={off}:linear=true".format(
                i=lufs, tp=tp, mi=m["input_i"], ml=m["input_lra"],
                mt=m["input_tp"], mth=m["input_thresh"], off=m["target_offset"]))
    else:
        chain.append(f"loudnorm=I={lufs}:TP={tp}:LRA=11")

    meta = plan.get("meta") or {}
    cmd = [FFMPEG, "-y", "-v", "error",
           "-ss", f"{start}", "-t", f"{dur}",
           "-i", src, "-i", video,
           "-map", "1:v:0", "-map", "0:a:0",
           "-c:v", "copy",
           "-af", ",".join(chain),
           "-c:a", "aac", "-b:a", bitrate, "-ar", "48000", "-ac", "2",
           "-shortest", "-movflags", "+faststart"]
    if meta.get("title"):
        cmd += ["-metadata", f"title={meta['title']}"]
    if meta.get("artist"):
        cmd += ["-metadata", f"artist={meta['artist']}"]
    cmd.append(out)

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 and m:
        print("warning: linear loudnorm failed, retrying in dynamic mode",
              file=sys.stderr)
        cmd[cmd.index("-af") + 1] = ",".join(
            [c for c in chain if not c.startswith("loudnorm")] +
            [f"loudnorm=I={lufs}:TP={tp}:LRA=11"])
        proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr[-3000:], file=sys.stderr)
        die("mux failed")

    info = ffprobe_json(out)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if not v or not a:
        die("output is missing a video or audio stream")
    print(f"ok: {out}")
    print(f"  duration {float(info['format']['duration']):.2f}s  "
          f"{os.path.getsize(out) / 1e6:.1f} MB")
    print(f"  video {v['codec_name']} {v['width']}x{v['height']} "
          f"{v.get('avg_frame_rate')}")
    print(f"  audio {a['codec_name']} {a.get('sample_rate')} Hz "
          f"{a.get('channels')} ch {int(a.get('bit_rate', 0)) // 1000} kbps")
    if abs(duration(out) - dur) > 0.15:
        die(f"muxed duration {duration(out):.2f}s != planned {dur:.2f}s")


if __name__ == "__main__":
    main(sys.argv)

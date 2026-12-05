#!/usr/bin/env bash
# End-to-end self test: render the bundled demo, then assert the result passes
# the same quality gate a real delivery has to pass.
#
# Usage: tools/selftest.sh [workdir]
# Exit code is 0 only when the pipeline produced a verifiable video.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PY:-python3}"
WORK="${1:-$(mktemp -d "${TMPDIR:-/tmp}/video-editing-selftest.XXXXXX")}"
KEEP="${KEEP:-0}"

cleanup() {
  if [ "$KEEP" != "1" ]; then rm -rf "$WORK"; else echo "kept $WORK"; fi
}
trap cleanup EXIT

mkdir -p "$WORK"
cd "$ROOT"

echo "== doctor =="
"$PY" scripts/doctor.py

if [ ! -f examples/assets/click.wav ] || [ ! -f examples/assets/shot_00.png ]; then
  echo "== fixtures (missing) =="
  "$PY" tools/make_fixtures.py examples/assets
fi

echo "== analyze =="
"$PY" scripts/analyze_audio.py examples/assets/click.wav "$WORK/analysis.json" \
  --min-bpm 100 --max-bpm 140 | tee "$WORK/analyze.txt"

# the click track is exactly 120 BPM; the detector must be within 1 BPM
BPM="$("$PY" -c "import json,sys;print(json.load(open(sys.argv[1]))['bpm'])" "$WORK/analysis.json")"
"$PY" - "$BPM" <<'EOF'
import sys
bpm = float(sys.argv[1])
if abs(bpm - 120.0) > 1.0:
    raise SystemExit(f"FAIL: detected {bpm:.2f} BPM, expected 120")
print(f"bpm ok ({bpm:.2f})")
EOF

echo "== plan =="
"$PY" scripts/build_plan.py examples/config.demo.json "$WORK/analysis.json" "$WORK/plan.json"

echo "== render =="
"$PY" scripts/render.py "$WORK/plan.json" "$WORK/out" 4

echo "== mux =="
"$PY" scripts/mux_video.py "$WORK/plan.json" "$WORK/out/video_silent.mp4" "$WORK/demo.mp4"

echo "== verify =="
"$PY" scripts/verify.py "$WORK/plan.json" "$WORK/demo.mp4" --sheet "$WORK/sheet.jpg"

# an independent check that the file is a real, seekable H.264/AAC MP4
"$PY" - "$WORK/demo.mp4" "$WORK/plan.json" <<'EOF'
import json, subprocess, sys
sys.path.insert(0, "scripts")
from common import ffprobe_json
video, plan_path = sys.argv[1], sys.argv[2]
plan = json.load(open(plan_path))
info = ffprobe_json(video)
v = next(s for s in info["streams"] if s["codec_type"] == "video")
a = next(s for s in info["streams"] if s["codec_type"] == "audio")
assert v["codec_name"] == "h264", v["codec_name"]
assert a["codec_name"] == "aac", a["codec_name"]
assert v["pix_fmt"] == "yuv420p", v["pix_fmt"]
assert int(v["width"]) == plan["width"] and int(v["height"]) == plan["height"]
dur = float(info["format"]["duration"])
assert abs(dur - plan["duration"]) < 0.15, dur
faststart = info["format"].get("format_name", "")
print(f"container ok ({dur:.2f}s, {v['width']}x{v['height']}, {faststart})")
EOF

echo "== clips (footage EDL) =="
FF="$("$PY" -c "import sys;sys.path.insert(0,'scripts');from common import FFMPEG;print(FFMPEG)")"
"$FF" -y -v error -f lavfi -i "testsrc2=size=320x180:rate=30:duration=2" \
  -c:v libx264 -crf 22 -pix_fmt yuv420p "$WORK/clip_a.mp4"
"$FF" -y -v error -f lavfi -i "testsrc2=size=240x320:rate=25:duration=2" \
  -c:v libx264 -crf 22 -pix_fmt yuv420p "$WORK/clip_b.mp4"

cat > "$WORK/edit.json" <<EOF
{
  "video": {"width": 320, "height": 180, "fps": 30, "crf": 23, "preset": "veryfast"},
  "clips": [
    {"source": "clip_a.mp4", "in": 0.2, "out": 1.2},
    {"source": "$ROOT/examples/assets/shot_00.png", "duration": 0.8, "zoom": [1.0, 1.1]},
    {"source": "clip_b.mp4", "in": 0.0, "out": 1.0, "speed": 2.0}
  ],
  "audio": {"source": "$ROOT/examples/assets/click.wav", "start": 0,
            "fade_in": 0.2, "fade_out": 0.5, "lufs": -15}
}
EOF

"$PY" scripts/cut_clips.py "$WORK/edit.json" "$WORK/clip_out" 2

"$PY" - "$WORK/clip_out/final.mp4" <<'EOF'
import sys
sys.path.insert(0, "scripts")
from common import ffprobe_json, video_frame_count
final = sys.argv[1]
info = ffprobe_json(final)
v = next(s for s in info["streams"] if s["codec_type"] == "video")
a = next(s for s in info["streams"] if s["codec_type"] == "audio")
dur = float(info["format"]["duration"])
frames = video_frame_count(final)
assert v["codec_name"] == "h264", v["codec_name"]
assert a["codec_name"] == "aac", a["codec_name"]
assert (int(v["width"]), int(v["height"])) == (320, 180), (v["width"], v["height"])
assert v["avg_frame_rate"] == "30/1", v["avg_frame_rate"]
assert v["pix_fmt"] == "yuv420p", v["pix_fmt"]
assert abs(dur - 2.3) < 0.12, dur
assert abs(frames - round(2.3 * 30)) <= 2, frames
print(f"clip edit ok ({dur:.2f}s, {frames} frames, mixed 30/25fps + still + 2x)")
EOF

echo
echo "SELFTEST PASS"

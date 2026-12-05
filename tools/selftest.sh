#!/usr/bin/env bash
# End-to-end self test: render the bundled demo, then assert the result passes
# the same quality gate a real delivery has to pass.
#
# Usage: tools/selftest.sh [workdir]
# Exit code is 0 only when the pipeline produced a verifiable video.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PY:-python3}"
WORK="${1:-$(mktemp -d "${TMPDIR:-/tmp}/beat-montage-selftest.XXXXXX")}"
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

echo
echo "SELFTEST PASS"

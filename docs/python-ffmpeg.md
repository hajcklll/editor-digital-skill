# How to edit video with Python and ffmpeg

The method, not the pipeline. Read this before writing any editing code: the
first decision (architecture) determines everything that follows.

---

## 1. Three architectures — pick deliberately

| | Pure ffmpeg filtergraph | Frame server (Python → ffmpeg) | Hybrid |
| --- | --- | --- | --- |
| **How** | one `-filter_complex` graph | each frame drawn in Python, piped as raw RGB into x264 | Python renders plates/overlays, ffmpeg composites and encodes |
| **Good at** | cuts, trims, concat, audio, fades, simple overlays, encoding | per-pixel logic: custom motion, masks, per-shot effects, precise timing | titles, graphics, HUDs over real footage |
| **Bad at** | anything conditional or per-frame; long graphs become unmaintainable | CPU cost; you are the compositor | two tools, two failure modes |
| **Determinism** | high | total — the picture is a pure function of `t` | medium |
| **Speed** | very fast (often > realtime) | minutes per minute of 1080p | fast |

Decide by asking: *does the picture depend on the frame's content?*

- No → filtergraph. Cutting a clip, normalising audio, muxing, concatenating.
- Yes, and the logic is geometric or editorial → frame server.
- Some of each → hybrid, but render everything to intermediate H.264 at high
  quality and only then encode once. Never chain lossy re-encodes.

`zoompan` (ffmpeg) and a frame server both "do a Ken Burns move". `zoompan`
computes `z` per output frame on an integer-pixel crop, so slow moves visibly
stair-step and it often fights the source's frame rate. A frame server does
`Image.transform` with sub-pixel sampling and can ease in log space. That is
the whole reason this project is a frame server.

---

## 2. The frame server, exactly

The contract: **one frame in, one frame out, no timing state.**

```python
import subprocess
from PIL import Image

W, H, FPS = 1920, 1080, 30

cmd = [
    "ffmpeg", "-y", "-v", "error",
    "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
    "-i", "-",                                    # frames arrive here
    "-an",
    "-c:v", "libx264", "-preset", "medium", "-crf", "15",
    "-pix_fmt", "yuv420p", "-g", str(FPS * 2),
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    "-movflags", "+faststart",
    "out_silent.mp4",
]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

for f in range(total_frames):
    t = f / FPS
    frame = render(t, W, H)          # a PIL "RGB" image, exactly W x H
    proc.stdin.write(frame.tobytes())

proc.stdin.close()
if proc.wait() != 0:
    raise SystemExit("x264 failed")

```

Rules that prevent 90 % of the failures:

1. **`"RGB"` mode, exactly `W×H`.** Any other mode or size desynchronises the
   stream and you get garbage or a crash, not an error message.
2. **`frame.tobytes()`** in memory order — no transposes, no `.crop()` leftovers.
3. **Close stdin**, then **check the return code**. A silently failed encode is
   the classic "video is black/truncated" bug.
4. **Never compute state from the previous frame** unless you must (ghost
   trails). If you do, the first frame of every chunk has no history — that is
   a visible seam. This project accepts it because ghost is applied only inside
   a shot, never across a chunk boundary.
5. **`t = f / fps`** and derive everything from `t`. Never accumulate floats.

### Why raw RGB and not PNG frames

PNG frames to disk cost 3–10× the CPU and fill the disk; the pipe is the
cheapest possible interface. `rawvideo` at 1080p30 is ~187 MB/s — a pipe
handles that, a network filesystem does not.

### Encode settings and what they cost

| Flag | Value | Why |
| --- | --- | --- |
| `-crf` | 15 delivery, 17–18 light, 20+ drafts | constant quality; zoom moves every pixel, so it costs more bits than a static edit |
| `-preset` | `medium` | `slow` buys ~5 % for 2× time; `veryfast` for iteration |
| `-pix_fmt` | `yuv420p` | the only universally safe pixel format (phones, browsers, editors) |
| `-g` | `fps*2` | 2 s GOP: fast seeking, streaming friendly |
| `-colorspace/-primaries/-trc` | `bt709` | without tags, players guess; screenshots are sRGB, tagged content stays consistent |
| `-movflags +faststart` | on | moov atom first, plays while downloading |
| `-an` | on | audio is muxed later, separately normalised |

---

## 3. Parallelism and resume

A frame server is embarrassing parallel: **split the timeline into contiguous
frame ranges**, render each in its own process to its own MP4, concat at the
end with `-c copy`.

```python
step = math.ceil(total / workers)
jobs = [(i * step, min(total, (i + 1) * step)) for i in range(workers)]
```

- Chunk boundaries must be **GOP boundaries** conceptually, but since each part
  is an independent encode starting at its own keyframe, any frame index works.
- Write a part only if its **duration matches its frame count** — file
  existence is not proof. A killed process leaves a valid-looking truncated
  MP4.
- Concat with the **demuxer and absolute paths**; relative paths break when the
  list is written from a different directory, and a double-joined path produces
  `Impossible to open 'out/out/part_00.mp4'`.
- Workers ≈ `min(4, cores)`. More does not help: each worker already runs a
  fully-loaded x264.

Measured on 8 ARM cores, 1080p30, 1402 frames: 2 m 38 s with 4 workers.

---

## 4. The Pillow toolkit that matters

| Need | Call | Note |
| --- | --- | --- |
| sub-pixel crop / zoom / pan | `im.transform((W, H), Image.EXTENT, box, BICUBIC)` | **only NEAREST/BILINEAR/BICUBIC** — Pillow ≥ 11 raises `ValueError` for LANCZOS |
| rotate a phone screenshot upright | `ImageOps.exif_transpose` | always, before anything else |
| grade | `im.point(lut)` | one 768-entry list for RGB; cheap and monotonic if you build it right |
| glow / bloom | `ImageChops.screen(im, im.filter(GaussianBlur(r)))` | screen, not add: no clipping |
| vignette / light leak | precompute an L mask at ¼ resolution, resize | per-pixel Python loops per frame are too slow |
| sharpen | `UnsharpMask(radius=1.5, percent=55, threshold=2)` | threshold prevents halos on text/HUD |
| saturation | `ImageEnhance.Color(im).enhance(1.05)` | after the LUT, not before |
| ghosting | `Image.blend(cur, prev, 0.26)` | needs the previous frame; breaks parallelism at chunk seams |
| channel split | `ImageChops.offset(r, d, 0)` on the R and B bands | `d` in pixels, scale with output width |

**Cost model.** Resampling to output size dominates; effects are noise. So:
draft at half resolution, and never resample twice per frame.

**Cache everything static**: the LUT, the vignette mask, the leak texture,
decoded source images (`base_image()` keyed by path+aspect, LRU 7). Loading and
cropping a 4K screenshot per frame would multiply render time by ~5.

---

## 5. Timing and sync

Everything is frames. Convert at the edges.

```python
frames  = round(seconds * fps)
seconds = frames / fps            # use THIS as the video duration
```

- Round **once**, at the end. Rounding each shot accumulates drift: 56 shots ×
  0.5 frame = 28 frames = ~1 s.
- Audio must be the same length as the picture. Cut it with
  `-ss START -t DURATION` where `DURATION` came from the frame count, then
  `-shortest` is a safety net rather than the mechanism.
- `-ss` before `-i` is a fast seek. With `-c copy` it snaps to the nearest
  keyframe; re-encode when accuracy matters (audio almost always).
- Source frame rate ≠ output frame rate is fine, but force it: `-fps_mode cfr`
  (or `-r`) so the output has constant timing.

---

## 6. Verification is part of the method

Rendering is the cheap part; **proving it worked** is what makes the output
deliverable. Measure the file you ship, not the plan:

| Claim | Measurement |
| --- | --- |
| right length | `ffprobe format=duration` vs `frames/fps` |
| right picture | resolution, `avg_frame_rate`, `nb_read_frames` |
| not corrupt | decode the whole file to `-f null -` and require **zero** stderr lines |
| on the beat | detect onsets in the shipped audio, measure each cut's distance to the nearest attack |
| right loudness | `ebur128` integrated value vs target |
| looks right | one frame per shot as a contact sheet, then a human/agent looks at it |

Every one of these is mechanical. Skipping them is how "it looked fine in
preview" ships a black frame at 00:32.

---

## 7. Things that bite

| Symptom | Cause | Fix |
| --- | --- | --- |
| black or garbage frames | wrong pixel format or size in the pipe | `"RGB"`, exact `W×H`, assert it |
| video ends early | stdin not closed, or the loop wrote fewer frames | close, compare written vs expected |
| audio drifts later and later | per-shot rounding | round the total once |
| audio ahead by a fixed amount | `-ss` placement or a synced intro | derive the in-point from the beat grid |
| `Impossible to open ...` on concat | double-joined paths | absolute paths in the list |
| soft picture | LANCZOS in `transform`, or a small source | BICUBIC in `transform`; source ≥ 1.5× output |
| banding in skies | crf too high with motion | crf 15–16, or add grain |
| moiré on screenshots | downscaling UI text | keep sources near output size; avoid >1.3× output |
| loudness pumping | dynamic `loudnorm` | two-pass, `linear=true` |
| players show washed-out colour | missing colour tags | `-colorspace bt709 -color_primaries bt709 -color_trc bt709` |
| first frame black in players | no keyframe at 0 / no faststart | `+faststart`, short GOP |

Command-level answers for all of these are in [recipes.md](recipes.md).

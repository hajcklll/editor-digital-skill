---
name: beat-montage
description: How to edit video with Python + Pillow + ffmpeg, and a working beat-synced montage pipeline built on it. Covers the frame-server method (piping raw RGB frames into x264), the ffmpeg commands that matter (cut, concat, loudnorm, xfade, zoompan, contact sheet), and the aesthetic rules (pacing, cut timing, contrast, colour, audio). Use when the user wants photos cut to the beat, a 卡点/卡点剪辑-style edit, a slideshow music video, a terminal boot intro, dolly-in motion, asks how to render video from Python, or wants a montage fixed because it drifts off the beat, looks soft, or has wrong loudness/bitrate.
license: MIT
---

# Beat montage

Turn stills + a song into a short video where **every cut lands on a note**.

This skill is two things in one folder: **the method** — how to edit video
with Python + ffmpeg, and what separates a montage from a slideshow — and **a
working pipeline** that applies it end to end. The pipeline analyses the
track, builds a beat-aligned timeline, renders frames with Pillow, encodes with
x264, normalises loudness, and then *proves* the result is good with a verifier.
If the verifier fails, the edit is not delivered.

## What it produces

```
final.mp4   H.264 High, 1920x1080 (configurable), 30 fps, crf 15,
            AAC 256k 48 kHz, loudness-normalised to -14 LUFS,
            +faststart, title/artist tags
plan.json   The timeline in numbers (shot, start, end, zoom, effects)
            — keep it, it is the edit decision list
```

## Requirements

- Python **3.9+** (stdlib only apart from Pillow)
- **Pillow** 9+ (`pip install pillow`)
- **ffmpeg / ffprobe** with `libx264` and `aac`
- A monospace TTF only if you use the terminal intro (JetBrains Mono, DejaVu
  Sans Mono, Menlo, Consolas — auto-detected, or set `intro.spec.font`)

No numpy, no moviepy, no ImageMagick, no system codecs beyond ffmpeg. The whole
renderer is pure Pillow, so it behaves identically on Linux, macOS, Windows,
and inside Termux.

## 60-second quickstart

```bash
export FFMPEG=/path/to/ffmpeg FFPROBE=/path/to/ffprobe   # if not on PATH

python3 scripts/doctor.py                      # 1. is this machine ready?

python3 scripts/analyze_audio.py song.m4a analysis.json --min-bpm 70 --max-bpm 160
python3 scripts/build_plan.py my_edit/config.json analysis.json plan.json
python3 scripts/render.py plan.json out/ 4     # silent video, 4 workers
python3 scripts/mux_video.py plan.json out/video_silent.mp4 final.mp4
python3 scripts/verify.py plan.json final.mp4 --sheet sheet.jpg
```

`python3 scripts/verify.py` prints `PASS` or a list of failures. **Do not
deliver a file that does not PASS.**

Try it with no assets of your own:

```bash
make demo        # generates 6 stills + a 120 BPM click track, renders examples/
```

---

# Part 1 — The method

Before using (or rewriting) the scripts, understand the three ways to edit with
Python + ffmpeg, because the wrong one makes every problem harder:

| | Pure ffmpeg filtergraph | Frame server (Python → ffmpeg) | Hybrid |
| --- | --- | --- | --- |
| How | one `-filter_complex` graph | each frame drawn in Python, piped as raw RGB into x264 | Python renders plates, ffmpeg composites |
| Use when | cuts, trims, audio, fades, encode | the picture depends on frame content: motion, masks, per-shot effects, exact timing | titles/HUDs over real footage |
| Not for | anything conditional per frame | long realtime-ish footage (CPU) | — |

This repo is a **frame server**, because a beat edit needs sub-pixel motion,
per-shot effects and frame-exact cut times, none of which `zoompan` +
`xfade` do well.

The whole interface is this:

```python
proc = subprocess.Popen([
    "ffmpeg", "-y", "-v", "error",
    "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
    "-i", "-", "-an",
    "-c:v", "libx264", "-preset", "medium", "-crf", "15",
    "-pix_fmt", "yuv420p", "-g", str(FPS * 2),
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    "-movflags", "+faststart", "out.mp4",
], stdin=subprocess.PIPE)
for f in range(total):
    proc.stdin.write(render(f / FPS).tobytes())   # PIL "RGB", exactly W x H
proc.stdin.close()
if proc.wait() != 0:
    raise SystemExit("x264 failed")
```

Five rules that prevent almost all failures:

1. **`"RGB"`, exact `W×H`** — anything else desynchronises the stream and you
   get garbage, not an error.
2. **`t = frame / fps`**; derive everything from `t`, never accumulate floats.
3. **Round the frame count once**, at the end (`frames = round(total*fps)`),
   or 56 shots accumulate ~1 s of drift.
4. **Close stdin and check the exit code** — a silently failed encode is the
   "black video" bug.
5. **Verify the shipped file, not the plan**: duration, frame count, decode to
   `-f null -` with zero output, cut timing, loudness.

Pillow specifics that matter: `Image.transform(..., Image.EXTENT)` for
sub-pixel crop/zoom (BICUBIC only — Pillow ≥ 11 rejects LANCZOS there),
`point()` for a 768-entry LUT, `ImageChops.screen` for glow, precomputed
quarter-res masks for vignette/leak, `UnsharpMask(1.5, 55, 2)` after the grade.
Resampling dominates the cost; cache the LUT, masks and decoded sources.

Parallelism: split the timeline into contiguous frame ranges, one process per
range, each encoding its own MP4, then concat with `-c copy`. A part counts as
done only when its **duration matches its frame count** — a killed process
leaves a valid-looking truncated file.

Full treatment: [docs/python-ffmpeg.md](docs/python-ffmpeg.md) (architecture,
Pillow toolkit, performance, pitfalls) and [docs/recipes.md](docs/recipes.md)
(the ffmpeg commands: attach, concat, loudnorm, xfade, zoompan, contact sheet,
waveform, QC scans).

---

# Part 2 — The taste

Numbers can be computed; judgement cannot. These are the rules that survived
two shipped edits.

**Shot length is about information, not the beat.** The beat says *where* to
cut; the content says *how long*: a simple subject reads in 0.4 s, a busy
screenshot needs 0.7–1.0 s, a wide establishing shot 1.0–1.5 s, the last shot
2–3 s. A 45 s stills edit is 45–60 shots.

**Cut on the attack, and if unsure one frame early.** Picture arriving before
sound feels tight; picture arriving after sound feels late. Never cut late.

**Contrast is the trick.** Every cut should change one axis (scale, brightness,
colour, motion, subject) and no two adjacent shots should look alike. Effects
are contrast too: one primary effect per cut, long clean runs between them, or
nothing lands.

**One motion direction, constant perceived speed.** Hence exponential zoom
(`z = z0·(z1/z0)^p`), 8–15 % per shot. Linear zoom front-loads and appears to
stall; above ~20 % per beat it lurches.

**One grade.** A mild S-curve, saturation 1.05, vignette ~0.3, highlights
protected. Mismatched white balance between shots is the loudest amateur tell.

**Sound is half the edit.** −14 LUFS (−23 for broadcast), true peak ≤ −1.5,
two-pass linear normalisation, 2–3 s fade-out matched by the picture.

**Structure before shots:** hook (0–3 s) → build → exactly one peak → release.
If you cannot sketch that curve for the track, you do not know the track yet.

**Crop out the interface.** HUDs, waypoints and watermarks read as errors. If
you cannot clean a screenshot, drop it — do not "fix" it with an effect.

Full treatment, including the tells of an amateur edit and a self-critique
routine: [docs/aesthetics.md](docs/aesthetics.md).

---

# Part 3 — The reference implementation

## The five steps

### 1. Analyse the music — `analyze_audio.py`

Decode to mono 22.05 kHz, high-pass (first difference) frame energy, log flux,
autocorrelation for the period, brute-force + parabolic search for the phase,
then refine against real transients.

Output: `period`, `bpm`, `phase` (time of beat 0), `sigma` (how tightly real
onsets sit on the grid), plus `onset`/`rms` envelopes and `peaks`.

Read the printout before continuing:

| Output | Meaning | Good |
| --- | --- | --- |
| `bpm` | tempo | double/half of what you expect is normal — pick the range that matches the *editing* pulse |
| `sigma` | onset scatter | `< 25 ms` tight; `> 60 ms` the track is rubato, expect to nudge cuts by hand |
| `grid alignment` | onset energy on the grid vs global mean | `> 1.5x` when you analyse just the section; on a whole track it is diluted by the rest of the song, so trust `sigma` and the planner's `predicted cut-onset` there |

If the tempo comes out doubled, re-run with `--bpm`. Forcing the BPM sets the
period only; the phase is still measured.

### 2. Write the config — `build_plan.py`

The config is the *editorial* input; `build_plan.py` turns it into numbers.

```jsonc
{
  "image_dir": "stills",
  "video":  {"width": 1920, "height": 1080, "fps": 30, "crf": 15},
  "audio":  {"source": "song.m4a", "start": 229.5, "fade_in": 0.8,
             "fade_out": 2.4, "lufs": -14},
  "timeline": {
    "anchor": 236.011,          // music time (s) of the FIRST cut
    "intro": {"type": "terminal", "duration": 6.5, "spec": { /* see docs */ }},
    "fade_out": 2.4
  },
  "motion": {"mode": "push"},
  "shots": [
    {"image": "01.png", "beats": 2, "fx": ["flash", "punch"]},
    {"image": "02.png", "beats": 1, "fx": ["whip"], "focus": [0.42, 0.5]},
    {"image": "03.png", "beats": 2, "fx": ["ghost"]}
  ]
}
```

Rules the planner enforces:

- **The anchor is snapped to the beat grid.** Give the music time of the first
  cut, not a rough file offset; the planner solves for the exact one.
- **Audio in-point is derived, not given.** `audio.start = anchor - intro`.
  You cannot desynchronise the music from the cuts by typing a wrong number.
- **Every shot lasts an integer number of beats.** Sum of `beats` defines the
  duration; the frame count is rounded once, so picture and sound end together.
- **The grid is refitted to the section you use.** A tempo measured over a whole
  track drifts tens of ms across a 45 s chorus; the planner fits period+phase
  to the peaks inside the excerpt, so cuts stay on attack for the whole edit.
- **Every image must exist** — the planner fails loudly instead of rendering
  black.
- Unknown `fx` names are rejected with the valid list.

Pacing that survives being watched twice (from two shipped edits):

| Beats per shot | Seconds @120 BPM | Use for |
| --- | --- | --- |
| 1 | 0.5 | accent hits, the drop, whip-pans; **at most 3–4 in a row** |
| 2 | 1.0 | default body of the edit |
| 3–4 | 1.5–2.0 | breathing room at phrase ends, wide establishing shots |
| 8+ | 4.0+ | only with a real move (long push, pan) — stills get boring |

A 45 s edit lands around **45–60 shots**. Fewer than ~30 means the cuts are
too slow for a chorus; more than ~90 for stills reads as a strobe.

### 3. Render — `render.py`

Pillow draws each frame; raw RGB is piped straight into x264. The timeline is
split into contiguous chunks that render in parallel processes; each part is
validated by **duration**, not existence, so a killed run resumes instead of
silently concatenating half a file.

Per frame: crop for `z` → dolly move → shake/whip → ghost → flash → light leak
→ LUT → unsharp → saturation → RGB split → vignette → fades.

Typical speed: **1080p30, ~47 s, 4 workers ≈ 2.5 min** on 8 ARM cores. 640×360
demos take seconds.

### 4. Mux — `mux_video.py`

Two-pass loudness: measure the excerpt with `loudnorm`, then apply those
measured values **linearly** (`linear=true`). One-pass dynamic mode pumps on
beat-heavy music; linear mode cannot.

Video is stream-copied — muxing never degrades the picture.

### 5. Verify — `verify.py`

| Check | Fails when |
| --- | --- |
| streams | missing audio/video, wrong resolution or fps |
| duration | off by > 150 ms |
| frame count | off by > 1 |
| decode | any ffmpeg decode error |
| **cut timing** | the median cut is > 30 ms from the nearest transient, or < 70 % of cuts have one within 90 ms |
| loudness | more than 1.5 LU from target |

`--sheet sheet.jpg` also writes one frame per shot as a contact sheet — look at
it. Numbers cannot tell you that a screenshot has a HUD in the middle.

## Motion: the continuous push

The signature move is that **every shot advances toward the viewer**, so the
edit feels like one long dolly through the material.

- Zoom is interpolated **exponentially**: `z = z0 · (z1/z0)^p`. Linear zoom
  front-loads the movement (fast at first, then apparently stalling) because
  the *rate of apparent size change* falls off; exponential keeps a constant
  perceived speed.
- Defaults: 1 beat `1.030 → 1.135`, 2 beats `1.030 → 1.175`, 3 beats
  `1.035 → 1.165`, plus ±0.4 % deterministic jitter per shot so consecutive
  shots do not pulse in lockstep.
- More than ~20 % per beat reads as a lurch, not a push.
- `punch` adds a small extra kick on accents (`+3.2 %` decaying at 14/s).
- The intro pushes too, accelerating into the first cut — the flash and the
  cut land on the same frame as the first beat.

## Effects: one primary per cut

`flash`, `whip`, `shake`, `ghost`, `leak`, `rgb`, `punch`.

Stacking three of them on one cut looks like a mistake. The shipped edits use
exactly one primary effect per cut, `punch` on accents, and nothing on the
quiet shots — contrast is what makes the loud ones land.

Pairing that works:

- drop / downbeat → `flash` + `punch`
- fast pan between two related shots → `whip`
- new location → `leak`
- inside a montage run of similar shots → `ghost` (blends previous frame)
- climax → `shake` + `punch`, or `rgb` for a "broken signal" beat

## Failure → fix

| Symptom | Cause | Fix |
| --- | --- | --- |
| cuts feel off by a constant amount | wrong in-point | use `timeline.anchor` (music time of cut 1) and re-plan |
| cuts drift progressively | wrong BPM (double/half) | re-analyse with `--bpm` |
| verifier: `cut timing +48 ms median` | grid is offset | re-plan (the planner refits the grid to the section); if it persists, `sigma` is large — pick a section with clearer attacks |
| muddy, soft picture | LANCZOS in `transform` | not possible here — the renderer pins BICUBIC (Pillow ≥ 11 rejects LANCZOS in `transform`) |
| "cannot open out/out/part_00.mp4" | double-joined paths in the concat list | parts are written as absolute paths |
| render resumes with a broken video | truncated part from a kill | `part_ok()` checks duration; delete the part and re-run |
| loudness off target | impulse-only / over-compressed source | `verify` tells you the real value; lower `audio.lufs` or accept |
| audio and video out of sync | `-shortest` trimming | planner guarantees `audio.duration >= video.duration`; never hand-edit the mux |
| intro looks empty | too few log lines for the duration | add lines, or shorten the intro to ~6 s |
| file too big | high-motion zoom at crf 15 | raise `video.crf` to 17–18; keep 15 for delivery |

## Files

```
SKILL.md                  this file — method, taste, then the pipeline
README.md                 human-facing overview + install
docs/python-ffmpeg.md     THE METHOD: architectures, frame server, Pillow, encode
docs/recipes.md           ffmpeg command cookbook (attach, concat, loudnorm, ...)
docs/aesthetics.md        THE TASTE: pacing, contrast, colour, sound, critique
scripts/doctor.py         environment check (first thing to run)
scripts/analyze_audio.py  tempo / phase / onset envelope
scripts/build_plan.py     config + analysis -> plan.json
scripts/render.py         plan.json -> silent H.264
scripts/intro_terminal.py fake terminal boot intro (data-driven spec)
scripts/mux_video.py      silent video + normalised music -> final.mp4
scripts/verify.py         quality gate + contact sheet
scripts/common.py         ffmpeg discovery, IO helpers
examples/                 runnable demo (6 stills + 120 BPM track)
docs/config.md            every config key with defaults
docs/workflow.md          editorial workflow and decision rules in depth
docs/theory.md            the maths: onsets, phase, exponential zoom, loudnorm
docs/troubleshooting.md   symptom-by-symptom diagnosis
docs/agents.md            install into Claude Code / Codex / Cursor / others
tools/make_fixtures.py    regenerate the demo assets
tools/beat_report.py      ASCII energy/beat map — pick a section in a terminal
tools/selftest.sh         end-to-end test used by CI
```

## Non-negotiables

1. Never deliver before `verify.py` prints `PASS`.
2. Never hand-write a `plan.json` — always go through `build_plan.py`, or the
   audio in-point can drift from the cuts.
3. Keep `plan.json` next to the finished video: it is the only record of the
   edit, and it makes a re-render (new grade, new zoom) a one-minute job.
4. Music licensing is the user's problem, not the pipeline's — ask what the
   track is for.

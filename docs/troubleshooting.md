# Troubleshooting

Work down the table: the first match is almost always the cause.

---

## Setup

### `missing ffmpeg and ffprobe`

ffmpeg is not on `PATH`. Either install it (`apt install ffmpeg`,
`brew install ffmpeg`, `pkg install ffmpeg` in Termux) or point at a static
build:

```bash
export FFMPEG=/opt/ffmpeg/bin/ffmpeg
export FFPROBE=/opt/ffmpeg/bin/ffprobe
python3 scripts/doctor.py
```

`doctor.py` also checks `libx264`, Pillow, a monospace font, and free disk.

### `no monospace font found`

The terminal intro needs a monospace TTF. Install one
(`fonts-jetbrains-mono`, `fonts-dejavu-core`, `fonts-noto-mono`, or macOS
system fonts are auto-detected), or set an explicit path:

```json
"intro": {"spec": {"font": "/path/to/JetBrainsMono-Regular.ttf"}}
```

### `ModuleNotFoundError: No module named 'PIL'`

`pip install pillow`. On Debian/Ubuntu with PEP 668, use
`python3 -m venv .venv && . .venv/bin/activate` first.

---

## Analysis

### `bpm` is exactly double or half of what I tap

Autocorrelation locked onto a metrical level, not a tempo error. Pass the value
you tap (the *editing* pulse):

```bash
python3 scripts/analyze_audio.py song.m4a analysis.json --bpm 92.7
```

This sets the period only; the phase is still measured from the audio.

### `grid alignment` is close to `1.0x`

The grid is not on transients. In order of likelihood:

1. **The section is rubato or has no clear attacks** (ambient pad, sustained
   strings). Try a section with percussion.
2. **The period is wrong** — see the previous item.
3. **The chosen in-point is in the middle of a held note.** Move `anchor` to
   the next bar.

A click track should read ~8–9×. A full track will read lower because the mean
includes dense sections — that is expected, not a failure. The planner's
`predicted cut-onset` is computed over the excerpt and is the number to trust.

### `sigma` is huge (> 60 ms)

The performance is not quantised. The pipeline will still cut on the grid, and
that is usually the right call, but if it sounds wrong:

- shorten the section until `sigma` drops (a rubato bridge will not tighten),
- or snap cuts manually by editing `plan.json` shot starts (then re-run
  `render.py` only — but remember the audio is anchored).

### `audio excerpt runs past the end of the track`

`audio.start + duration > track length`. Either start earlier, choose fewer
beats, or trim to a section that fits. The planner refuses rather than shipping
a short soundtrack.

---

## Planning

### `config needs timeline.anchor ... or audio.start`

Give `timeline.anchor` — the music time of the **first cut**. It is snapped to
the grid, and the audio in-point is derived from it. This is the value you want
99 % of the time.

### `shot 3: image not found: /.../stills/05.png`

Relative `image` paths resolve against `image_dir`, which itself resolves
against the **config file's directory**, not the shell's working directory. Run
`build_plan.py` with the config path and the paths inside stay relative to the
project.

### `shot 7: unknown fx ['flahs']; known: [...]`

Typo in an effect name. Valid: `flash`, `whip`, `shake`, `ghost`, `leak`,
`rgb`, `punch`.

### The video is shorter/longer than the music section

Duration is `intro + Σ(beats)·period`. If your section is 46.7 s and the plan
says 44.2 s, the `beats` values do not sum to the section. Adjust `beats` (not
`audio.start`) until the planner report matches.

---

## Rendering

### `ValueError: Image.Resampling.LANCZOS (1) cannot be used`

Pillow ≥ 11 removed LANCZOS from `Image.transform`. This pipeline pins BICUBIC
in the renderer, so you only see this if you edited `render.py`. Use
`Image.Resampling.BICUBIC` (or `BILINEAR`) in `transform`; keep LANCZOS for
`resize` if you like.

### `Impossible to open 'out/out/part_00.mp4'`

The concat list contains a path that was joined twice (out dir + path that
already contains the out dir). The renderer writes **absolute** part paths, so
this cannot happen here — but if you add your own concat step, pass paths as
the renderer reports them.

### The render stops at 3/4 parts and resumes from scratch

It shouldn't: a part is skipped only if it exists **and** its duration matches
its frame count within tolerance. A truncated part (killed process) fails that
test and is re-rendered. `--force` re-renders everything.

### `wrote 214 frames, expected 225`

x264 died mid-chunk (out of memory, or the pipe broke). Nothing is written in
that case; fix the cause, then re-run. 8 GB is enough for 1080p with 4 workers;
reduce workers on smaller machines (`render.py plan.json out 2`).

### The render is very slow

Cost is dominated by the per-frame resample at output resolution, not by the
effects. Options:

- fewer workers than cores is fine, more is not (ffmpeg and Pillow both
  saturate),
- draft at `"width": 960, "height": 540, "crf": 24, "preset": "veryfast"`,
  review, then render final,
- disable `lut`, `sharpen`, `vignette` while iterating on timing.

### The picture looks soft or noisy

- Softness is expected at high zoom on small sources: a 1080p screenshot
  magnified 15 % is fine; a 720p one is not. Prefer sources ≥ 1.5× output size.
- `sharpen` 55 with threshold 2 is the shipped look; pushing to 100+ creates
  halos on screenshots with text.
- `crf` above 18 plus heavy zoom produces blocking in the gradients of skies.
  Keep 15 for delivery.

---

## Muxing

### The soundtrack pumps / the kick breathes

`loudnorm` fell back to dynamic mode. That happens when the linear pass cannot
hit the target within the true-peak ceiling. Lower the target
(`"lufs": -16`), raise `"tp"`, or accept — but check the warning
`linear loudnorm failed, retrying in dynamic mode` in the output.

### Audio is a fraction of a second late

Almost always an `-ss` placement issue in a hand-written ffmpeg command. This
pipeline seeks **before** `-i` (fast, frame-accurate for audio in current
ffmpeg) and derives `audio.start` from the beat grid. Do not hand-edit the mux.

### `muxed duration 46.55s != planned 46.70s`

`-shortest` trimmed the video because the audio excerpt was shorter than the
picture. The planner prevents this; if you see it, `audio.duration` in
`plan.json` was edited by hand. Re-run `build_plan.py`.

---

## Verification

### `cut timing +48 ms median`

Every cut is late (or early) by a similar amount: the grid is offset, not the
render. Re-run `build_plan.py` — it refits period+phase to the peaks inside the
section and snaps the anchor again. If the offset survives the refit, `sigma` is
large (rubato), so pick a section with clearer attacks or accept a looser
`--max-offset`.

If the median is near zero but `p90` is large, individual cuts land in
sustained notes; that is usually the arrangement, not a bug — the contact sheet
will show whether those shots should be longer.

`cut energy` is informational: it rises even when every cut is 50 ms late,
because a nearby attack still carries energy. `cut timing` is the gate.

### `loudness -23.0 LUFS is off target -14.0`

The source cannot reach the target without clipping (impulse-heavy, already
limited, or very quiet with peaks). Either accept it, lower `audio.lufs`, or
compress the source first:

```bash
ffmpeg -i in.wav -af acompressor=ratio=3:threshold=-18dB out.wav
```

`verify.py` compares against `plan.audio.lufs`, so a deliberate change to the
target must be made in the config, not by relaxing the check.

### `decode errors`

The file is damaged — almost always a truncated part or a killed ffmpeg. Delete
`out/` and re-render. Do not deliver a file that fails this check.

---

## Delivery

### The finished file disappears from the output folder

A cloud-sync client (OneDrive, iCloud Drive, Dropbox, …) is watching the
folder and relocating large files. Verify with `md5sum` before deleting the source
copy, and deliver from a directory the sync client is not watching.

### The file plays on desktop but not on the phone

`+faststart` is missing, or the profile is too high. The muxer sets
`-movflags +faststart`; check with `ffprobe -show_entries
format_tags` or by streaming it. Keep `yuv420p` (the renderer pins it).

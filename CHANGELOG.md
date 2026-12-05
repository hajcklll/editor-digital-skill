# Changelog

## 1.3.0

The skill is no longer only a beat-synced montage.

- **scripts/cut_clips.py** — assemble an edit from real footage, stills, or
  both. Each EDL item is trimmed in the filter graph (`trim` + `setpts`, so a
  retimed clip is not truncated), conformed to one size/fps/SAR/pixel format,
  encoded once, then concatenated with `-c copy`. Resumable, validated by
  duration + frame count, and muxed through the existing two-pass loudness path.
- **docs/clip-editing.md** — the footage process and taste: ingest and project
  layout, conform (VFR, rotation, HDR, audio drift), selects in three passes,
  the grammar of cuts (action, match, J/L, jump, smash, dissolve, whip, speed
  ramp, freeze), pacing and the retention curve for short-form, mixing stills
  with footage, vertical reframing, sound design, titles, QC, templates.
- **SKILL.md** — renamed to `video-editing`; description covers footage,
  stills, beat sync, vlogs/reels/tutorials/trailers, and the failure modes the
  skill can fix. Part 1 now contrasts the filtergraph footage path with the
  frame-server stills path; Part 2 adds cut-on-action, short-form, J/L and
  vertical rules; Part 3 documents the EDL.
- **README.md** — restructured around the two paths (footage / stills), in
  English and Chinese, with a footage quick start, both pipeline diagrams and
  the new document index.
- **tools/selftest.sh** — cuts a synthetic footage EDL (two clips at different
  sizes/fps + a still + a speed change) and asserts duration, frame count,
  streams and clean decode, alongside the existing stills demo.
- **CONTRIBUTING.md** — the rules that keep the repo reviewable: Python 3.9
  stdlib + Pillow only, validate by duration and frame count, an asset and
  privacy policy (no third-party media, brand names, personal paths or tokens),
  and the one command a PR has to pass. Plus issue forms, a PR checklist,
  Dependabot for the Actions used in CI, and README status badges.
- Cross-links from aesthetics, workflow, agents and the ffmpeg method docs.

## 1.2.1

- CI runs on `ubuntu-24.04` (the 26.04 image no longer ships Python 3.9), and
  the clone commands use the real repository URL.

## 1.2.0

- Bilingual README, `.gitattributes`, clean public git history, and no personal
  paths or third-party titles in the tree.

## 1.1.0

- **docs/python-ffmpeg.md** — the method: choosing between a filtergraph, a
  frame server and a hybrid; the raw-RGB pipe to x264; the Pillow toolkit that
  matters; encode settings and what they cost; parallelism and resume; the
  failure table.
- **docs/recipes.md** — ffmpeg cookbook with the trap each command avoids
  (attach before/after `-i`, two-pass loudnorm, concat demuxer, xfade,
  zoompan's integer-pixel jitter, contact sheets, QC scans, delivery flags).
- **docs/aesthetics.md** — pacing by information density, cutting one frame
  early, contrast between cuts, composition for screenshots, colour restraint,
  loudness, the tells of an amateur edit, a self-critique routine.
- **tools/beat_report.py** — ASCII loudness/onset map with beat ticks and
  per-bar energy, for choosing a section without plotting libraries.
- `SKILL.md` restructured as method → taste → reference implementation.

## 1.0.0

First public release: the pipeline used for two shipped 1080p montages
(a 45 s game-capture edit and a 46.7 s chorus cut at the same tempo).

### Pipeline

- `analyze_audio.py` — high-passed frame energy → log flux → autocorrelation →
  parabolic + transient-refined phase. Reports `bpm`, `period`, `phase`,
  `sigma`, and a grid-alignment ratio.
- `build_plan.py` — config + analysis → `plan.json`. Beat-anchored first cut,
  audio in-point derived from the anchor, integer beats per shot, one rounding
  of the frame count.
- `render.py` — Pillow frame loop piped to x264, parallel chunks, duration-based
  resume, concat via the demuxer with absolute paths.
- `intro_terminal.py` — data-driven fake shell intro with typed command, log
  stream, progress bar, launch banner, accelerating push, flash into the cut.
- `mux_video.py` — two-pass linear `loudnorm`, fades inside the measurement,
  `+faststart`, metadata.
- `verify.py` — stream/duration/frame/decode checks, measured cut-to-onset
  ratio, loudness, optional contact sheet.

### Fixes carried over from the first edits

- Beat phase was refined from plateau argmax peaks, biasing every cut a few ms
  early; peaks now use the energy-weighted centroid of the onset bump.
- `phase_score` stepped in seconds while indexing frames, making the coarse
  phase search meaningless; it now works entirely in frames.
- Pillow ≥ 11 rejects `LANCZOS` in `Image.transform` (the renderer showed
  `ValueError: Image.Resampling.LANCZOS cannot be used`); the dolly path pins
  `BICUBIC`.
- Concat lists were written with paths that had the output directory joined
  twice; parts are now absolute.
- A cancelled render left a truncated part that `os.path.exists` accepted;
  resume now validates duration.
- The demo's click track was too impulsive to reach the loudness target, which
  made the self test fail for a reason unrelated to the montage; the fixture
  now includes a harmonic pad.

### Beat grid

- `build_plan.py` refits period and phase to the peaks **inside the excerpt**
  (weighted least squares, iterated beat assignment). A tempo averaged over a
  whole track drifts ~50 ms across a 47 s chorus; the local fit brings the
  measured median cut-to-transient error to −1 ms on the real montage.
- `verify.py` gates on **cut timing** (median/p90 distance from the nearest
  transient) instead of the onset-energy ratio, which stays high even when
  every cut is 50 ms late. Measured on the shipped piano edit: −1 ms median,
  +17 ms p90, 51/55 cuts on a transient.
- `analyze_audio.py` reports the phase on the transcript's own frame grid and
  refines it parabolically before the peak pass.

### Motion

- Exponential zoom interpolation (`z = z0·(z1/z0)^p`) so the dolly runs at a
  constant perceived speed instead of decelerating.
- Per-shot jitter so consecutive shots do not pulse identically.
- Intro push accelerating into the first cut.

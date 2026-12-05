# Theory: what the numbers are doing

Short maths for each stage, enough to debug it when the defaults do not fit.
Sections 1–5 are about music and the beat grid (stills path); sections 6–10
apply to any edit. For conforming footage (VFR, HDR, retiming) see
[clip-editing.md](clip-editing.md).

---

## 1. Onset detection

Decoded to mono 22050 Hz, 20 ms hop (441 samples), 50 frames/s.

**High-pass by first difference.** For sample `v` and its predecessor `p`,
`d = v - p`. Frame energy of the differences is a crude but very effective
one-pole high-pass: it isolates note attacks and suppresses bass rumble, which
is what dominates the low band of most tracks. A plain RMS envelope would be
dominated by the kick and the bass line and would report the *loudness*, not
the *rhythm*.

```
env[i] = sqrt( mean(d^2 over frame i) )
```

**Log flux.** Onset strength is the positive change in log energy:

```
le[i] = log(1 + k·env[i]),  k = 40
on[i] = max(0, le[i] - le[i-1])
```

The log makes the detector amplitude-invariant (a quiet passage still registers
attacks), and the half-wave rectification removes decays. A 3-frame box blur
keeps attacks and removes single-sample noise.

**Latency.** `on[i]` measures the rise *into* frame `i`, so a transient inside
frame `i` produces a bump centred near `i + 0.5` frames. Peak times are
therefore reported as `(centroid + 0.5) / 50`. Getting this wrong by half a
frame is only 10 ms, but it is 10 ms on *every* cut.

---

## 2. Tempo

Autocorrelation of the onset curve, searched between `60/max_bpm` and
`60/min_bpm`:

```
R(lag) = mean over j of on[j]·on[j+lag]
```

Normalising by the number of terms makes long lags comparable to short ones.
The peak lag is refined by fitting a parabola to the three samples around it,
which gives sub-frame period resolution.

Limits worth knowing:

- Autocorrelation finds the *strongest* periodicity, which can be the
  half-note or the bar rather than the beat. If the result is ~2× or ~0.5× what
  you tap, it is not wrong, just a different metrical level — choose the level
  that matches the editing pulse with `--bpm`.
- Tracks with a tempo change inside the analysis window will fail here. Analyse
  only the section you are using (trim it first with ffmpeg).

---

## 3. Phase

Given the period, find the offset `φ` that maximises the mean onset sampled at
`φ + k·period`:

```
S(φ) = mean_k  on[φ + k·period]        (linear interpolation)
```

Searched on a grid of `8·period` steps (in frames), then refined with one
parabolic step — the onset curve is smooth around each attack, so the maximum
is interpolatable. Without the parabola the phase is quantised to 20 ms.

Then two refinement passes: for every detected peak, the residual
`t - (φ + round((t-φ)/period)·period)` is averaged, weighted by peak strength,
keeping only residuals within 12 % of a bar. This locks onto the *actual*
transients rather than the idealised grid, and produces `sigma`, the scatter of
real onsets around the grid — the honest measure of how "square" the track is.

Sign conventions: `phase` is the absolute time in seconds of a beat, reduced to
`[0, period)`. Beat `k` is at `phase + k·period`.

---

## 4. A local grid for the section you use

The tempo estimate above is an average over the whole file. Real performances
drift: on the shipped piano track, a 0.13 % period error (0.6475 vs 0.6483 s)
accumulates to **50 ms of drift across the 47 s chorus** — half a frame at the
start, four frames at the end.

So `build_plan.py` refits period and phase to the peaks that actually occur
inside the excerpt, by weighted least squares:

```
k_i   = round((t_i - phase) / period)        // beat index of peak i
minimise  Σ w_i · (t_i - phase - k_i·period)²
```

which has the closed form of a weighted linear regression of `t` on `k`
(iterated twice so the `k_i` assignment settles). The fit is rejected if it
needs fewer than 6 peaks, spans fewer than 6 beats, or moves the period by more
than 3 %.

This matters because it changes the error model: with the global grid the cuts
drift monotonically; with the local fit the residuals are zero-mean, so the
median cut-to-onset time lands near 0 ms (measured: −1 ms on the real montage,
−11 ms on a click track, limited by the 20 ms onset quantisation).

## 5. Snapping the edit to the grid

The user gives the music time of the **first cut** (`anchor`). It is snapped:

```
k = round((anchor - phase) / period)
anchor' = phase + k·period
```

Everything downstream is an integer number of periods:

```
shot_i start = anchor' + (Σ_{j<i} beats_j)·period
shot_i end   = start + beats_i·period
```

so cut times are exact multiples of the grid by construction, and no rounding
accumulates. The single rounding happens at the end, on the total:

```
frames = round(total_seconds · fps)
duration = frames / fps
```

The last shot is stretched/shrunk by at most half a frame to meet `duration`.

The music in-point is *derived*, not supplied:

```
audio.start = anchor' - intro_duration
```

This is the single most important design choice in the pipeline: it makes
picture/sound drift structurally impossible, instead of a value the user has to
get right.

---

## 6. Why exponential zoom

Apparent size on screen is proportional to the crop size `1/z`. A linear ramp
`z = z0 + (z1-z0)·p` makes the *crop shrink* by a constant amount per frame,
which means the relative rate of change `dz/z` starts high and falls: the move
looks fast, then stalls. It reads as "dolly in, then slide to a stop".

Exponential interpolation keeps `dz/z` per unit time constant:

```
z(p) = z0 · (z1/z0)^p
```

which is a camera moving at constant speed in a straight line. Equivalently,
the apparent scale is `exp(linear)`, i.e. the perceived speed is uniform.

The same reasoning is why the intro uses `z = 1 + base·u²` while drifting and
then adds `rush·v²` over its last 20 %: quadratic acceleration into the cut
gives the flash momentum instead of arriving at constant speed.

Practical bounds: apparent displacement per second is `ln(z1/z0)/duration`.

| Range over | Feel |
| --- | --- |
| < 5 % | frozen — the push is lost |
| 8–15 % per beat | the signature "continuous push" |
| > 20 % per beat | lurch / motion sickness, and visible resampling softness |

Resampling is BICUBIC. Every shot magnifies a crop, and Pillow's `transform`
does not accept LANCZOS (Pillow ≥ 11 raises `ValueError`); BICUBIC is the
correct filter for magnification anyway.

---

## 7. Effects as decaying envelopes

All effects are expressed as a function of `dt`, time since the cut, so they
are frame-rate independent and never need keyframes:

| Effect | Envelope | Peak |
| --- | --- | --- |
| `flash` | `a = 0.72·exp(-9·dt)` | white blend |
| `punch` | `z *= 1 + 0.032·exp(-14·dt)` | extra zoom |
| `shake` | `amp = 0.013·w·exp(-11·dt)`, sin/cos at 78/61 rad/s | crop jitter |
| `whip` | `0.55·(1 - dt/0.16)` | blend with a 10 % zoom-blurred copy |
| `rgb` | `d = 9·exp(-12·dt)` px | R/B offset |
| `leak` | `0.5·sin(π·dt/0.6)` | screen-blended warm sweep |
| `ghost` | `0.26` constant | blend with previous frame |

`ghost` is the only one that needs state (the previous frame); everything else
is a pure function of `dt`, which is why chunks can render in parallel
processes without coordination.

Vignette and leak images are precomputed once per (size, strength) and cached;
the per-frame cost is a multiply and a screen blend.

---

## 8. Encoding

- **crf 15, preset medium.** At 1080p30 with constant zoom motion this lands
  around 12–13 Mbps for a stills montage — 74 MB for 46.7 s. Zoom always
  changes every pixel, so it is more expensive than a static edit at the same
  crf; 17–18 is a reasonable delivery alternative, 20+ for drafts.
- **`-g fps*2`** (2 s GOP) keeps seeking responsive and is friendly to
  streaming.
- **`yuv420p`** for universal playback (phones, browsers, editors).
- **`+faststart`** moves the moov atom to the front so the file starts playing
  before it is fully downloaded.
- Parts are written as `libx264` MP4s and concatenated with the concat demuxer
  (`-c copy`); same codec, same parameters, so no re-encode and no generation
  loss.

---

## 9. Loudness

`loudnorm` is an EBU R128 implementation (K-weighting, 400 ms gating blocks,
absolute gate −70 LUFS, relative gate −10 LU below the ungated mean).

Two passes:

1. **Measure** the exact excerpt: integrated loudness, LRA, true peak, threshold.
2. **Apply** with `linear=true` and the measured values, which computes a single
   gain and applies it to the whole excerpt.

One-pass `loudnorm` in dynamic mode rides the gain per block; on beat-heavy
music that audibly pumps the kick against the pad. Linear mode cannot pump
because there is only one gain — but it also cannot reach the target if the
true-peak ceiling forbids it (impulse-only content, already-limited masters).
That is a property of the source, not a bug: `verify.py` reports the achieved
value so you can decide to lower the target or accept.

Fades are applied **before** the loudnorm filter so they are included in the
measurement.

---

## 10. Why the verifier is the deliverable

The pipeline's output is a claim ("these cuts are on the beat"). The verifier
tests the claim on the **encoded file**, not on the plan:

- decodes the shipped audio,
- recomputes onsets and peaks with the same detector,
- for every planned cut, finds the nearest transient and records the signed
  error,
- gates on the median and 90th-percentile error, and on how many cuts have any
  transient within 90 ms.

Measured on the shipped piano montage: **−1 ms median, +17 ms p90, 51/55 cuts
on a transient** — i.e. the edit is on the beat within one frame, which is the
same claim a human reviewer would make by ear.

The onset-energy ratio is still printed, but it is *not* a gate: it stays high
even when every cut is 50 ms late, because a nearby attack still carries
energy. Timing cannot be faked that way.

That is the whole point of shipping `verify.py` with the renderer: it turns a
subjective judgement into a pass/fail gate.

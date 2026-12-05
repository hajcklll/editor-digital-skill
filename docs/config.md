# Configuration reference

`build_plan.py` takes one JSON file. Relative paths are resolved against the
**config file's directory** (not the current working directory), so a config
plus an `assets/` folder is a self-contained project you can move anywhere.

Unknown keys are ignored; unknown `fx` names and missing images are fatal.

```jsonc
{
  "name": "my-montage",
  "image_dir": "stills",
  "video":   { ... },
  "audio":   { ... },
  "timeline":{ ... },
  "motion":  { ... },
  "style":   { ... },
  "meta":    { ... },
  "shots":   [ ... ]
}
```

---

## `name`

String. Written into `plan.json` as `name`. Default `"video-editing"`. Cosmetic.

---

## `image_dir`

Directory that `shots[].image` is resolved against. Default `"."` (the config's
own directory). Absolute paths in `shots[].image` bypass it.

---

## `video`

| Key | Default | Notes |
| --- | --- | --- |
| `width` | `1920` | even numbers only (H.264 4:2:0) |
| `height` | `1080` | |
| `fps` | `30` | integer; the whole timeline is quantised to it |
| `crf` | `15` | 15 = delivery for high-motion dolly; 17–18 for lighter files; 20+ for drafts |
| `preset` | `"medium"` | x264 preset; `"veryfast"` for tests |

Frame count is `round(total_seconds * fps)` — rounded **once**, after the last
shot, so the audio and video end on the same frame.

---

## `audio`

| Key | Default | Notes |
| --- | --- | --- |
| `source` | **required** | path to the song (any format ffmpeg reads) |
| `start` | derived | music in-point in seconds. **Omit it and let `timeline.anchor` decide** — if both are present and disagree by > 50 ms the planner warns and uses the anchor |
| `fade_in` | `0` | seconds of audio fade-in, from the start of the excerpt |
| `fade_out` | `timeline.fade_out` | seconds of audio fade-out, ending with the picture |
| `lufs` | `-14.0` | integrated loudness target |
| `tp` | `-1.5` | true-peak ceiling |
| `bitrate` | `"256k"` | AAC bitrate |

The excerpt length is the video length, so `audio.start + duration` must fit
inside the track; the planner refuses otherwise instead of producing a short
soundtrack.

Typical targets: `-14 LUFS` for YouTube/Bilibili/phone playback, `-16` for
podcast-ish, `-23` for broadcast (EBU R128).

---

## `timeline`

| Key | Default | Notes |
| --- | --- | --- |
| `anchor` | — | **music time in seconds of the first cut.** Snapped to the nearest beat. Exactly one of `anchor` / `audio.start` is required |
| `intro` | none | terminal intro object, see below |
| `fade_in` | `0` with intro, `0.6` without | video fade from black |
| `fade_out` | `0` | video fade to black; also the default audio fade-out |

### How the in-point is solved

With an intro of length `D` and beat grid `phase + k·period`:

```
anchor'  = phase + round((anchor - phase) / period) · period   // snapped
audio.start = anchor' - D                                       // music for frame 0
```

so cut #1 happens on `anchor'`, exactly on a beat, whatever `D` is. Without an
intro the first shot starts at 0 and `anchor == audio.start`.

Because a tempo averaged over a whole track drifts (0.13 % of period is 50 ms
across a 47 s chorus), the planner then **refits period and phase to the peaks
inside the excerpt** and re-snaps the anchor. `plan.json` stores both:

```jsonc
"beat": {
  "bpm": 92.47, "period": 0.648884, "phase": -0.1597, "anchor": 236.032,
  "period_global": 0.647456, "phase_global": 0.3198   // from analysis.json
}
```

`period`/`phase` are the local ones used for every cut.

### `timeline.intro`

```jsonc
"intro": {
  "type": "terminal",
  "duration": 6.5,
  "spec": { ... }
}
```

A fake shell that types a command, streams log lines, fills a progress bar,
prints a launch banner, then flashes white into the first shot.

`sched` and every other timing is a **fraction of `duration`**, so the same spec
works for a 2 s sting or a 12 s cold open.

| Spec key | Default | Notes |
| --- | --- | --- |
| `title` | `"project — shell"` | window title, top-left |
| `badge` | `"1920×1080 · 80×24"` | top-right, set `""` to hide |
| `prompt` | `"~/project $ "` | |
| `command` | `"./launch --scene demo --quality high"` | typed character by character |
| `subtitle` | resolved-libs line | printed once typing ends; `""` to skip |
| `logs` | 10 lines | `["LEVEL", "text"]` or `["LEVEL", "text", at_fraction]`; the text `__BAR__` becomes a progress bar |
| `sched` | see below | `type_start`, `type_end`, `log_start`, `log_end`, `launch`, `flash`, `fade_in` (fractions) |
| `bar_label` | `"Loading assets"` | |
| `bar_width` | `34` | characters |
| `bar_frac` | `0.115` | fraction of the intro the bar takes |
| `launch_text` | `"Launching scene 01"` | |
| `push` | `{base:0.03, rush:0.115, rush_span:0.20}` | slow drift, then a rush into the flash |
| `colors` | dark blue-grey palette | `bg`, `fg`, `green`, `dim`, `cyan`, `yellow` |
| `font` | auto-detected | path to a monospace TTF |

`flash` must be **on or just before** the first beat: the white frame is the
last frame of the intro, and the first shot's own `flash` carries the light
into the picture.

---

## `motion`

| Key | Default | Notes |
| --- | --- | --- |
| `mode` | `"push"` | `"push"` (dolly in), `"pull"` (start tight, recede), `"none"` (locked-off) |
| `push` | `{"1":[1.030,1.135],"2":[1.030,1.175],"3":[1.035,1.165]}` | `z0 → z1` per beat count |
| `jitter` | `true` | ±0.3–0.4 % deterministic variation so shots don't pulse identically |

Zoom is applied **exponentially** over the shot:

```
z(p) = z0 · (z1/z0)^p        p = elapsed / duration  in [0, 1]
```

Shot-level overrides:

| Key | Default | Notes |
| --- | --- | --- |
| `zoom` | from the table | `[z0, z1]`, explicit |
| `focus` | `[0.5, 0.5]` | crop centre, normalised; `[0.3, 0.4]` keeps a subject left of centre in frame |
| `pan` | `[0, 0]` | added to `focus` by the end of the shot, normalised; combined with the zoom it becomes an arc |

`pan` is in *normalised image* units, so `[0.06, 0]` drifts 6 % of the width
over the shot, independent of resolution.

---

## `style`

Rendering constants; the defaults are the shipped look.

| Key | Default | Effect |
| --- | --- | --- |
| `lut` | `true` | per-channel S-curve: slight lift, warm highlights, cooler shadows |
| `vignette` | `0.34` | corner darkening strength |
| `vignette_start` | `0.32` | normalised radius where darkening begins |
| `sharpen` | `55` | unsharp percent (radius 1.5, threshold 2) |
| `saturation` | `1.05` | after the LUT |
| `flash` | `0.72` | white flash peak opacity |
| `shake` | `0.013` | shake amplitude as a fraction of width |
| `rgb` | `9` | channel-split distance in px |
| `ghost` | `0.26` | blend with the previous frame |
| `leak` | `0.50` | light-leak peak opacity |
| `punch` | `0.032` | extra zoom kick at cut accents |

Set `"lut": false, "vignette": 0, "sharpen": 0` for a neutral, un-graded
look — useful when the source is already graded.

---

## `meta`

Written into the MP4 container.

```json
"meta": {"title": "My Montage", "artist": "Your Artist"}
```

---

## `shots`

An ordered list; order is the cut order.

```jsonc
{"image": "01.png", "beats": 2, "fx": ["flash", "punch"],
 "name": "sunrise", "focus": [0.5, 0.45], "pan": [0.04, 0], "zoom": [1.03, 1.18]}
```

| Key | Default | Notes |
| --- | --- | --- |
| `image` | **required** | resolved against `image_dir` |
| `beats` | `1` | integer ≥ 1 |
| `fx` | `[]` | subset of `flash`, `whip`, `shake`, `ghost`, `leak`, `rgb`, `punch` |
| `name` | file name | shown in the planner report and the contact sheet |
| `focus` | `[0.5, 0.5]` | see `motion` |
| `pan` | `[0, 0]` | see `motion` |
| `zoom` | table | see `motion` |

### Effects

| Name | Duration | What it does | Use for |
| --- | --- | --- | --- |
| `flash` | ~0.34 s decay | white blend from the cut | drop, downbeat, reveal |
| `punch` | ~0.2 s | +3.2 % zoom decaying at 14/s | accents; **also applied by `flash`** |
| `whip` | 0.16 s | zoom-blur crossfade into the shot | fast lateral moves between related shots |
| `shake` | 0.5 s | decaying jitter of the crop centre | impact, climax |
| `ghost` | whole shot | 26 % blend with the previous frame | one shot inside a run of similar frames |
| `leak` | 0.6 s | warm light sweep from alternating edges | new location, time passing |
| `rgb` | 0.3 s | R/B channel split, fading | glitch beat, "signal" |

`flash` implies `punch`. Everything else stacks, but a cut should normally have
exactly **one** primary effect.

---

## Complete example

See [`examples/config.demo.json`](../examples/config.demo.json) for a runnable
6-shot demo (1.5 s terminal intro, 120 BPM click track, all six effect types).

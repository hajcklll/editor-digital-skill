# Editorial workflow

The scripts are mechanical; this document is the part that decides whether the
result is good. It is distilled from two real edits (a 45 s game-capture
montage and a 46.7 s chorus cut) and the mistakes made along the way.

This document is the stills/beat-sync path. For material that already moves —
selects, cut-on-action, J/L cuts, speed ramps, vertical reframing, mixing
footage with photos — read [clip-editing.md](clip-editing.md). The structural
rules here (energy curve, shot length, contrast, one grade) apply to both.

---

## 0. Ask three questions first

1. **What is the edit for?** A 15 s vertical teaser and a 45 s 1080p montage
   need different pacing, framing, and loudness.
2. **What is the music, and which part of it?** A chorus edit wants the 30–60 s
   where the arrangement is fullest.
3. **How many usable stills are there?** You need roughly **one still per
   beat** of the chosen section, plus a few spares. 40 usable stills → ~25 s of
   1–2 beat cutting, not 60 s.

If any answer is "I don't know yet", the pipeline can still run — but expect to
re-cut after the first contact sheet.

---

## 1. Choose the section by listening, cut by numbers

Pick the section that has:

- a **clear downbeat** you can point at (the edit starts there),
- audible transients for at least the first two bars (the verifier needs them),
- no tempo change or rubato, unless you are happy nudging cuts by hand.

Then run `analyze_audio.py` and look at three numbers: `bpm`, `phase`, `sigma`.

- `sigma < 25 ms`: the grid is real, trust it.
- `sigma > 60 ms`: rubato or heavy reverb tails. Snap to the grid anyway, but
  expect the verifier's cut-sync ratio to be lower; check the contact sheet and
  the waveform by ear.
- `bpm` roughly double what you tap: that is a subdivision, not the pulse. Use
  `--bpm` with the value you tap.

The planner refits the grid to the peaks inside your section before placing
cuts (see [theory.md](theory.md#4-a-local-grid-for-the-section-you-use)), so a
whole-track analysis is fine as input — you do not have to cut the song up
first. A section with clear attacks still gives a better fit than a legato one.

**Lesson from the real edits:** at 92.67 BPM one beat is 0.648 s. A *bar* is
2.59 s, which is far too slow for stills in a chorus — shoot for 1–2 beats per
shot and use the bar only for structure (change of location, end of phrase).

---

## 2. Build the shot list before touching the config

Lay the stills out in the order they will play and write, next to each one, how
many beats it gets. Three passes:

1. **Structure pass.** Mark the musical landmarks in the section: intro/drop,
   phrase ends, the build, the last hit. Each landmark gets a shot with 2–4
   beats and a distinct effect.
2. **Filling pass.** Assign the remaining stills to the gaps, alternating 1 and
   2 beats. Never place more than 3–4 one-beat shots consecutively.
3. **Trim pass.** Drop shots until the total equals the section length exactly.
   It is normal to discard 30 % of the stills.

Write the result as `beats` in the config — not as seconds. You then have one
place where pacing lives, and re-timing the whole edit is a one-character edit.

### Framing

- `focus` is the crop centre, normalised. Screenshots often have a HUD or logo
  at an edge: shift `focus` toward the subject so the push does not reveal UI.
- Truly bad frames exist. **Replace the opener if it has UI chrome** — the
  first frame is the thumbnail, and a waypoint marker in the corner reads as a
  mistake. In the second shipped edit the opener was swapped for a clean
  village shot for exactly this reason.
- Mixed portrait/landscape: the crop is centred to the target aspect, so
  portrait screenshots lose their top and bottom. Check those shots with
  `focus` before rendering.

---

## 3. Pacing

| Beats | @120 BPM | @92.67 BPM | Feels like |
| --- | --- | --- | --- |
| 1 | 0.50 s | 0.65 s | a hit; only works as an accent |
| 2 | 1.00 s | 1.30 s | the default body of a chorus edit |
| 3 | 1.50 s | 1.94 s | a breath; use at phrase ends |
| 4 | 2.00 s | 2.59 s | a held shot; needs a real move (long push or pan) |
| 8 | 4.00 s | 5.19 s | only for a deliberate "let it breathe" moment |

Rules that held up in both edits:

- **Never** open with a 1-beat shot. The first shot gets 2–3 beats so the
  viewer can parse the world before the cutting starts.
- The **first cut after the intro** should be on the strongest transient in the
  section (usually the drop) and carry `flash`.
- Alternate 1 and 2 beats in the body. Constant 2s are calm but flat; constant
  1s are a strobe.
- The last shot gets 2–3 beats *and* the `fade_out`; ending on a 1-beat cut
  feels like a mistake.
- 45 s at 1–2 beats → **45–60 shots**. If you have 30, the edit is too slow;
  if you have 90, you are strobing.

---

## 4. The continuous push

The signature of this pipeline: **no shot is static**, and every shot moves in
the same direction (into the screen), so the edit reads as one dolly through the
material rather than a sequence of pictures.

- Use `motion.mode: "push"` and leave the table alone unless you have a reason.
- Per-shot zoom range of **8–15 %** is the sweet spot. Above 20 % per beat the
  frame lurches; below 5 % it looks frozen and the push is lost.
- Keep `jitter` on. Identical zoom rates on consecutive shots create a visible
  pulse at every cut.
- When the zoom reveals an unwanted element (HUD, watermark), move `focus` or
  pull `zoom` down — do not zoom out on a push edit.
- Reserve `pull` for a single shot, if at all: one receding shot in a pushing
  edit is a deliberate "step back" beat.

The intro pushes too (`intro.spec.push`), accelerating in the last ~20 % so the
flash arrives with momentum. Without this the intro feels like a separate video.

---

## 5. Effects: contrast, not decoration

One primary effect per cut, `punch` on accents, **nothing** on the quiet shots.
An edit where every cut flashes has no dynamics left.

| Musical moment | Effect |
| --- | --- |
| the drop / first hit | `flash` (+ `punch` implied) |
| fast pans between adjacent frames of the same scene | `whip` |
| a new location or time of day | `leak` |
| a run of similar shots (e.g. many village frames) | `ghost` on one of them |
| the climax | `shake` (+ `punch`), or `rgb` for a glitch beat |
| quiet bars, held shots | none — let the push carry it |

Sequencing that works: `flash → 2 quiet → whip → 3 quiet → leak → ghost →
flash+shake → fade`. Note the gaps: effects land harder with silence between
them.

**Skipped on purpose:** title cards and black dips mid-edit (they kill the
continuous push and clash with the snapshot aesthetic), and stacked
flash+shake+rgb on a single cut (reads as a rendering error, not style).

---

## 6. The terminal intro

A 4–7 s fake shell that types a launch command, streams log lines, fills a
progress bar, then flashes into the first shot.

- **Length:** 4–7 s, and never more than ~15 % of the runtime. At 46.7 s the
  shipped intro is 6.5 s (14 %).
- **Log density:** 8–12 lines. Fewer than 6 over 6 s leaves visible emptiness
  below the command.
- **The flash must land on the first beat.** Set `sched.flash` so the white
  frame is the last frame before `duration`, and make `duration` exactly
  `anchor - audio.start`. The planner does this if you give `anchor`.
- Make the content specific: real mod names, real shader versions, a plausible
  "Done (6.421s)!" line. Generic output looks like a placeholder.
- Keep the intro's palette far from the first shot's — the flash is more
  dramatic coming out of near-black.

---

## 7. Audio

- Two-pass, **linear** loudness. −14 LUFS for social platforms; −23 for
  broadcast.
- Fade in 0.5–1.0 s and fade out 2–3 s of **audio**, matched by a video
  `fade_out` of the same length. An abrupt audio cut is the most common
  amateur tell.
- Cut the excerpt at zero-ish crossings where possible; the fades hide the rest.
- Never normalise before the excerpt render — the muxer measures the exact
  excerpt that ships.

---

## 8. Review like a viewer, then like an engineer

1. **Watch once at 1× with sound, without pausing.** Note every moment you
   notice the machinery (a cut that does not land, a shot you cannot read in
   time).
2. **Look at the contact sheet** (`verify.py --sheet`). It exposes repeated
   frames, clipped subjects, and HUD leftovers far better than playback.
3. **Scrub the cut points** at 0.25× — every cut should coincide with a
   transient you can hear.
4. Only then run `verify.py` and check the numbers.

Numbers catch drift, wrong duration, and loudness. They cannot catch a boring
shot list. Both passes are needed.

---

## 9. Delivery

- Name the file for its content and version: `my-montage_chorus_v2.mp4`.
- Keep `plan.json` beside it: a re-render with a new grade or a different zoom
  table is a one-minute job, and the file is the record of what was cut where.
- `+faststart` is set by the muxer; verify by streaming the file over the web
  before uploading.
- If a cloud sync client is watching the output folder, expect it to **move**
  finished files out from under you. Hash the output (`md5sum` / `shasum`)
  before deleting your source copy or your working directory.

---

## Typical timelines

| Task | Wall clock |
| --- | --- |
| analysis + plan | seconds |
| 47 s / 1080p render, 4 workers, 8 cores | ~2.5 min |
| 47 s / 1080p mux + verify | ~30 s |
| re-render after a `zoom` change | full render (all parts invalidated) |
| re-render after a `style` change | full render |
| change only `meta` / `lufs` | mux only, seconds |

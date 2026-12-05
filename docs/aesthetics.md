# Aesthetics: what makes the edit good

The method produces a file. This document is about the 40 decisions that make
it worth watching. Numbers are included where taste can be made measurable.

It is written for an edit built from **stills**. For footage — trims, coverage,
cut-on-action, J/L cuts, speed ramps, vertical reframing, and mixing clips with
photos — read [clip-editing.md](clip-editing.md), which is the companion for
material that already moves. The structural rules below (hook → build → peak →
release, contrast, one grade) apply to both.

---

## 1. Start from the energy curve, not from the shots

An edit is a shape. Sketch it before you look at a single photo:

```
energy
  ^            .-'''-.
  |          .'       '.
  |        .'           '.
  |   .-''''              '--.
  | .'                       '--.
  +-------------------------------→ time
    hook      build    peak    release
    0–3 s     ⅓       ⅔       end
```

- **Hook (first 3 s).** The viewer decides here. Best single frame, strongest
  transient, or the intro's flash. Never a slow fade-in from black on a static
  shot.
- **Build.** Introduce the world in an order that makes sense: outside → inside,
  wide → detail, day → night. The sequence should feel like travel, not a bag
  of photos.
- **Peak.** The fullest arrangement of the music meets the fastest cutting and
  the strongest effect. Exactly one peak.
- **Release.** Two or three longer shots, the fade. Ending on a 1-beat cut
  feels like the file got truncated.

If you cannot draw this curve for a track, you do not know the track well
enough to cut it.

---

## 2. Shot length is a function of information, not of the beat

The beat tells you *where* cuts go. It does not tell you *how long* a shot
should be. Two things govern that:

1. **Can it be read?** A still with one subject reads in ~0.4 s. A busy
   screenshot with text needs ~0.8 s. A wide landscape with a small subject
   needs ~1.0 s. Below that, the viewer sees a flash of colour, not a picture.
2. **Does repetition hurt?** Shots of the same place in a row should get
   *shorter*, not equal — the viewer already parsed the location.

Practical translation, at 90–120 BPM:

| Shot type | Minimum | Comfortable |
| --- | --- | --- |
| single subject, strong contrast | 0.4 s (1 beat) | 0.6–0.9 s |
| detailed scene / UI text | 0.7 s | 1.0–1.3 s |
| wide establishing | 0.9 s | 1.3–2.0 s |
| last shot | 1.5 s | 2–3 s |

A 45 s edit with stills lands at **45–60 shots**. Under ~30 the edit is too
slow for a chorus; over ~90 and stills become a strobe with no image left.

---

## 3. Cut *on* the attack, and slightly early

Perception is asymmetric: a picture that arrives a frame or two **before** the
sound is heard feels tight; a picture that arrives after the sound feels late.
So aim for the cut to land on the attack, and when in doubt, **one frame
(33 ms) early** — never later.

- Cut on the **onset** of the note (the attack), not on its peak or decay. The
  onset is what the ear uses to locate the beat.
- The downbeat of a bar is a structural cut (new location, new direction). The
  beats inside the bar are rhythm cuts (same world, next frame of it).
- Syncopated hits are free accents: use a 1-beat shot on an off-beat hit, then
  hold 2 beats. That is what makes an edit feel *musical* rather than metronomic.
- Do not cut on every beat of a slow track. At 70 BPM, a beat is 0.86 s and a
  still edit on quarter notes drags; cut on half-notes and use eighth-note
  accents.

---

## 4. Contrast is the whole trick

Every cut should change at least one axis, and adjacent shots should not
change all of them:

| Axis | Examples |
| --- | --- |
| scale | wide → close, close → wide |
| brightness | dark interior → bright sky |
| colour | warm sunset → cold night |
| motion | fast whip → still hold |
| subject | architecture → face |
| density | empty field → market crowd |

Two identical-looking shots in a row (same brightness, same scale, same
direction) read as one long shot with a glitch. The exception is deliberate:
three shots of the same corridor, each closer, reads as a move.

**Effects are contrast too.** A flash on every cut is the same as a flash on
none. In the shipped edits the rule was: one primary effect per cut, and long
stretches with none at all.

---

## 5. Composition for photographs you did not shoot

Screenshots and phone photos arrive badly framed. Fix them with the crop, not
with effects:

- **Crop out the interface.** HUDs, waypoint markers, watermarks, notification
  bars. A single UI element in a corner reads as a mistake and is the first
  thing a viewer notices. If the shot cannot be cleaned, drop the shot.
- **Keep the subject off-centre** where the composition allows; centre only
  when the subject is symmetric or the shot is a reveal.
- **Respect the horizon.** A tilted horizon in a still looks like an error,
  even though a tilted horizon in motion reads as energy.
- **Do not crop through text.** Half a word is worse than no word.
- **Check the thumbnail frame.** The first frame is what people see before
  pressing play — make sure it is a picture, not a logo.

Because the pipeline pushes in, the crop at `t = 0` is the widest and the crop
at the end is the tightest. Composition is therefore about the **end** frame:
whatever the zoom will centre on must still work when it fills the screen.

---

## 6. Motion: one direction, constant speed, no fighting

- **One direction per edit.** All push-ins, or all lateral drifts. Mixing
  directions per shot makes the montage feel like it is being shaken.
- **Constant perceived speed** means exponential zoom, not linear
  (`z = z0·(z1/z0)^p`). Linear zoom front-loads the movement and then appears
  to stall.
- **8–15 % per shot.** Above ~20 % in one beat the frame lurches; below 5 % the
  push is invisible and the shot looks static.
- **Never zoom and pan against each other** in a way that fights the subject;
  a slow drift plus a small push is an arc, not a fight.
- **Vary slightly.** Identical motion on consecutive shots pulses at every cut.

---

## 7. Colour: one look, restrained

- Pick **one** look and apply it to everything. Mismatched white balance
  between shots is the most common "amateur" tell after audio.
- A mild S-curve (lifted shadows, slightly warm highlights) plus a 5 %
  saturation bump is enough. More than that and skin, skies and UI colours
  break.
- **Protect the highlights.** Screenshots of bright skies clip easily; a
  highlight roll-off reads as "graded", a clipped white blob reads as "broken".
- Vignette ~0.3 at the corners: it focuses attention and hides edge
  imperfections. More looks like a filter.
- Match the grade to the music: piano/strings want restraint; electronic wants
  contrast and saturation.

---

## 8. Sound is half the edit

- **Loudness:** −14 LUFS integrated for social platforms, −16 for
  podcast-ish, −23 (EBU R128) for broadcast. True peak ≤ −1.5 dB.
- **Two-pass linear** normalisation. One-pass dynamic loudnorm pumps on
  beat-heavy music.
- **Fade in 0.5–1 s**, **fade out 2–3 s**, matched by the picture's fade. An
  abrupt audio stop is the loudest possible mistake.
- **End on a musical event**, not mid-phrase. If the excerpt ends on a held
  chord, let the picture hold with it.
- Do not add a whoosh/impact sample to every cut. If the music has transients,
  the cuts already have sound.

---

## 9. The intro and the ending

**Intro.** Justify its length: 4–7 s, never more than ~15 % of the runtime. It
must (a) set a world, (b) end on the first beat, (c) be skippable in the
viewer's mind — a boot log, a countdown, a single held frame with sound.

**Ending.** The last shot is the memory of the edit. Give it 2–3 beats, the
only real fade, and no effect. Cutting to black on a 1-beat hit is a technical
ending, not an emotional one.

---

## 10. Tells of an amateur edit

| Tell | Why it reads wrong | Fix |
| --- | --- | --- |
| cuts slightly after the beat | perception is asymmetric | cut on or 1 frame before the attack |
| identical shot lengths | no phrasing | alternate 1/2/3 beats |
| static frames in a "dynamic" edit | no motion cue | push every shot |
| effects on every cut | no contrast | one effect per cut, long clean runs |
| mismatched colour | two cameras / two grades | one LUT, one saturation |
| abrupt audio end | fade missing | 2–3 s audio + video fade |
| unnormalised audio | quiet on phones, loud on speakers | loudness target |
| letterboxed/portrait source in a 16:9 edit | no crop decision | crop to fill, choose the focus point |
| HUD/watermark in frame | no cleanup | replace or drop the shot |
| the same shot twice | re-use without intent | flag duplicates in the contact sheet |
| text overlay that duplicates the picture | redundancy | cut the text |

---

## 11. How to critique your own edit

1. **Mute it.** Watch silently: is the picture sequence still interesting? If
   not, the music is doing all the work.
2. **Listen with eyes closed.** Is the cut rhythm implied by the music alone?
3. **Watch at 0.25×** around every cut. Each cut should coincide with a
   visible attack, and no shot should be unreadable.
4. **Look at the contact sheet.** Repetition, clipped subjects, leftover UI and
   dead shots are obvious in a grid and invisible in playback.
5. **Watch it once on a phone screen.** That is where it will be seen; small
   text and subtle grades disappear.
6. **Wait a day, then watch again.** The first viewing is about your intent;
   the second is about the result.

---

## 12. Numbers worth memorising

| Thing | Value |
| --- | --- |
| cut lead vs transient | 0 to −33 ms (early, never late) |
| minimum readable still | 0.4 s |
| body shot length | 0.6–1.3 s |
| last shot | 2–3 s |
| push per shot | 8–15 % |
| shots in a 45 s stills edit | 45–60 |
| intro | 4–7 s, ≤ 15 % of runtime |
| loudness | −14 LUFS, TP −1.5 |
| audio/video fade out | 2–3 s |
| grade | S-curve, sat 1.05, vignette 0.3 |
| delivery encode | H.264 crf 15, yuv420p, faststart |

# Editing footage (and mixing footage with stills)

The beat-sync pipeline starts from stills. Most real work starts from
video: a phone roll, a screen recording, a game capture, a few drone shots,
plus a handful of photos. This document is the process and the taste for that
material — how to get from raw clips to a cut that reads.

It applies to any short video: a 15 s vertical hook, a 45 s montage, a 60 s
vlog, a tutorial, a product clip, a trailer. The cutting grammar is the same;
only the runtime and the aspect ratio change.

`cut_clips.py` is the runnable reference: an edit is a JSON list of trims, and
each item becomes an intermediate H.264 part, conformed and concatenated. See
[the EDL](#7-the-edl-is-the-edit) below. Everything in this document can also
be done by hand with the commands in [recipes.md](recipes.md).

---

## 1. What changes when the source is footage

| | Stills | Footage |
| --- | --- | --- |
| length | free — hold as long as it reads | fixed; you choose in/out points |
| motion | you invent it (dolly, pan) | already in the frame, plus camera shake |
| audio | none (music only) | often usable: ambience, voice, effects |
| coverage | one frame per shot | many takes per moment; selection is the work |
| consistency | one file, one size | mixed sizes, fps, rotation, colour, HDR |
| failure mode | looks static | looks *late*: the cut misses the action |

Two consequences drive the whole workflow:

1. **Selection is 70 % of the edit.** A still edit is limited by how many good
   images you have. A footage edit is limited by how well you can find the two
   seconds where the action peaks.
2. **The picture moves, so the cut must move with it.** Cut on action, not on
   an arbitrary clock. A cut two frames after the hand leaves the frame reads
   as a mistake; the same cut two frames *before* reads as intent.

If the footage has no usable movement or performance, no amount of effects
will save it. Drop the shot.

---

## 2. Ingest: one folder, one truth

Before opening any editor:

```
project/
  footage/             originals, never modified
    A001_0001.MP4
    phone_2026-05-01.mov
  stills/              photos, logos, screenshots
  audio/               music, voice-over, sfx
  select/              optional proxies or trimmed selects
  edit.json            the timeline (source of truth)
  build/               renders — disposable
```

Rules that prevent most later pain:

- **Never edit the originals.** Everything downstream writes into `build/`.
- **Do not rename to "final_final".** Use take numbers (`A001_0001`) and keep
  the mapping to the story in the EDL, not in filenames.
- **Hash the delivery** (`md5sum` / `shasum`) before deleting anything.
- **Keep the EDL in version control.** It is 2 KB of text; a project file is
  a binary you cannot diff.

### Log what you have, not what you remember

A one-line-per-clip selects log saves an hour of scrubbing:

| field | why |
| --- | --- |
| source, in, out | the cut itself |
| shot size (WS/MS/CU) | avoid cutting wide → wide |
| camera move (static/pan/push/handheld) | motion continuity |
| subject / action | what the shot is *for* |
| quality (keep/maybe/reject + reason) | reject soft, shaky, clipped |
| audio (clean / wind / noise / none) | whether it can carry sound |

Then sort by *story*, not by filename.

---

## 3. Conform before you cut

Mixed material is the normal case: a 4K drone clip, a 1080p phone clip at
29.97, a 720p screen recording at 60, a portrait clip with rotation metadata.
Conform everything to one target before assembling:

| Property | Target | ffmpeg |
| --- | --- | --- |
| resolution | 1920×1080 or 1080×1920 | `scale=W:H:force_original_aspect_ratio=increase,crop=W:H` |
| frame rate | 24 / 25 / 30 / 60, constant | `fps=30` (never `-c copy` across rates) |
| pixel format | `yuv420p` | `format=yuv420p` |
| sample aspect | square | `setsar=1` |
| rotation | baked in | ffmpeg autorotates by default; do not rotate twice |
| audio | 48 kHz stereo | `-ar 48000 -ac 2` |
| colour | BT.709 SDR for delivery | tone-map HDR, tag with `-colorspace bt709 ...` |

**VFR is the classic phone-footage trap.** A phone records variable frame rate;
`avg_frame_rate` and `r_frame_rate` disagree, and `-c copy` concatenation then
produces audio drift and stuttering. Always run footage through `fps=30` when
re-encoding, and check:

```bash
ffprobe -v error -select_streams v:0 \
  -show_entries stream=r_frame_rate,avg_frame_rate,time_base -of json in.mp4
```

**HDR:** if the clip is HLG/PQ (`color_transfer=arib-std-b67` or `smpte2084`),
convert deliberately instead of letting the grade clip:

```bash
-vf "zscale=t=linear:npl=100,tonemap=hable,zscale=t=bt709:m=bt709:r=tv,format=yuv420p"
```

**Audio drift:** resample once and anchor the first sample:
`-af "aresample=48000:async=1:first_pts=0"`. Drift across a 10-minute take is
usually a sample-rate mismatch, not a sync problem.

---

## 4. Selects: three passes, then stop

1. **Pass 1 — technical reject.** Delete (from the *selects*, not the disk)
   anything soft, badly exposed, shaken, or with the subject clipped. Be
   ruthless; a marginal shot costs attention twice.
2. **Pass 2 — action.** For each keeper, find the frame where the action starts
   and the frame where it resolves. Keep **handles**: 12–24 frames on each side
   so you can slip the cut later. Mark in/out.
3. **Pass 3 — sequence.** Lay the selects in story order and watch it muted.
   If the story does not read without sound, the selection is wrong.

Do not colour, stabilise, or add effects during selects. Those are per-shot
polish and they hide structural problems.

---

## 5. The grammar of cuts

Every cut is a claim: *these two shots belong together*. The type of cut is how
you make that claim.

| Cut | What it does | Use when | Trap |
| --- | --- | --- | --- |
| **hard cut** | instant change | default; 90 % of cuts | none — but it must land on action or a beat |
| **cut on action** | hides the edit inside movement | a hand, a turn, a door, a step continues across the cut | match the action's phase and screen direction |
| **match cut** | links two shots by shape/motion/idea | a round object → the moon; a fall → a drop | forced matches read as a student exercise |
| **J-cut** | next scene's audio starts before its picture | dialogue, ambience, a voice-over lead-in | audio must be *motivated*, not just early |
| **L-cut** | previous audio continues over the new picture | reaction shots, smooth scene changes | do not let a dead line linger |
| **jump cut** | same framing, time skipped | energy, confession, tutorial step | must be a visible jump; a 2-frame slip looks like a bug |
| **smash cut** | violent contrast (loud→quiet, fast→still) | a joke, a reveal, a hard stop | one per edit; twice is a gimmick |
| **cross-dissolve** | soft overlap | time passing, dream, montage | never on a beat cut — it reads as a mistake |
| **whip pan** | motion blur hides the cut | fast transitions between locations | needs matching direction and speed on both sides |
| **speed ramp** | time stretches/compresses inside a shot | impact, sport, reveal | audio must be retimed too, or pitch-shifts weirdly |
| **freeze frame** | time stops | emphasis, end card, "look at this" | a frozen frame exposes softness — use a sharp one |
| **fade** | to/from black | open, close, chapter | more than two per minute feels like a slideshow |

### Cut on action, precisely

The frame you cut on is the frame *before* the action completes:

```
shot A:  ... hand reaches for cup ──► [cut]
shot B:  [cut] ──► hand lifts cup
```

If you cut after the hand lifts, the viewer sees the action finish twice. If
you cut before it starts, the viewer sees a hand hovering. Aim for the
midpoint of the movement, and keep both sides moving in the same direction.

### J-cut and L-cut are an audio edit

The picture cut and the sound cut are separate decisions. In ffmpeg that means
two tracks, not one:

```bash
# J-cut: clip B's audio leads its picture by 0.4 s, over clip A's tail.
# Picture: A 4.0 s + B 3.4 s = 7.4 s. Audio: A 4.0 s, B delayed 3.6 s.
ffmpeg -i a.mp4 -i b.mp4 -filter_complex "
  [0:v]trim=0:4,setpts=PTS-STARTPTS[v0];
  [1:v]trim=0:3.4,setpts=PTS-STARTPTS[v1];
  [v0][v1]concat=n=2:v=1:a=0[v];
  [0:a]atrim=0:4,asetpts=PTS-STARTPTS[a0];
  [1:a]atrim=0:3.4,asetpts=PTS-STARTPTS,adelay=3600|3600[a1];
  [a0][a1]amix=inputs=2:duration=longest:normalize=0,apad=whole_dur=7.4[a]" \
  -map "[v]" -map "[a]" out.mp4
```

The `adelay` is the overlap; `amix` is what makes it an overlap (a plain
`concat` would insert silence instead). Do this for dialogue; do not bother for
a music montage, where the music is the through-line.

### When a cut is invisible

A cut is invisible when the viewer's attention is already moving:

- the subject is in motion (cut on action),
- the camera is in motion in the same direction (whip, push),
- the sound bridges the edit (J-cut, ambience),
- the composition rhymes (match cut),
- the cut lands on a strong beat (music edit).

The opposite — static frame, static camera, hard cut, no sound — is the
"slide projector" feel. That is fine for a deliberate tableau, wrong for
energy.

---

## 6. Pacing for short-form

Short video is not a compressed film; it is a different contract. The viewer
can leave at any frame, usually with the sound off.

### The retention curve

```
attention
  ^
  |████
  |    ████
  |        ██████
  |              ████████
  |                      ██████
  +------------------------------► time
   0–1.5s   3–8s       middle     payoff   loop
   hook     promise    escalation  release  replay
```

- **0–1.5 s: the hook.** The single best frame or the strongest action, already
  in motion. No logo, no fade from black, no "hey guys".
- **1.5–8 s: the promise.** Tell the viewer what they will get ("three shots
  you can steal", "this took 4 hours"). One sentence, on screen or in voice.
- **Middle: escalate.** New location, new scale, new information every 2–4 s.
  A repeated shot is a place to cut away from, not to hold.
- **Payoff.** The thing the hook promised. Under-deliver and the edit is a
  bait; over-deliver with a twist and it gets shared.
- **Loop.** If the last frame rhymes with the first, the replay is seamless.
  That is worth more than a fade-out.

### Shot length for footage

Footage reads faster than a still because motion carries attention — but only
if the motion is legible.

| Shot | Minimum | Comfortable |
| --- | --- | --- |
| action beat (clear subject, movement) | 0.5 s | 0.8–1.5 s |
| dialogue line | as long as the line | + 0.3 s tail |
| establishing / wide | 1.0 s | 1.5–2.5 s |
| detail / insert | 0.4 s | 0.6–1.0 s |
| last shot / payoff | 2.0 s | 2.5–4.0 s |

At 30 fps, 0.5 s is 15 frames: enough to see a movement, not enough to read a
face. If a shot needs to be understood, give it a second.

**Cut frequency is a texture, not a target.** A 30 s edit with 40 cuts is a
strobe; the same edit with 12 cuts and two speed ramps can feel faster. Vary:
two short shots, one long, then a run of short ones.

---

## 7. The EDL is the edit

`cut_clips.py` takes a JSON edit decision list. It is deliberately boring:
sources, in/out, focus, speed. No keyframes, no effects stack.

```jsonc
{
  "video": {"width": 1080, "height": 1920, "fps": 30, "crf": 15},
  "clips": [
    {"source": "footage/A001_0001.MP4", "in": 12.4, "out": 14.9},
    {"source": "footage/phone.mov", "in": 3.0, "out": 4.2, "focus": [0.4, 0.5]},
    {"source": "stills/cover.jpg", "duration": 1.6, "zoom": [1.0, 1.08]},
    {"source": "footage/drone.mp4", "in": 8.0, "out": 11.0, "speed": 0.5},
    {"source": "footage/screen.mp4", "in": 0.0, "out": 6.0}
  ],
  "audio": {"source": "audio/music.m4a", "start": 42.0, "fade_out": 2.0},
  "meta": {"title": "My edit"}
}
```

```bash
python3 scripts/cut_clips.py edit.json build/ 4
```

What it guarantees:

- every part is trimmed with the **filter graph** (`trim`), so a retimed clip
  is not truncated by an output `-t`;
- every part is conformed to the same size/fps/pixel format, so
  `-c copy` concatenation is valid;
- a part counts as done only when its **duration and frame count** match the
  EDL, so `--force` and resume behave;
- audio is added afterwards by `mux_video.py` (two-pass linear loudness), not
  baked into the picture pass.

It deliberately does **not** do transitions, titles, or per-shot effects. Those
are either a second pass (render an overlay/transition clip and insert it in
the EDL) or a frame server (see [python-ffmpeg.md](python-ffmpeg.md)).

### When to use which tool

| Task | Tool |
| --- | --- |
| trim / reorder / retime real clips | `cut_clips.py` (filtergraph + concat) |
| stills with a continuous camera move and per-shot effects | `render.py` (frame server) |
| a few stills inside a footage edit | `cut_clips.py` items with `duration` + `zoom` |
| complex masks, tracking, per-frame logic | frame server (Pillow) or a compositor |
| titles / HUD / captions | pre-render PNG/ASS, overlay in the EDL or in ffmpeg |

---

## 8. Mixing stills with footage

Stills are not "failed video". They are the strongest frames you have: a
portrait, a product, a title card, a freeze frame from the footage itself.

To make a still sit inside footage:

1. **Match the grade.** Apply the same LUT/curve to stills and footage. A
   warmer still between two cool clips reads as a different camera, even if it
   is the same scene.
2. **Match the grain.** Footage has noise; a clean still looks pasted. Add a
   little grain (`noise=alls=6:allf=t+u` at 1080p) or denoise the footage.
3. **Move the still.** A held photo stops the edit dead. A 4–12 % push (the
   `zoom` field) keeps the eye moving. A still can also be a *freeze frame* of
   the footage — `tpad=stop_mode=clone:stop_duration=1.2` — which is more
   honest than the same frame exported as a JPEG.
4. **Match the shot size.** A wide photo next to a close-up footage shot is a
   scale jump; that is either a deliberate reveal or a mistake. Decide.
5. **Keep the sound alive.** When the picture holds on a still, keep the
   ambience or music moving; silence plus a still is a full stop.

Freeze frame from footage, with the ambience continuing:

```bash
ffmpeg -i in.mp4 -vf "select='eq(n,90)',tpad=stop_mode=clone:stop_duration=1.2" \
  -af "atrim=0:1.2,asetpts=PTS-STARTPTS" -c:v libx264 -crf 15 -c:a aac freeze.mp4
```

**Portrait stills in a landscape edit:** crop to fill and choose the focus
point; do not letterbox with black bars unless the bars are the design. The
crop must not cut through a face or text.

---

## 9. Vertical and square: reframe, do not shrink

9:16 is not 16:9 with black bars. Decide per shot:

| Source | Treatment |
| --- | --- |
| 16:9 action centred | crop the centre 9:16 (lose the edges deliberately) |
| 16:9 with subject off-centre | crop with `focus` on the subject |
| 16:9 wide landscape | stack: blur-fill background + sharp 16:9 inset |
| portrait phone clip | native, just conform |
| screen recording | crop the UI region, or rotate the whole frame |

Blur-fill (the "documentary vertical" look) is two layers, not a hack:

```bash
ffmpeg -i in.mp4 -filter_complex "
  [0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,
       gblur=sigma=28,eq=brightness=-0.12[bg];
  [0:v]scale=1080:-2[fg];
  [bg][fg]overlay=(W-w)/2:(H-h)/2" -c:v libx264 -crf 15 out.mp4
```

**Safe zones matter.** Platform UI covers the top ~10 % and the bottom ~18–25 %
of a 1080×1920 frame: keep faces, captions and key action out of those bands.
If the edit is also watched on a TV, keep a 16:9 centre crop clean as well
("frame within a frame").

---

## 10. Sound for footage

Picture gets you watched; sound gets you believed.

- **Keep the production audio when it carries information** (voice, a tool, a
  crowd). Replace it when it is wind, hiss, or a fridge.
- **Build a bed.** Room tone or ambience under every cut stops the "silent
  gap" that makes edits feel amateur.
- **Duck music under voice** instead of lowering the whole track:
  `sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400`.
- **Use silence deliberately.** Drop everything for 0.3 s before a reveal; the
  absence is louder than a riser.
- **Foley is cheap and effective**: a click, a whoosh, a footstep. One or two
  per edit, on the action, not on every cut.
- **Loudness:** −14 LUFS integrated for social, −16 for dialogue-led, true peak
  ≤ −1.5 dB. Two-pass linear normalisation; see [theory.md](theory.md#9-loudness).

**J/L cuts are free production value** and cost nothing but an audio trim.

---

## 11. Titles and captions

- **Burn captions in** for social: autoplay is muted, and a caption is the
  difference between watched and skipped.
- **One idea per caption**, 2–6 words, large, high contrast, inside the safe
  zone. Do not caption what the picture already says.
- **Timing:** caption leads the speech by 1–2 frames, holds through the pause.
- **Render text in Pillow or ASS**, not `drawtext`. Escaping `:`, `'`, `%` in
  `drawtext` is a 20-minute detour per line; see [recipes.md](recipes.md).

---

## 12. Colour: one look, matched

- Pick one look for the whole edit and apply it to every source, including
  stills.
- Match shots to each other before matching them to a reference. A shot that
  is 300 K off reads as a different location.
- Protect highlights; phone footage clips skies easily.
- Keep skin tones neutral; grade the background, not the face.
- For a montage of mixed cameras, a slight warm lift + 5 % saturation unifies
  more than a strong LUT.

---

## 13. QC the cut, not the intent

Watch the exported file, not the timeline:

| Check | What failure looks like | Command |
| --- | --- | --- |
| black frames | a gap between parts | `blackdetect=d=0.1:pix_th=0.10` |
| frozen frames | a still that should move, a stalled render | `freezedetect=n=0.001:d=0.5` |
| duplicated frame at cuts | a hitch on every cut | step frame-by-frame around each cut |
| audio gap/pop | a click at a join | listen at each cut; `astats` |
| loudness | quiet on phones, clipping on speakers | `ebur128` |
| legibility on a phone | captions under the UI | watch once at 100 % on a phone |
| the hook | first frame is a logo/black | look at the thumbnail only |
| decode | corruption | `ffmpeg -v error -i final.mp4 -f null -` (must print nothing) |

Then watch it muted, then with eyes closed. Those two passes find different
mistakes, and neither is replaceable by a metric.

---

## 14. Templates that work

| Format | Runtime | Structure |
| --- | --- | --- |
| vertical hook | 15–25 s | best action (0–1.5) → promise → 3 escalations → payoff → loop |
| photo + video montage | 30–60 s | music-led; stills carry scale, footage carries motion; cut on the beat |
| vlog | 45–90 s | cold open (best 2 s) → title → 3 beats of the day → end card |
| tutorial | 30–90 s | result first → 3 steps, one idea each → common mistake → result again |
| product | 15–30 s | problem → product in use → detail → proof → call to action |
| trailer | 30–60 s | mood → threat → montage of fragments → one line → title |

Every template is the same retention curve with different content. Steal the
structure, not the shots.

---

## 15. Tells of a footage edit made by an amateur

| Tell | Why it reads wrong | Fix |
| --- | --- | --- |
| cut after the action | the eye already saw it finish | cut mid-action |
| static shot, hard cut, no sound | slide-projector feel | cut on movement, add a sound bridge |
| every shot the same length | no phrasing | 1/2/3-beat lengths, vary |
| zoom used to "fix" a bad frame | soft, pumping | reframe or drop the shot |
| mix of frame rates in one cut | stutter on motion | conform to one fps |
| letterboxed source in a vertical edit | wasted screen | crop or blur-fill |
| music louder than the voice | words disappear | duck the bed, not the voice |
| captions outside the safe zone | hidden by the app UI | keep 10 % / 20 % margins |
| one effect on every cut | no contrast | one effect, long clean runs |
| no room tone | cuts "pop" | ambience bed under everything |
| the same shot twice | accidental repetition | flag duplicates in the selects log |

---

## 16. Numbers worth memorising

| Thing | Value |
| --- | --- |
| hook | 0–1.5 s, action already moving |
| action shot | 0.8–1.5 s |
| dialogue shot | line + 0.3 s |
| establishing shot | 1.5–2.5 s |
| payoff shot | 2.5–4 s |
| pattern interrupt | every 2–4 s |
| handles per select | 12–24 frames each side |
| J-cut lead | 0.3–0.8 s |
| music duck under voice | 12–18 dB |
| loudness | −14 LUFS, TP −1.5 |
| vertical safe zones | top 10 %, bottom 20 % |
| delivery | H.264 crf 15, yuv420p, faststart |

The cut is done when the story reads muted and the rhythm reads with your eyes
closed. Everything else is polish.

# ffmpeg command cookbook

Every command here is the exact form used to build and ship the montages in
this repo (ffmpeg 7.x). Each entry is *what you type* plus *why* and *the trap*.

Set the binary once if it is not on `PATH`:

```bash
export FFMPEG=/opt/ffmpeg/bin/ffmpeg FFPROBE=/opt/ffmpeg/bin/ffprobe
```

---

## Inspect

```bash
ffprobe -v error -show_entries format=duration,size,bit_rate \
        -show_entries stream=codec_name,width,height,avg_frame_rate,nb_frames \
        -of json in.mp4
```

Decode the whole file and require **zero** output lines — the cheapest
corruption check there is:

```bash
ffmpeg -v error -i in.mp4 -f null - 2>&1 | wc -l     # must print 0
```

Count real frames (not just the header's estimate):

```bash
ffprobe -v error -select_streams v:0 -count_frames \
        -show_entries stream=nb_read_frames -of csv=p=0 in.mp4
```

---

## Cut a section of audio/video

```bash
# fast, lossless, snaps to the nearest keyframe (fine for a whole song's audio)
ffmpeg -ss 229.511 -t 46.70 -i song.m4a -c:a copy section.m4a

# frame-accurate (re-encodes); use when you need exactly this frame
ffmpeg -ss 12.400 -t 2.100 -i in.mp4 -c:v libx264 -crf 16 -c:a aac out.mp4
```

**Trap:** `-ss` **before** `-i` is a fast seek; with `-c copy` the start snaps
to a keyframe, which can be seconds off. For audio in a beat edit, re-encode.

---

## Loudness: measure, then apply linearly

Measure the exact excerpt (this prints a JSON block):

```bash
ffmpeg -hide_banner -nostats -ss 229.5 -t 46.7 -i song.m4a \
  -af loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json -f null -
```

Apply with the measured values — **`linear=true` is the point**:

```bash
ffmpeg -ss 229.5 -t 46.7 -i song.m4a -i silent.mp4 \
  -map 1:v:0 -map 0:a:0 -c:v copy \
  -af "afade=t=in:st=0:d=0.8,afade=t=out:st=44.3:d=2.4,\
loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=-15.2:measured_LRA=5.4:\
measured_TP=-0.3:measured_thresh=-26.1:offset=1.2:linear=true" \
  -c:a aac -b:a 256k -ar 48000 -ac 2 \
  -shortest -movflags +faststart \
  -metadata title="My Montage" -metadata artist="Your Artist" \
  final.mp4
```

**Why:** one-pass dynamic `loudnorm` rides the gain per 400 ms block and pumps
on beat-heavy music. Linear mode applies one gain to the whole excerpt.
**Trap:** fades must come *before* `loudnorm` so they are inside the
measurement. **Trap:** if the source cannot reach the target within the true-peak
ceiling, the linear pass fails and ffmpeg falls back — watch for
`linear loudnorm failed` in stderr.

---

## Concat rendered parts

`parts.txt`:

```
file '/abs/path/out/part_00.mp4'
file '/abs/path/out/part_01.mp4'
```

```bash
ffmpeg -y -f concat -safe 0 -i parts.txt -c copy video_silent.mp4
```

**Trap:** absolute paths. A relative path is resolved against the list file's
directory, and a double-joined path gives
`Impossible to open 'out/out/part_00.mp4'`.
**Trap:** all parts must share codec, size, fps, pixel format and timebase, or
`-c copy` produces garbage. Encoding them with identical settings is the fix.

---

## Still image → moving clip (pure ffmpeg Ken Burns)

```bash
ffmpeg -loop 1 -i shot.png -t 3 \
  -vf "scale=7680:-1,zoompan=z='min(max(zoom,1)+0.0008,1.25)':\
x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1920x1080:fps=30" \
  -c:v libx264 -crf 15 -pix_fmt yuv420p -an clip.mp4
```

**Why the 4× upscale:** `zoompan` crops on integer pixels, so a 1.03 zoom of a
1080p source moves less than one pixel per frame and stair-steps. Upscaling
first (then zooming, then letting the encoder downscale) hides it.
**Trap:** `d=1` means "one output frame per input frame"; with `-loop 1` the
input is a stream of identical frames. Forgetting `-t` gives an infinite clip.

For anything more complex than a straight zoom, use the frame server instead —
see [python-ffmpeg.md](python-ffmpeg.md).

---

## Crossfade two clips

```bash
ffmpeg -i a.mp4 -i b.mp4 -filter_complex \
  "[0][1]xfade=transition=fade:duration=0.3:offset=2.7,format=yuv420p" \
  -c:v libx264 -crf 16 ab.mp4
```

`offset` = `duration(a) - transition`. **Trap:** `xfade` requires identical
size, fps, pixel format and timebase — normalise with
`scale=W:H:force_original_aspect_ratio=increase,crop=W:H,fps=30,setsar=1`
first. **Aesthetic trap:** a crossfade blurs two moments into one; on a beat
cut it reads as a mistake. Use it for time passing, not for rhythm.

---

## Contact sheet of one frame per shot

```bash
ffmpeg -v error -i final.mp4 -vf "fps=1/2,scale=320:-1,tile=7x8" \
  -frames:v 1 sheet.jpg
```

Or, to sample exactly the middle of each planned shot (what `verify.py --sheet`
does), extract a frame per timestamp with `-ss` in a loop and paste with
Pillow — that keeps one cell per *shot* rather than one per second.

---

## Waveform picture (picking an excerpt by eye)

```bash
ffmpeg -i song.m4a -filter_complex \
  "showwavespic=s=1920x300:colors=white|gray" -frames:v 1 wave.png
```

Look for the section where the waveform is dense **and** the transients are
evenly spaced. That is the section that cuts well.

---

## Loop a still into a clip, with audio

```bash
ffmpeg -loop 1 -t 5 -i cover.jpg -f lavfi -i anullsrc=r=48000:cl=stereo \
  -shortest -c:v libx264 -crf 18 -pix_fmt yuv420p -c:a aac out.mp4
```

`anullsrc` avoids a silent audio stream missing from the container, which some
editors refuse.

---

## Overlay a PNG plate (logo, HUD, title card)

```bash
ffmpeg -i base.mp4 -i plate.png -filter_complex \
  "[0][1]overlay=x=W-w-40:y=40:enable='between(t,1.2,3.4)'" \
  -c:v libx264 -crf 16 out.mp4
```

`enable='between(t,a,b)'` is the clean way to time an overlay.
**Trap:** the plate must have an alpha channel (RGBA PNG) or it will paint a
rectangle.

**Text:** prefer rendering words in Pillow and compositing the PNG over
`drawtext`. `drawtext` needs `:`, `'` and `%` escaped in the shell, in ffmpeg's
filter parser, *and* in the expression parser; getting it wrong is a 20-minute
detour for every line of text.

---

## Speed change

```bash
ffmpeg -i in.mp4 -filter_complex \
  "[0:v]setpts=0.5*PTS[v];[0:a]atempo=2.0[a]" -map "[v]" -map "[a]" out.mp4
```

Video uses `setpts`, audio uses `atempo` (chain `atempo=2.0,atempo=2.0` for
4×, since one instance is limited to 0.5–2.0). Changing only one of them
desynchronises the file.

---

## Quality-control scans

```bash
# frames that are (nearly) black, with timestamps
ffmpeg -i final.mp4 -vf "blackdetect=d=0.1:pix_th=0.10" -an -f null - 2>&1 | grep blackdetect

# frozen stretches (a render that stalled)
ffmpeg -i final.mp4 -vf "freezedetect=n=0.001:d=0.5" -an -f null - 2>&1 | grep freeze

# integrated loudness of the shipped file
ffmpeg -hide_banner -nostats -i final.mp4 -map 0:a -af ebur128 -f null - 2>&1 | tail -12
```

Run these on the file you are about to deliver, not on the source.

---

## Target a bitrate instead of a quality level

CRF is the right default. If a platform demands a bitrate, use two passes:

```bash
ffmpeg -y -i in.mp4 -c:v libx264 -b:v 8M -pass 1 -an -f null /dev/null
ffmpeg -y -i in.mp4 -c:v libx264 -b:v 8M -pass 2 -c:a aac -b:a 256k out.mp4
```

Two passes exist to spend bits where they are needed; with motion-heavy zoom,
one pass at the same bitrate visibly starves the busiest shots.

---

## Flag reference for delivery

| Flag | Effect |
| --- | --- |
| `-pix_fmt yuv420p` | universal compatibility (4:2:0, 8-bit) |
| `-movflags +faststart` | `moov` atom first; starts playing before download finishes |
| `-g fps*2` | 2 s GOP; fast seeking, sane streaming |
| `-colorspace bt709 -color_primaries bt709 -color_trc bt709` | tag HD colour so players do not guess |
| `-fps_mode cfr` | constant frame rate even from a VFR source |
| `-map 1:v:0 -map 0:a:0` | take video from input 1, audio from input 0 — no guessing |
| `-shortest` | stop at the shorter stream; a safety net, not a design |
| `-an` / `-vn` | drop the stream you will supply later |
| `-movflags frag_keyframe+empty_moov` | fragmented MP4 for streaming; do **not** use for delivery files |

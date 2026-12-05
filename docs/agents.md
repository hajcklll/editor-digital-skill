# Installing the skill in an agent

`SKILL.md` follows the **Agent Skills** convention (YAML frontmatter with
`name` + `description`, then a body the model reads only when the skill is
relevant), which is the format shared by Claude Code, Claude.ai, and a growing
set of other tools. For agents that read `AGENTS.md` or rules files instead,
this folder drops in unchanged — the scripts are the contract, the manifest is
just how the agent finds them.

The skill is **self-contained**: copy the whole `video-editing/` directory. Do
not copy only `SKILL.md`, or the agent will describe a pipeline it cannot run.

---

## Claude Code / Claude Desktop / Claude.ai

Personal skills (available in every project):

```bash
git clone https://github.com/hajcklll/editor-digital-skill.git ~/.claude/skills/video-editing
# or, if you already cloned it:
ln -s "$PWD/video-editing" ~/.claude/skills/video-editing
```

Project skills (shared with a repo):

```bash
mkdir -p .claude/skills
cp -R video-editing .claude/skills/video-editing
```

Then ask: *"cut my stills to the chorus of this track"*, *"edit these phone
clips into a 20 s vertical video"*, or *"mix these photos into the drone
footage"* — the description matches on montage / 卡点 / vlog / reel / tutorial /
trailer / trim / concat / dolly-in.

For claude.ai, zip the folder and upload it under **Settings → Capabilities →
Skills**.

---

## OpenAI Codex CLI

Codex reads `AGENTS.md` from the repository root:

```markdown
<!-- AGENTS.md -->
## Video editing
When the task is cutting video, a montage, or a photo+clip edit, read
`video-editing/SKILL.md` and follow it exactly. Run
`python3 video-editing/scripts/doctor.py` before anything else. Footage is
assembled with `scripts/cut_clips.py`; stills with `scripts/render.py` +
`verify.py` (never deliver a stills edit unless it prints PASS).
```

Keep `video-editing/` in the repo so the relative paths resolve.

---

## Cursor

Cursor rules live in `.cursor/rules/*.mdc`. Create
`.cursor/rules/video-editing.mdc`:

```markdown
---
description: Video editing (footage, stills, beat-synced montage)
globs: ["video-editing/**"]
alwaysApply: false
---
Read video-editing/SKILL.md and follow it. Use the scripts in
video-editing/scripts/ rather than writing new rendering code. Footage goes
through cut_clips.py; stills through build_plan.py + render.py. For stills, the
quality gate is verify.py — a run that does not PASS is not done.
```

---

## Windsurf / Cline / Roo / Aider / Continue

All of these read a project-level instruction file. Point it at the skill:

```markdown
# .windsurfrules   /   .clinerules   /   CONVENTIONS.md
For any video edit: read video-editing/SKILL.md first.
Scripts: video-editing/scripts/. For stills, verify.py must print PASS.
```

---

## Gemini CLI / generic agent frameworks

Use `SKILL.md` as the tool description. If the framework wants a JSON tool
schema, expose one tool per script:

| Tool | Command |
| --- | --- |
| `video_doctor` | `python3 scripts/doctor.py` |
| `video_cut` | `python3 scripts/cut_clips.py <edit.json> <outdir> [workers]` |
| `montage_analyze` | `python3 scripts/analyze_audio.py <audio> <out.json>` |
| `montage_plan` | `python3 scripts/build_plan.py <config> <analysis> <plan>` |
| `montage_render` | `python3 scripts/render.py <plan> <outdir> [workers]` |
| `montage_mux` | `python3 scripts/mux_video.py <plan> <silent> <final>` |
| `montage_verify` | `python3 scripts/verify.py <plan> <final>` |

Each script is a plain CLI with a non-zero exit code on failure, which is what
every framework needs for tool use.

---

## If the task is not this pipeline

The method and taste documents stand alone. For any request like "edit these
clips with Python", "make a video from images", "grade this footage", load:

| Request | Read |
| --- | --- |
| cutting real clips, mixing clips with photos, short-form/vertical | [clip-editing.md](clip-editing.md) |
| any custom rendering code | [python-ffmpeg.md](python-ffmpeg.md) |
| "how do I cut/concat/normalise with ffmpeg" | [recipes.md](recipes.md) |
| "does this look good / how should I cut this" (stills) | [aesthetics.md](aesthetics.md) |

They contain no repo-specific assumptions: the trim/concat path, the frame
server, the command cookbook and the pacing rules work for footage, screen
recordings and stills alike.

## The prompt that works

> Make a beat-synced montage from the images in `stills/` using
> `music/song.m4a`. Use the chorus, 1–2 beats per shot, a continuous push on
> every shot, and a short terminal intro. Deliver a 1080p MP4.

or, for footage:

> Cut `footage/` into a 25 s 9:16 video: best action first, three escalations,
> one still from `stills/cover.jpg` at the payoff, music from `audio/track.m4a`
> starting at 0:42, captions inside the safe zone. Deliver H.264 crf 15.

The agent should then:

1. run `doctor.py`,
2. run `analyze_audio.py` and report BPM / phase / grid alignment,
3. ask (or decide, if instructed) which section to use,
4. write a config with `beats` per shot,
5. run `build_plan.py`, `render.py`, `mux_video.py`,
6. run `verify.py --sheet`, look at the sheet, and only then report success.

---

## What to keep out of the skill's reach

These are judgement calls the pipeline cannot make for the user:

- **Music licensing.** Ask what the track is for. Do not download music
  automatically.
- **Which photographs are private.** The pipeline copies nothing anywhere; but
  a delivery step that uploads is the user's decision.
- **Deleting originals.** `render.py` writes into an output directory and never
  touches sources. Never add a cleanup step that removes the user's stills.
- **Loudness for broadcast.** −14 LUFS is a social-platform target. If the user
  says "TV" or "broadcast", it is −23 LUFS.

---

## Version pins

- `SKILL.md` frontmatter: `name`, `description`, `license` — the fields
  required by the Agent Skills spec.
- Python ≥ 3.9 so the scripts run in the same interpreter as most agent
  sandboxes.
- No network access, no GPU, no system packages beyond ffmpeg: an agent can run
  the whole pipeline inside a container with a read-only filesystem plus one
  writable output directory.

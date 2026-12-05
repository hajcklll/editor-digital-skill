# Installing the skill in an agent

`SKILL.md` follows the **Agent Skills** convention (YAML frontmatter with
`name` + `description`, then a body the model reads only when the skill is
relevant), which is the format shared by Claude Code, Claude.ai, and a growing
set of other tools. For agents that read `AGENTS.md` or rules files instead,
this folder drops in unchanged — the scripts are the contract, the manifest is
just how the agent finds them.

The skill is **self-contained**: copy the whole `beat-montage/` directory. Do
not copy only `SKILL.md`, or the agent will describe a pipeline it cannot run.

---

## Claude Code / Claude Desktop / Claude.ai

Personal skills (available in every project):

```bash
git clone https://github.com/hajcklll/editor-digital-skill.git ~/.claude/skills/beat-montage
# or, if you already cloned it:
ln -s "$PWD/beat-montage" ~/.claude/skills/beat-montage
```

Project skills (shared with a repo):

```bash
mkdir -p .claude/skills
cp -R beat-montage .claude/skills/beat-montage
```

Then ask: *"cut my stills to the chorus of this track"* — the description
matches on montage / 卡点 / slideshow-to-music / terminal intro / dolly-in.

For claude.ai, zip the folder and upload it under **Settings → Capabilities →
Skills**.

---

## OpenAI Codex CLI

Codex reads `AGENTS.md` from the repository root:

```markdown
<!-- AGENTS.md -->
## Beat montage
When the task is a beat-synced photo/video montage, read
`beat-montage/SKILL.md` and follow it exactly. Run
`python3 beat-montage/scripts/doctor.py` before anything else, and never
deliver a video unless `python3 beat-montage/scripts/verify.py` prints PASS.
```

Keep `beat-montage/` in the repo so the relative paths resolve.

---

## Cursor

Cursor rules live in `.cursor/rules/*.mdc`. Create
`.cursor/rules/beat-montage.mdc`:

```markdown
---
description: Beat-synced montage pipeline
globs: ["beat-montage/**"]
alwaysApply: false
---
Read beat-montage/SKILL.md and follow its five steps. Use the scripts in
beat-montage/scripts/ rather than writing new rendering code. The quality gate
is beat-montage/scripts/verify.py — a run that does not PASS is not done.
```

---

## Windsurf / Cline / Roo / Aider / Continue

All of these read a project-level instruction file. Point it at the skill:

```markdown
# .windsurfrules   /   .clinerules   /   CONVENTIONS.md
For beat-synced montages: read beat-montage/SKILL.md first.
Scripts: beat-montage/scripts/. Quality gate: verify.py must print PASS.
```

---

## Gemini CLI / generic agent frameworks

Use `SKILL.md` as the tool description. If the framework wants a JSON tool
schema, expose one tool per script:

| Tool | Command |
| --- | --- |
| `montage_doctor` | `python3 scripts/doctor.py` |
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
| any custom rendering code | [python-ffmpeg.md](python-ffmpeg.md) |
| "how do I cut/concat/normalise with ffmpeg" | [recipes.md](recipes.md) |
| "does this look good / how should I cut this" | [aesthetics.md](aesthetics.md) |

They contain no repo-specific assumptions: the frame-server skeleton, the
command cookbook and the pacing rules work for footage, screen recordings and
stills alike.

## The prompt that works

> Make a beat-synced montage from the images in `stills/` using
> `music/song.m4a`. Use the chorus, 1–2 beats per shot, a continuous push on
> every shot, and a short terminal intro. Deliver a 1080p MP4.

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

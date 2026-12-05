# beat-montage

**Turn a folder of stills and one song into a video where every cut lands on a note.**

Also a complete, runnable reference for *how* to edit video with Python + Pillow
+ ffmpeg, and *what makes the result good*.

English · [中文](#中文)

![terminal intro, flash into the first shot, push-in shots, fade out](docs/preview.jpg)

---

## What it is

A small, dependency-light pipeline for beat-synced photo edits ("卡点" edits):
measure the track, snap the timeline to its beat grid, render a continuous
dolly-in on every shot with optional flash / whip / ghost / leak / RGB effects,
normalise loudness, then **verify** the result instead of hoping.

And because the same questions come up every time ("how do I pipe frames into
ffmpeg?", "why does my zoom look jerky?", "why do my cuts feel off?"), the repo
is also the written answer: a method document, an ffmpeg cookbook, and an
aesthetics guide. The scripts are the worked example of all three.

- 1920×1080 · 30 fps · H.264 crf 15 · AAC 256k · −14 LUFS · faststart
- cuts fitted to the section's own beat grid, verified by cut-to-transient timing
- one continuous forward push across the whole edit (exponential dolly)
- optional fake terminal boot intro that lands its flash on the first beat
- resumable parallel render: an interrupted run costs seconds, not minutes
- no numpy, no moviepy, no GUI — Python + Pillow + ffmpeg only

## Requirements

| | |
| --- | --- |
| Python | 3.9+ |
| Pillow | 9+ (`pip install pillow`) |
| ffmpeg | any build with `libx264` + `aac` |
| font | monospace TTF, only for the terminal intro |

ffmpeg is found on `PATH`, or via the `FFMPEG` / `FFPROBE` environment
variables — handy when you drop a static build in `~/bin`.

## Install

```bash
git clone https://github.com/hajcklll/editor-digital-skill.git beat-montage
cd beat-montage
pip install pillow
python3 scripts/doctor.py        # python, Pillow, ffmpeg, x264, font, disk
```

**As an agent skill** (Claude Code, Claude.ai, or anything reading `SKILL.md`):

```bash
cp -R beat-montage ~/.claude/skills/beat-montage     # personal
# or: mkdir -p .claude/skills && cp -R beat-montage .claude/skills/
```

For Codex / Cursor / Windsurf / generic frameworks see
[docs/agents.md](docs/agents.md).

## Quick start

```bash
make demo        # 6 generated stills + a 120 BPM click track, ~10 s
```

`make` is only a thin wrapper — every target is `python3 scripts/*.py`.

Your own edit:

```bash
# 1. tempo, phase, onset envelope
python3 scripts/analyze_audio.py song.m4a analysis.json --min-bpm 70 --max-bpm 160

# optional: loudness/beat map in the terminal, to pick the section
python3 tools/beat_report.py analysis.json --start 220 --end 290

# 2. describe the edit in JSON (shot lengths in beats, never seconds)
$EDITOR my_edit/config.json

# 3. timeline  (audio in-point is derived from the first cut)
python3 scripts/build_plan.py my_edit/config.json analysis.json plan.json

# 4. silent render, 4 parallel chunks (~2.5 min for 47 s at 1080p on 8 cores)
python3 scripts/render.py plan.json out/ 4

# 5. music + loudness
python3 scripts/mux_video.py plan.json out/video_silent.mp4 final.mp4

# 6. prove it
python3 scripts/verify.py plan.json final.mp4 --sheet sheet.jpg
```

`verify.py` prints `PASS`, or the exact reasons the file is not deliverable:
wrong duration, decode errors, cuts off the beat, loudness off target.

## A config is the edit

```jsonc
{
  "image_dir": "stills",
  "video": {"width": 1920, "height": 1080, "fps": 30, "crf": 15},
  "audio": {"source": "song.m4a", "fade_in": 0.8, "fade_out": 2.4, "lufs": -14},
  "timeline": {
    "anchor": 236.011,                    // music time of cut #1, snapped to the grid
    "intro": {"type": "terminal", "duration": 6.5, "spec": {"command": "./launch --scene demo"}},
    "fade_out": 2.4
  },
  "motion": {"mode": "push"},
  "shots": [
    {"image": "01.png", "beats": 2, "fx": ["flash", "punch"]},
    {"image": "02.png", "beats": 1, "fx": ["whip"], "focus": [0.42, 0.5]},
    {"image": "03.png", "beats": 2, "fx": ["ghost"]}
  ]
}
```

## How it works

```
song ──► analyze_audio ──► analysis.json ─┐
                                          ├─► build_plan ──► plan.json ──► render ──► video_silent.mp4
config.json ─────────────────────────────┘                                      │
song ──► measure + linear loudnorm ─────────────────────────────────────────────┴─► mux ──► final.mp4
                                                                                   │
                                                                            verify ──┴─► PASS / FAIL
```

- **Onsets.** High-passed (first-difference) frame energy → log flux. Note
  attacks, not bass rumble. Tempo by autocorrelation; phase by brute force,
  parabolic refinement, then transient fitting.
- **Timeline.** The first cut is snapped to the grid, the music in-point is
  derived from it, every shot is an integer number of beats, and the frame
  count is rounded once — so picture and sound cannot drift apart.
- **Render.** Pillow does crop → dolly → effects → grade per frame and pipes
  raw RGB into x264. Chunks render in parallel and are validated by duration,
  so a killed run resumes cleanly.
- **Mux.** Two-pass `loudnorm` applied linearly (no pumping), video
  stream-copied.
- **Verify.** Decodes the delivered file, measures each cut's distance to the
  nearest real transient, gates on median/p90, checks loudness, and can write a
  contact sheet.

## Docs

| Document | Contents |
| --- | --- |
| [docs/python-ffmpeg.md](docs/python-ffmpeg.md) | **the method**: architectures, the frame server, Pillow toolkit, encode settings, parallelism, pitfalls |
| [docs/recipes.md](docs/recipes.md) | **ffmpeg cookbook**: cut, concat, loudnorm, xfade, zoompan, contact sheet, waveform, QC scans |
| [docs/aesthetics.md](docs/aesthetics.md) | **the taste**: pacing, cut timing, contrast, composition, colour, sound, amateur tells |
| [docs/workflow.md](docs/workflow.md) | editorial workflow and decision rules in depth |
| [docs/theory.md](docs/theory.md) | the maths: onsets, phase, local grid fit, exponential zoom, loudnorm |
| [docs/config.md](docs/config.md) | every config key, defaults, worked examples |
| [docs/troubleshooting.md](docs/troubleshooting.md) | symptom → cause → fix |
| [docs/agents.md](docs/agents.md) | installing the skill in Claude Code / Codex / Cursor / … |
| [SKILL.md](SKILL.md) | the agent-facing skill manifest |

## Tests

```bash
make test        # full demo render + verify, asserts PASS
make doctor
```

CI runs the same thing on Ubuntu with distro ffmpeg
(`.github/workflows/ci.yml`, Python 3.9 and 3.12).

## Licence

MIT — see [LICENSE](LICENSE). The repository ships no music and no photographs:
the demo's stills are generated and its audio is a synthesised click/pad track.
Anything you edit with it is your own responsibility, including the rights to
the music and images you feed it.

---

## 中文

**把一堆静帧和一首歌，剪成"每一刀都落在拍子上"的视频。**
同时它也是一份完整可跑的方法参考：用 Python + Pillow + ffmpeg 到底该怎么剪，
以及什么样的剪辑才算好看。

![终端片头 → 闪白进第一镜 → 全程推镜 → 淡出](docs/preview.jpg)

### 它是什么

一条依赖很轻的卡点剪辑流水线：分析音频节拍 → 把时间线吸附到节拍网格 →
每一镜都做持续推镜（可选闪白/甩镜/拖影/漏光/RGB 分离）→ 响度归一化 →
最后**验证成片**而不是凭感觉交付。

因为同类问题总在重复（"怎么把帧喂给 ffmpeg？""推镜为什么一顿一顿？"
"切点为什么听感偏了？"），仓库同时也是这些问题的书面答案：一篇方法文档、
一本 ffmpeg 命令手册、一篇审美指南。脚本只是三者的完整示例。

- 1920×1080 · 30 fps · H.264 crf 15 · AAC 256k · −14 LUFS · faststart
- 切点按所用片段的节拍网格局部重拟合，并用"切点到最近瞬态的时间差"验收
- 全程同向推镜（指数插值，视觉上是匀速前进）
- 可选假终端开机动画，闪白精确落在第一拍
- 分块并行渲染、按时长续渲：中断一次只损失几秒
- 不依赖 numpy / moviepy / GUI，只要 Python + Pillow + ffmpeg

### 环境要求

| | |
| --- | --- |
| Python | 3.9+ |
| Pillow | 9+（`pip install pillow`） |
| ffmpeg | 带 `libx264` 和 `aac` 的任意构建 |
| 字体 | 等宽 TTF，仅终端片头需要 |

ffmpeg 从 `PATH` 查找，也可以用 `FFMPEG` / `FFPROBE` 环境变量指定静态构建。

### 安装

```bash
git clone https://github.com/hajcklll/editor-digital-skill.git beat-montage
cd beat-montage
pip install pillow
python3 scripts/doctor.py        # 自检：python / Pillow / ffmpeg / x264 / 字体 / 磁盘
```

**作为 agent skill 使用**（Claude Code、Claude.ai，或任何读取 `SKILL.md` 的工具）：

```bash
cp -R beat-montage ~/.claude/skills/beat-montage     # 个人级
# 或：mkdir -p .claude/skills && cp -R beat-montage .claude/skills/
```

Codex / Cursor / Windsurf 等见 [docs/agents.md](docs/agents.md)。

### 快速开始

```bash
make demo        # 自动生成 6 张静帧 + 120 BPM 节拍轨，约 10 秒出片
```

没有 `make` 也没关系，每个目标都只是 `python3 scripts/*.py`。

剪自己的素材：

```bash
# 1. 速度、相位、onset 包络
python3 scripts/analyze_audio.py song.m4a analysis.json --min-bpm 70 --max-bpm 160

# 可选：终端里看响度/节拍图，用来挑段落
python3 tools/beat_report.py analysis.json --start 220 --end 290

# 2. 用 JSON 描述剪辑（镜头长度写拍数，不写秒数）
$EDITOR my_edit/config.json

# 3. 生成时间线（音乐入点由第一刀自动推导）
python3 scripts/build_plan.py my_edit/config.json analysis.json plan.json

# 4. 并行渲染无声视频（8 核 4 进程，47 秒 1080p 约 2.5 分钟）
python3 scripts/render.py plan.json out/ 4

# 5. 混入音乐并归一化响度
python3 scripts/mux_video.py plan.json out/video_silent.mp4 final.mp4

# 6. 验收
python3 scripts/verify.py plan.json final.mp4 --sheet sheet.jpg
```

`verify.py` 要么输出 `PASS`，要么把不能交付的原因逐条列出来：时长不对、
解码报错、切点不在拍上、响度偏离目标。

### 配置文件就是剪辑本身

```jsonc
{
  "image_dir": "stills",
  "video": {"width": 1920, "height": 1080, "fps": 30, "crf": 15},
  "audio": {"source": "song.m4a", "fade_in": 0.8, "fade_out": 2.4, "lufs": -14},
  "timeline": {
    "anchor": 236.011,                    // 第一刀在歌里的时间，会吸附到拍点
    "intro": {"type": "terminal", "duration": 6.5, "spec": {"command": "./launch --scene demo"}},
    "fade_out": 2.4
  },
  "motion": {"mode": "push"},
  "shots": [
    {"image": "01.png", "beats": 2, "fx": ["flash", "punch"]},
    {"image": "02.png", "beats": 1, "fx": ["whip"], "focus": [0.42, 0.5]},
    {"image": "03.png", "beats": 2, "fx": ["ghost"]}
  ]
}
```

### 工作原理

```
歌曲 ──► analyze_audio ──► analysis.json ─┐
                                          ├─► build_plan ──► plan.json ──► render ──► 无声视频
配置 ────────────────────────────────────┘                                    │
歌曲 ──► 测量 + 线性响度归一化 ───────────────────────────────────────────────┴─► 混流 ──► final.mp4
                                                                              │
                                                                       verify ──┴─► PASS / FAIL
```

- **起音检测**：高频（一阶差分）帧能量 → 对数通量，抓的是音符起音而不是低频轰鸣；
  自相关求速度，粗搜索 + 抛物线细化求相位，最后用真实瞬态做加权拟合。
- **时间线**：第一刀吸附到网格，音乐入点由它反推，每镜都是整数拍，
  总帧数只在最后取整一次——所以音画结构上不可能漂移。
- **渲染**：Pillow 逐帧做裁切 → 推镜 → 特效 → 调色，原始 RGB 直接管道给 x264；
  分块并行，按"时长是否等于帧数"判断是否可以跳过，中断可续渲。
- **混流**：两遍 `loudnorm` 线性应用（不抽吸），视频流直接复制不二次编码。
- **验收**：解码成片，量每一刀到最近真实瞬态的距离，按中位数/p90 判定，
  再查响度，并可选输出联系表（每镜一帧）。

### 文档

| 文档 | 内容 |
| --- | --- |
| [docs/python-ffmpeg.md](docs/python-ffmpeg.md) | **方法**：三种架构选型、逐帧管道、Pillow 工具箱、编码参数、并行与续渲、常见坑 |
| [docs/recipes.md](docs/recipes.md) | **命令手册**：截取、拼接、响度归一化、xfade、zoompan、联系表、波形、质检 |
| [docs/aesthetics.md](docs/aesthetics.md) | **审美**：能量曲线、镜头时长、切点时机、对比、构图、色彩、声音、业余感信号 |
| [docs/workflow.md](docs/workflow.md) | 编辑流程与决策规则 |
| [docs/theory.md](docs/theory.md) | 背后的数学：起音、相位、局部网格拟合、指数推镜、响度 |
| [docs/config.md](docs/config.md) | 全部配置项与默认值 |
| [docs/troubleshooting.md](docs/troubleshooting.md) | 症状 → 原因 → 修法 |
| [docs/agents.md](docs/agents.md) | 装进 Claude Code / Codex / Cursor 等 |
| [SKILL.md](SKILL.md) | 面向 agent 的 skill 说明 |

> 文档正文目前是英文（agent 与英文语境下更通用）；中文说明以上面的 README 为准。

### 测试

```bash
make test        # 完整跑一遍 demo 渲染 + 校验，断言 PASS
make doctor
```

CI（`.github/workflows/ci.yml`）在 Ubuntu 上用系统 ffmpeg 跑同一套流程，
覆盖 Python 3.9 与 3.12。

### 许可

MIT，见 [LICENSE](LICENSE)。仓库不包含任何音乐与照片：demo 的静帧是生成的，
音频是合成的节拍/铺底音。你用本工具剪辑的素材（尤其是音乐版权）由你自己负责。

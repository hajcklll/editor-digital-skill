# video-editing

[![ci](https://github.com/hajcklll/editor-digital-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/hajcklll/editor-digital-skill/actions/workflows/ci.yml)
[![python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Cut footage, stills, or both into a short video that reads.**

A complete, runnable reference for *how* to edit video with Python + Pillow +
ffmpeg, *what makes the result good*, and two pipelines that apply it:

- **footage** — trim, conform, retime and concatenate real clips, mix in
  photos, then normalise the audio
- **stills** — analyse the song, snap every cut to its beat grid, draw each
  frame with Pillow, then verify the cut timing

English · [中文](#中文)

![terminal intro, flash into the first shot, push-in shots, fade out](docs/preview.jpg)

---

## What it is

Most "edit video with Python" advice stops at `moviepy`. This repo is the rest
of it: the three architectures and when each is right, the raw-RGB frame server
that keeps a 1080p render exact, the ffmpeg commands worth memorising, and the
editorial rules that separate a montage from a slideshow.

| Path | You have | Pipeline |
| --- | --- | --- |
| **footage** | phone clips, screen recordings, drone shots, photos | `edit.json` → trim/conform → concat → mux |
| **stills** | a folder of photos + one song | analysis → beat grid → Pillow frames → mux → verify |

Both deliver the same thing: 1920×1080 (or 1080×1920) · H.264 crf 15 · AAC
256k · −14 LUFS · faststart · verified. No numpy, no moviepy, no GUI — Python +
Pillow + ffmpeg only.

Other things it handles:

- vertical short-form: hooks, captions, safe zones, blur-fill reframing
- beat-synced montages with a local grid fit, so cuts do not drift across 45 s
- stills inside a footage edit, with a slow push and matched grade
- speed ramps, J/L cuts, cut-on-action, match cuts (documented + command recipes)
- resumable parallel render: an interrupted run costs seconds, not minutes
- a verifier that measures the delivered file, not the plan

## Requirements

| | | |
| --- | --- | --- |
| Python | 3.9+ | |
| Pillow | 9+ (`pip install pillow`) | only needed for the stills path |
| ffmpeg | any build with `libx264` + `aac` | both paths |
| font | monospace TTF | only the terminal intro |

ffmpeg is found on `PATH`, or via the `FFMPEG` / `FFPROBE` environment
variables — handy when you drop a static build in `~/bin`.

## Install

```bash
git clone https://github.com/hajcklll/editor-digital-skill.git video-editing
cd video-editing
pip install pillow
python3 scripts/doctor.py        # python, Pillow, ffmpeg, x264, font, disk
```

**As an agent skill** (Claude Code, Claude.ai, or anything reading `SKILL.md`):

```bash
cp -R video-editing ~/.claude/skills/video-editing     # personal
# or: mkdir -p .claude/skills && cp -R video-editing .claude/skills/
```

For Codex / Cursor / Windsurf / generic frameworks see
[docs/agents.md](docs/agents.md).

## Quick start — footage

```jsonc
// edit.json — one object per cut, times in the source
{
  "video": {"width": 1080, "height": 1920, "fps": 30, "crf": 15},
  "clips": [
    {"source": "footage/A001.MP4", "in": 12.4, "out": 14.9},
    {"source": "footage/phone.mov", "in": 3.0, "out": 4.2, "focus": [0.4, 0.5]},
    {"source": "stills/cover.jpg", "duration": 1.6, "zoom": [1.0, 1.08]},
    {"source": "footage/drone.mp4", "in": 8.0, "out": 11.0, "speed": 0.5}
  ],
  "audio": {"source": "audio/music.m4a", "start": 42.0, "fade_out": 2.0}
}
```

```bash
python3 scripts/cut_clips.py edit.json build/ 4
# build/final.mp4
```

Every clip is trimmed in the filter graph, conformed to one size/fps, encoded
once, concatenated with `-c copy`, then muxed with two-pass loudness. Parts are
validated by duration and frame count, so `--force` and resume are safe.

## Quick start — stills (beat-synced)

```bash
# 1. tempo, phase, onset envelope
python3 scripts/analyze_audio.py song.m4a analysis.json --min-bpm 70 --max-bpm 160

# optional: loudness/beat map in the terminal, to pick the section
python3 tools/beat_report.py analysis.json --start 220 --end 290

# 2. describe the edit in JSON (shot lengths in beats, never seconds)
$EDITOR my_edit/config.json

# 3. timeline (audio in-point is derived from the first cut)
python3 scripts/build_plan.py my_edit/config.json analysis.json plan.json

# 4. silent render, 4 parallel chunks (~2.5 min for 47 s at 1080p on 8 cores)
python3 scripts/render.py plan.json out/ 4

# 5. music + loudness
python3 scripts/mux_video.py plan.json out/video_silent.mp4 final.mp4

# 6. prove it
python3 scripts/verify.py plan.json final.mp4 --sheet sheet.jpg
```

`make demo` runs the whole thing on generated stills + a 120 BPM click track.
`make test` is the same, with assertions (CI entry point).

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
# footage
edit.json ──► cut_clips ──► part_000.mp4 … ──► concat ──► video_silent.mp4 ─┐
audio ──► measure + linear loudnorm ─────────────────────────────────────────┴─► final.mp4

# stills
song ──► analyze_audio ──► analysis.json ─┐
                                          ├─► build_plan ──► plan.json ──► render ──► video_silent.mp4
config.json ─────────────────────────────┘                                      │
song ──► measure + linear loudnorm ─────────────────────────────────────────────┴─► mux ──► final.mp4
                                                                                   │
                                                                            verify ──┴─► PASS / FAIL
```

- **Footage.** Each cut is `trim` + `setpts` + `scale/crop` + `fps` in one
  filter graph; every part shares one format so `-c copy` concat is valid.
  Audio is a separate pass.
- **Stills.** The first cut is snapped to the grid, the music in-point is
  derived from it, every shot is an integer number of beats, and the frame
  count is rounded once — picture and sound cannot drift apart.
- **Onsets.** High-passed frame energy → log flux; tempo by autocorrelation;
  phase by brute force, parabolic refinement, then a local grid refit over the
  peaks inside the excerpt.
- **Render.** Pillow does crop → dolly → effects → grade per frame and pipes
  raw RGB into x264. Chunks render in parallel and are validated by duration.
- **Mux.** Two-pass `loudnorm` applied linearly (no pumping), video copied.
- **Verify.** Decodes the delivery, measures each cut's distance to the nearest
  transient, gates on median/p90, checks loudness, writes a contact sheet.

## Docs

| Document | Contents |
| --- | --- |
| [docs/clip-editing.md](docs/clip-editing.md) | **footage**: ingest, conform (VFR/HDR), selects, cut grammar (J/L, match, action), stills + clips, short-form retention, vertical, sound, QC |
| [docs/python-ffmpeg.md](docs/python-ffmpeg.md) | **the method**: architectures, the frame server, Pillow toolkit, encode settings, parallelism, pitfalls |
| [docs/recipes.md](docs/recipes.md) | **ffmpeg cookbook**: cut, concat, loudnorm, xfade, zoompan, contact sheet, waveform, QC scans |
| [docs/aesthetics.md](docs/aesthetics.md) | **the taste (stills)**: pacing, cut timing, contrast, composition, colour, sound, amateur tells |
| [docs/workflow.md](docs/workflow.md) | editorial workflow and decision rules in depth |
| [docs/theory.md](docs/theory.md) | the maths: onsets, phase, local grid fit, exponential zoom, loudnorm |
| [docs/config.md](docs/config.md) | every config key, defaults, worked examples |
| [docs/troubleshooting.md](docs/troubleshooting.md) | symptom → cause → fix |
| [docs/agents.md](docs/agents.md) | installing the skill in Claude Code / Codex / Cursor / … |
| [SKILL.md](SKILL.md) | the agent-facing skill manifest |

## Tests

```bash
make test        # stills demo render + verify + a footage EDL cut, asserts PASS
make doctor
```

CI runs the same thing on Ubuntu with distro ffmpeg
(`.github/workflows/ci.yml`, Python 3.9 and 3.12).

## Contributing

Issues and pull requests are welcome. Start with
[CONTRIBUTING.md](CONTRIBUTING.md): it covers the one-command test, the rules
for adding a document, and the asset policy (no third-party music, photos or
brand names). Participation is covered by the
[code of conduct](CODE_OF_CONDUCT.md). Small, focused PRs with a `SELFTEST PASS` are easy to merge.

## Licence

MIT — see [LICENSE](LICENSE). The repository ships no music and no photographs:
the demo's stills are generated and its audio is a synthesised click/pad track.
Anything you edit with it is your own responsibility, including the rights to
the music and images you feed it.

---

## 中文

**把视频素材、照片，或者两者混在一起，剪成一条看得下去的短片。**

一份完整可跑的方法参考：用 Python + Pillow + ffmpeg 到底该怎么剪，什么样的剪辑才算好看，
以及两条真正能跑通的流水线：

- **视频素材**：裁切、统一规格、变速、拼接真实片段，可混入照片，最后统一响度
- **静帧卡点**：分析歌曲 → 吸附节拍网格 → Pillow 逐帧渲染 → 混音 → 校验切点

![终端片头 → 闪白进第一镜 → 全程推镜 → 淡出](docs/preview.jpg)

### 它是什么

大多数「用 Python 剪视频」的教程停在 moviepy。这个仓库讲的是剩下的部分：
三种架构怎么选、把原始 RGB 帧喂给 x264 的逐帧服务、真正值得记住的 ffmpeg 命令，
以及把「幻灯片」和「剪辑」区分开的判断。

| 路径 | 你手上有什么 | 流程 |
| --- | --- | --- |
| **视频素材** | 手机片段、录屏、航拍、照片 | `edit.json` → 裁切/统一规格 → 拼接 → 混音 |
| **静帧卡点** | 一文件夹照片 + 一首歌 | 分析 → 节拍网格 → Pillow 逐帧 → 混音 → 校验 |

两条路径交付同一种文件：1920×1080（或 1080×1920）· H.264 crf 15 · AAC 256k ·
−14 LUFS · faststart · 经过校验。不依赖 numpy / moviepy / GUI，只要 Python + Pillow + ffmpeg。

还覆盖：

- 竖屏短视频：钩子、字幕、安全区、模糊填充重构画幅
- 卡点剪辑：按片段内的峰值局部重拟合节拍网格，45 秒内不漂
- 视频里混静帧：慢推 + 统一调色，不让照片像贴上去的
- 变速、J/L cut、动作剪辑、匹配剪辑（有方法说明和命令）
- 分块并行、按时长续渲：中断一次只损失几秒
- 验收器量的是成片，不是计划

### 环境要求

| | | |
| --- | --- | --- |
| Python | 3.9+ | |
| Pillow | 9+（`pip install pillow`） | 只有静帧路径需要 |
| ffmpeg | 带 `libx264` 和 `aac` 的任意构建 | 两条路径都需要 |
| 字体 | 等宽 TTF | 只有终端片头需要 |

ffmpeg 从 `PATH` 查找，也可以用 `FFMPEG` / `FFPROBE` 环境变量指定静态构建。

### 安装

```bash
git clone https://github.com/hajcklll/editor-digital-skill.git video-editing
cd video-editing
pip install pillow
python3 scripts/doctor.py        # 自检：python / Pillow / ffmpeg / x264 / 字体 / 磁盘
```

**作为 agent skill 使用**（Claude Code、Claude.ai，或任何读取 `SKILL.md` 的工具）：

```bash
cp -R video-editing ~/.claude/skills/video-editing     # 个人级
# 或：mkdir -p .claude/skills && cp -R video-editing .claude/skills/
```

Codex / Cursor / Windsurf 等见 [docs/agents.md](docs/agents.md)。

### 快速开始 · 视频素材

```jsonc
// edit.json —— 一个对象就是一刀，时间是源素材里的秒数
{
  "video": {"width": 1080, "height": 1920, "fps": 30, "crf": 15},
  "clips": [
    {"source": "footage/A001.MP4", "in": 12.4, "out": 14.9},
    {"source": "footage/phone.mov", "in": 3.0, "out": 4.2, "focus": [0.4, 0.5]},
    {"source": "stills/cover.jpg", "duration": 1.6, "zoom": [1.0, 1.08]},
    {"source": "footage/drone.mp4", "in": 8.0, "out": 11.0, "speed": 0.5}
  ],
  "audio": {"source": "audio/music.m4a", "start": 42.0, "fade_out": 2.0}
}
```

```bash
python3 scripts/cut_clips.py edit.json build/ 4
# build/final.mp4
```

每一刀在滤镜图里裁切、统一到同一尺寸/帧率、只编码一次，然后 `-c copy` 拼接，
最后两遍线性响度混音。分块是否完成按时长 + 帧数判断，所以 `--force` 和续渲都安全。

### 快速开始 · 静帧卡点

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

`make demo` 用生成的静帧 + 120 BPM 节拍轨跑完整流程；`make test` 是同一套加断言（CI 入口）。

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
# 视频素材
edit.json ──► cut_clips ──► part_000.mp4 … ──► 拼接 ──► 无声视频 ─┐
音频 ──► 测量 + 线性响度归一化 ────────────────────────────────────┴─► final.mp4

# 静帧卡点
歌曲 ──► analyze_audio ──► analysis.json ─┐
                                          ├─► build_plan ──► plan.json ──► render ──► 无声视频
配置 ────────────────────────────────────┘                                    │
歌曲 ──► 测量 + 线性响度归一化 ───────────────────────────────────────────────┴─► 混流 ──► final.mp4
                                                                              │
                                                                       verify ──┴─► PASS / FAIL
```

- **视频素材**：每一刀在一条滤镜图里完成 `trim` + `setpts` + `scale/crop` + `fps`，
  所有分块规格一致，`-c copy` 拼接才成立；音频单独一遍处理。
- **静帧**：第一刀吸附到网格，音乐入点由它反推，每镜整数拍，总帧数只在最后取整一次。
- **起音检测**：高频帧能量 → 对数通量；自相关求速度；粗搜索 + 抛物线细化求相位，
  最后用片段内的峰值做局部网格重拟合。
- **渲染**：Pillow 逐帧做裁切 → 推镜 → 特效 → 调色，原始 RGB 直接管道给 x264；分块并行，按时长续渲。
- **混流**：两遍 `loudnorm` 线性应用（不抽吸），视频流直接复制。
- **验收**：解码成片，量每一刀到最近真实瞬态的距离，按中位数/p90 判定，再查响度，可选输出联系表。

### 文档

| 文档 | 内容 |
| --- | --- |
| [docs/clip-editing.md](docs/clip-editing.md) | **视频素材**：素材整理、统一规格（VFR/HDR）、选片、剪辑语法（J/L、匹配、动作）、静帧混剪、短视频留存、竖屏、声音、质检 |
| [docs/python-ffmpeg.md](docs/python-ffmpeg.md) | **方法**：三种架构选型、逐帧管道、Pillow 工具箱、编码参数、并行与续渲、常见坑 |
| [docs/recipes.md](docs/recipes.md) | **命令手册**：截取、拼接、响度归一化、xfade、zoompan、联系表、波形、质检 |
| [docs/aesthetics.md](docs/aesthetics.md) | **审美（静帧）**：能量曲线、镜头时长、切点时机、对比、构图、色彩、声音、业余感信号 |
| [docs/workflow.md](docs/workflow.md) | 编辑流程与决策规则 |
| [docs/theory.md](docs/theory.md) | 背后的数学：起音、相位、局部网格拟合、指数推镜、响度 |
| [docs/config.md](docs/config.md) | 全部配置项与默认值 |
| [docs/troubleshooting.md](docs/troubleshooting.md) | 症状 → 原因 → 修法 |
| [docs/agents.md](docs/agents.md) | 装进 Claude Code / Codex / Cursor 等 |
| [SKILL.md](SKILL.md) | 面向 agent 的 skill 说明 |

> 文档正文目前是英文（agent 与英文语境下更通用）；中文说明以本 README 为准。

### 测试

```bash
make test        # 静帧 demo 渲染 + 校验 + 一次视频 EDL 剪辑，断言 PASS
make doctor
```

CI（`.github/workflows/ci.yml`）在 Ubuntu 上用系统 ffmpeg 跑同一套流程，
覆盖 Python 3.9 与 3.12。

### 参与贡献

欢迎提 issue 和 PR，先看 [CONTRIBUTING.md](CONTRIBUTING.md)：里面写了怎么用一条命令跑测试、
新增文档的规范，以及素材政策（不引入第三方音乐、照片或品牌名）。
改动小而聚焦、并且 `SELFTEST PASS` 的 PR 最容易合入。

### 许可

MIT，见 [LICENSE](LICENSE)。仓库不包含任何音乐与照片：demo 的静帧是生成的，
音频是合成的节拍/铺底音。你用本工具剪辑的素材（尤其是音乐版权）由你自己负责。

SHELL := /bin/bash
PY ?= python3

# ffmpeg is located on PATH by default; override on machines with a static build:
#   make demo FFMPEG=/opt/ffmpeg/bin/ffmpeg FFPROBE=/opt/ffmpeg/bin/ffprobe
export FFMPEG
export FFPROBE

BUILD ?= build
CONFIG ?= examples/config.demo.json

.PHONY: all doctor demo test run clean distclean fixtures

all: demo

## doctor: check python, Pillow, ffmpeg, libx264, font, disk
doctor:
	$(PY) scripts/doctor.py

## fixtures: regenerate the demo stills + click track
fixtures:
	$(PY) tools/make_fixtures.py examples/assets

## demo: render the bundled demo and verify it
demo:
	@mkdir -p $(BUILD)
	$(PY) scripts/analyze_audio.py examples/assets/click.wav $(BUILD)/analysis.json \
		--min-bpm 100 --max-bpm 140
	$(PY) scripts/build_plan.py $(CONFIG) $(BUILD)/analysis.json $(BUILD)/plan.json
	$(PY) scripts/render.py $(BUILD)/plan.json $(BUILD)/out 4
	$(PY) scripts/mux_video.py $(BUILD)/plan.json $(BUILD)/out/video_silent.mp4 \
		$(BUILD)/demo.mp4
	$(PY) scripts/verify.py $(BUILD)/plan.json $(BUILD)/demo.mp4 \
		--sheet $(BUILD)/sheet.jpg

## test: demo + assert PASS (CI entry point)
test:
	bash tools/selftest.sh

## run: render a real project (make run CONFIG=path/to/config.json)
run:
	@mkdir -p $(BUILD)
	$(PY) scripts/analyze_audio.py $(CONFIG) $(BUILD)/analysis.json
	$(PY) scripts/build_plan.py $(CONFIG) $(BUILD)/analysis.json $(BUILD)/plan.json
	$(PY) scripts/render.py $(BUILD)/plan.json $(BUILD)/out 4
	$(PY) scripts/mux_video.py $(BUILD)/plan.json $(BUILD)/out/video_silent.mp4 \
		$(BUILD)/final.mp4
	$(PY) scripts/verify.py $(BUILD)/plan.json $(BUILD)/final.mp4 \
		--sheet $(BUILD)/sheet.jpg

## clean: remove render output, keep analysis/plan
clean:
	rm -rf $(BUILD)/out $(BUILD)/demo.mp4 $(BUILD)/video_silent.mp4

## distclean: remove the whole build directory and caches
distclean:
	rm -rf $(BUILD) scripts/__pycache__ tools/__pycache__

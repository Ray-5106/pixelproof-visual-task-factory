# PixelProof: Visual Task Factory

Innodata AI Hackathon 2026, Challenge 02 (Visual Task Factory). Team Phoenix Horizons, Chennai Institute of Technology.

PixelProof is a reusable system that generates visual questions with answers that are known by construction, checks every answer a second time from the rendered pixels, and then measures how well multimodal AI models actually read images.

**Demo video (2 min 46 s):** https://ray-5106.github.io/pixelproof-visual-task-factory/

## What it does

1. **Generates** 8 families of visual tasks: bar charts, line charts, pie charts, counting shapes, spatial relations, tables, analogue clocks and coloured grids. There are 25 question types in total, each at 3 difficulty levels.
2. **Varies** every scene in 4 ways. *base* is the clean image. *restyle* changes the theme, palette and font size. *stress* adds low resolution, blur, noise and heavy JPEG to the restyle. *edit* is a contrast pair: the smallest change to the scene that changes the right answer.
3. **Verifies** each answer twice. The answer comes from the scene data, and a separate verifier then measures the drawn pixels (bar heights, slice areas, blob counts, clock hand angles, cell colours). If the two disagree in any of the 4 images, the item is dropped. Questions that a person could not answer with confidence (bars too close, clock hands overlapping) are rejected before rendering.
4. **Evaluates** any vision model through Ollama (local) or the Gemini API, with a strict answer parser for each answer type.
5. **Reports** everything in one HTML page: the task set, the validation evidence, accuracy by family and difficulty, robustness across looks, contrast pair scores and examples of mistakes.

## Setup (Windows, macOS or Linux)

You need Python 3.10 or newer.

```
pip install -r requirements.txt
```

Only Pillow and NumPy are needed. Everything else uses the Python standard library.

## Quick start

```
python -m pixelproof all --out data --seed 7 --per-cell 6
```

This command builds 576 tasks from 144 scenes in about 15 seconds. It then validates them, scores the oracle and random baselines, and writes `data/report.html`. The same seed always gives byte-identical images and answers.

## Testing real models

**Ollama (local, free).** Install Ollama from https://ollama.com/download, then:

```
ollama pull qwen2.5vl:3b
python -m pixelproof eval --data data --model ollama:qwen2.5vl:3b
```

**Gemini (free API key).** Create a key at https://aistudio.google.com/apikey, then:

```
set GEMINI_API_KEY=your-key            (Windows)
export GEMINI_API_KEY=your-key         (macOS or Linux)
python -m pixelproof eval --data data --model gemini:gemini-3.5-flash-lite
```

On Windows you can instead double-click `run_ollama.bat` or `run_gemini.bat`.

Every answer is saved as soon as it arrives. If a run stops (for example because the free quota ran out), run the same command again and it carries on from where it stopped. The report updates after every run. Useful options:

```
--limit 100              only the first 100 tasks
--variants base,edit     only some of the 4 images per scene
--families clock,grid    only some families
```

## Commands

| Command | What it does |
|---|---|
| `python -m pixelproof all` | generate, validate, score the baselines, write the report |
| `python -m pixelproof generate --per-cell 10 --seed 42` | make a new task set (any size, any seed) |
| `python -m pixelproof validate --data data` | repeatability, verifier power, answer checker, balance, uniqueness, contrast pairs |
| `python -m pixelproof eval --data data --model <model>` | score `oracle`, `random`, `ollama:<name>` or `gemini:<name>` |
| `python -m pixelproof report --data data` | rebuild `report.html` |

## Output format

`data/tasks.jsonl` has one task per line:

```json
{"id": "clock-hard-002-edit", "family": "clock", "qtype": "time", "difficulty": "hard",
 "variant": "edit", "group": "clock-hard-002", "question": "What time does the clock show?",
 "answer": "7:20", "answer_type": "time", "tol": 2, "choices": [],
 "params": {"scene": {...}, "question": {...}}, "style": {...},
 "verification": {"method": "pixel re-measurement", "derived": "7:20", "passed": true},
 "image": "images/clock-hard-002-edit.png", "image_sha256": "<hash of the decoded pixels>"}
```

Other files: `manifest.json` holds the settings and every rejected candidate with its reason. `validation.json` holds the validation evidence. `results/<model>.jsonl` holds each model reply, the parsed answer and whether it was right. `report.html` is the full report.

## Adding a new task family

Write a module in `pixelproof/families/` with a `NAME`, a `QTYPES` list and 5 functions: `make_scene`, `make_question` (returns the question or a rejection reason), `render`, `verify` (reads the answer back from pixels) and `counterfactual` (the minimal edit). Then register it in `families/__init__.py`. The pipeline, validation, evaluation and report pick it up automatically.

## Project layout

```
pixelproof/
  common.py      seeding, themes, fonts, stress transform, pixel tools
  families/      bar, line, pie, objects (counting, spatial), table, clock, grid
  generate.py    scene, gate, render, verify, contrast pair, save
  validate.py    evidence that the set is correct, varied and repeatable
  answers.py     prompts, reply parser, tolerant answer checking
  models.py      oracle, random, Ollama and Gemini adapters
  evaluate.py    resumable model runs
  report.py      single-file HTML report
data/            the submitted task set, results and report
```

## Licence

MIT

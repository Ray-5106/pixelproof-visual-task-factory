# PixelProof: technical note

Team Phoenix Horizons, Chennai Institute of Technology. Innodata AI Hackathon 2026, Visual Task Factory.

## The problem

Vision language models can describe a picture well and still get the details wrong. They miscount objects, misread clock hands, pick the wrong bar and change their answer when the same chart is drawn in a different colour. To measure this properly you need a large and varied supply of image questions whose answers are certainly correct. Hand labelling is slow and has its own errors, and scraped benchmarks leak into training data. PixelProof generates fresh tasks on demand and proves that every answer is right before any model sees it.

## Design

**Scenes first, pixels second.** Every task starts as a small data structure (bar values, shape positions and sizes, the hour and minute, cell colours) built from a seeded random generator. The answer is computed from that data, so it is known before anything is drawn. The renderer then draws the scene with Pillow, without anti-aliasing on the data marks, so that each mark has an exact, known colour.

**Ambiguity gate.** A question is only kept if a careful person could answer it with confidence. Bars and slices must differ by at least 4 units, the line series being compared must differ by at least 6, clock hands must be at least 15 degrees apart, the nearest object must be at least 1.3 times closer than the next one, and objects must not overlap. In the submitted set, 56 candidate questions were rejected this way and replaced.

**Independent pixel verification.** Each family has a verifier that reads the answer back from the rendered image without looking at the scene data. For bar charts it finds the runs of bar-coloured columns and measures their tops. For pie charts it counts the pixels of each slice colour. For counting it finds the connected components and classifies each blob by how much of its bounding box it fills (square about 1.0, circle about 0.79, triangle about 0.5). For clocks it measures the angle of the hand pixels in 2 rings, one that only the minute hand reaches and one for the hour hand. For grids it reads the colour at each cell centre, and for line charts it finds each marker's centre. An item is kept only if the verifier agrees with the stored answer in every image of the scene. Tables cannot be read back without OCR, so they pass a legibility gate instead: every value must fit inside its cell and the font must be at least 12 px.

**4 images per scene.** *base* is the clean image. *restyle* changes the theme (light, dark or paper), the palette and the font size. *stress* adds 60% resolution loss, blur, Gaussian noise and JPEG at quality 35 to the restyle. *edit* is a contrast pair: the smallest change to the scene that changes the right answer, such as swapping the 2 tallest bars, moving the minute hand, removing one target shape, mirroring the scene or recolouring one cell. The edit is pixel-verified like everything else. This tells apart a model that reads the image from one that guesses from habit: the guesser cannot get both images of a pair right.

**Strict, tolerant scoring.** Each answer type has its own parser: an option from a list, a whole number, a number with a tolerance (for reading values off charts), yes or no, or a time with a tolerance in minutes. The parser accepts natural phrasing such as "The tallest bar is E." and Markdown bold, and it scores wrong answers as wrong.

## Evidence of correctness (submitted set: seed 7, 576 tasks, 144 scenes)

| Check | Result |
|---|---|
| Repeatability: regenerate from the same seed | 576 of 576 images pixel-identical and answers identical, also on a second machine with different library versions |
| Pixel verification during generation | all kept items agree in all 4 images. 1 candidate was dropped because the pixels could not confirm it |
| Verifier power: give each verifier a wrong answer | 378 of 378 wrong answers rejected |
| Answer checker: right answers in 4 phrasings, then wrong answers | 576 of 576 accepted, 576 of 576 rejected |
| Contrast pairs change the answer | 144 of 144 |
| Duplicate images or scenes | 0 and 0 |
| Baselines | oracle 100%, random guessing about 21% |

## Meaningful variation

The set has 8 families, 25 question types, 3 difficulty levels per family (more bars, more series, smaller and more numerous shapes, no clock numerals, larger tables), 3 looks per scene and a contrast pair per scene. Yes and no answers are balanced and option lists are shuffled, so a model cannot score by always picking the first option. Any seed and any size can be generated: `--per-cell 50` gives 4,800 tasks in a few minutes on a laptop.

## What the model results show

See `data/report.html`, which is rebuilt after every model run. It shows accuracy by family and difficulty, the drop from *base* to *stress*, how often a model changes its answer between looks of the same scene, the contrast pair score, the weakest question types and example mistakes for every model.

## Limitations

The images are synthetic and clean by design, so a high score here does not prove a model reads real-world photos well. Table answers are protected by the legibility gate, not by reading the pixels back. Text is drawn with Pillow's built-in font. We checked that a second machine with different Pillow, NumPy, FreeType and Python versions produced the same pixels for all 576 images. A much older or newer font engine could still change text pixels slightly, and because every image's pixel hash is stored, any change would show up in the validation.

## Extending it

A new family is one module with a `NAME`, a `QTYPES` list and 5 functions (`make_scene`, `make_question`, `render`, `verify`, `counterfactual`). Generation, validation, evaluation and the report pick it up with no other changes. New models need one adapter class with an `ask(image, prompt, task)` method.

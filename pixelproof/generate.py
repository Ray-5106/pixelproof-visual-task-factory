"""Generate a verified visual task set.

For each family, difficulty and slot:
  1. build a random scene from a seed (so the same seed always gives the same scene)
  2. ask a question about it; reject it if the answer would be ambiguous to a human
  3. render 3 looks of the same scene: base, restyle, stress (low resolution, noise, blur, JPEG)
  4. make a contrast pair: the smallest edit to the scene that changes the right answer
  5. re-measure the answer from the rendered pixels with a separate verifier; if the
     pixels disagree with the stored answer in ANY image, the whole item is thrown away
"""
import json
import time
from collections import Counter
from pathlib import Path

import numpy as np

from .answers import is_correct
from .common import (VARIANT_NAMES, Task, degrade, make_rng, pixel_sha256, png_bytes,
                     style_for_variant, sub_seed)
from .families import DIFFICULTIES, FAMILIES, VERIFY_TOL

VERSION = "1.0"


def _verify_ok(fam_name, derived, q):
    if derived is None:
        return False
    if fam_name == "table":
        return derived == "LEGIBLE"
    at = q["answer_type"]
    return is_correct(derived, q["answer"], at, VERIFY_TOL.get(at, 0))


def generate(out_dir, per_cell=4, seed=7, families=None, difficulties=None,
             variants=4, max_tries=60, quiet=False):
    t0 = time.time()
    out = Path(out_dir)
    (out / "images").mkdir(parents=True, exist_ok=True)
    families = families or list(FAMILIES)
    difficulties = difficulties or DIFFICULTIES
    tasks, rejected, accepted_scenes, pixel_fail, balanced_redraws = [], Counter(), 0, 0, 0
    seen_scenes = set()

    for fam_name in families:
        fam = FAMILIES[fam_name]
        for diff in difficulties:
            for k in range(per_cell):
                qtype = fam.QTYPES[k % len(fam.QTYPES)]
                group = f"{fam_name}-{diff}-{k:03d}"
                for attempt in range(max_tries):
                    rng = make_rng(seed, fam_name, diff, k, attempt)
                    scene = fam.make_scene(rng, diff)
                    if scene is None:
                        rejected[(fam_name, "objects could not be placed without overlap")] += 1
                        continue
                    q, why = fam.make_question(scene, qtype, rng, diff)
                    if q is None:
                        rejected[(fam_name, "ambiguity gate: " + why)] += 1
                        continue
                    if q["answer_type"] == "yesno":
                        want = "yes" if (k // len(fam.QTYPES)) % 2 == 0 else "no"
                        if q["answer"] != want:
                            balanced_redraws += 1
                            continue
                    if q.get("choices"):
                        q["choices"] = rng.sample(q["choices"], len(q["choices"]))
                    rendered, ok = [], True
                    for v in range(min(variants, 3)):
                        style = style_for_variant(v, make_rng(seed, group, "style"))
                        img, layout = fam.render(scene, style)
                        derived = fam.verify(np.asarray(img), layout, q, qtype)
                        if not _verify_ok(fam_name, derived, q):
                            ok = False
                            pixel_fail += 1
                            rejected[(fam_name, f"pixel check disagreed ({VARIANT_NAMES[v]})")] += 1
                            break
                        if style.stress:
                            img = degrade(img, sub_seed(seed, group, "noise"))
                        rendered.append((v, style, img, derived, scene, q))
                    if ok and variants >= 4:
                        # contrast pair: smallest edit to the scene that changes the right answer
                        cf = fam.counterfactual(scene, q, qtype, make_rng(seed, group, "edit", attempt), diff)
                        if cf is None:
                            rejected[(fam_name, "no clean minimal edit for this scene")] += 1
                            continue
                        scene2, ans2 = cf
                        q2 = dict(q, answer=ans2)
                        if is_correct(ans2, q["answer"], q["answer_type"], q.get("tol", 0)):
                            rejected[(fam_name, "edit did not change the answer enough")] += 1
                            continue
                        style = style_for_variant(3, None)
                        img, layout = fam.render(scene2, style)
                        derived = fam.verify(np.asarray(img), layout, q2, qtype)
                        if not _verify_ok(fam_name, derived, q2):
                            pixel_fail += 1
                            rejected[(fam_name, "pixel check disagreed (edit)")] += 1
                            continue
                        rendered.append((3, style, img, derived, scene2, q2))
                    if not ok:
                        continue
                    keys = {json.dumps([fam_name, r[4]], sort_keys=True, default=_json_default) for r in rendered}
                    if keys & seen_scenes or len(keys) < (2 if variants >= 4 else 1):
                        rejected[(fam_name, "same scene as an earlier item")] += 1
                        continue
                    seen_scenes |= keys
                    accepted_scenes += 1
                    for v, style, img, derived, sc, qq in rendered:
                        tid = f"{group}-{VARIANT_NAMES[v]}"
                        b = png_bytes(img)
                        (out / "images" / f"{tid}.png").write_bytes(b)
                        extra = {k2: v2 for k2, v2 in qq.items()
                                 if k2 not in ("question", "answer", "answer_type", "choices", "tol")}
                        tasks.append(Task(
                            id=tid, family=fam_name, qtype=qtype, difficulty=diff,
                            variant=VARIANT_NAMES[v], group=group, question=qq["question"],
                            answer=qq["answer"], answer_type=qq["answer_type"],
                            choices=qq.get("choices", []), tol=qq.get("tol", 0),
                            seed=sub_seed(seed, fam_name, diff, k, attempt),
                            params=dict(scene=sc, question=extra), style=style.as_dict(),
                            verification=dict(
                                method="legibility gate" if fam_name == "table" else "pixel re-measurement",
                                derived=derived, passed=True),
                            image=f"images/{tid}.png", image_sha256=pixel_sha256(img)))
                    break
                else:
                    rejected[(fam_name, "gave up after max tries")] += 1
            if not quiet:
                print(f"  {fam_name:14s} {diff:6s} done")

    with open(out / "tasks.jsonl", "w", encoding="utf-8") as f:
        for t in tasks:
            f.write(json.dumps(t.to_json(), default=_json_default) + "\n")
    manifest = dict(
        version=VERSION, seed=seed, per_cell=per_cell, variants=variants,
        families=families, difficulties=difficulties, n_tasks=len(tasks),
        n_scenes=accepted_scenes, pixel_check_failures=pixel_fail,
        yesno_balance_redraws=balanced_redraws,
        rejections=[dict(family=f, reason=r, count=c) for (f, r), c in sorted(rejected.items())],
        seconds=round(time.time() - t0, 1))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return tasks, manifest


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    raise TypeError(type(o))


def load_tasks(data_dir):
    with open(Path(data_dir) / "tasks.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]

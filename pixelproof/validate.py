"""Evidence that the task set is correct, varied and repeatable.

Checks:
  1. Repeatability: regenerate from the same seed and compare every image (pixel hash) and answer.
  2. Verifier power: feed each verifier a WRONG answer and confirm it rejects it.
  3. Answer checker: correct answers written in messy ways pass, wrong answers fail.
  4. Balance: yes/no split, where the right option sits in the list, spread of counts.
  5. Uniqueness: no two different scenes share an image or a scene.
  6. Contrast pairs: every edit image really has a different answer from its base image.
"""
import json
import random
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from .answers import is_correct, parse
from .common import Style
from .families import FAMILIES, VERIFY_TOL
from .generate import _verify_ok, generate, load_tasks


def _mutate(t, rng):
    a, at = t["answer"], t["answer_type"]
    if at == "int":
        return a + 1 if (a == 0 or rng.random() < 0.5) else a - 1
    if at == "number":
        return a + (max(t["tol"], VERIFY_TOL["number"]) + 3) * rng.choice([-1, 1])
    if at == "label":
        return rng.choice([c for c in t["choices"] if c != a])
    if at == "yesno":
        return "no" if a == "yes" else "yes"
    if at == "time":
        h, m = map(int, a.split(":"))
        m2 = (m + 6 + int(t["tol"])) % 60
        return f"{h}:{m2:02d}"


def _messy(a, at):
    return [str(a), f"The answer is {a}.", f"**{a}**", f"I think it is {a}"]



def validate(data_dir, quiet=False):
    data_dir = Path(data_dir)
    man = json.loads((data_dir / "manifest.json").read_text())
    tasks = load_tasks(data_dir)
    rng = random.Random(0)
    rep = dict(n_tasks=len(tasks), n_scenes=man["n_scenes"])

    # 1. repeatability
    with tempfile.TemporaryDirectory() as tmp:
        again, _ = generate(tmp, man["per_cell"], man["seed"], man["families"],
                            man["difficulties"], man["variants"], quiet=True)
        b = {t.id: (t.image_sha256, t.answer) for t in again}
    same = sum(1 for t in tasks if b.get(t["id"]) == (t["image_sha256"], t["answer"]))
    rep["repeatability"] = dict(identical=same, total=len(tasks), rate=same / max(1, len(tasks)))

    # 2. verifier power: does the pixel check catch a wrong answer?
    caught, tried = Counter(), Counter()
    for t in tasks:
        if t["family"] == "table" or t["variant"] == "stress":
            continue
        fam = FAMILIES[t["family"]]
        st = t["style"]
        img, layout = fam.render(t["params"]["scene"], Style(st["theme"], st["palette"], st["font_scale"], False))
        q = dict(t["params"]["question"], answer=_mutate(t, rng), answer_type=t["answer_type"])
        derived = fam.verify(np.asarray(img), layout, q, t["qtype"])
        tried[t["family"]] += 1
        caught[t["family"]] += int(not _verify_ok(t["family"], derived, q))
    rep["verifier_mutation_test"] = {f: dict(wrong_answers=tried[f], rejected=caught[f]) for f in tried}

    # 3. answer checker
    ok_right = ok_wrong = n = 0
    for t in tasks:
        n += 1
        right = all(is_correct(parse(s, t["answer_type"], t["choices"]), t["answer"], t["answer_type"], t["tol"])
                    for s in _messy(t["answer"], t["answer_type"]))
        w = _mutate(t, rng)
        wrong = not is_correct(parse(str(w), t["answer_type"], t["choices"]), t["answer"], t["answer_type"], t["tol"])
        ok_right += right
        ok_wrong += wrong
    rep["answer_checker"] = dict(tasks=n, right_answers_accepted=ok_right, wrong_answers_rejected=ok_wrong)

    # 4. balance
    base = [t for t in tasks if t["variant"] == "base"]
    yn = [t["answer"] for t in base if t["answer_type"] == "yesno"]
    lab = [t for t in base if t["answer_type"] == "label"]
    first = sum(t["choices"].index(t["answer"]) == 0 for t in lab)
    last = sum(t["choices"].index(t["answer"]) == len(t["choices"]) - 1 for t in lab)
    expect = sum(1.0 / len(t["choices"]) for t in lab)
    ints = [t["answer"] for t in base if t["answer_type"] == "int"]
    rep["balance"] = dict(
        yes_share=round(yn.count("yes") / max(1, len(yn)), 2), yesno_items=len(yn),
        label_items=len(lab), answer_listed_first=first, answer_listed_last=last,
        expected_first_if_random=round(expect, 1),
        int_answers=dict(min=min(ints) if ints else None, max=max(ints) if ints else None,
                         distinct=len(set(ints))))

    # 5. uniqueness across scenes (variants of one scene are meant to match)
    shas = Counter(t["image_sha256"] for t in tasks)
    scenes = Counter(json.dumps(t["params"]["scene"], sort_keys=True) for t in base)
    per_q = defaultdict(set)
    for t in base:
        per_q[(t["family"], t["qtype"])].add(json.dumps(t["answer"]))
    rep["uniqueness"] = dict(
        duplicate_images=sum(c - 1 for c in shas.values() if c > 1),
        duplicate_scenes=sum(c - 1 for c in scenes.values() if c > 1),
        distinct_answers_per_question_type=round(
            sum(len(v) for v in per_q.values()) / max(1, len(per_q)), 1))

    # 6. contrast pairs: the edit must change the answer
    by_g = defaultdict(dict)
    for t in tasks:
        by_g[t["group"]][t["variant"]] = t
    pairs = [g for g in by_g.values() if "base" in g and "edit" in g]
    changed = sum(not is_correct(g["edit"]["answer"], g["base"]["answer"], g["base"]["answer_type"], g["base"]["tol"])
                  for g in pairs)
    rep["contrast_pairs"] = dict(pairs=len(pairs), answer_changed=changed)

    # coverage
    cov = defaultdict(int)
    for t in base:
        cov[f"{t['family']}/{t['qtype']}"] += 1
    rep["coverage"] = dict(families=len({t["family"] for t in tasks}),
                           question_types=len(cov), by_question_type=dict(sorted(cov.items())))
    rep["rejections"] = man["rejections"]
    rep["pixel_check_failures_during_generation"] = man["pixel_check_failures"]
    (data_dir / "validation.json").write_text(json.dumps(rep, indent=2))
    if not quiet:
        print(json.dumps({k: v for k, v in rep.items() if k not in ("rejections", "coverage")}, indent=2))
    return rep

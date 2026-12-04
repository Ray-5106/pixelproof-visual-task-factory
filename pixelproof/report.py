"""Build one self-contained HTML report: the task set, the validation evidence and every model's results."""
import base64
import html
import io
import json
from collections import defaultdict
from pathlib import Path

from PIL import Image

from .families import DIFFICULTIES, FAMILIES
from .generate import load_tasks

VARIANTS = ["base", "restyle", "stress", "edit"]
LOOKS = VARIANTS[:3]
COLOURS = ["#1f77cd", "#e4572e", "#2ca02c", "#9467bd", "#ff9f1c", "#17becf", "#8c564b"]
NICE = {"bar_chart": "Bar charts", "line_chart": "Line charts", "pie_chart": "Pie charts",
        "count_shapes": "Counting shapes", "spatial": "Spatial relations", "table": "Tables",
        "clock": "Analogue clocks", "grid": "Coloured grids"}


def _thumb(path, w=260):
    im = Image.open(path).convert("RGB")
    im = im.resize((w, int(im.height * w / im.width)))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=72)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def _e(x):
    return html.escape(str(x))


def _pct(a, n):
    return f"{100 * a / n:.0f}%" if n else "n/a"


def _load_results(data_dir):
    res = {}
    for p in sorted((data_dir / "results").glob("*.jsonl")) if (data_dir / "results").exists() else []:
        last = {}
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("error") is None:
                    last[r["id"]] = r
        if last:
            res[next(iter(last.values()))["model"]] = last
    order = lambda m: (m in ("oracle", "random"), m)
    return dict(sorted(res.items(), key=lambda kv: order(kv[0])))


def _acc(rows):
    return sum(r["correct"] for r in rows), len(rows)


def _bar_svg(series, cats, title):
    """Grouped horizontal bar chart: series = {model: {cat: accuracy 0..1}}."""
    models = list(series)
    rowh, barh = 12 * len(models) + 14, 11
    W, left = 760, 170
    H = 40 + rowh * len(cats) + 24 * ((len(models) + 3) // 4)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{_e(title)}">']
    for g in range(0, 101, 25):
        x = left + (W - left - 40) * g / 100
        out.append(f'<line x1="{x}" y1="22" x2="{x}" y2="{22 + rowh * len(cats)}" stroke="#ddd"/>'
                   f'<text x="{x}" y="16" font-size="11" text-anchor="middle" fill="#666">{g}%</text>')
    for i, c in enumerate(cats):
        y = 26 + i * rowh
        out.append(f'<text x="{left - 8}" y="{y + rowh / 2}" font-size="12" text-anchor="end" fill="#222">{_e(NICE.get(c, c))}</text>')
        for j, m in enumerate(models):
            v = series[m].get(c)
            if v is None:
                continue
            w = (W - left - 40) * v
            out.append(f'<rect x="{left}" y="{y + j * 12}" width="{w:.1f}" height="{barh}" fill="{COLOURS[j % len(COLOURS)]}"/>'
                       f'<text x="{left + w + 4:.1f}" y="{y + j * 12 + 9}" font-size="10" fill="#333">{100 * v:.0f}</text>')
    ly = 34 + rowh * len(cats)
    for j, m in enumerate(models):
        x = left + (j % 4) * 150
        yy = ly + (j // 4) * 20
        out.append(f'<rect x="{x}" y="{yy}" width="12" height="12" fill="{COLOURS[j % len(COLOURS)]}"/>'
                   f'<text x="{x + 18}" y="{yy + 10}" font-size="12" fill="#222">{_e(m)}</text>')
    out.append("</svg>")
    return "".join(out)


def build_report(data_dir, out_name="report.html"):
    data_dir = Path(data_dir)
    man = json.loads((data_dir / "manifest.json").read_text())
    val_p = data_dir / "validation.json"
    val = json.loads(val_p.read_text()) if val_p.exists() else None
    tasks = load_tasks(data_dir)
    by_id = {t["id"]: t for t in tasks}
    results = _load_results(data_dir)
    fams = [f for f in FAMILIES if any(t["family"] == f for t in tasks)]

    h = []
    h.append(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PixelProof report</title>
<style>
body{{font-family:Arial,Helvetica,sans-serif;margin:0;background:#f6f7f9;color:#1d2330}}
main{{max-width:1080px;margin:0 auto;padding:28px 22px 60px}}
h1{{font-size:30px;margin:0 0 4px}} h2{{font-size:21px;margin:38px 0 10px;border-bottom:2px solid #dfe3ea;padding-bottom:6px}}
h3{{font-size:16px;margin:20px 0 8px}} p,li{{line-height:1.5}} .muted{{color:#5d6675}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:18px 0}}
.card{{background:#fff;border:1px solid #e3e6ec;border-radius:10px;padding:14px}}
.card b{{display:block;font-size:24px}} .card span{{font-size:12px;color:#5d6675}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:13px;margin:8px 0}}
th,td{{border:1px solid #e3e6ec;padding:6px 8px;text-align:left;vertical-align:top}} th{{background:#eef1f5}}
td.n{{text-align:right;font-variant-numeric:tabular-nums}}
.gal{{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}}
.tile{{background:#fff;border:1px solid #e3e6ec;border-radius:10px;padding:8px;font-size:12.5px}}
.tile img{{width:100%;border-radius:6px;border:1px solid #eee}} .ok{{color:#1a7f37}} .bad{{color:#c62828}}
code{{background:#eef1f5;padding:1px 4px;border-radius:4px}}
</style></head><body><main>
<h1>PixelProof: Visual Task Factory</h1>
<p class="muted">Synthetic visual tasks with answers that are known by construction and then checked again from the pixels.
Seed {man['seed']}, {man['per_cell']} scenes per family and difficulty, {man['variants']} looks per scene, built in {man['seconds']} s.</p>""")

    verified_cells = sum(1 for t in tasks if t["verification"]["method"] == "pixel re-measurement")
    cards = [(man["n_tasks"], "tasks (image + question + answer)"), (man["n_scenes"], "distinct scenes"),
             (len(fams), "task families"),
             (len({(t['family'], t['qtype']) for t in tasks}), "question types"),
             (_pct(verified_cells, len(tasks)), "answers re-checked from pixels")]
    if val:
        cards.append((_pct(val["repeatability"]["identical"], val["repeatability"]["total"]), "identical on regeneration"))
    h.append('<div class="cards">' + "".join(f'<div class="card"><b>{_e(a)}</b><span>{_e(b)}</span></div>' for a, b in cards) + "</div>")

    # ---------------- how it works
    h.append("""<h2>How each task is made</h2><ol>
<li><b>Build a scene from a seed.</b> The scene is data (bar values, shape positions, the time on a clock), so the right answer is known before anything is drawn. The same seed always gives the same scene.</li>
<li><b>Ask a question and gate it.</b> If a human could not answer it with confidence (two bars within 4 units, clock hands overlapping, two shapes equally close), the item is thrown away and a new scene is drawn.</li>
<li><b>Render 3 looks of the same scene.</b> <i>base</i> (clean, light theme), <i>restyle</i> (new theme, palette and font size) and <i>stress</i> (the restyle at lower resolution, with blur, noise and heavy JPEG). The answer does not change, so a good model should not change its answer either.</li>
<li><b>Make a contrast pair.</b> A 4th image, <i>edit</i>, makes the smallest change to the scene that changes the right answer: swap the two tallest bars, move the minute hand, remove one triangle, mirror the scene. A model that really reads the image gets both right. A model that guesses from habit cannot.</li>
<li><b>Check the answer again from the pixels.</b> A separate verifier measures the drawn image (bar heights, slice areas, blob counts, hand angles, cell colours) without looking at the scene data. If it disagrees in any of the 4 images, the whole item is dropped. Tables are checked for legibility instead (every value fits its cell, font of at least 12 px).</li>
<li><b>Score models with a strict parser.</b> Replies are parsed by answer type (option, whole number, number with tolerance, yes or no, time) and compared with the stored answer.</li></ol>""")

    # ---------------- sample gallery
    h.append("<h2>What the tasks look like</h2><div class='gal'>")
    for f in fams:
        t = next(t for t in tasks if t["family"] == f and t["variant"] == "base" and t["difficulty"] == "medium")
        h.append(f"<div class='tile'><img src='{_thumb(data_dir / t['image'])}' alt=''><b>{_e(NICE.get(f, f))}</b> "
                 f"({_e(t['difficulty'])})<br>{_e(t['question'])}<br>Answer: <b>{_e(t['answer'])}</b></div>")
    h.append("</div><h3>One scene, four images</h3><p class='muted'>The first 3 share one answer. The edit changes it.</p><div class='gal'>")
    g = next(t["group"] for t in tasks if t["family"] == "bar_chart" and t["difficulty"] == "hard")
    for t in [t for t in tasks if t["group"] == g]:
        h.append(f"<div class='tile'><img src='{_thumb(data_dir / t['image'])}' alt=''><b>{_e(t['variant'])}</b>: "
                 f"{_e(t['question'])} Answer: <b>{_e(t['answer'])}</b></div>")
    h.append("</div>")

    # ---------------- validation evidence
    if val:
        mt = val["verifier_mutation_test"]
        caught, tried = sum(v["rejected"] for v in mt.values()), sum(v["wrong_answers"] for v in mt.values())
        ac = val["answer_checker"]
        b = val["balance"]
        u = val["uniqueness"]
        rows = [
            ("Repeatability", f"Regenerated the whole set from seed {man['seed']}: {val['repeatability']['identical']} of {val['repeatability']['total']} tasks have pixel-identical images and the same answer."),
            ("Pixel verification", f"Every kept item agrees with an independent measurement of its own pixels in all 4 images. {man['pixel_check_failures']} candidate item(s) were dropped because the pixels could not confirm the answer."),
            ("Contrast pairs", f"In {val['contrast_pairs']['answer_changed']} of {val['contrast_pairs']['pairs']} pairs the edit changes the right answer, and the new answer is pixel-checked like every other item."),
            ("Verifiers catch wrong answers", f"Each verifier was given a deliberately wrong answer for every item: {caught} of {tried} wrong answers were rejected."),
            ("Answer checker", f"Right answers written 4 different ways: {ac['right_answers_accepted']} of {ac['tasks']} items accepted all 4. Wrong answers: {ac['wrong_answers_rejected']} of {ac['tasks']} rejected."),
            ("Ambiguity gate", f"{sum(r['count'] for r in man['rejections'] if r['reason'].startswith('ambiguity'))} candidate questions were rejected as too close to call (details below)."),
            ("Balance", f"Yes share {b['yes_share']:.0%} over {b['yesno_items']} yes or no items. Options are shuffled: the right option is listed first {b['answer_listed_first']} times out of {b['label_items']} (about {b['expected_first_if_random']} expected by chance). Count answers range from {b['int_answers']['min']} to {b['int_answers']['max']}."),
            ("Uniqueness", f"{u['duplicate_images']} duplicate images and {u['duplicate_scenes']} duplicate scenes. On average {u['distinct_answers_per_question_type']} different answers per question type."),
        ]
        h.append("<h2>Validation evidence</h2><table><tr><th>Check</th><th>Result</th></tr>" +
                 "".join(f"<tr><td><b>{_e(a)}</b></td><td>{_e(c)}</td></tr>" for a, c in rows) + "</table>")
        h.append("<h3>Items rejected during generation</h3><table><tr><th>Family</th><th>Reason</th><th>Count</th></tr>" +
                 "".join(f"<tr><td>{_e(NICE.get(r['family'], r['family']))}</td><td>{_e(r['reason'])}</td><td class='n'>{r['count']}</td></tr>"
                         for r in man["rejections"]) + "</table>")

    # ---------------- model results
    h.append("<h2>Model results</h2>")
    if not results:
        h.append("<p>No model has been run yet. See the README for how to run Ollama and Gemini.</p>")
    else:
        h.append("<p class='muted'><b>oracle</b> returns the stored answer, so it must score 100% (this checks the scoring). "
                 "<b>random</b> guesses an answer of the right type, which is the floor a real model must beat.</p>")
        h.append("<table><tr><th>Model</th><th>Tasks</th><th>Accuracy</th><th>Base</th><th>Restyle</th><th>Stress</th><th>Edit</th>"
                 "<th>Same answer in all 3 looks</th><th>All 3 looks right</th><th>Contrast pair both right</th>"
                 "<th>Unparseable replies</th><th>Avg s</th></tr>")
        fam_series, diff_rows = {}, []
        for m, rs in results.items():
            rows = [(by_id[i], r) for i, r in rs.items() if i in by_id]
            a, n = _acc([r for _, r in rows])
            var = {v: _acc([r for t, r in rows if t["variant"] == v]) for v in VARIANTS}
            groups, pairs = defaultdict(list), defaultdict(dict)
            for t, r in rows:
                if t["variant"] in LOOKS:
                    groups[t["group"]].append(r)
                if t["variant"] in ("base", "edit"):
                    pairs[t["group"]][t["variant"]] = r
            full = [g for g in groups.values() if len(g) == 3]
            cp = [p for p in pairs.values() if len(p) == 2]
            cp_ok = sum(p["base"]["correct"] and p["edit"]["correct"] for p in cp)
            same = sum(len({json.dumps(r["parsed"]) for r in g}) == 1 for g in full)
            allok = sum(all(r["correct"] for r in g) for g in full)
            unp = sum(r["parsed"] is None for _, r in rows)
            secs = sum(r["seconds"] for _, r in rows) / max(1, n)
            h.append(f"<tr><td><b>{_e(m)}</b></td><td class='n'>{n}</td><td class='n'><b>{_pct(a, n)}</b></td>" +
                     "".join(f"<td class='n'>{_pct(*var[v])}</td>" for v in VARIANTS) +
                     f"<td class='n'>{_pct(same, len(full))}</td><td class='n'>{_pct(allok, len(full))}</td>"
                     f"<td class='n'>{_pct(cp_ok, len(cp))}</td>"
                     f"<td class='n'>{_pct(unp, n)}</td><td class='n'>{secs:.1f}</td></tr>")
            fam_series[m] = {}
            for f in fams:
                fa, fn = _acc([r for t, r in rows if t["family"] == f])
                if fn:
                    fam_series[m][f] = fa / fn
            diff_rows.append((m, [_acc([r for t, r in rows if t["difficulty"] == d]) for d in DIFFICULTIES]))
        h.append("</table>")
        h.append("<h3>Accuracy by task family</h3>" + _bar_svg(fam_series, fams, "Accuracy by family"))
        h.append("<h3>Accuracy by difficulty</h3><table><tr><th>Model</th>" + "".join(f"<th>{d}</th>" for d in DIFFICULTIES) + "</tr>" +
                 "".join(f"<tr><td>{_e(m)}</td>" + "".join(f"<td class='n'>{_pct(a, n)}</td>" for a, n in cells) + "</tr>"
                         for m, cells in diff_rows) + "</table>")

        # weakest question types per real model
        real = [m for m in results if m not in ("oracle", "random")]
        if real:
            h.append("<h3>Where each model struggles most</h3><table><tr><th>Model</th><th>Weakest question types (accuracy, items)</th></tr>")
            for m in real:
                per = defaultdict(list)
                for i, r in results[m].items():
                    if i in by_id:
                        per[(by_id[i]["family"], by_id[i]["qtype"])].append(r)
                worst = sorted(((sum(r["correct"] for r in v) / len(v), k, len(v)) for k, v in per.items() if len(v) >= 3))[:5]
                h.append(f"<tr><td>{_e(m)}</td><td>" + "; ".join(
                    f"{_e(NICE.get(k[0], k[0]))} / {_e(k[1])}: {100 * acc:.0f}% ({n})" for acc, k, n in worst) + "</td></tr>")
            h.append("</table>")
            h.append("<h3>Examples of mistakes</h3><div class='gal'>")
            for m in real:
                shown = defaultdict(int)
                for i, r in results[m].items():
                    t = by_id.get(i)
                    if t and not r["correct"] and shown[t["family"]] < 1:
                        shown[t["family"]] += 1
                        h.append(f"<div class='tile'><img src='{_thumb(data_dir / t['image'])}' alt=''>"
                                 f"<b>{_e(m)}</b> ({_e(t['variant'])}, {_e(t['difficulty'])})<br>{_e(t['question'])}<br>"
                                 f"<span class='ok'>Truth: {_e(t['answer'])}</span><br>"
                                 f"<span class='bad'>Model: {_e((r['reply'] or '').strip()[:120])}</span></div>")
            h.append("</div>")

    h.append("<h2>Reproduce</h2><p><code>python -m pixelproof all --seed "
             f"{man['seed']} --per-cell {man['per_cell']}</code> rebuilds this exact set. See README.md.</p>")
    h.append("</main></body></html>")
    out = data_dir / out_name
    out.write_text("".join(h), encoding="utf-8")
    return out

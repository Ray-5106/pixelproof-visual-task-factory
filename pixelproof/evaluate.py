"""Run one model over the task set. Results are saved after every answer, so a stopped run resumes."""
import json
import re
import time
from pathlib import Path

from .answers import is_correct, parse, prompt_for
from .generate import load_tasks
from .models import call_with_retry, load_model


def slug(name):
    return re.sub(r"[^A-Za-z0-9.]+", "_", name).strip("_")


def evaluate(data_dir, model_spec, limit=None, variants=None, families=None, quiet=False):
    data_dir = Path(data_dir)
    model = load_model(model_spec)
    tasks = load_tasks(data_dir)
    if variants:
        tasks = [t for t in tasks if t["variant"] in variants]
    if families:
        tasks = [t for t in tasks if t["family"] in families]
    if limit:
        tasks = tasks[:limit]
    out = data_dir / "results" / f"{slug(model.name)}.jsonl"
    out.parent.mkdir(exist_ok=True)
    done = {}
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("error") is None:
                    done[r["id"]] = r
    todo = [t for t in tasks if t["id"] not in done]
    if not quiet:
        print(f"{model.name}: {len(tasks)} tasks, {len(done)} already done, {len(todo)} to run")
    errors = streak = 0
    with open(out, "a", encoding="utf-8") as f:
        for i, t in enumerate(todo, 1):
            t0 = time.time()
            reply, err = call_with_retry(model, str(data_dir / t["image"]), prompt_for(t), t)
            pred = parse(reply, t["answer_type"], t["choices"])
            rec = dict(id=t["id"], model=model.name, reply=reply, parsed=pred,
                       correct=bool(err is None and is_correct(pred, t["answer"], t["answer_type"], t["tol"])),
                       seconds=round(time.time() - t0, 2), error=err)
            f.write(json.dumps(rec) + "\n")
            f.flush()
            errors += err is not None
            streak = streak + 1 if err else 0
            if not quiet and (i % 25 == 0 or i == len(todo)):
                print(f"  {i}/{len(todo)} done, {errors} errors")
            if streak >= 5:
                print("  Stopped: 5 calls in a row failed. Last error:", err)
                print("  Is the model running and the API key set? If it says quota or 429, the free")
                print("  limit is used up: run the same command later and it carries on where it stopped.")
                break
    return out

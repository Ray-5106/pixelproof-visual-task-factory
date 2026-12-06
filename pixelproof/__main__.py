"""Command line: python -m pixelproof <command> ...

  all       generate + validate + score the oracle and random baselines + build the report
  generate  make the task set
  validate  write validation.json (repeatability, verifier power, balance, uniqueness)
  eval      score one model, e.g. --model ollama:qwen2.5vl:3b or --model gemini:gemini-3.5-flash-lite
  report    rebuild report.html from everything in the data folder
"""
import argparse

from .evaluate import evaluate
from .families import DIFFICULTIES, FAMILIES
from .generate import generate
from .report import build_report
from .validate import validate


def _list(s):
    return [x.strip() for x in s.split(",") if x.strip()] if s else None


def main():
    p = argparse.ArgumentParser(prog="pixelproof", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def gen_args(sp):
        sp.add_argument("--out", default="data")
        sp.add_argument("--seed", type=int, default=7)
        sp.add_argument("--per-cell", type=int, default=6, help="scenes per family and difficulty")
        sp.add_argument("--families", help="comma list, default all: " + ",".join(FAMILIES))
        sp.add_argument("--difficulties", help="comma list, default " + ",".join(DIFFICULTIES))
        sp.add_argument("--variants", type=int, default=4, choices=[1, 2, 3, 4],
                        help="1 base, 2 +restyle, 3 +stress, 4 +edit (contrast pair)")

    gen_args(sub.add_parser("generate"))
    gen_args(sub.add_parser("all"))
    sub.add_parser("validate").add_argument("--data", default="data")
    sub.add_parser("report").add_argument("--data", default="data")
    e = sub.add_parser("eval")
    e.add_argument("--data", default="data")
    e.add_argument("--model", required=True)
    e.add_argument("--limit", type=int)
    e.add_argument("--variants", help="e.g. base,stress")
    e.add_argument("--families")
    a = p.parse_args()

    if a.cmd in ("generate", "all"):
        print(f"Generating into {a.out} ...")
        _, man = generate(a.out, a.per_cell, a.seed, _list(a.families), _list(a.difficulties), a.variants)
        print(f"{man['n_tasks']} tasks from {man['n_scenes']} scenes in {man['seconds']} s")
    if a.cmd == "all":
        print("Validating ...")
        validate(a.out, quiet=True)
        for m in ("oracle", "random"):
            evaluate(a.out, m)
        print("Report:", build_report(a.out))
    if a.cmd == "validate":
        validate(a.data)
    if a.cmd == "eval":
        evaluate(a.data, a.model, a.limit, _list(a.variants), _list(a.families))
        print("Report:", build_report(a.data))
    if a.cmd == "report":
        print("Report:", build_report(a.data))


if __name__ == "__main__":
    main()

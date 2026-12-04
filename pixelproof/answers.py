"""Turn a model's free-text reply into a typed answer and check it against the truth."""
import re

NUM_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty".split())}

FORMAT_HINT = {
    "label": "Answer with only one of these options: {choices}.",
    "int": "Answer with a single whole number only.",
    "number": "Answer with a single number only.",
    "yesno": "Answer with only yes or no.",
    "time": "Answer with the time in H:MM format only (12-hour clock).",
}


def prompt_for(task):
    hint = FORMAT_HINT[task["answer_type"]].format(choices=", ".join(task.get("choices") or []))
    return f"{task['question']}\n{hint}"


def parse(text, answer_type, choices=None):
    if text is None:
        return None
    s = str(text).strip().lower()
    s = re.sub(r"[*_`]", "", s)
    s = re.sub(r"^(i think|i believe|i'd say|my answer is|the answer is|answer:)\s*(?:(?:it is|it's|is)\b)?\s*", "", s)
    if answer_type == "label":
        best = None
        for c in choices or []:
            key = re.sub(r"^the ", "", c.lower())
            m = re.search(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])", s)
            if m and (best is None or m.start() < best[0] or
                      (m.start() == best[0] and len(c) > len(best[1]))):
                best = (m.start(), c)
        return best[1] if best else None
    if answer_type == "yesno":
        m = re.search(r"\b(yes|no|true|false)\b", s)
        if not m:
            return None
        return "yes" if m.group(1) in ("yes", "true") else "no"
    if answer_type == "time":
        m = re.search(r"\b(\d{1,2})\s*[:.h]\s*(\d{2})\b", s)
        if not m:
            return None
        h, mi = int(m.group(1)) % 12 or 12, int(m.group(2))
        return f"{h}:{mi:02d}" if mi < 60 else None
    if answer_type in ("int", "number"):
        m = re.search(r"-?\d+(?:\.\d+)?", s.replace(",", ""))
        if m:
            v = float(m.group(0))
            return int(round(v)) if answer_type == "int" else v
        for w, v in NUM_WORDS.items():
            if re.search(rf"\b{w}\b", s):
                return v
        return None
    raise ValueError(answer_type)


def _minutes(t):
    h, m = t.split(":")
    return (int(h) % 12) * 60 + int(m)


def is_correct(pred, truth, answer_type, tol=0.0):
    if pred is None:
        return False
    if answer_type in ("int",):
        return int(pred) == int(truth)
    if answer_type == "number":
        return abs(float(pred) - float(truth)) <= tol + 1e-9
    if answer_type == "time":
        d = abs(_minutes(pred) - _minutes(str(truth)))
        return min(d, 720 - d) <= tol
    return str(pred).strip().lower() == str(truth).strip().lower()

"""Model adapters. Each one takes (image path, prompt) and returns the reply text.

  oracle            returns the true answer (sanity check: must score 100%)
  random            a random guess of the right type (the floor any model must beat)
  ollama:<name>     a local vision model through Ollama, e.g. ollama:qwen2.5vl:3b
  gemini:<name>     Google Gemini through the API, e.g. gemini:gemini-3.5-flash-lite
                    (needs the GEMINI_API_KEY environment variable)
"""
import base64
import json
import os
import random
import time
import urllib.error
import urllib.request


def _post(url, body, headers=None, timeout=180):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


class Oracle:
    name = "oracle"

    def ask(self, image, prompt, task):
        return str(task["answer"])


class RandomGuess:
    name = "random"

    def __init__(self, seed=0):
        self.rng = random.Random(seed)

    def ask(self, image, prompt, task):
        at = task["answer_type"]
        if at == "label":
            return self.rng.choice(task["choices"])
        if at == "yesno":
            return self.rng.choice(["yes", "no"])
        if at == "time":
            return f"{self.rng.randint(1, 12)}:{self.rng.randrange(0, 60, 5):02d}"
        if at == "int":
            return str(self.rng.randint(0, 12))
        return str(self.rng.randint(0, 100))


class Ollama:
    def __init__(self, model, host=None):
        self.model = model
        self.name = "ollama:" + model
        self.host = (host or os.environ.get("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
        if not self.host.startswith("http"):
            self.host = "http://" + self.host

    def ask(self, image, prompt, task):
        r = _post(f"{self.host}/api/generate", dict(
            model=self.model, prompt=prompt, images=[_b64(image)], stream=False,
            options=dict(temperature=0, num_predict=48)), timeout=300)
        return r.get("response", "")


class Gemini:
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"

    def __init__(self, model, rpm=None):
        self.model = model
        self.name = "gemini:" + model
        self.key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not self.key:
            raise SystemExit("Set GEMINI_API_KEY first (see README, step 4).")
        self.gap = 60.0 / float(rpm or os.environ.get("GEMINI_RPM", 9))
        self.last = 0.0

    def ask(self, image, prompt, task):
        wait = self.gap - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        self.last = time.time()
        body = dict(contents=[dict(parts=[
            dict(inline_data=dict(mime_type="image/png", data=_b64(image))), dict(text=prompt)])],
            generationConfig=dict(temperature=0))
        base = os.environ.get("GEMINI_BASE_URL")  # only for offline testing
        url = (base.rstrip("/") + "/v1beta/models/{m}:generateContent" if base else self.URL).format(m=self.model)
        r = _post(url, body, {"x-goog-api-key": self.key})
        parts = r.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def load_model(spec):
    if spec == "oracle":
        return Oracle()
    if spec == "random":
        return RandomGuess()
    kind, _, name = spec.partition(":")
    if kind == "ollama" and name:
        return Ollama(name)
    if kind == "gemini" and name:
        return Gemini(name)
    raise SystemExit(f"Unknown model '{spec}'. Use oracle, random, ollama:<name> or gemini:<name>.")


def call_with_retry(model, image, prompt, task, tries=4):
    err = None
    for i in range(tries):
        try:
            return model.ask(image, prompt, task), None
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}: {e.read()[:200]!r}"
            if e.code in (400, 401, 403, 404):
                break
            time.sleep(5 * (2 ** i))      # 429 rate limit or 5xx: back off and retry
        except Exception as e:            # connection refused, timeout
            err = f"{type(e).__name__}: {e}"
            time.sleep(3 * (i + 1))
    return None, err

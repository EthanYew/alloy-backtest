"""Run every grader in graders.toml on one case's reply.

A grader is any command. It reads one JSON object on stdin and prints one JSON object on stdout:

in:  {case, mode, question, rubric, key, reply, snapshot_index}
out: {scores: {cause 0-2, evidence 0-2, fix 0-2, limits 0-1, cites 0-1, false_claims >= 0},
      reasons: {criterion: why}, outcome: useful | wrong | rightly_inconclusive,
      supports_claim: yes | partly | no | none cited}

Graders see the key. They are the customer's choice, and the report names them.
"""
import json
import re
import subprocess
import tomllib
from pathlib import Path

from .common import read_json, write_json

MAX = dict(cause=2, evidence=2, fix=2, limits=1, cites=1)
OUTCOMES = {"useful", "wrong", "rightly_inconclusive"}


def payload(case_dir, rubric_path):
    case = read_json(case_dir / "case.json")
    idx = case_dir / "ask" / "index.md"
    return dict(case=case["case"], mode=case.get("mode", "live"),
                question=(case_dir / "question.md").read_text(),
                rubric=Path(rubric_path).read_text(),
                key=(case_dir / "key.md").read_text(),
                reply=(case_dir / "reply.md").read_text(),
                snapshot_index=idx.read_text() if idx.exists() else "(archived case: the snapshot was the benchmark's loaded waves)")


def parse(text):
    """Take the last JSON object in the output; graders may print words around it."""
    dec, found = json.JSONDecoder(), []
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text, m.start())
        except ValueError:
            continue
        if isinstance(obj, dict) and "scores" in obj:
            found.append(obj)
    if not found:
        raise ValueError("no JSON verdict with scores in the grader's output")
    data = found[-1]
    s = data["scores"]
    for k, hi in MAX.items():
        if not isinstance(s.get(k), (int, float)) or not 0 <= s[k] <= hi:
            raise ValueError(f"{k} must be 0 to {hi}, got {s.get(k)!r}")
    if not isinstance(s.get("false_claims", 0), int) or s.get("false_claims", 0) < 0:
        raise ValueError("false_claims must be a count")
    if data.get("outcome") not in OUTCOMES:
        raise ValueError(f"outcome must be one of {sorted(OUTCOMES)}")
    data["total"] = sum(s[k] for k in MAX) - s.get("false_claims", 0)
    return data


def run(case_dir, graders_toml, rubric_path, only=None, timeout=900):
    conf = tomllib.loads(Path(graders_toml).read_text())["graders"]
    base = Path(graders_toml).parent
    inp = json.dumps(payload(case_dir, rubric_path))
    done = {}
    for name, g in conf.items():
        if only and name not in only:
            continue
        # A script named in the command is found beside graders.toml.
        cmd = [str(base / c) if (base / c).is_file() else c for c in g["command"]]
        try:
            p = subprocess.run(cmd, input=inp, capture_output=True, text=True, timeout=timeout)
            if p.returncode:
                raise RuntimeError(f"exit {p.returncode}: {(p.stderr or p.stdout)[-300:]}")
            res = parse(p.stdout)
            res.update(grader=name, model=g.get("model", ""), ok=True)
        except Exception as e:  # a grader that fails is recorded, not hidden
            res = dict(grader=name, ok=False, error=str(e)[:500])
        write_json(case_dir / "grades" / f"{name}.json", res)
        done[name] = res
    return done

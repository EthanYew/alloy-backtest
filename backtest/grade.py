"""Run every grader in graders.toml on one case's reply.

A grader is any command. It reads one JSON object on stdin and prints one JSON object on stdout:

in:  {case, mode, question, rubric, key, reply, snapshot_index, evidence, evidence_note}
out: {scores: {cause 0-2, evidence 0-2, fix 0-2, limits 0-1, cites 0-1, false_claims >= 0},
      reasons: {criterion: why}, outcome: useful | wrong | rightly_inconclusive,
      supports_claim: yes | partly | no | unverified | none cited}

Graders see the key, and the text of the approved evidence (ask/evidence/), so they can check whether a cited
source says what the reply claims. They are not given the recordings: a claim that rests on a recording
measurement is "unverified" unless the key or the text settles it. Comparing a reply with the key is not the same
as verifying its evidence, and the report keeps the two apart.

Each grade records the hashes of the key, reply, question and payload it was based on, so the report can tell
when a grade is stale. Earlier grades are kept in grades/history/, never overwritten.

Graders are the customer's choice, and the report names them.
"""
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

from .common import read_json, sha256, write_json

MAX = dict(cause=2, evidence=2, fix=2, limits=1, cites=1)
OUTCOMES = {"useful", "wrong", "rightly_inconclusive"}
SUPPORT = {"yes", "partly", "no", "unverified", "none cited"}
EVIDENCE_LIMIT = 200_000  # characters of evidence text given to a grader


def inputs(case_dir):
    """What a grade depends on. If any of these change, the grade is stale."""
    h = lambda p: sha256(p) if p.exists() else None
    ask = sorted(p for p in (case_dir / "ask").rglob("*") if p.is_file()) if (case_dir / "ask").exists() else []
    payload = hashlib.sha256("".join(sha256(p) for p in ask).encode()).hexdigest() if ask else None
    return dict(key=h(case_dir / "key.md"), reply=h(case_dir / "reply.md"), question=h(case_dir / "question.md"), payload=payload)


def evidence(case_dir):
    files = sorted((case_dir / "ask" / "evidence").glob("*.md")) if (case_dir / "ask" / "evidence").exists() else []
    out, used = {}, 0
    for f in files:
        body = f.read_text()
        if used + len(body) > EVIDENCE_LIMIT:
            return out, (f"Only {len(out)} of {len(files)} evidence files fit in this grading input. Mark claims that rest on "
                         "the others 'unverified'. Recordings were not supplied to you.")
        out[f.name] = body
        used += len(body)
    if not files:
        return out, "No evidence text was supplied: mark every source-based claim 'unverified'."
    return out, "All approved evidence text is included. Recordings were not supplied to you: mark claims resting on recording measurements 'unverified'."


def payload(case_dir, rubric_path):
    case = read_json(case_dir / "case.json")
    idx = case_dir / "ask" / "index.md"
    return dict(case=case["case"], mode=case.get("mode", "live"),
                question=(case_dir / "question.md").read_text(),
                rubric=Path(rubric_path).read_text(),
                key=(case_dir / "key.md").read_text(),
                reply=(case_dir / "reply.md").read_text(),
                snapshot_index=idx.read_text() if idx.exists() else "(archived case: the snapshot was the benchmark's loaded waves)",
                evidence=evidence(case_dir)[0], evidence_note=evidence(case_dir)[1])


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
    if data.get("supports_claim", "unverified") not in SUPPORT:
        raise ValueError(f"supports_claim must be one of {sorted(SUPPORT)}")
    data.setdefault("supports_claim", "unverified")
    data["total"] = sum(s[k] for k in MAX) - s.get("false_claims", 0)
    return data


def run(case_dir, graders_toml, rubric_path, only=None, timeout=900):
    conf = tomllib.loads(Path(graders_toml).read_text())["graders"]
    base = Path(graders_toml).parent
    inp = json.dumps(payload(case_dir, rubric_path))
    based_on = inputs(case_dir)
    case = read_json(case_dir / "case.json")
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
        res.update(based_on=based_on, graded_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                   fixed=bool(g.get("fixed")), synthetic=bool(case.get("synthetic")))
        path = case_dir / "grades" / f"{name}.json"
        if path.exists():  # keep every attempt
            hist = case_dir / "grades" / "history"
            hist.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), hist / f"{name}-{len(list(hist.glob(name + '-*.json'))) + 1}.json")
        write_json(path, res)
        done[name] = res
    return done

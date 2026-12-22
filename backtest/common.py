"""Shared helpers: JSON lines, times with precision, hashing."""
import datetime as dt
import hashlib
import json
import re
from pathlib import Path


def read_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path, rows):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_json(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text())


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def t(s):
    """Parse an ISO time. A value without an offset is refused: times must say where they are."""
    v = dt.datetime.fromisoformat(s)
    if v.tzinfo is None:
        raise ValueError(f"time without an offset: {s}")
    return v


def day_bounds(day, offset):
    """A date-only value is a whole day: earliest and latest, never one exact time."""
    return f"{day}T00:00:00{offset}", f"{day}T23:59:59{offset}"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def slug(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")[:80]


def section(md, name):
    """The body of '## name' in a markdown file, up to the next '## '."""
    m = re.search(rf"(?ms)^## {re.escape(name)}\s*\n(.*?)(?=^## |\Z)", md)
    return m.group(1).strip() if m else ""


def bullets(text):
    return [re.sub(r"^[-*]\s+", "", l).strip() for l in text.splitlines() if re.match(r"\s*[-*]\s+\S", l)]


def order(r):
    """Sort key for records: the parsed instant, never the text, so +02:00 and +00:00 compare correctly.
    Ties go to the higher version, then the id, so the choice is deterministic."""
    return (t(r["latest"]), r.get("version") or 0, r["id"])

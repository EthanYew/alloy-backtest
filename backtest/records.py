"""Check collected records and recordings, and note gaps in what was collected.

records.jsonl: one record per line (a ticket, a comment, a page version, a message, a commit).
recordings.jsonl: one recording per line, with its start and end and the code revision it ran.
The fields are described in skills/backtest/reference/case-schema.md.
"""
import collections
import datetime as dt
import json
import struct
from pathlib import Path

from .common import read_jsonl, t

SOURCES = {"jira", "confluence", "slack", "github", "other"}
NEED = ("id", "source", "kind", "title", "text", "earliest", "latest", "time_basis")


def check_records(records):
    problems, ids = [], set()
    for i, r in enumerate(records):
        where = r.get("id", f"line {i + 1}")
        miss = [k for k in NEED if k not in r]
        if miss:
            problems.append(f"{where}: missing {', '.join(miss)}")
            continue
        if r["id"] in ids:
            problems.append(f"{where}: duplicate id")
        ids.add(r["id"])
        if r["source"] not in SOURCES:
            problems.append(f"{where}: unknown source {r['source']}")
        try:
            if t(r["earliest"]) > t(r["latest"]):
                problems.append(f"{where}: earliest is after latest")
        except ValueError as e:
            problems.append(f"{where}: {e}")
    for r in records:
        if r.get("parent") and r["parent"] not in ids:
            problems.append(f"{r['id']}: parent {r['parent']} not collected")
    return problems


def gaps(records, recordings):
    by = collections.Counter(r["source"] for r in records)
    notes = [f"{n} {s} records" for s, n in sorted(by.items())]
    for s in ("jira", "confluence", "slack", "github"):
        if not by[s]:
            notes.append(f"no {s} records collected")
    loose = [r for r in records if r["time_basis"].startswith("unknown")]
    if loose:
        notes.append(f"{len(loose)} records with no usable time; they can't be admitted to any snapshot")
    span = sum(1 for r in records if (t(r["latest"]) - t(r["earliest"])).total_seconds() > 60)
    if span:
        notes.append(f"{span} records known only to a day or a range, not a minute")
    partial = [g for r in records for g in r.get("gaps") or []]
    if partial:
        notes.append(f"{len(partial)} collection gaps inside records, for example: {partial[0]}")
    notes.append(f"{len(recordings)} recordings, {sum(1 for x in recordings if x.get('commit'))} with a code revision in their metadata")
    return notes


# MCAP: the statistics record in the summary section holds the first and last message times.
MAGIC = b"\x89MCAP0\r\n"


def mcap_interval(path):
    """(start, end) in UTC, read from the file's own summary. None if the file has no statistics."""
    with open(path, "rb") as f:
        f.seek(-(8 + 1 + 8 + 8 + 8 + 4), 2)
        foot = f.read(1 + 8 + 8 + 8 + 4)
        if foot[0] != 0x02:
            return None
        summary_start = struct.unpack_from("<Q", foot, 9)[0]
        if not summary_start:
            return None
        f.seek(summary_start)
        while True:
            head = f.read(9)
            if len(head) < 9:
                return None
            op, n = head[0], struct.unpack_from("<Q", head, 1)[0]
            body = f.read(n)
            if op == 0x0B:  # statistics
                start, end = struct.unpack_from("<QQ", body, 8 + 2 + 4 + 4 + 4 + 4)
                to = lambda ns: dt.datetime.fromtimestamp(ns / 1e9, dt.timezone.utc)
                return to(start), to(end)
            if op == 0x02:  # footer reached
                return None


def index_recordings(folder, offset):
    """Build recordings.jsonl rows from a folder of <name>/<name>.mcap with a *metadata*.json sidecar."""
    tz = dt.datetime.fromisoformat("2000-01-01T00:00:00" + offset).tzinfo
    rows = []
    for mcap in sorted(Path(folder).glob("*/*.mcap")):
        side = sorted(mcap.parent.glob("*metadata*.json"))
        meta = json.loads(side[0].read_text()) if side else {}
        span = mcap_interval(mcap)
        rows.append(dict(
            id=mcap.stem, path=str(mcap), sidecar=str(side[0]) if side else None,
            start=span[0].astimezone(tz).isoformat() if span else None,
            end=span[1].astimezone(tz).isoformat() if span else None,
            commit=meta.get("commit"), size=mcap.stat().st_size))
    return rows


def main(args):
    recs = read_jsonl(args.records)
    recd = read_jsonl(args.recordings) if args.recordings else []
    probs = check_records(recs)
    for p in probs:
        print("PROBLEM", p)
    for n in gaps(recs, recd):
        print("NOTE", n)
    return 1 if probs else 0

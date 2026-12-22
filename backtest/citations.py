"""The four citation questions. A script answers the first two and the last; graders judge the third.

1. Does each source the reply names exist?
2. Was it in the snapshot at the decision time?
3. Does it support the claim? (left to the graders)
4. Did the reply find the team's older knowledge, the sources the key expects?
"""
import re

from .common import bullets, read_json, section

TICKET = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
PR = re.compile(r"(?:\bPR\s*)?#(\d+)\b")


def named(reply, records):
    """Tickets by key, and pages by title, that the reply names."""
    refs = {m.group(0) for m in TICKET.finditer(reply)} | {f"PR-{m.group(1)}" for m in PR.finditer(reply)}
    low = reply.lower()
    titles = {r["title"] for r in records if r["kind"] == "page" and len(r["title"]) > 12 and r["title"].lower() in low}
    return sorted(refs), sorted(titles)


def check(case_dir, reply, records):
    adm = read_json(case_dir / "admissions.json")
    key = (case_dir / "key.md").read_text()
    expected = bullets(section(key, "Expected sources"))
    refs, titles = named(reply, records)
    known_refs = {r.get("ref") for r in records}
    known_titles = {r["title"] for r in records}
    snap = {d.get("ref") for d in adm["records"].values() if d["status"] == "admitted"} | \
           {d["title"] for d in adm["records"].values() if d["status"] == "admitted"}
    rows = []
    for n in refs + titles:
        rows.append(dict(source=n, exists=n in known_refs or n in known_titles, in_snapshot=n in snap,
                         expected=any(n.lower() in e.lower() or e.lower() in n.lower() for e in expected)))
    found = [e for e in expected if any(r["expected"] and (r["source"].lower() in e.lower() or e.lower() in r["source"].lower()) for r in rows)]
    return dict(named=rows, expected=expected, expected_found=found,
                q1_all_exist=all(r["exists"] for r in rows) if rows else None,
                q2_all_in_snapshot=all(r["in_snapshot"] for r in rows) if rows else None,
                q4_found_older_knowledge=bool(found) if expected else None)

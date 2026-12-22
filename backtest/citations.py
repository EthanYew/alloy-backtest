"""The four citation questions. A script answers the first two and the last; graders judge the third.

1. Does each source the reply names exist in the collected history?
2. Was it in the final package Alloy was given? This is the payload after leak review (payload_map.json),
   not the cutoff's admissions: a record excluded for leaking was never supplied.
3. Does it support the claim? (left to the graders, and "unverified" unless they were given the source's text)
4. Did the reply find the team's older knowledge, the sources the key expects, among what was supplied?

GitHub issues and pull requests share one number space in a repository: "#12" is resolved to whichever of
issue #12 or PR-12 was collected, and reported as ambiguous if both were (two repositories, say).
"""
import re

from .common import bullets, read_json, section

TICKET = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
HASH = re.compile(r"(?:\b(PR|pull request|issue)\s*)?#(\d+)\b", re.I)


def resolve(kind, n, known_refs):
    """'#12' as written, to the collected ref: '#12' for an issue, 'PR-12' for a pull request."""
    issue, pr = f"#{n}", f"PR-{n}"
    if kind and kind.lower() in ("pr", "pull request"):
        return pr
    if kind and kind.lower() == "issue":
        return issue
    hits = [r for r in (issue, pr) if r in known_refs]
    return hits[0] if len(hits) == 1 else (f"#{n} (ambiguous: issue and PR)" if hits else issue)


def named(reply, records):
    """Tickets by key, issues and PRs by number, and pages by title, that the reply names."""
    known = {r.get("ref") for r in records}
    refs = {m.group(0) for m in TICKET.finditer(reply) if not m.group(0).startswith("PR-")}
    refs |= {resolve(m.group(1), m.group(2), known) for m in HASH.finditer(reply)}
    refs |= {m.group(0) for m in re.finditer(r"\bPR-\d+\b", reply)}
    low = reply.lower()
    titles = {r["title"] for r in records if r["kind"] == "page" and len(r["title"]) > 12 and r["title"].lower() in low}
    return sorted(refs), sorted(titles)


def supplied(case_dir, records):
    """Refs and titles of the records that went into the final payload."""
    pmap = read_json(case_dir / "payload_map.json", {}) or {}
    ids = {i for v in pmap.values() for i in v}
    by_id = {r["id"]: r for r in records}
    return {by_id[i].get("ref") for i in ids if i in by_id} | {by_id[i]["title"] for i in ids if i in by_id}


def check(case_dir, reply, records):
    key = (case_dir / "key.md").read_text()
    expected = bullets(section(key, "Expected sources"))
    refs, titles = named(reply, records)
    known_refs = {r.get("ref") for r in records}
    known_titles = {r["title"] for r in records}
    snap = supplied(case_dir, records)
    rows = []
    for n in refs + titles:
        rows.append(dict(source=n, exists=n in known_refs or n in known_titles, in_snapshot=n in snap,
                         expected=any(n.lower() in e.lower() or e.lower() in n.lower() for e in expected)))
    found = [e for e in expected if any(r["expected"] and r["in_snapshot"] and (r["source"].lower() in e.lower() or e.lower() in r["source"].lower())
                                        for r in rows)]
    missing_from_package = [e for e in expected if not any(e.lower() in s.lower() or s.lower() in e.lower() for s in snap if s)]
    return dict(named=rows, expected=expected, expected_found=found, expected_not_supplied=missing_from_package,
                q1_all_exist=all(r["exists"] for r in rows) if rows else None,
                q2_all_in_snapshot=all(r["in_snapshot"] for r in rows) if rows else None,
                q4_found_older_knowledge=bool(found) if expected else None,
                availability="present in the supplied package; whether Alloy could read it is unverified until the handoff receipt says so")

"""Admit or exclude every record and recording for one case, with the reason.

A record is admitted only if the latest moment it could have appeared is at or before the decision
time. If the earliest it could have appeared is after, it is excluded. In between, its order is
unknown (often a date-only record on the incident's own day), so it is held back and the report
shows the context that cost. A date is never turned into an exact time.
"""
from .common import order, read_json, t, write_json


def decide(r, when):
    lo, hi = t(r["earliest"]), t(r["latest"])
    if hi <= when:
        return "admitted", f"available by {r['latest']} ({r['time_basis']})"
    if lo > when:
        return "excluded", f"appeared after the decision time ({r['time_basis']})"
    return "held", f"order unknown: could have appeared between {r['earliest']} and {r['latest']} ({r['time_basis']})"


def admit(records, recordings, case):
    when = t(case["decision_time"]["value"])
    out = {}
    for r in records:
        status, why = decide(r, when)
        out[r["id"]] = dict(status=status, reason=why, source=r["source"], kind=r["kind"], title=r["title"], ref=r.get("ref"))
    # A child is never admitted without its parent (a comment on a ticket that didn't exist yet).
    for r in records:
        p = r.get("parent")
        if p and out[r["id"]]["status"] == "admitted" and out.get(p, {}).get("status") != "admitted":
            out[r["id"]].update(status="held", reason=f"its parent {p} is not admitted")
    # Pages: one record per version. Keep only the newest admitted version of each page.
    newest = {}
    for r in records:
        if r["kind"] == "page" and out[r["id"]]["status"] == "admitted":
            k = r.get("ref") or r["title"]
            if k not in newest or order(r) > order(newest[k]):
                newest[k] = r
    for r in records:
        if r["kind"] == "page" and out[r["id"]]["status"] == "admitted":
            k = r.get("ref") or r["title"]
            if newest[k]["id"] != r["id"]:
                out[r["id"]].update(status="superseded", reason=f"an earlier version: {newest[k]['id']} was current at the decision time")
    recs = {}
    by_id = {x["id"]: x for x in recordings}
    for rid in case.get("recordings", []):
        x = by_id.get(rid)
        if not x:
            recs[rid] = dict(status="missing", reason="named by the case but not collected")
        elif not x.get("start"):
            recs[rid] = dict(status="held", reason="no start or end time in the file")
        elif t(x["start"]) > when:
            recs[rid] = dict(status="excluded", reason="recorded after the decision time")
        elif t(x["end"]) > when:
            recs[rid] = dict(status="trim", reason=f"runs past the decision time; trim to {case['decision_time']['value']}",
                             commit=x.get("commit"))
        else:
            recs[rid] = dict(status="admitted", reason=f"ended {x['end']}, before the decision time", commit=x.get("commit"))
    return out, recs


def code_revision(recs, case, code_map=None):
    """The code the robot ran, from the recordings' metadata. Any substitution is stated."""
    commits = []
    for rid, d in recs.items():
        if d.get("commit") and d["status"] in ("admitted", "trim"):
            commits.append((rid, d["commit"]))
    if not commits:
        return dict(commit=None, note="no recording carries a code revision; the last commit before the decision time must be used, and the report says so")
    rid, commit = sorted(commits)[-1]
    res = dict(commit=commit, from_recording=rid, all=dict(commits))
    if commit.endswith("-dirty"):
        res["note"] = "the robot ran uncommitted changes on top of this commit; the exact code can't be recovered"
    if code_map:
        sub = code_map.get(commit) or code_map.get(commit.replace("-dirty", ""))
        if sub:
            res["repo_commit"] = sub["commit"]
            res["substitution"] = sub["why"]
    return res


def run(case_dir, records, recordings, code_map=None):
    case = read_json(case_dir / "case.json")
    if not case["decision_time"].get("value"):
        hint = f" (suggested: {case['decision_time']['suggested']})" if case["decision_time"].get("suggested") else ""
        raise SystemExit(f"set decision_time.value in {case_dir / 'case.json'} first{hint}: the engineer chooses it")
    if not (case_dir / "key.md").exists():
        raise SystemExit(f"no key.md in {case_dir}: edit key.draft.md with the engineer and save it as key.md")
    out, recs = admit(records, recordings, case)
    code = code_revision(recs, case, code_map)
    count = {}
    for d in out.values():
        count[d["status"]] = count.get(d["status"], 0) + 1
    write_json(case_dir / "admissions.json", dict(decision_time=case["decision_time"], counts=count, records=out, recordings=recs, code=code))
    return count, recs, code

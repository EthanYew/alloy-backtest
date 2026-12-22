"""Find candidate incidents in the collected records and mark each eligible or not, with the reason.

An incident is a ticket with its comments, a postmortem page, a Slack thread, or any record the collector
marked "incident": true (such as a retrospective kept outside a ticket tracker). The four checks:
a first report with a time, a written cause, a traceable fix, and recordings from the time
(with the code revision they ran). Recordings are optional: a case without them can still be
asked if its question can be answered from text and code, and the report says so.
"""
import collections
import re

from .common import order, t

# General words only. A team's own words (and the labels it gives bugs) go in a profile, which adds to these.
DEFAULTS = dict(
    cause_words=[r"root cause", r"caused by", r"cause[ds]?", r"because", r"turned out", r"traced (?:it |this )?(?:back )?to",
                 r"culprit", r"the (?:problem|issue|bug) was", r"was the (?:problem|issue|bug)", r"due to", r"rca"],
    fix_words=[r"resolution", r"fix(?:ed|es)?", r"hotfix", r"patch(?:ed)?", r"merged", r"revert(?:ed)?", r"rolled back",
               r"workaround", r"mitigat(?:ed|ion)", r"replaced", r"resolved"],
    postmortem_words=[r"post-?mortem", r"incident review", r"incident report", r"retro(?:spective)?", r"root cause analysis",
                      r"\brca\b", r"after.action", r"5 whys", r"lessons learned"],
    incident_labels=["bug", "defect", "incident", "regression", "crash", "outage", "failure", "field", "sev", "p0", "p1",
                     "hardware", "safety", "flaky"],
    ignore_labels=["feature", "enhancement", "docs", "documentation", "question", "chore", "refactor", "duplicate",
                   "wontfix", "invalid", "epic", "story", "task"],
)
EXPLAIN = re.compile(r"(?i)\b(so|which|isn't|wasn't|it's the|was the|comes from|due to|differs?|depends)\b")
STOP = set("the a an and or of to in on at for with from by is are was were it its this that be as not no on off into out when then than one two".split())
RESOLVED = re.compile(r"(?i)\bRESOLUTION:")
TICKET = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
CLOSES = re.compile(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b:?\s+((?:[\w.-]+/[\w.-]+)?#\d+)")


def profile(custom=None):
    """The default patterns, plus the team's own words and labels from profile.json (lists are added, not replaced)."""
    p = {k: list(v) for k, v in DEFAULTS.items()}
    for k, v in (custom or {}).items():
        if k in p:
            p[k] += list(v)
    words = lambda ws: re.compile(r"(?i)\b(" + "|".join(ws) + r")\b")
    return dict(p, cause=words(p["cause_words"]), fix=words(p["fix_words"]), postmortem=re.compile("(?i)" + "|".join(p["postmortem_words"])))


def is_incident_ticket(r, prof):
    """A ticket is a candidate unless every label it carries marks it as something else (a feature, a docs task)."""
    labels = [l.lower() for l in r.get("labels") or []]
    if not labels:
        return True
    if any(w in l for l in labels for w in prof["incident_labels"]):
        return True
    return not all(any(w in l for w in prof["ignore_labels"]) for l in labels)


def fix_links(records):
    """Ticket refs that a commit or PR names: "Fixes #12", or a tracker key such as ARM-7 in its message.
    This is how most teams link a fix to its ticket, so it counts as a traceable fix whatever the wording."""
    links = collections.defaultdict(list)
    for r in records:
        if r["kind"] not in ("commit", "pr"):
            continue
        text = r["title"] + "\n" + r["text"]
        for ref in {m.group(1).split("/")[-1] if "#" in m.group(1) else m.group(1) for m in CLOSES.finditer(text)}:
            links["#" + ref.split("#")[-1]].append(r["id"])
        for ref in set(TICKET.findall(text)):
            if not ref.startswith("PR-"):
                links[ref].append(r["id"])
    return links


def incidents(records, prof):
    """Group records into candidate incidents: (root record, [records in the thread])."""
    kids = collections.defaultdict(list)
    for r in records:
        if r.get("parent"):
            kids[r["parent"]].append(r)
    out = []
    for r in records:
        if r.get("parent"):
            continue
        if (r.get("incident") or (r["kind"] == "ticket" and is_incident_ticket(r, prof))
                or (r["kind"] == "page" and prof["postmortem"].search(r["title"]))
                or (r["kind"] == "message" and kids[r["id"]])):
            out.append((r, [r] + sorted(kids[r["id"]], key=lambda k: t(k["earliest"]))))
    # Pages have one record per version: keep the latest version of each page as the candidate.
    latest = {}
    for root, group in out:
        key = (root["source"], root.get("ref") or root["title"]) if root["kind"] == "page" else root["id"]
        if key not in latest or order(root) > order(latest[key][0]):
            latest[key] = (root, group)
    return list(latest.values())


def explained(group):
    """A resolved thread whose other comments explain what happened: the cause is written, if not by that name."""
    resolved = any(RESOLVED.search(g["text"]) for g in group)
    talk = [g for g in group[1:] if not RESOLVED.search(g["text"]) and EXPLAIN.search(g["text"])]
    return resolved and bool(talk)


def check(root, group, recordings, prof=None, links=()):
    prof = prof or profile()
    text = "\n".join(g["title"] + "\n" + g["text"] for g in group)
    named = [x for x in recordings if x["id"] in text]
    day = root["earliest"][:10]
    near = [x for x in recordings if x.get("start") and x["start"][:10] == day and x not in named]
    recs = named or near
    res = dict(
        first_report=not root["time_basis"].startswith("unknown"),
        cause=bool(prof["cause"].search(text)) or explained(group),
        fix=bool(links) or bool(prof["fix"].search(text)),
        fix_links=list(links),
        recordings=[x["id"] for x in recs],
        recordings_basis="named in the thread" if named else ("same day as the first report" if near else "none found"),
        code_revision=sorted({x["commit"] for x in recs if x.get("commit")}),
    )
    why = []
    if not res["first_report"]:
        why.append("no time for the first report, so it can't be frozen")
    if not res["cause"]:
        why.append("no written cause")
    if not res["fix"]:
        why.append("no traceable fix")
    if recs and not res["code_revision"]:
        why.append("recordings carry no code revision")
    res["eligible"] = not why
    res["reasons"] = why or (["eligible"] if recs else ["eligible on text and code only: no recordings found"])
    revs = res["code_revision"]
    res["code_exact"] = bool(revs) and not all(c.endswith("-dirty") for c in revs)
    if not recs and not revs:
        res.setdefault("warnings", []).append("no recordings and no code revision: Alloy would get text only")
    if revs and not res["code_exact"]:
        res.setdefault("warnings", []).append("every recording ran uncommitted code: the exact code can't be recovered, only the commit under it")
    res["score"] = sum([res["first_report"], res["cause"], res["fix"], bool(recs), bool(res["code_revision"])])
    return res


def words(r):
    body = (r["title"] + " " + r["text"][:400]).lower()
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9][a-z0-9-]{2,}", body)} - STOP


def related(a, b):
    """A postmortem page and a ticket about the same incident: the page names the ticket, or they were
    reported within a day of each other and share several words."""
    ref = a[0].get("ref") if a[0]["kind"] == "ticket" else None
    if ref and re.search(rf"\b{re.escape(ref)}\b", b[0]["title"] + " " + b[0]["text"]):
        return True
    from datetime import date
    da, db = date.fromisoformat(a[0]["earliest"][:10]), date.fromisoformat(b[0]["earliest"][:10])
    return abs((da - db).days) <= 1 and len(words(a[0]) & words(b[0])) >= 4


def assess(records, recordings, prof=None):
    prof = prof or profile()
    links = fix_links(records)
    groups = incidents(records, prof)
    tickets = [g for g in groups if g[0]["kind"] != "page"]
    pages = [g for g in groups if g[0]["kind"] == "page"]
    merged = []
    for t_ in tickets:
        merged.append([t_])
    for p in pages:
        best = max(merged, key=lambda m: len(words(m[0][0]) & words(p[0])) if related(m[0], p) else -1, default=None)
        if best is not None and related(best[0], p):
            best.append(p)
        else:
            merged.append([p])
    rows = []
    for m in merged:
        root, group = m[0]
        allg = [g for _, gs in m for g in gs]
        fixed_by = sorted({i for g, _ in m if g["kind"] == "ticket" for i in links.get(g.get("ref"), [])})
        c = check(root, allg, recordings, prof, fixed_by)
        rows.append(dict(id=root["id"], ref=root.get("ref") or root["title"], source=root["source"], kind=root["kind"],
                         title=root["title"], reported=root["earliest"][:10], records=[g["id"] for g in allg],
                         related=[g[0].get("ref") or g[0]["title"] for g in m[1:]], **c))
    rows.sort(key=lambda r: (-r["eligible"], -r["score"], r["reported"]))
    return rows


def write_markdown(rows, path, limit=10):
    ok = [r for r in rows if r["eligible"]]
    lines = [f"# Candidate incidents\n", f"**Verdict:** {readiness_summary(rows)['verdict']}.\n",
             f"{len(ok)} of {len(rows)} candidates are eligible. The top {min(limit, len(ok))} are proposed. "
             "The team picks one to run end to end first, then adds more, up to about five; it can swap any out "
             "and add incidents nobody wrote up.\n",
             "| # | Incident | Source | First report | Cause | Fix | Recordings | Code revision | Status |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    yes = lambda b: "yes" if b else "no"
    for i, r in enumerate(rows, 1):
        rel = f" (with {'; '.join(r['related'])})" if r.get("related") else ""
        lines.append(f"| {i} | {r['ref']}: {r['title'][:70]}{rel} | {r['source']} | {r['reported']} | {yes(r['cause'])} | {yes(r['fix'])} | "
                     f"{len(r['recordings'])} ({r['recordings_basis']}) | {', '.join(r['code_revision']) or '-'} | "
                     f"{'proposed' if r['eligible'] and i <= limit else '; '.join(r['reasons'])}"
                     f"{' (warning: ' + '; '.join(r['warnings']) + ')' if r.get('warnings') else ''} |")
    lines.append("\nNo candidate is a case until a person who worked it confirms the cause and approves its key.")
    open(path, "w").write("\n".join(lines) + "\n")


def readiness_summary(rows):
    ok = [r for r in rows if r["eligible"]]
    with_rec = [r for r in ok if r["recordings"]]
    if len(ok) >= 5:
        verdict = "ready for a backtest: run one case end to end first, then add more, up to about five"
    elif ok:
        verdict = (f"ready for a one-case pilot ({len(ok)} eligible): run one case end to end first; about five are needed "
                   "before the results say much about Alloy, so add forward tests on new incidents")
    else:
        verdict = "not ready: no eligible incident. Start forward tests on new incidents, and use this report to see what to capture"
    return dict(candidates=len(rows), eligible=len(ok), eligible_with_recordings=len(with_rec),
                eligible_with_exact_code=sum(1 for r in ok if r.get("code_exact")), verdict=verdict,
                blockers=collections.Counter(w for r in rows for w in r["reasons"] if not r["eligible"]).most_common())

"""Collect a git repository's history into records.jsonl. Reads only; changes nothing in the repo.

What it collects, and which time it trusts:
- changes on the branch: one record per first-parent commit (a merge, or a direct commit), with the messages of
  every commit it brought in. Time: when it landed on the branch (the committer time of that first-parent commit),
  since a branch's commits weren't available on the branch before they were merged.
- every version of the tracked docs you name: one page record per version, timed when it landed on the branch.
- pull requests, through the GitHub CLI (`gh`), if asked: one record per PR. A PR's body can be edited after it is
  opened, so it spans from when it was opened to when it was last updated.
- sections of a long tracked doc, if asked (`--sections`): one record per `## ` section, marked as an incident,
  with the section's text as first written and timed when that version landed. A date in the heading is taken
  as the earliest it could have been reported. Later edits stay in the doc's own version records.
- GitHub issues, through `gh`, if asked (`--issues`): one ticket record per issue and one record per comment, with
  the issue's labels. The body and each comment span from when they were written to their last edit, so text
  edited after the fix (a root cause added later) is held back.
- notes kept outside git (for example gitignored retrospectives), if asked: one page record per file, marked as an
  incident. With no version history, a note spans from the date in its file name (or, without one, an unknown
  start) to the time the file was last modified, so a note edited after the event is held back.
"""
import datetime as dt
import fnmatch
import json
import re
import subprocess
from pathlib import Path

US, RS = "\x1f", "\x1e"
DATE = re.compile(r"(20\d\d-\d\d-\d\d)")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def changes(repo, branch):
    """One record per first-parent commit on the branch, with the messages of the commits it merged."""
    out = []
    log = git(repo, "log", "--first-parent", branch, f"--format=%H{US}%P{US}%cI{US}%an{US}%s{US}%b{RS}")
    for row in filter(str.strip, log.split(RS)):
        sha, parents, when, author, subject, body = row.strip("\n").split(US)
        parents = parents.split()
        text = (subject + "\n\n" + body).strip()
        if len(parents) > 1:  # a merge: add the messages of the commits it brought in
            merged = git(repo, "log", f"{parents[0]}..{parents[1]}", f"--format=- %s%n%b{RS}")
            text += "\n\nCommits merged:\n" + "\n".join(m.strip() for m in merged.split(RS) if m.strip())
        out.append(dict(id=f"git:{sha[:10]}", source="github", kind="commit", ref=sha[:7], title=subject, text=text,
                        author=author, earliest=when, latest=when, time_basis=f"landed on {branch} (committer time)"))
    return out


def tracked(repo, patterns):
    files = git(repo, "ls-files").splitlines()
    return sorted({f for f in files for p in patterns if fnmatch.fnmatch(f, p)})


def doc_versions(repo, branch, path):
    """Every version of one tracked file on the branch, oldest first, timed when it landed."""
    log = git(repo, "log", "--first-parent", branch, f"--format=%H{US}%cI{US}%an", "--", path)
    rows = [r.split(US) for r in log.splitlines() if r.strip()][::-1]
    out = []
    for n, (sha, when, author) in enumerate(rows, 1):
        try:
            text = git(repo, "show", f"{sha}:{path}")
        except subprocess.CalledProcessError:  # deleted in this commit
            continue
        head = next((l.lstrip("# ").strip() for l in text.splitlines() if l.startswith("#")), path)
        out.append(dict(id=f"doc:{path}@{sha[:10]}", source="github", kind="page", ref=path, title=f"{path}: {head}"[:200],
                        text=text, author=author, version=n, earliest=when, latest=when,
                        time_basis=f"version landed on {branch} (committer time)"))
    return out


def sections(versions, offset):
    """Each '## ' section of a doc, from the first version that contains its heading."""
    seen, out = set(), []
    for v in versions:
        parts = re.split(r"(?m)^## ", v["text"])[1:]
        for part in parts:
            head, _, body = part.partition("\n")
            head = head.strip()
            if head in seen:
                continue
            seen.add(head)
            m = DATE.search(head)
            lo = f"{m.group(1)}T00:00:00{offset}" if m else v["earliest"]
            if dt.datetime.fromisoformat(lo) > dt.datetime.fromisoformat(v["earliest"]):
                lo = v["earliest"]
            out.append(dict(id=f"section:{v['ref']}#{len(out) + 1}", source=v["source"], kind="page", ref=f"{v['ref']}#{head[:60]}",
                            title=head[:200], text=body.strip(), version=1, incident=True, earliest=lo, latest=v["earliest"],
                            time_basis="section as first written: from the date in its heading (if any) to when that version landed"))
    return out


def utc_to(s, offset):
    tz = dt.datetime.fromisoformat("2000-01-01T00:00:00" + offset).tzinfo
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(tz).isoformat()


def slug(repo):
    """owner/name of the GitHub repository, so PR and issue ids stay unique across repositories."""
    meta = json.loads(subprocess.run(["gh", "repo", "view", "--json", "owner,name"], cwd=repo, capture_output=True,
                                     text=True, check=True).stdout)
    return f"{meta['owner']['login']}/{meta['name']}"


def qualified(kind, n, repo):
    return f"{kind}:{repo}#{n}" if repo else f"{kind}:{n}"


def pull_requests(repo, offset, limit=1000, coverage=None, name=""):
    raw = json.loads(subprocess.run(["gh", "pr", "list", "--state", "all", "--limit", str(limit), "--json",
                                     "number,title,body,createdAt,updatedAt,mergedAt,author,headRefName,url"],
                                    cwd=repo, capture_output=True, text=True, check=True).stdout)
    if coverage is not None and len(raw) >= limit:
        coverage.append(f"pull requests: stopped at the limit of {limit}; older PRs were not collected")
    out = []
    for p in raw:
        out.append(dict(id=qualified("pr", p["number"], name), repo=name or None, source="github", kind="pr", ref=f"PR-{p['number']}",
                        title=p["title"], text=(p.get("body") or "").strip(),
                        author=(p.get("author") or {}).get("login"),
                        earliest=utc_to(p["createdAt"], offset), latest=utc_to(p["updatedAt"], offset),
                        time_basis="opened, to last updated (the body may have been edited until then)"))
    return out


ISSUES = """query($owner: String!, $name: String!, $cursor: String) { repository(owner: $owner, name: $name) {
  issues(first: 50, after: $cursor, orderBy: {field: CREATED_AT, direction: ASC}) {
    pageInfo { hasNextPage endCursor }
    nodes { number title body url createdAt lastEditedAt closedAt author { login } labels(first: 20) { nodes { name } }
      comments(first: 100) { totalCount nodes { body createdAt lastEditedAt author { login } } } } } } }"""


def fetch_issues(repo):
    """Every issue with its comments and edit times, through the GitHub CLI's GraphQL call."""
    run = lambda *a: subprocess.run(["gh", *a], cwd=repo, capture_output=True, text=True, check=True).stdout
    meta = json.loads(run("repo", "view", "--json", "owner,name"))
    nodes, cursor = [], None
    while True:
        args = ["api", "graphql", "-f", f"query={ISSUES}", "-f", f"owner={meta['owner']['login']}", "-f", f"name={meta['name']}"]
        page = json.loads(run(*args, *(["-f", f"cursor={cursor}"] if cursor else [])))["data"]["repository"]["issues"]
        nodes += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return nodes
        cursor = page["pageInfo"]["endCursor"]


def issue_records(nodes, offset, name=""):
    """Issue and comment records from GraphQL issue nodes. Kept apart from fetching so it can be tested offline."""
    who = lambda x: (x.get("author") or {}).get("login")
    span = lambda x: (utc_to(x["createdAt"], offset), utc_to(x.get("lastEditedAt") or x["createdAt"], offset),
                      "written, to its last edit" if x.get("lastEditedAt") else "written (never edited)")
    out = []
    for n in nodes:
        iid = qualified("issue", n["number"], name)
        lo, hi, basis = span(n)
        comments = n.get("comments") or {}
        rec = dict(id=iid, repo=name or None, source="github", kind="ticket", ref=f"#{n['number']}", title=n["title"],
                   text=(n.get("body") or "").strip(), author=who(n), labels=[l["name"] for l in (n.get("labels") or {}).get("nodes", [])],
                   earliest=lo, latest=hi, time_basis=f"issue {basis}")
        if n.get("closedAt"):
            rec["closed"] = utc_to(n["closedAt"], offset)
        missing = comments.get("totalCount", 0) - len(comments.get("nodes", []))
        if missing > 0:
            rec["gaps"] = [f"{missing} comments not collected (only the first 100 are fetched)"]
        out.append(rec)
        for i, c in enumerate(comments.get("nodes", []), 1):
            lo, hi, basis = span(c)
            out.append(dict(id=f"{iid}/c{i}", source="github", kind="comment", parent=iid, title=f"Comment on #{n['number']}",
                            text=(c.get("body") or "").strip(), author=who(c), earliest=lo, latest=hi, time_basis=f"comment {basis}"))
    return out


def notes(folder, offset, start=None):
    tz = dt.datetime.fromisoformat("2000-01-01T00:00:00" + offset).tzinfo
    out = []
    for f in sorted(Path(folder).rglob("*.md")):
        text = f.read_text(errors="replace")
        mtime = dt.datetime.fromtimestamp(f.stat().st_mtime, tz).replace(microsecond=0).isoformat()
        m = DATE.search(f.name)
        if m:
            lo, basis = f"{m.group(1)}T00:00:00{offset}", "the date in the file name, to the file's last change (no version history)"
        else:
            lo, basis = (start or mtime), "unknown start (no date in the name, no history), to the file's last change"
        if dt.datetime.fromisoformat(lo) > dt.datetime.fromisoformat(mtime):
            lo = mtime
        head = next((l.lstrip("# ").strip() for l in text.splitlines() if l.startswith("#")), f.stem)
        out.append(dict(id=f"note:{f.name}", source="other", kind="page", ref=f.stem, title=head[:200], text=text,
                        version=1, incident=True, earliest=lo, latest=mtime, time_basis=basis))
    return out


def collect(repo, branch="main", docs=(), prs=False, note_dirs=(), offset="+00:00", section_docs=(), issues=False,
            since=None, until=None, coverage=None):
    """All records, oldest knowledge included unless since is given. coverage, if a list, gets a note for every
    limit hit or range applied, so the readiness report can say what wasn't collected."""
    repo = Path(repo)
    coverage = [] if coverage is None else coverage
    name = slug(repo) if (prs or issues) else ""
    recs = changes(repo, branch)
    for path in tracked(repo, list(docs) + list(section_docs)):
        versions = doc_versions(repo, branch, path)
        recs += versions
        if any(fnmatch.fnmatch(path, p) for p in section_docs):
            recs += sections(versions, offset)
    if prs:
        recs += pull_requests(repo, offset, coverage=coverage, name=name)
    if issues:
        recs += issue_records(fetch_issues(repo), offset, name)
    first = min((r["earliest"] for r in recs), key=lambda s: dt.datetime.fromisoformat(s), default=None)
    for d in note_dirs:
        recs += notes(repo / d if not Path(d).is_absolute() else d, offset, first)
    if since or until:
        lo = dt.datetime.fromisoformat(since + ("T00:00:00" + offset if len(since) == 10 else "")) if since else None
        hi = dt.datetime.fromisoformat(until + ("T23:59:59" + offset if len(until) == 10 else "")) if until else None
        before = len(recs)
        recs = [r for r in recs if not (lo and dt.datetime.fromisoformat(r["latest"]) < lo)
                and not (hi and dt.datetime.fromisoformat(r["earliest"]) > hi)]
        coverage.append(f"range {since or 'start'} to {until or 'now'}: {before - len(recs)} records outside it were left out; "
                        "older knowledge from before the range can't be cited by Alloy")
    gapped = sum(1 for r in recs if r.get("gaps"))
    if gapped:
        coverage.append(f"{gapped} records were collected only in part (see each record's gaps)")
    return recs

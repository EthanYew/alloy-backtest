"""Pre-fill one case from a readiness candidate, so the engineer corrects a draft instead of answering from scratch.

Writes into cases/<ID>/:
  case.json        reported time from the first report; the decision time left for the engineer, with a suggestion
  question.md      the first report as written, to trim to the asker's own words
  interview.md     the twelve questions, each with what the history already says and where it says it
  key.draft.md     a draft key built from those answers

Nothing here is a decision. The key is a draft until the engineer edits it and saves it as key.md: the cutoff, leak
and package steps read key.md only, so an unapproved draft can't flow into a payload. Every drafted line is marked.
"""
import collections
import json
import math
import re
from pathlib import Path

from . import readiness
from .common import read_json, read_jsonl, t, write_json

DRAFT = "drafted by the agent from the history; the engineer confirms or corrects"


def sentences(text):
    """Sentences, with markdown line wraps joined and table rows, headings and code left out."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    lines = [l for l in text.splitlines() if not l.lstrip().startswith(("|", "#", ">"))]
    text = re.sub(r"(?<!\n)\n(?!\n|\s*[-*\d])", " ", "\n".join(lines))
    return [s.strip(" -*") for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip(" -*")) > 15]


def rarity(records):
    """How rare each word is across the history (inverse document frequency): common words weigh little."""
    docs = [readiness.words(r) for r in records if r["kind"] != "commit"]
    df = collections.Counter(w for d in docs for w in d)
    return lambda w: math.log((len(docs) + 1) / (df.get(w, 0) + 1))


def found(recs, pattern, limit=4):
    """(sentence, record) for the first sentence of each record that matches."""
    out = []
    for r in recs:
        for s in sentences(r["text"]):
            if pattern.search(s):
                out.append((s[:220], r))
                break
        if len(out) >= limit:
            break
    return out


def cite(pairs):
    return [f'"{s}" ({r.get("ref") or r["id"]}, {r["earliest"][:10]})' for s, r in pairs]


def older_knowledge(root, group, records, rare, limit=5):
    """Records from before the first report that share several words with the incident (its thread, write-up and
    same-day discussion): candidates for Expected sources."""
    day = root["earliest"][:10]
    around = group + [r for r in records if r["earliest"][:10] == day]
    mine = {w for w in set().union(*(readiness.words(r) for r in around)) if len(w) >= 4 and re.search("[a-z]", w)
            and not re.fullmatch(r"[\d-]+", w)}
    own = {r.get("ref") or r["title"] for r in group}
    before = [r for r in records if not r.get("parent") and t(r["latest"]) < t(root["earliest"]) and r["kind"] != "commit"
              and (r.get("ref") or r["title"]) not in own]
    best = {}
    for r in before:  # one entry per page or ticket, whichever version shares most
        k = r.get("ref") or r["title"]
        shared = mine & readiness.words(r)
        score = sum(rare(w) for w in shared)
        if score > best.get(k, (0, None))[0]:
            best[k] = (score, r, shared)
    scored = sorted(best.items(), key=lambda kv: -kv[1][0])
    top = lambda shared: ", ".join(sorted(shared, key=lambda w: -rare(w))[:4])
    return [f"{k} ({r['earliest'][:10]}; shares {top(sh)})" for k, (sc, r, sh) in scored[:limit] if len(sh) >= 2]


def answer_words(cause_fix, root, prof, rare, limit=6):
    """Words in the cause and fix sentences that the first report doesn't use: candidates for answer phrases.
    Ticket keys and the general words for a cause or a fix ("root cause", "replaced") are left out."""
    first = readiness.words(root)
    seen, out = set(), []
    for line in cause_fix:
        line = readiness.TICKET.sub(" ", line)
        for w in re.findall(r"[a-z][a-z0-9_]{3,}", line.lower()):
            w2 = w.rstrip("s")
            if prof["cause"].search(w) or prof["fix"].search(w) or prof["postmortem"].search(w) or w in ("resolution", "ticket", "root", "issue", "problem"):
                continue
            if w2 not in first and w2 not in readiness.STOP and w2 not in seen:
                seen.add(w2)
                out.append(w)
    return sorted(out, key=lambda w: -rare(w.rstrip("s")))[:limit]


def draft(row, records, recordings, out, prof=None):
    prof = prof or readiness.profile()
    by_id = {r["id"]: r for r in records}
    group = [by_id[i] for i in row["records"] if i in by_id]
    fixes = [by_id[i] for i in row.get("fix_links", []) if i in by_id]
    root = group[0]
    later = sorted(group[1:] + fixes, key=lambda r: t(r["earliest"]))
    recs = {x["id"]: x for x in recordings}
    rows = [recs[i] for i in row["recordings"] if i in recs]
    after = sorted((x for x in rows if x.get("end") and t(x["start"]) >= t(root["earliest"])), key=lambda x: t(x["start"]))
    suggest = after[0]["end"] if after else None
    day_only = root["earliest"][11:19] == "00:00:00" and root["latest"][11:19] == "23:59:59"

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    case = dict(
        case=out.name, mode="live", drafted_by="agent",
        question_source=f"{root['source']} {root['kind']} {root.get('ref') or root['id']}",
        reported_time=dict(value=root["earliest"][:10] if day_only else root["earliest"], precision="day" if day_only else "minute",
                           basis=root["time_basis"]),
        decision_time=dict(value=None, precision=None, basis="the engineer sets this (question 2)", suggested=suggest,
                           suggested_basis=f"the end of {after[0]['id']}, the first recording after the report" if after else None),
        recordings=row["recordings"],
        answer=dict(inconclusive_ok=None),
        run=dict(surface=None, allowed_sources=sorted({r["source"] for r in records}) + ["recordings"], first_look=None,
                 retry_limit=1, budget_credits=None),
    )
    if (out / "case.json").exists():
        raise SystemExit(f"{out / 'case.json'} exists: drafts never overwrite a case. Move it aside to draft again.")
    write_json(out / "case.json", case)
    (out / "question.md").write_text(f"<!-- {DRAFT}: cut this to the question as first asked, in the asker's words -->\n"
                                     f"{root['title']}\n\n{root['text'].strip()[:1500]}\n")

    cause_s, fix_s = found(later, prof["cause"]), found(later, prof["fix"])
    cause = cite(cause_s)
    fix = [f"{r['title'][:120]} ({r.get('ref') or r['id']}, {r['earliest'][:10]})" for r in fixes] + cite(fix_s)
    rare = rarity(records)
    older = older_knowledge(root, group + fixes, records, rare)
    words = answer_words([s for s, _ in cause_s + fix_s], root, prof, rare)
    code = sorted({x.get("commit") for x in rows if x.get("commit")})
    dirty = [c for c in code if c.endswith("-dirty")]
    none = "- (nothing found in the history: ask)"
    li = lambda xs: "\n".join(f"- {x}" for x in xs) if xs else none
    qa = [
        f"# Interview draft: {out.name}", "", f"Each answer below is {DRAFT}. Ask every question anyway; the history "
        "is often wrong about what was known when.", "",
        "## When", "",
        "**1. When was it first reported, and where? Is the minute known, or only the day?**", "",
        f"- {root['earliest'][:16]} in {case['question_source']} ({root['time_basis']}). "
        + ("Only the day is known." if day_only else "The minute is known."), "",
        "**2. At what moment would you have wanted the answer?** (the decision time)", "",
        f"- Suggested: {suggest}, {case['decision_time']['suggested_basis']}." if suggest else none, "",
        "**3. Which recordings existed by then? Which code was the robot running?**", "",
        li([f"{x['id']}: {x.get('start', '?')[:16]} to {x.get('end', '?')[11:16]}, code {x.get('commit') or 'unknown'}" for x in rows]),
        *(["", f"- Warning: {', '.join(dirty)} ran uncommitted changes, so Alloy can only be given the commit beneath them."] if dirty else []), "",
        "## The question", "",
        "**4. What was the question, in the words it was first asked?**", "", "- See question.md: the first report as written.", "",
        "## The answer", "",
        "**5. What was the cause, as you know it now?**", "", li(cause), "",
        "**6. What could the evidence at the decision time support?**", "", "- Ask: was the cause visible then, or only a narrower finding?", "",
        "**7. What would you have done next, given a good answer then?**", "", li(fix), "",
        "**8. What can't the evidence tell, even now?**", "", "- Ask.", "",
        "**9. Are there other valid routes to the same conclusion?**", "", "- Ask.", "",
        "**10. Which older tickets or pages should a good answer find?**", "", li(older), "",
        "**11. Which words would give the answer away?**", "", li(words), "",
        "## Check", "",
        "**12. Is anything in the held list something you knew before the decision time?**", "",
        "- Answer after the cutoff step: it lists the held records.",
    ]
    (out / "interview.md").write_text("\n".join(qa) + "\n")
    key = [f"<!-- {DRAFT}. Edit it with the engineer, then save it as key.md: only key.md is used. -->", "",
           "## Cause", "", *(cause[:2] or ["(ask)"]), "",
           "## Evidence available at the decision time", "", "(ask: question 6)", "",
           "## Fix or next step", "", *(fix[:2] or ["(ask)"]), "",
           "## Limits", "", "(ask: question 8)", "",
           "## Acceptable conclusions", "", "(ask: question 9)", "",
           "## Expected sources", "", *([f"- {o.rsplit(' (', 1)[0]}" for o in older] or ["(ask: question 10)"]), "",
           "## Answer phrases", "", *([f"- `{w}`" for w in words] or ["(ask: question 11)"])]
    (out / "key.draft.md").write_text("\n".join(key) + "\n")
    return dict(case=str(out), cause=len(cause), fix=len(fix), older=len(older), answer_words=len(words), suggested_decision=suggest)


def find(readiness_json, which):
    rows = read_json(readiness_json)["candidates"]
    for i, r in enumerate(rows, 1):
        if which in (r["id"], r["ref"], str(i)):
            return r
    raise SystemExit(f"no candidate {which!r} in {readiness_json}: use its row number, id or ref from candidates.md")


def main(x):
    row = find(x.readiness, x.candidate)
    res = draft(row, read_jsonl(x.records), read_jsonl(x.recordings), x.out,
                readiness.profile(read_json(x.profile) if x.profile else None))
    print(json.dumps(res, indent=1))
    return 0

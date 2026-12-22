"""One static report for a run: outcome states with their counts, grades beside the engineer's rulings,
the four citation questions, and what each snapshot held back. Also a short FDE brief.

What the report will and won't say:
- No headline until an engineer has ruled. The headline counts the engineer's outcomes, never the graders'.
- A case marked synthetic (the demo) says so on every page: no Alloy request or model grading happened.
- A grade whose inputs (key, reply, question or payload) changed since it was made is stale, and set aside.
- Whether Alloy actually had the evidence is unverified until the case's receipt.json records the handoff.
- The FDE brief uses the engineer's rulings, reasons and accepted actions, not the graders' raw scores.

rulings.draft.json is written once per case and never overwritten: if the grades change after it was drafted,
it is marked stale rather than replaced. rule() confirms it and rebuilds this report.
"""
import html
import json
from pathlib import Path

from . import citations
from .common import read_json, read_jsonl, write_json
from .grade import MAX, inputs

STATES = ["useful", "wrong", "rightly_inconclusive", "blocked", "unscorable"]
CRIT = list(MAX) + ["false_claims"]
SYNTHETIC = "Synthetic demonstration: no Alloy request or model grading happened. The reply and grades are fixtures."
RECEIPT_FIELDS = ["asked_by", "asked_at", "surface", "workspace", "code_access", "recordings_uploaded", "documents_attached",
                  "fresh_context", "later_sources_visible", "reply_saved_whole", "conversation_ref", "credits"]


def receipt_status(case_dir):
    """('verified' | 'incomplete' | 'none', what is missing). The receipt records what Alloy was actually given."""
    r = read_json(case_dir / "receipt.json")
    if not r:
        return "none", ["receipt.json"]
    missing = [f for f in RECEIPT_FIELDS if r.get(f) in (None, "")]
    if r.get("later_sources_visible") is True:
        missing.append("later_sources_visible is true: Alloy could see history after the decision time")
    if r.get("fresh_context") is False:
        missing.append("fresh_context is false: the asking session had seen the key")
    approved = (read_json(case_dir / "manifest.json") or {}).get("manifest_sha256")
    if r.get("manifest_sha256") and approved and r["manifest_sha256"] != approved:
        missing.append("manifest_sha256 differs from the approved manifest")
    return ("verified" if not missing else "incomplete"), missing


def case_summary(case_dir, records):
    case = read_json(case_dir / "case.json")
    adm = read_json(case_dir / "admissions.json", {})
    gdir = case_dir / "grades"
    grades = {p.stem: read_json(p) for p in sorted(gdir.glob("*.json"))} if gdir.exists() else {}
    now = inputs(case_dir)
    stale = {n for n, g in grades.items() if g.get("based_on") and g["based_on"] != now}
    ruling = read_json(case_dir / "rulings.json")
    reply = case_dir / "reply.md"
    cit = citations.check(case_dir, reply.read_text(), records) if reply.exists() and adm else None
    ok = [g for n, g in grades.items() if g.get("ok") and n not in stale]
    if case.get("status") in ("blocked", "unscorable"):
        state, basis = case["status"], case.get("status_reason", "")
    elif ruling and ruling.get("outcome"):
        state, basis = ruling["outcome"], f"engineer's ruling ({ruling.get('by', '?')})"
    elif ok and len({g["outcome"] for g in ok}) == 1:
        state, basis = ok[0]["outcome"], "graders agree; awaiting the engineer's review"
    elif ok:
        state, basis = "disputed", "graders disagree; awaiting the engineer's ruling"
    elif stale:
        state, basis = "stale", "the key, reply, question or payload changed since grading: grade again"
    else:
        state, basis = "ungraded", "no grades yet"
    agree = sum(len({g["scores"].get(c, 0) for g in ok}) == 1 for c in CRIT) if len(ok) >= 2 else None
    held = [d for d in adm.get("records", {}).values() if d["status"] == "held"]
    handoff, handoff_missing = receipt_status(case_dir)
    q = case_dir / "question.md"
    return dict(case=case, state=state, basis=basis, grades=grades, stale=stale, ruling=ruling, citations=cit,
                agree=agree, counts=adm.get("counts", {}), held=held,
                leaks=read_json(case_dir / "leaks.json", {}).get("flags", []),
                question=q.read_text().strip() if q.exists() else "",
                reply=reply.read_text().strip() if reply.exists() else "",
                handoff=handoff, handoff_missing=handoff_missing,
                synthetic=bool(case.get("synthetic")) or any(g.get("fixed") or g.get("synthetic") for g in grades.values()))


def ruled(r):
    return bool(r["ruling"] and r["ruling"].get("outcome"))


def headline(rows):
    reviewed = [r for r in rows if ruled(r) or r["state"] in ("blocked", "unscorable")]
    completed = [r for r in reviewed if ruled(r)]
    accepted = sum(r["state"] in ("useful", "rightly_inconclusive") for r in completed)
    stuck = sum(r["state"] in ("blocked", "unscorable") for r in rows)
    prefix = "SYNTHETIC DEMONSTRATION. " if any(r["synthetic"] for r in rows) else ""
    if not reviewed:
        graded = sum(bool(r["grades"]) for r in rows)
        return (f"{prefix}{graded} of {len(rows)} cases graded; no engineer has ruled on an outcome yet, "
                "so there is no headline result.")
    unverified = sum(r["handoff"] != "verified" for r in completed)
    tail = f" The handoff to Alloy is unverified for {unverified} of them (no complete receipt.json)." if unverified else ""
    return (f"{prefix}Given the approved evidence, Alloy produced an engineer-accepted next step in {accepted} of "
            f"{len(completed)} completed cases; {stuck} more were blocked or unscorable.{tail}")


def agreed(r):
    return "-" if r["agree"] is None else f"{r['agree']} of {len(CRIT)}"


def esc(x):
    return html.escape(str(x))


def excerpt(text, n=700):
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + " ..."


def grade_cell(r, g):
    x = r["grades"].get(g)
    if not x:
        return "<td>-</td>"
    if not x.get("ok"):
        return f"<td>failed: {esc(x.get('error', ''))[:80]}</td>"
    tags = (" STALE" if g in r["stale"] else "") + (" (fixed test grader)" if x.get("fixed") else "")
    return f"<td>{x['total']} ({esc(x['outcome'])}){tags}</td>"


def write(run_dir, records_path, title="Backtest report"):
    run_dir = Path(run_dir)
    records = read_jsonl(records_path)
    write_json(run_dir / ".report.json", dict(records=str(Path(records_path).resolve()), title=title))
    rows = [case_summary(d.parent, records) for d in sorted(run_dir.glob("*/case.json"))]
    modes = {r["case"].get("mode", "live") for r in rows}
    h = [f"<!doctype html><meta charset=utf-8><title>{esc(title)}</title><style>"
         "body{font:15px/1.5 system-ui,sans-serif;max-width:1000px;margin:2em auto;padding:0 1em;color:#222}"
         "table{border-collapse:collapse;margin:.5em 0 1.5em;width:100%}td,th{border:1px solid #ccc;padding:4px 8px;text-align:left;vertical-align:top}"
         "th{background:#f3f3f3}.tag{display:inline-block;padding:0 6px;border-radius:4px;background:#eee;font-size:13px}"
         ".banner{background:#fff1cc;border:1px solid #e0c060;padding:8px 12px;font-weight:600}"
         "blockquote{margin:.5em 0;padding:.3em 1em;border-left:3px solid #ccc;background:#fafafa;white-space:pre-wrap}"
         ".useful,.rightly_inconclusive{background:#dff3e3}.wrong{background:#f8dddd}.disputed,.stale{background:#fff1cc}</style>",
         f"<h1>{esc(title)}</h1>"]
    if any(r["synthetic"] for r in rows):
        h.append(f"<p class=banner>{esc(SYNTHETIC)}</p>")
    if "archived-regrade" in modes:
        h.append("<p><b>Archived regrade.</b> These replies were saved from an earlier run and graded again now. "
                 "They are not fresh answers, and their snapshot was the benchmark's loaded history, not a package built here.</p>")
    h.append(f"<p><b>{esc(headline(rows))}</b></p>")
    graders = sorted({g for r in rows for g in r["grades"]})
    h.append("<h2>Outcomes</h2><table><tr><th>Case</th><th>Mode</th><th>Outcome</th><th>Basis</th><th>Handoff</th>"
             + "".join(f"<th>{esc(g)}</th>" for g in graders) + "<th>Criteria agreed</th></tr>")
    for r in rows:
        mode = r["case"].get("mode", "live") + (" (synthetic)" if r["synthetic"] else "")
        h.append(f"<tr><td>{esc(r['case']['case'])}</td><td>{esc(mode)}</td>"
                 f"<td><span class='tag {esc(r['state'])}'>{esc(r['state'])}</span></td><td>{esc(r['basis'])}</td>"
                 f"<td>{esc(r['handoff'])}</td>{''.join(grade_cell(r, g) for g in graders)}<td>{agreed(r)}</td></tr>")
    h.append("</table>")
    counts = {s: sum(r["state"] == s for r in rows) for s in STATES + ["disputed", "stale", "ungraded"]}
    h.append("<p>" + ", ".join(f"{esc(k)}: {v}" for k, v in counts.items() if v) + f" (of {len(rows)} cases)</p>")
    for r in rows:
        ru = r["ruling"] or {}
        h.append(f"<h2>{esc(r['case']['case'])}</h2>")
        if r["question"]:
            h.append(f"<p><b>The question</b></p><blockquote>{esc(excerpt(r['question'], 600))}</blockquote>")
        if r["reply"]:
            h.append(f"<p><b>The answer</b>{' (a fixture, not Alloy)' if r['synthetic'] else ''}</p>"
                     f"<blockquote>{esc(excerpt(r['reply']))}</blockquote>")
        if ru.get("outcome"):
            h.append(f"<p><b>Engineer's ruling ({esc(ru.get('by', '?'))}): {esc(ru['outcome'])}.</b> {esc(ru.get('reason') or '')}</p>")
            if ru.get("accepted_action"):
                label = "Next check that would settle it" if ru["outcome"] == "rightly_inconclusive" else "Accepted next action"
                h.append(f"<p><b>{label}:</b> {esc(ru['accepted_action'])}</p>")
            if ru.get("follow_up"):
                h.append(f"<p><b>Follow-up for Alloy:</b> {esc(ru['follow_up'])}</p>")
        h.append(f"<p>Handoff to Alloy: <b>{esc(r['handoff'])}</b>"
                 + (f" (missing or wrong in receipt.json: {esc('; '.join(r['handoff_missing']))})" if r["handoff"] != "verified" else "") + "</p>")
        if r["counts"]:
            h.append("<p>Snapshot: " + ", ".join(f"{v} {esc(k)}" for k, v in sorted(r["counts"].items())) + " records.</p>")
        if r["held"]:
            h.append("<p>Held back because their order on the day is unknown:</p><ul>"
                     + "".join(f"<li>{esc(d['title'])}: {esc(d['reason'])}</li>" for d in r["held"][:12]) + "</ul>")
        if r["leaks"]:
            h.append("<p>Leak flags and decisions:</p><ul>" + "".join(
                f"<li>{esc(f['record'])}: {esc(f['why'])}, '{esc(f['match'])}': <b>{esc(f.get('decision'))}</b> {esc(f.get('note', ''))}</li>"
                for f in r["leaks"]) + "</ul>")
        if r["grades"]:
            h.append("<table><tr><th>Criterion</th>" + "".join(f"<th>{esc(g)}{' (stale)' if g in r['stale'] else ''}</th>" for g in r["grades"])
                     + ("<th>Ruling</th>" if ru else "") + "</tr>")
            for k in CRIT:
                row = "".join(f"<td>{x['scores'].get(k, 0)}: {esc(x.get('reasons', {}).get(k, ''))}</td>" if x.get("ok") else "<td>-</td>"
                              for x in r["grades"].values())
                rule_cell = f"<td>{esc((ru.get('scores') or {}).get(k, ''))}</td>" if ru else ""
                h.append(f"<tr><td>{k}</td>{row}{rule_cell}</tr>")
            h.append("</table>")
        cit = r["citations"]
        if cit:
            sup = "; ".join(f"{g}: {x.get('supports_claim', 'unverified')}" for g, x in r["grades"].items() if x.get("ok"))
            named = ", ".join(f"{esc(n['source'])} ({'exists' if n['exists'] else 'NOT FOUND'}, "
                              f"{'in the supplied package' if n['in_snapshot'] else 'not supplied'}{', expected' if n['expected'] else ''})"
                              for n in cit["named"]) or "none named"
            h.append(f"<p>Citations: {named}</p>"
                     f"<ol><li>All exist: {esc(cit['q1_all_exist'])}</li><li>All in the supplied package: {esc(cit['q2_all_in_snapshot'])}</li>"
                     f"<li>Support the claim (graders, against the evidence text; recordings unverified): {esc(sup or '-')}</li>"
                     f"<li>Found the team's older knowledge: {esc(cit['q4_found_older_knowledge'])}"
                     f" ({esc(', '.join(cit['expected_found']) or 'none of: ' + '; '.join(cit['expected']))})</li></ol>"
                     + (f"<p>Expected sources that were never supplied: {esc(', '.join(cit['expected_not_supplied']))}</p>"
                        if cit.get("expected_not_supplied") else "")
                     + (f"<p><i>{esc(cit['availability'])}</i></p>" if cit.get("availability") else ""))
    out = run_dir / "report.html"
    out.write_text("\n".join(h))
    brief(run_dir, rows)
    return out, rows


def brief(run_dir, rows):
    """For a first call with an Alloy FDE: the engineer's rulings and accepted actions, the evidence status, and the
    handoff status. Built from rulings, never from the graders' raw scores."""
    lines = ["# Brief for a first call with Alloy", ""]
    if any(r["synthetic"] for r in rows):
        lines += [f"**{SYNTHETIC}**", ""]
    lines += [headline(rows), "",
              "| Case | Outcome | Why (engineer) | Accepted action or next check | Short on (engineer's scores) | Evidence status | Handoff |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    cell = lambda s: str(s).replace("|", "/").replace("\n", " ")
    for r in rows:
        ru = r["ruling"] or {}
        if ru.get("outcome"):
            short = ", ".join(k for k, hi in MAX.items() if (ru.get("scores") or {}).get(k, hi) < hi) or "-"
            outcome, why, action = ru["outcome"], ru.get("reason") or "", ru.get("accepted_action") or "-"
            if ru.get("follow_up"):
                why += f" Follow-up: {ru['follow_up']}"
        else:
            outcome, why, action, short = f"{r['state']} (not ruled)", r["basis"], "-", "not ruled yet"
        cit = r["citations"] or {}
        status = []
        if r["held"]:
            status.append(f"{len(r['held'])} records held back")
        if cit.get("expected_not_supplied"):
            status.append("expected but not supplied: " + ", ".join(cit["expected_not_supplied"]))
        if cit.get("named") and not cit.get("q2_all_in_snapshot"):
            status.append("cites sources not supplied")
        if cit.get("expected") and not cit.get("expected_found"):
            status.append("found none of the expected older sources")
        lines.append(f"| {cell(r['case']['case'])} | {cell(outcome)} | {cell(why)} | {cell(action)} | {short} | "
                     f"{cell('; '.join(status) or 'complete')} | {r['handoff']} |")
    lines += ["", "A missing citation alone doesn't show Alloy failed to find a source: check that it was collected, supplied, "
              "and visible through the route used (the Handoff column).", "",
              "No incident text is in this brief beyond what the engineer wrote in a ruling: share it, or the report, only if the team chooses."]
    (Path(run_dir) / "fde-brief.md").write_text("\n".join(lines) + "\n")


def draft_rulings(run_dir):
    """rulings.draft.json for each graded case with no ruling: criteria where every grader agrees are filled in,
    disputed ones are left empty with each grader's score beside them. Never overwritten: if the grades changed
    since, the draft is marked stale for the engineer to check."""
    made = []
    for case_json in sorted(Path(run_dir).glob("*/case.json")):
        d = case_json.parent
        gdir = d / "grades"
        if not gdir.exists() or (read_json(d / "rulings.json") or {}).get("outcome"):
            continue
        now = inputs(d)
        ok = [(p.stem, read_json(p)) for p in sorted(gdir.glob("*.json"))]
        ok = [(n, g) for n, g in ok if g.get("ok") and g.get("based_on", now) == now]
        if not ok:
            continue
        sig = json.dumps({n: [g.get("scores"), g.get("outcome")] for n, g in ok}, sort_keys=True)
        existing = read_json(d / "rulings.draft.json")
        if existing:
            if existing.get("grades_sig") != sig and not existing.get("stale"):
                existing["stale"] = "the grades changed after this draft was written: check it against grades/ before confirming"
                write_json(d / "rulings.draft.json", existing)
            continue
        scores, disputed = {}, {}
        for c in CRIT:
            vals = {n: g["scores"].get(c, 0) for n, g in ok}
            if len(set(vals.values())) == 1:
                scores[c] = next(iter(vals.values()))
            else:
                scores[c] = None
                disputed[c] = {n: dict(score=vals[n], reason=g.get("reasons", {}).get(c, "")) for n, g in ok}
        outcomes = {n: g["outcome"] for n, g in ok}
        agree = len(set(outcomes.values())) == 1 and len(ok) > 1
        write_json(d / "rulings.draft.json", dict(
            drafted_by="agent",
            note=("Criteria where all graders agree are filled in. Fill every null; write the reason, and the accepted next "
                  "action (for rightly_inconclusive, the next check that would settle it). follow_up is optional. "
                  "Then: backtest rule CASE --by NAME"),
            outcome=next(iter(outcomes.values())) if agree else None, scores=scores, disputed=disputed,
            reason=None, accepted_action=None, follow_up=None, outcome_by_grader=outcomes, single_grader=len(ok) == 1,
            graders_fixed=any(g.get("fixed") for _, g in ok), grades_sig=sig))
        made.append((d.name, len(disputed), agree))
    return made


def rule(case_dir, by):
    """Confirm a draft ruling as the engineer's own, then rebuild the run's report so it shows the ruling.
    Returns (outcome, refreshed report path or None)."""
    case_dir = Path(case_dir)
    draft = read_json(case_dir / "rulings.draft.json")
    if not draft:
        raise SystemExit(f"no rulings.draft.json in {case_dir}: run report first")
    gaps = [c for c, v in draft["scores"].items() if v is None]
    gaps += [k for k in ("outcome", "reason", "accepted_action") if not draft.get(k)]
    if gaps:
        raise SystemExit(f"fill these in {case_dir / 'rulings.draft.json'} first: {', '.join(gaps)}")
    if draft.get("stale"):
        raise SystemExit(f"{draft['stale']}. Delete the 'stale' line once you have checked it, then rule again.")
    write_json(case_dir / "rulings.json", dict(
        by=by, outcome=draft["outcome"], scores=draft["scores"], reason=draft["reason"],
        accepted_action=draft["accepted_action"], follow_up=draft.get("follow_up"),
        confirmed_from_draft=True, disputed_were=sorted(draft["disputed"]), based_on=inputs(case_dir)))
    conf = read_json(case_dir.parent / ".report.json")
    refreshed = None
    if conf and Path(conf["records"]).exists():
        draft_rulings(case_dir.parent)
        refreshed, _ = write(case_dir.parent, conf["records"], conf.get("title", "Backtest report"))
    return draft["outcome"], refreshed

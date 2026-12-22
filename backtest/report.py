"""One static report for a run: outcome states with their counts, grades beside the engineer's rulings,
the four citation questions, and what each snapshot held back. Also a short FDE brief."""
import html
from pathlib import Path

from . import citations
from .common import read_json, read_jsonl, write_json
from .grade import MAX

STATES = ["useful", "wrong", "rightly_inconclusive", "blocked", "unscorable"]
CRIT = list(MAX) + ["false_claims"]


def case_summary(case_dir, records):
    case = read_json(case_dir / "case.json")
    adm = read_json(case_dir / "admissions.json", {})
    grades = {p.stem: read_json(p) for p in sorted((case_dir / "grades").glob("*.json"))} if (case_dir / "grades").exists() else {}
    ruling = read_json(case_dir / "rulings.json")
    reply = case_dir / "reply.md"
    cit = citations.check(case_dir, reply.read_text(), records) if reply.exists() and adm else None
    ok = [g for g in grades.values() if g.get("ok")]
    if case.get("status") in ("blocked", "unscorable"):
        state, basis = case["status"], case.get("status_reason", "")
    elif ruling and ruling.get("outcome"):
        state, basis = ruling["outcome"], f"engineer's ruling ({ruling.get('by', '?')})"
    elif ok and len({g["outcome"] for g in ok}) == 1:
        state, basis = ok[0]["outcome"], "graders agree; awaiting the engineer's review"
    elif ok:
        state, basis = "disputed", "graders disagree; awaiting the engineer's ruling"
    else:
        state, basis = "ungraded", "no grades yet"
    agree = None
    if len(ok) >= 2:
        agree = sum(len({g["scores"].get(c, 0) for g in ok}) == 1 for c in CRIT)
    held = [d for d in adm.get("records", {}).values() if d["status"] == "held"]
    return dict(case=case, state=state, basis=basis, grades=grades, ruling=ruling, citations=cit, agree=agree,
                counts=adm.get("counts", {}), held=held, leaks=read_json(case_dir / "leaks.json", {}).get("flags", []))


def headline(rows):
    ruled = lambda r: bool(r["ruling"] and r["ruling"].get("outcome"))
    reviewed = [r for r in rows if ruled(r) or r["state"] in ("blocked", "unscorable")]
    accepted = sum(r["state"] in ("useful", "rightly_inconclusive") for r in reviewed if ruled(r))
    completed = sum(1 for r in reviewed if ruled(r))
    stuck = sum(r["state"] in ("blocked", "unscorable") for r in rows)
    if not reviewed:
        graded = sum(bool(r["grades"]) for r in rows)
        return (f"{graded} of {len(rows)} cases graded; no engineer has ruled on an outcome yet, "
                "so there is no headline result.")
    return (f"Given the approved evidence, Alloy produced an engineer-accepted next step in {accepted} of {completed} "
            f"completed cases; {stuck} more were blocked or unscorable.")


def agreed(r):
    return "-" if r["agree"] is None else f"{r['agree']} of {len(CRIT)}"


def esc(x):
    return html.escape(str(x))


def write(run_dir, records_path, title="Backtest report"):
    records = read_jsonl(records_path)
    rows = [case_summary(d.parent, records) for d in sorted(Path(run_dir).glob("*/case.json"))]
    modes = {r["case"].get("mode", "live") for r in rows}
    h = [f"<!doctype html><meta charset=utf-8><title>{esc(title)}</title><style>"
         "body{font:15px/1.5 system-ui,sans-serif;max-width:1000px;margin:2em auto;padding:0 1em;color:#222}"
         "table{border-collapse:collapse;margin:.5em 0 1.5em;width:100%}td,th{border:1px solid #ccc;padding:4px 8px;text-align:left;vertical-align:top}"
         "th{background:#f3f3f3}.tag{display:inline-block;padding:0 6px;border-radius:4px;background:#eee;font-size:13px}"
         ".useful,.rightly_inconclusive{background:#dff3e3}.wrong{background:#f8dddd}.disputed{background:#fff1cc}</style>",
         f"<h1>{esc(title)}</h1>"]
    if "archived-regrade" in modes:
        h.append("<p><b>Archived regrade.</b> These replies were saved from an earlier run and graded again now. "
                 "They are not fresh answers, and their snapshot was the benchmark's loaded history, not a package built here.</p>")
    h.append(f"<p><b>{esc(headline(rows))}</b></p>")
    h.append("<h2>Outcomes</h2><table><tr><th>Case</th><th>Mode</th><th>Outcome</th><th>Basis</th>" +
             "".join(f"<th>{esc(g)}</th>" for g in sorted({g for r in rows for g in r['grades']})) + "<th>Criteria agreed</th></tr>")
    graders = sorted({g for r in rows for g in r["grades"]})
    for r in rows:
        cells = []
        for g in graders:
            x = r["grades"].get(g)
            cells.append("<td>-</td>" if not x else (f"<td>{x['total']} ({esc(x['outcome'])})</td>" if x.get("ok") else f"<td>failed: {esc(x.get('error', ''))[:80]}</td>"))
        h.append(f"<tr><td>{esc(r['case']['case'])}</td><td>{esc(r['case'].get('mode', 'live'))}</td>"
                 f"<td><span class='tag {esc(r['state'])}'>{esc(r['state'])}</span></td><td>{esc(r['basis'])}</td>{''.join(cells)}"
                 f"<td>{agreed(r)}</td></tr>")
    h.append("</table>")
    counts = {s: sum(r["state"] == s for r in rows) for s in STATES + ["disputed", "ungraded"]}
    h.append("<p>" + ", ".join(f"{esc(k)}: {v}" for k, v in counts.items() if v) + f" (of {len(rows)} cases)</p>")
    for r in rows:
        c = r["case"]
        h.append(f"<h2>{esc(c['case'])}</h2>")
        if r["counts"]:
            h.append("<p>Snapshot: " + ", ".join(f"{v} {esc(k)}" for k, v in sorted(r["counts"].items())) + " records.</p>")
        if r["held"]:
            h.append("<p>Held back because their order on the day is unknown:</p><ul>" +
                     "".join(f"<li>{esc(d['title'])}: {esc(d['reason'])}</li>" for d in r["held"][:12]) + "</ul>")
        if r["leaks"]:
            h.append("<p>Leak flags and decisions:</p><ul>" + "".join(
                f"<li>{esc(f['record'])}: {esc(f['why'])}, '{esc(f['match'])}': <b>{esc(f.get('decision'))}</b> {esc(f.get('note', ''))}</li>" for f in r["leaks"]) + "</ul>")
        if r["grades"]:
            h.append("<table><tr><th>Criterion</th>" + "".join(f"<th>{esc(g)}</th>" for g in r["grades"]) + ("<th>Ruling</th>" if r["ruling"] else "") + "</tr>")
            for k in CRIT:
                row = "".join(f"<td>{x['scores'].get(k, 0)}: {esc(x.get('reasons', {}).get(k, ''))}</td>" if x.get("ok") else "<td>-</td>" for x in r["grades"].values())
                rule = f"<td>{esc((r['ruling'].get('scores') or {}).get(k, ''))}</td>" if r["ruling"] else ""
                h.append(f"<tr><td>{k}</td>{row}{rule}</tr>")
            h.append("</table>")
        cit = r["citations"]
        if cit:
            sup = "; ".join(f"{g}: {x.get('supports_claim', '?')}" for g, x in r["grades"].items() if x.get("ok"))
            h.append("<p>Citations: " + (", ".join(f"{esc(n['source'])} ({'exists' if n['exists'] else 'NOT FOUND'}, "
                                                   f"{'in snapshot' if n['in_snapshot'] else 'not in snapshot'}{', expected' if n['expected'] else ''})" for n in cit["named"]) or "none named") + "</p>"
                     f"<ol><li>All exist: {esc(cit['q1_all_exist'])}</li><li>All in the snapshot: {esc(cit['q2_all_in_snapshot'])}</li>"
                     f"<li>Support the claim (graders): {esc(sup or '-')}</li><li>Found the team's older knowledge: {esc(cit['q4_found_older_knowledge'])}"
                     f" ({esc(', '.join(cit['expected_found']) or 'none of: ' + '; '.join(cit['expected']))})</li></ol>")
    out = Path(run_dir) / "report.html"
    out.write_text("\n".join(h))
    brief(run_dir, rows)
    return out, rows


def brief(run_dir, rows):
    lines = ["# Brief for a first call with Alloy", "", headline(rows), "",
             "| Case | Outcome | Where it fell short |", "| --- | --- | --- |"]
    for r in rows:
        low = []
        for g in r["grades"].values():
            if g.get("ok"):
                low += [k for k, hi in MAX.items() if g["scores"].get(k, 0) < hi]
        lines.append(f"| {r['case']['case']} | {r['state']} | {', '.join(sorted(set(low))) or '-'} |")
    lines += ["", "No incident text is in this brief: share it, or the report, only if the team chooses."]
    (Path(run_dir) / "fde-brief.md").write_text("\n".join(lines) + "\n")


def draft_rulings(run_dir):
    """rulings.draft.json for each graded case with no ruling: criteria where every grader agrees are filled in,
    disputed ones are left empty with each grader's score beside them. The engineer fills the gaps, checks the rest,
    and confirms with rule()."""
    made = []
    for case_json in sorted(Path(run_dir).glob("*/case.json")):
        d = case_json.parent
        grades = [read_json(p) for p in sorted((d / "grades").glob("*.json"))] if (d / "grades").exists() else []
        names = [p.stem for p in sorted((d / "grades").glob("*.json"))] if grades else []
        ok = [(n, g) for n, g in zip(names, grades) if g.get("ok")]
        ruling = read_json(d / "rulings.json")
        if not ok or (ruling and ruling.get("outcome")):
            continue
        scores, disputed = {}, {}
        for c in CRIT:
            vals = {n: g["scores"].get(c, 0) for n, g in ok}
            if len(set(vals.values())) == 1:
                scores[c] = next(iter(vals.values()))
            else:
                scores[c] = None
                disputed[c] = {n: dict(score=v, reason=g.get("reasons", {}).get(c, "")) for (n, g), v in zip(ok, vals.values())}
        outcomes = {n: g["outcome"] for n, g in ok}
        agreed = len(set(outcomes.values())) == 1 and len(ok) > 1
        draft = dict(drafted_by="agent", note="Criteria where all graders agree are filled in. Fill every null, check the rest, then confirm with: backtest rule CASE --by NAME",
                     outcome=next(iter(outcomes.values())) if agreed else None, scores=scores, disputed=disputed,
                     outcome_by_grader=outcomes, single_grader=len(ok) == 1)
        write_json(d / "rulings.draft.json", draft)
        made.append((d.name, len(disputed), agreed))
    return made


def rule(case_dir, by):
    """Confirm a draft ruling as the engineer's own. Refuses while anything is still empty."""
    draft = read_json(case_dir / "rulings.draft.json")
    if not draft:
        raise SystemExit(f"no rulings.draft.json in {case_dir}: run report first, or write rulings.json by hand")
    gaps = [c for c, v in draft["scores"].items() if v is None] + ([] if draft.get("outcome") else ["outcome"])
    if gaps:
        raise SystemExit(f"fill these in {case_dir / 'rulings.draft.json'} first: {', '.join(gaps)}")
    write_json(case_dir / "rulings.json", dict(by=by, outcome=draft["outcome"], scores=draft["scores"], confirmed_from_draft=True,
                                                disputed_were=sorted(draft["disputed"])))
    return draft["outcome"]

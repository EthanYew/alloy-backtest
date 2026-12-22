"""python3 -m backtest <step> ...   Each step reads and writes plain files; run them in order.

  doctor     [--graders TOML]                    check tools and sign-ins before starting
  collect-git REPO --out R [--branch main] [--docs GLOB ...] [--prs] [--issues] [--notes DIR ...] [--sections DOC ...]
                                                 [--since DATE] [--until DATE]
                                                 --offset=+02:00
                                                 history from git (and gh, and notes outside git)
  check      RECORDS [--recordings R]           validate collected records, note gaps
  index      FOLDER --offset=+02:00 --out R      index recordings (.mcap + *metadata*.json);
                                                 write a negative offset as --offset=-07:00
  readiness  RECORDS --recordings R --out DIR [--profile P]   candidates.md and readiness.json
  draft-case N --readiness J --records R --recordings R --out CASE [--profile P]
                                                 pre-fill a case, interview and draft key from candidate N
  cutoff     CASE --records --recordings [--code-map]   admissions.json
  leaks      CASE --records [--accept-drafts [keep|exclude] --by NAME]
                                                 leaks.json: each flag drafted; a person confirms
  package    CASE --records                     ask/ from the allowlist, scanned for key material; review.md
  bundle     CASE --recordings R [--drop-topics RE]   the upload-ready bundle, recordings trimmed, and its check
  approve    CASE --by NAME                     final approval: payload, bundle and source recordings, hashed
  verify     CASE                               fail if anything changed since approval (run before asking)
  grade      CASE --graders TOML --rubric MD     grades/<grader>.json
  report     RUN --records                      report.html, fde-brief.md, and rulings.draft.json per case
  rule       CASE --by NAME [--reason R --action A]   confirm rulings.draft.json, then refresh the report
  status     RUN|CASE                            where each case stands, and the next step
"""
import argparse
import json
import sys
from pathlib import Path

from . import bundle, collect_git, doctor, interview, cutoff, grade, leaks, package, readiness, records, report, status
from .common import read_json, read_jsonl, write_json, write_jsonl


def main(argv=None):
    ap = argparse.ArgumentParser(prog="backtest", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    a = sub.add_parser("doctor"); a.add_argument("--graders", default=str(Path(__file__).resolve().parents[1] / "graders" / "graders.toml"))
    a = sub.add_parser("draft-case"); a.add_argument("candidate"); a.add_argument("--readiness", required=True)
    a.add_argument("--records", required=True); a.add_argument("--recordings", required=True); a.add_argument("--out", required=True)
    a.add_argument("--profile")
    a = sub.add_parser("rule"); a.add_argument("case"); a.add_argument("--by", required=True)
    a.add_argument("--reason", help="why, if not already written in rulings.draft.json")
    a.add_argument("--action", help="the accepted next action (or, for rightly_inconclusive, the next check)")
    a.add_argument("--follow-up", help="optional: what Alloy should have done differently")
    a = sub.add_parser("collect-git"); a.add_argument("repo"); a.add_argument("--out", required=True)
    a.add_argument("--branch", default="main"); a.add_argument("--docs", nargs="*", default=[])
    a.add_argument("--prs", action="store_true"); a.add_argument("--issues", action="store_true"); a.add_argument("--notes", nargs="*", default=[])
    a.add_argument("--sections", nargs="*", default=[])
    a.add_argument("--offset", required=True)
    a.add_argument("--since", help="leave out records last changed before this date (YYYY-MM-DD)")
    a.add_argument("--until", help="leave out records first written after this date")
    a = sub.add_parser("status"); a.add_argument("path")
    a = sub.add_parser("check"); a.add_argument("records"); a.add_argument("--recordings")
    a = sub.add_parser("index"); a.add_argument("folder"); a.add_argument("--offset", required=True); a.add_argument("--out", required=True)
    a = sub.add_parser("readiness"); a.add_argument("records"); a.add_argument("--recordings", required=True); a.add_argument("--out", required=True)
    a.add_argument("--profile", help="profile.json: the team's own labels and words for incidents, causes and fixes")
    for n in ("cutoff", "leaks", "package"):
        a = sub.add_parser(n); a.add_argument("case"); a.add_argument("--records", required=True)
        if n == "leaks":
            a.add_argument("--accept-drafts", nargs="?", const="all", choices=["all", "keep", "exclude"],
                           help="confirm the drafted decisions (all, or only keep or exclude drafts); needs --by")
            a.add_argument("--by", help="who is confirming the drafts")
        if n == "cutoff":
            a.add_argument("--recordings", required=True); a.add_argument("--code-map")
    a = sub.add_parser("approve"); a.add_argument("case"); a.add_argument("--by", required=True)
    a = sub.add_parser("verify"); a.add_argument("case")
    a = sub.add_parser("bundle"); a.add_argument("case"); a.add_argument("--recordings", required=True)
    a.add_argument("--drop-topics", help="regular expression: leave these topics out of every recording, such as 'camera|image'")
    a = sub.add_parser("grade"); a.add_argument("case"); a.add_argument("--graders", required=True); a.add_argument("--rubric", required=True); a.add_argument("--only", nargs="*")
    a = sub.add_parser("report"); a.add_argument("run"); a.add_argument("--records", required=True); a.add_argument("--title", default="Backtest report")
    x = ap.parse_args(argv)
    case = Path(x.case) if hasattr(x, "case") else None

    if x.step == "doctor":
        return doctor.main(x)
    if x.step == "draft-case":
        return interview.main(x)
    if x.step == "rule":
        fill = {k: v for k, v in (("reason", x.reason), ("accepted_action", x.action), ("follow_up", x.follow_up)) if v}
        if fill:
            draft = read_json(case / "rulings.draft.json")
            if not draft:
                raise SystemExit(f"no rulings.draft.json in {case}: run report first")
            write_json(case / "rulings.draft.json", dict(draft, **fill))
        outcome, refreshed = report.rule(case, x.by)
        print("ruled:", outcome + (f"; report refreshed: {refreshed}" if refreshed else "; run report to see it"))
        return 0
    if x.step == "status":
        rows = status.run(x.path)
        for name, state, nxt in rows:
            print(f"{name}: {state}\n    next: {nxt}")
        return 0
    if x.step == "collect-git":
        coverage = []
        rows = collect_git.collect(x.repo, x.branch, x.docs, x.prs, x.notes, x.offset, x.sections, x.issues,
                                   x.since, x.until, coverage)
        write_jsonl(x.out, rows)
        for n in coverage:
            print("coverage:", n)
        by = {}
        for r in rows:
            by[r["kind"]] = by.get(r["kind"], 0) + 1
        print(f"{len(rows)} records:", ", ".join(f"{n} {k}" for k, n in sorted(by.items())))
        return 0
    if x.step == "check":
        return records.main(x)
    if x.step == "index":
        rows = records.index_recordings(x.folder, x.offset)
        write_jsonl(x.out, rows)
        print(f"{len(rows)} recordings indexed")
    elif x.step == "readiness":
        prof = readiness.profile(read_json(x.profile) if x.profile else None)
        rows = readiness.assess(read_jsonl(x.records), read_jsonl(x.recordings), prof)
        out = Path(x.out); out.mkdir(parents=True, exist_ok=True)
        readiness.write_markdown(rows, out / "candidates.md")
        summ = readiness.readiness_summary(rows)
        write_json(out / "readiness.json", dict(summary=summ, candidates=rows))
        print(json.dumps(summ, indent=1))
    elif x.step == "cutoff":
        cmap = read_json(x.code_map) if x.code_map else None
        count, recs, code = cutoff.run(case, read_jsonl(x.records), read_jsonl(x.recordings), cmap)
        print("records:", count)
        for rid, d in recs.items():
            print(f"recording {rid}: {d['status']} ({d['reason']})")
        print("code:", json.dumps(code))
    elif x.step == "leaks":
        if x.accept_drafts:
            if not x.by:
                ap.error("--accept-drafts needs --by: the person confirming them")
            n = leaks.accept_drafts(case, x.by, None if x.accept_drafts == "all" else x.accept_drafts)
            print(f"{n} drafts confirmed by {x.by}; {len(leaks.undecided(case))} flags still undecided")
            return 0
        flags = leaks.run(case, read_jsonl(x.records))
        for f in flags:
            d = f["draft"]
            print(f"FLAG {f['record']}: {f['why']} '{f['match']}' -> {f['decision'] or 'undecided'} "
                  f"(draft: {d['decision']}, {d['reason']})")
        print(f"{len(flags)} flags, {len(leaks.undecided(case))} undecided. Read the drafts in leaks.json, then confirm them "
              f"with --accept-drafts --by NAME, or set decisions by hand.")
    elif x.step == "package":
        recs = read_jsonl(x.records)
        n = package.build(case, recs)
        package.review(case, recs)
        print(f"ask/ built: {n} evidence files; payload scan clean. Read {case / 'review.md'} first, then the files it points to.")
    elif x.step == "approve":
        print("manifest sha256:", package.approve(case, x.by))
    elif x.step == "verify":
        bad = package.verify(case)
        print("\n".join(bad) or "verified: nothing changed since approval")
        return 1 if bad else 0
    elif x.step == "bundle":
        res = bundle.build(case, x.recordings, x.drop_topics)
        print(json.dumps(res, indent=1))
        return 0 if res["ok"] else 1
    elif x.step == "grade":
        for name, r in grade.run(case, x.graders, x.rubric, x.only).items():
            print(name, r.get("total", "-"), r.get("outcome", r.get("error", "")))
    elif x.step == "report":
        made = report.draft_rulings(x.run)
        out, rows = report.write(x.run, x.records, x.title)
        print(out, "|", report.headline(rows))
        for name, n, agreed in made:
            print(f"rulings.draft.json for {name}: {n} disputed criteria to fill"
                  + ("" if agreed else ", and the outcome (graders differ)") + f"; then: python3 -m backtest rule {Path(x.run) / name} --by NAME")
    return 0


if __name__ == "__main__":
    sys.exit(main())

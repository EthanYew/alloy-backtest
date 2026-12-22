"""python3 -m backtest <step> ...   Each step reads and writes plain files; run them in order.

  collect-git REPO --out R [--branch main] [--docs GLOB ...] [--prs] [--issues] [--notes DIR ...] [--sections DOC ...]
                                                 --offset=+02:00
                                                 history from git (and gh, and notes outside git)
  check      RECORDS [--recordings R]           validate collected records, note gaps
  index      FOLDER --offset=+02:00 --out R      index recordings (.mcap + *metadata*.json);
                                                 write a negative offset as --offset=-07:00
  readiness  RECORDS --recordings R --out DIR [--profile P]   candidates.md and readiness.json
  cutoff     CASE --records --recordings [--code-map]   admissions.json
  leaks      CASE --records                     leaks.json (each flag needs a decision)
  package    CASE --records                     ask/ from the allowlist, scanned for key material
  approve    CASE --by NAME                     hash every file into manifest.json
  verify     CASE                               fail if anything changed since approval
  bundle     CASE --recordings R                 the upload-ready bundle and its check
  grade      CASE --graders TOML --rubric MD     grades/<grader>.json
  report     RUN --records                      report.html and fde-brief.md
"""
import argparse
import json
import sys
from pathlib import Path

from . import bundle, collect_git, cutoff, grade, leaks, package, readiness, records, report
from .common import read_json, read_jsonl, write_json, write_jsonl


def main(argv=None):
    ap = argparse.ArgumentParser(prog="backtest", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    a = sub.add_parser("collect-git"); a.add_argument("repo"); a.add_argument("--out", required=True)
    a.add_argument("--branch", default="main"); a.add_argument("--docs", nargs="*", default=[])
    a.add_argument("--prs", action="store_true"); a.add_argument("--issues", action="store_true"); a.add_argument("--notes", nargs="*", default=[])
    a.add_argument("--sections", nargs="*", default=[])
    a.add_argument("--offset", required=True)
    a = sub.add_parser("check"); a.add_argument("records"); a.add_argument("--recordings")
    a = sub.add_parser("index"); a.add_argument("folder"); a.add_argument("--offset", required=True); a.add_argument("--out", required=True)
    a = sub.add_parser("readiness"); a.add_argument("records"); a.add_argument("--recordings", required=True); a.add_argument("--out", required=True)
    a.add_argument("--profile", help="profile.json: the team's own labels and words for incidents, causes and fixes")
    for n in ("cutoff", "leaks", "package"):
        a = sub.add_parser(n); a.add_argument("case"); a.add_argument("--records", required=True)
        if n == "cutoff":
            a.add_argument("--recordings", required=True); a.add_argument("--code-map")
    a = sub.add_parser("approve"); a.add_argument("case"); a.add_argument("--by", required=True)
    a = sub.add_parser("verify"); a.add_argument("case")
    a = sub.add_parser("bundle"); a.add_argument("case"); a.add_argument("--recordings", required=True)
    a = sub.add_parser("grade"); a.add_argument("case"); a.add_argument("--graders", required=True); a.add_argument("--rubric", required=True); a.add_argument("--only", nargs="*")
    a = sub.add_parser("report"); a.add_argument("run"); a.add_argument("--records", required=True); a.add_argument("--title", default="Backtest report")
    x = ap.parse_args(argv)
    case = Path(x.case) if hasattr(x, "case") else None

    if x.step == "collect-git":
        rows = collect_git.collect(x.repo, x.branch, x.docs, x.prs, x.notes, x.offset, x.sections, x.issues)
        write_jsonl(x.out, rows)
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
        flags = leaks.run(case, read_jsonl(x.records))
        for f in flags:
            print(f"FLAG {f['record']}: {f['why']} '{f['match']}' -> {f['decision'] or 'NEEDS A DECISION'}")
        print(f"{len(flags)} flags, {len(leaks.undecided(case))} undecided")
    elif x.step == "package":
        n = package.build(case, read_jsonl(x.records))
        print(f"ask/ built: {n} evidence files; payload scan clean")
    elif x.step == "approve":
        print("manifest sha256:", package.approve(case, x.by))
    elif x.step == "verify":
        bad = package.verify(case)
        print("\n".join(bad) or "verified: nothing changed since approval")
        return 1 if bad else 0
    elif x.step == "bundle":
        res = bundle.build(case, x.recordings)
        print(json.dumps(res, indent=1))
        return 0 if res["ok"] else 1
    elif x.step == "grade":
        for name, r in grade.run(case, x.graders, x.rubric, x.only).items():
            print(name, r.get("total", "-"), r.get("outcome", r.get("error", "")))
    elif x.step == "report":
        out, rows = report.write(x.run, x.records, x.title)
        print(out, "|", report.headline(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())

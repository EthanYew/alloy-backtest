"""Where each case stands and what to do next, so a run can be picked up after a break.

The states, in order: needs cutoff, needs leak decisions, needs package, needs evidence (bundle incomplete),
ready for review (approve), changed since approval, ready to ask, answer captured (grade), needs ruling, done.
"""
from pathlib import Path

from . import leaks, package, report
from .common import read_json
from .grade import inputs


def one(case_dir):
    d = Path(case_dir)
    case = read_json(d / "case.json")
    if case.get("status") in ("blocked", "unscorable"):
        return case["status"], case.get("status_reason", "")
    if not (d / "admissions.json").exists():
        return "needs cutoff", f"python3 -m backtest cutoff {d} --records R --recordings R"
    if not (d / "leaks.json").exists():
        return "needs leak review", f"python3 -m backtest leaks {d} --records R"
    if leaks.undecided(d):
        return "needs leak decisions", f"{len(leaks.undecided(d))} flags in leaks.json; then --accept-drafts --by NAME, or decide each"
    if not (d / "ask" / "question.md").exists():
        return "needs package", f"python3 -m backtest package {d} --records R"
    check = read_json(d / "bundle" / "check.json")
    if not check:
        return "needs bundle", f"python3 -m backtest bundle {d} --recordings R"
    if not check.get("ready_for_approval"):
        return "needs evidence", check.get("next", "see bundle/check.json")
    if not (d / "manifest.json").exists():
        return "ready for review", f"read {d / 'review.md'}, then: python3 -m backtest approve {d} --by NAME"
    bad = package.verify(d)
    if bad:
        return "changed since approval", f"{bad[0]}{' and more' if len(bad) > 1 else ''}: rebuild, review and approve again"
    if not (d / "reply.md").exists():
        return "ready to ask", "ask Alloy from a fresh session with only bundle/; save reply.md and receipt.json"
    grades = sorted((d / "grades").glob("*.json")) if (d / "grades").exists() else []
    if not grades:
        hint = "" if report.receipt_status(d)[0] == "verified" else " (receipt.json is incomplete: the handoff will show as unverified)"
        return "answer captured", f"python3 -m backtest grade {d} --graders TOML --rubric MD{hint}"
    now = inputs(d)
    if all(read_json(g).get("based_on", now) != now for g in grades):
        return "grades stale", "the key, reply, question or payload changed since grading: grade again"
    if not (read_json(d / "rulings.json") or {}).get("outcome"):
        return "needs ruling", f"run report, fill {d / 'rulings.draft.json'}, then: python3 -m backtest rule {d} --by NAME"
    return "done", "ruled; see the run's report.html"


def run(path):
    p = Path(path)
    cases = [p] if (p / "case.json").exists() else sorted(c.parent for c in p.glob("*/case.json"))
    return [(c.name, *one(c)) for c in cases]

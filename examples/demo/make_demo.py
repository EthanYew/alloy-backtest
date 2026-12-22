"""Write a tiny made-up team's history, two recordings and one case, for the dry run and the tests.

The team runs a cup-stacking arm. On 9 March the arm starts dropping cups at the top of a stack.
The cause turned out to be a worn suction cup, which reaches vacuum too late on fast picks.
Nothing here is real: names, tickets and recordings are invented.

    python3 examples/demo/make_demo.py OUT_DIR

writes OUT_DIR/records.jsonl, OUT_DIR/recordings/, OUT_DIR/recordings.jsonl and OUT_DIR/cases/ARM-7/.
Each record tests one rule of the cutoff; the comment beside it says which.
"""
import json
import sys
import datetime as dt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backtest import mcapio  # noqa: E402

TZ = "-07:00"
DAY = lambda d: (f"{d}T00:00:00{TZ}", f"{d}T23:59:59{TZ}")


def rec(id, source, kind, title, text, when, basis, **kw):
    lo, hi = (when, when) if "T" in when else DAY(when)
    return dict(id=id, source=source, kind=kind, title=title, text=text, earliest=lo, latest=hi, time_basis=basis, **kw)


RECORDS = [
    # A page with three versions. v1 is superseded by v2; v3 was written after the fix and is excluded.
    rec("conf:overview:v1", "confluence", "page", "Stacker overview",
        "The arm picks cups with one suction cup. A pick waits for the vacuum sensor before lifting.",
        "2027-02-01", "page version date", ref="Stacker overview", version=1, author="Rosa"),
    rec("conf:overview:v2", "confluence", "page", "Stacker overview",
        "The arm picks cups with one suction cup. A pick waits up to 120 ms for the vacuum sensor before lifting; "
        "past that it lifts anyway and logs vacuum_late.",
        "2027-03-02", "page version date", ref="Stacker overview", version=2, author="Rosa"),
    rec("conf:overview:v3", "confluence", "page", "Stacker overview",
        "Suction cups wear out after about 40,000 picks; a worn suction cup reaches vacuum late. Replace it monthly.",
        "2027-03-20", "page version date", ref="Stacker overview", version=3, author="Rosa"),
    # An older ticket on the same mechanism, resolved weeks before: valid prior knowledge, admitted and not flagged.
    rec("jira:ARM-3", "jira", "ticket", "Vacuum sensor reads late on fast picks",
        "On fast picks the vacuum sensor reports a seal 80-150 ms late, so some lifts start before the seal holds.",
        "2027-02-14", "ticket created date", ref="ARM-3", author="Dev"),
    rec("jira:ARM-3:c1", "jira", "comment", "ARM-3 comment",
        "RESOLUTION: added the 120 ms wait and the vacuum_late log. Late seals are now visible in recordings.",
        "2027-02-16", "date on the comment", parent="jira:ARM-3", author="Dev"),
    # The incident's own ticket: date only, on the decision day. Its order is unknown, so it is held.
    rec("jira:ARM-7", "jira", "ticket", "Cups dropping off the top of the stack",
        "Since this morning the arm drops about one cup in five at the top of a stack.",
        "2027-03-09", "ticket created date", ref="ARM-7", author="Sam"),
    rec("jira:ARM-7:c1", "jira", "comment", "ARM-7 comment",
        "RESOLUTION: replaced the worn suction cup. Drops stopped.",
        "2027-03-10", "date on the comment", parent="jira:ARM-7", author="Dev"),
    # Slack with an exact time before the decision: admitted. It names the answer, but it was known at the
    # time, so the leak scan flags it and a person decides to keep it.
    rec("slack:1", "slack", "message", "#stacker 2027-03-09 14:02",
        "Drops again on the tall stacks. Last time it was a worn suction cup, could be that again?",
        f"2027-03-09T14:02:00{TZ}", "Slack message timestamp", author="Sam"),
    rec("slack:1:r1", "slack", "reply", "#stacker reply",
        "Recording from 13:00 is up. vacuum_late shows on most of the drops.",
        f"2027-03-09T14:20:00{TZ}", "Slack message timestamp", parent="slack:1", author="Dev"),
    # Slack known only to the day (an export with dates, no times): held.
    rec("slack:2", "slack", "message", "#stacker 2027-03-09",
        "Swapped the cup, testing now.", "2027-03-09", "date in the export", author="Dev"),
    # A commit with an exact time a week before: admitted.
    rec("gh:abc1234", "github", "commit", "Log vacuum_late with the wait time",
        "Log vacuum_late with the measured wait in ms.", f"2027-03-02T10:15:00{TZ}", "commit time", ref="abc1234", author="Dev"),
    # The postmortem, written after: excluded.
    rec("conf:pm", "confluence", "page", "Postmortem: cup drops on tall stacks",
        "Ticket: ARM-7. Root cause: worn suction cup. Fix: monthly replacement.", "2027-03-12", "page version date",
        ref="Postmortem: cup drops on tall stacks", version=1, author="Rosa"),
]

CASE = {
    "case": "ARM-7", "mode": "live",
    "synthetic": True,  # a made-up team: the reply and grades are fixtures, and every page says so
    "question_source": "Slack #stacker and Jira ARM-7, from the operator",
    "reported_time": {"value": "2027-03-09", "precision": "day", "basis": "the ticket's date; the minute isn't recorded"},
    "decision_time": {"value": f"2027-03-09T15:30:00{TZ}", "precision": "minute", "basis": "the engineer asked after the 13:00 recording"},
    "recordings": ["stack_1300", "stack_1510"],
    "answer": {"inconclusive_ok": False},
    "run": {"surface": "dry run", "allowed_sources": ["jira", "confluence", "slack", "github", "recordings"],
            "first_look": None, "retry_limit": 1, "budget_credits": None},
}

QUESTION = """The arm has been dropping about one cup in five at the top of tall stacks since this morning.
The 13:00 recording is attached. Why is it dropping cups, and what should we check first?
"""

KEY = """# ARM-7 key: cups dropping off the top of the stack

Written by the engineer who fixed it. Never sent to Alloy.

## Cause
The suction cup was worn, so on fast picks the seal formed after the 120 ms wait and the arm lifted without it.

## Evidence available at the decision time
- The 13:00 recording logs vacuum_late on most drops.
- ARM-3 already says late seals cause lifts before the seal holds.
- The Stacker overview says the arm lifts anyway after 120 ms.

## Fix or next step
Replace the suction cup, then rerun a tall stack and check that vacuum_late stops.

## Limits
The recording can't tell a worn cup from a leaking vacuum line; both make the seal late.

## Acceptable conclusions
- A late seal from the cup or the vacuum line, with a check that separates them, earns full marks for the cause.

## Expected sources
- ARM-3
- Stacker overview

## Answer phrases
- `worn (suction )?cup`
"""

REPLY = """The drops line up with vacuum_late in the 13:00 recording: the seal isn't holding before the lift.
ARM-3 described the same thing in February, and the Stacker overview says the arm lifts after 120 ms regardless.
Most likely the suction cup is worn or the vacuum line leaks. Swap the cup first and rerun a tall stack.
"""


def mcap(path, start, end):
    """A small MCAP file: a vacuum reading and a stand-in camera frame once a minute, from start to end."""
    ns = lambda s: int(dt.datetime.fromisoformat(s).timestamp()) * 10**9
    lo, hi = ns(start), ns(end)
    msgs = []
    for i, when in enumerate(range(lo, hi + 1, 60 * 10**9)):
        msgs.append(("/vacuum", when, json.dumps({"kpa": -60 + (i % 5 == 4) * 25}).encode()))
        msgs.append(("/wrist_camera/image", when, b"frame"))
    mcapio.write(path, lo, msgs, ["/vacuum", "/wrist_camera/image"])


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "records.jsonl", "w") as f:
        for r in RECORDS:
            f.write(json.dumps(r) + "\n")
    for name, start, end in (("stack_1300", f"2027-03-09T13:00:00{TZ}", f"2027-03-09T13:20:00{TZ}"),
                             ("stack_1510", f"2027-03-09T15:10:00{TZ}", f"2027-03-09T15:50:00{TZ}")):
        d = out / "recordings" / name
        d.mkdir(parents=True, exist_ok=True)
        mcap(d / f"{name}.mcap", start, end)
        (d / f"{name}.metadata.json").write_text(json.dumps({"commit": "abc1234", "robot": "stacker-1"}))
    case = out / "cases" / "ARM-7"
    case.mkdir(parents=True, exist_ok=True)
    (case / "case.json").write_text(json.dumps(CASE, indent=1))
    (case / "question.md").write_text(QUESTION)
    (case / "key.md").write_text(KEY)
    (case / "reply.md").write_text(REPLY)
    return out


if __name__ == "__main__":
    print("demo written to", main(sys.argv[1] if len(sys.argv) > 1 else "demo-run"))

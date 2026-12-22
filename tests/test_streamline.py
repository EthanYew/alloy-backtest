"""The streamlining steps: drafted cases, drafted leak decisions, the review page, drafted rulings, the setup check."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "demo"))
import make_demo  # noqa: E402
from backtest import cutoff, doctor, interview, leaks, package, readiness, records, report  # noqa: E402
from backtest.common import read_json, read_jsonl, write_json, write_jsonl  # noqa: E402
from test_backtest import Demo  # noqa: E402


class DraftCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        make_demo.main(self.dir)
        self.records = read_jsonl(self.dir / "records.jsonl")
        self.recordings = records.index_recordings(self.dir / "recordings", "-07:00")
        rows = readiness.assess(self.records, self.recordings)
        write_json(self.dir / "readiness.json", dict(candidates=rows))
        self.row = interview.find(self.dir / "readiness.json", "ARM-7")
        self.out = self.dir / "cases" / "ARM-7-draft"
        self.res = interview.draft(self.row, self.records, self.recordings, self.out)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_the_draft_finds_the_cause_and_suggests_a_decision_time(self):
        self.assertGreaterEqual(self.res["cause"], 1)
        case = read_json(self.out / "case.json")
        self.assertIsNone(case["decision_time"]["value"])  # the engineer sets it
        self.assertEqual(case["reported_time"]["precision"], "day")
        self.assertIn("worn", (self.out / "interview.md").read_text())

    def test_older_knowledge_is_proposed_as_an_expected_source(self):
        key = (self.out / "key.draft.md").read_text()
        self.assertIn("ARM-3", key)
        self.assertIn("Stacker overview", key)

    def test_answer_phrases_skip_ticket_keys_and_general_words(self):
        phrases = (self.out / "key.draft.md").read_text().split("## Answer phrases")[1]
        self.assertIn("`worn`", phrases)
        for w in ("arm-7", "cause", "resolution", "replaced", "postmortem"):
            self.assertNotIn(f"`{w}`", phrases)

    def test_a_draft_cannot_be_cut_off_or_packaged(self):
        with self.assertRaises(SystemExit):
            cutoff.run(self.out, self.records, self.recordings)
        case = read_json(self.out / "case.json")
        case["decision_time"]["value"] = "2027-03-09T15:30:00-07:00"
        write_json(self.out / "case.json", case)
        with self.assertRaises(SystemExit):  # still no key.md: only the draft
            cutoff.run(self.out, self.records, self.recordings)
        shutil.copy(self.out / "key.draft.md", self.out / "key.md")
        cutoff.run(self.out, self.records, self.recordings)
        leaks.run(self.out, self.records)
        leaks.accept_drafts(self.out, "test")
        with self.assertRaises(SystemExit):  # question.md still carries the draft note
            package.build(self.out, self.records)

    def test_drafts_never_overwrite_a_case(self):
        with self.assertRaises(SystemExit):
            interview.draft(self.row, self.records, self.recordings, self.out)


class LeakDrafts(Demo):
    def test_every_flag_gets_a_draft_but_no_decision(self):
        flags = leaks.run(self.case, self.records)
        self.assertTrue(flags)
        self.assertTrue(all(f["draft"]["decision"] in ("keep", "exclude") and f["decision"] is None for f in flags))
        self.assertEqual(len(leaks.undecided(self.case)), len(flags))

    def test_a_hint_posted_before_the_decision_is_drafted_keep(self):
        flags = leaks.run(self.case, self.records)
        hint = [f for f in flags if f["record"] == "slack:1"]
        self.assertTrue(hint)
        self.assertEqual(hint[0]["draft"]["decision"], "keep")
        self.assertIn("timestamped", hint[0]["draft"]["reason"])

    def test_confirming_drafts_records_who(self):
        leaks.run(self.case, self.records)
        n = leaks.accept_drafts(self.case, "dana", only="keep")
        data = read_json(self.case / "leaks.json")
        confirmed = [f for f in data["flags"] if f["decision"]]
        self.assertEqual(len(confirmed), n)
        self.assertTrue(all("confirmed by dana" in f["note"] for f in confirmed))


class Review(Demo):
    def test_review_page_sits_outside_the_payload(self):
        self.packaged()
        package.review(self.case, self.records)
        page = (self.case / "review.md").read_text()
        self.assertIn("## Left out", page)
        self.assertIn("Held", page)
        self.assertFalse((self.case / "ask" / "review.md").exists())
        self.assertEqual(package.verify(self.case), [])  # writing it doesn't break the approval


class Rulings(Demo):
    def grades(self, a, b):
        g = self.case / "grades"
        g.mkdir(exist_ok=True)
        for name, scores, outcome in (("a", a, "useful"), ("b", b, "useful")):
            write_json(g / f"{name}.json", dict(ok=True, scores=scores, outcome=outcome, reasons={"evidence": f"{name} says so"}))

    def test_agreed_criteria_are_filled_and_disputed_left_empty(self):
        base = dict(cause=2, evidence=2, fix=2, limits=1, cites=1, false_claims=0)
        self.grades(base, dict(base, evidence=1))
        report.draft_rulings(self.dir / "cases")
        d = read_json(self.case / "rulings.draft.json")
        self.assertIsNone(d["scores"]["evidence"])
        self.assertEqual(d["scores"]["cause"], 2)
        self.assertEqual(d["outcome"], "useful")
        self.assertEqual(d["disputed"]["evidence"]["b"]["score"], 1)
        with self.assertRaises(SystemExit):
            report.rule(self.case, "dana")
        d["scores"]["evidence"] = 1
        write_json(self.case / "rulings.draft.json", d)
        with self.assertRaises(SystemExit):  # a ruling needs its reason and the accepted action
            report.rule(self.case, "dana")
        d.update(reason="Right cause, one log line short.", accepted_action="Re-seat the camera cable and re-run the stack.")
        write_json(self.case / "rulings.draft.json", d)
        self.assertEqual(report.rule(self.case, "dana")[0], "useful")
        self.assertEqual(read_json(self.case / "rulings.json")["by"], "dana")


class Doctor(unittest.TestCase):
    def test_required_checks_pass_here(self):
        rows = doctor.checks(mcp=False)
        self.assertTrue(all(r["ok"] for r in rows if r["need"] == "required"))

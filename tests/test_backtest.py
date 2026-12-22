"""Tests for the prototype, run on the made-up demo team.  python3 -m unittest discover tests"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples" / "demo"))

import make_demo  # noqa: E402
from backtest import bundle, citations, cutoff, grade, leaks, package, readiness, records, report  # noqa: E402
from backtest.common import read_json, read_jsonl, t, write_json, write_jsonl  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
RUBRIC = ROOT / "skills" / "backtest" / "reference" / "rubric.md"


class Demo(unittest.TestCase):
    """Each test gets a fresh demo team, cut off and ready for review."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        make_demo.main(self.dir)
        self.records = read_jsonl(self.dir / "records.jsonl")
        self.recordings = records.index_recordings(self.dir / "recordings", "-07:00")
        write_jsonl(self.dir / "recordings.jsonl", self.recordings)
        self.case = self.dir / "cases" / "ARM-7"
        cutoff.run(self.case, self.records, self.recordings)
        self.adm = read_json(self.case / "admissions.json")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def status(self, rid):
        return self.adm["records"][rid]["status"]

    def keep_flags(self):
        leaks.run(self.case, self.records)
        d = read_json(self.case / "leaks.json")
        for f in d["flags"]:
            f["decision"] = "keep"
        write_json(self.case / "leaks.json", d)

    def packaged(self):
        """The order a person follows: leak decisions, package, bundle (and decide any metadata flags), approve."""
        self.keep_flags()
        package.build(self.case, self.records)
        res = bundle.build(self.case, self.dir / "recordings.jsonl")
        if res["undecided_flags"]:
            leaks.accept_drafts(self.case, "test")
            res = bundle.build(self.case, self.dir / "recordings.jsonl")
        assert res["ready_for_approval"], res
        package.approve(self.case, "test")
        return res


class Times(Demo):
    def test_time_without_offset_is_refused(self):
        bad = dict(self.records[0], earliest="2027-03-01T00:00:00")
        self.assertTrue(any("without an offset" in p for p in records.check_records([bad])))

    def test_date_only_record_is_never_exact(self):
        arm7 = next(r for r in self.records if r["id"] == "jira:ARM-7")
        self.assertNotEqual(arm7["earliest"], arm7["latest"])
        self.assertIn("order unknown", self.adm["records"]["jira:ARM-7"]["reason"])

    def test_same_day_date_only_records_are_held(self):
        self.assertEqual(self.status("jira:ARM-7"), "held")
        self.assertEqual(self.status("slack:2"), "held")

    def test_same_day_record_with_a_minute_is_admitted(self):
        self.assertEqual(self.status("slack:1"), "admitted")

    def test_older_ticket_on_the_same_mechanism_is_admitted(self):
        self.assertEqual(self.status("jira:ARM-3"), "admitted")
        self.assertEqual(self.status("jira:ARM-3:c1"), "admitted")

    def test_later_records_are_excluded(self):
        for rid in ("jira:ARM-7:c1", "conf:pm", "conf:overview:v3"):
            self.assertEqual(self.status(rid), "excluded", rid)

    def test_page_is_rolled_back_to_the_version_current_at_the_time(self):
        self.assertEqual(self.status("conf:overview:v2"), "admitted")
        self.assertEqual(self.status("conf:overview:v1"), "superseded")

    def test_child_of_a_held_record_is_held(self):
        recs = self.records + [make_demo.rec("jira:ARM-7:c0", "jira", "comment", "c", "early note",
                                             "2027-03-08", "date", parent="jira:ARM-7")]
        out, _ = cutoff.admit(recs, self.recordings, read_json(self.case / "case.json"))
        self.assertEqual(out["jira:ARM-7:c0"]["status"], "held")


class Recordings(Demo):
    def test_mcap_interval_is_read_from_the_file(self):
        r = {x["id"]: x for x in self.recordings}["stack_1300"]
        self.assertEqual(r["start"], "2027-03-09T13:00:00-07:00")
        self.assertEqual(r["end"], "2027-03-09T13:20:00-07:00")

    def test_recording_past_the_decision_time_is_trimmed(self):
        self.assertEqual(self.adm["recordings"]["stack_1510"]["status"], "trim")
        self.assertEqual(self.adm["recordings"]["stack_1300"]["status"], "admitted")

    def test_missing_recording_is_reported(self):
        case = dict(read_json(self.case / "case.json"), recordings=["nope"])
        _, recs = cutoff.admit(self.records, self.recordings, case)
        self.assertEqual(recs["nope"]["status"], "missing")

    def test_code_revision_comes_from_metadata(self):
        self.assertEqual(self.adm["code"]["commit"], "abc1234")

    def test_code_substitution_is_stated(self):
        _, recs = cutoff.admit(self.records, self.recordings, read_json(self.case / "case.json"))
        code = cutoff.code_revision(recs, {}, {"abc1234": {"commit": "fff0000", "why": "rebuilt repo"}})
        self.assertEqual(code["repo_commit"], "fff0000")
        self.assertEqual(code["substitution"], "rebuilt repo")


class Leaks(Demo):
    def test_answer_phrase_in_an_admitted_record_is_flagged(self):
        flags = leaks.run(self.case, self.records)
        self.assertEqual([f["record"] for f in flags], ["slack:1"])

    def test_old_resolution_is_not_flagged(self):
        flags = leaks.run(self.case, self.records)
        self.assertNotIn("jira:ARM-3:c1", [f["record"] for f in flags])

    def test_package_waits_for_every_decision(self):
        leaks.run(self.case, self.records)
        with self.assertRaises(SystemExit):
            package.build(self.case, self.records)

    def test_excluded_record_leaves_the_payload(self):
        leaks.run(self.case, self.records)
        d = read_json(self.case / "leaks.json")
        d["flags"][0]["decision"] = "exclude"
        write_json(self.case / "leaks.json", d)
        package.build(self.case, self.records)
        self.assertFalse(any("slack" in p.name for p in (self.case / "ask" / "evidence").iterdir()))


class Payload(Demo):
    def test_ask_holds_only_the_allowlist(self):
        self.packaged()
        names = sorted(p.name for p in (self.case / "ask").iterdir())
        self.assertEqual(names, ["code.txt", "evidence", "index.md", "question.md", "recordings.txt"])

    def test_ask_holds_no_key_material(self):
        self.packaged()
        body = "\n".join(p.read_text() for p in (self.case / "ask").rglob("*") if p.is_file())
        self.assertNotIn("Never sent to Alloy", body)
        self.assertNotIn("Root cause", body)
        self.assertNotIn("RESOLUTION: replaced", body)
        self.assertEqual(package.scan_payload(self.case), [])

    def test_key_line_planted_in_the_payload_is_caught(self):
        self.packaged()
        (self.case / "ask" / "evidence" / "planted.md").write_text(
            "Replace the suction cup, then rerun a tall stack and check that vacuum_late stops.\n")
        self.assertTrue(any("verbatim" in h for h in package.scan_payload(self.case)))

    def test_edit_after_approval_fails_verify(self):
        self.packaged()
        self.assertEqual(package.verify(self.case), [])
        with open(self.case / "ask" / "question.md", "a") as f:
            f.write("one more line\n")
        self.assertIn("changed since approval: ask/question.md", package.verify(self.case))

    def test_unapproved_case_fails_verify(self):
        self.assertTrue(package.verify(self.case))


class Bundle(Demo):
    def test_bundle_passes_the_sdk_check(self):
        self.packaged()
        res = bundle.build(self.case, self.dir / "recordings.jsonl")
        self.assertTrue(res["ok"], res["problems"])
        self.assertEqual(res["sdk_files"], ["stack_1300.mcap", "stack_1300.metadata.json", "stack_1510.mcap", "stack_1510.metadata.json"])
        self.assertTrue(any("stack_1510: trimmed to the decision time" in n for n in res["notes"]))

    def test_the_recording_past_the_decision_is_trimmed_to_it(self):
        self.packaged()
        bundle.build(self.case, self.dir / "recordings.jsonl")
        sdk = self.case / "bundle" / "sdk-upload"
        start, end = records.mcap_interval(sdk / "stack_1510.mcap")
        self.assertEqual(end, t("2027-03-09T15:30:00-07:00"))
        self.assertEqual(start, t("2027-03-09T15:10:00-07:00"))
        meta = json.loads((sdk / "stack_1510.metadata.json").read_text())
        self.assertEqual(meta["commit"], "abc1234")
        self.assertEqual(meta["backtest"]["messages"], 42)  # 15:10 to 15:30, two topics, once a minute
        original = self.dir / "recordings" / "stack_1510" / "stack_1510.mcap"
        self.assertEqual(records.mcap_interval(original)[1], t("2027-03-09T15:50:00-07:00"))  # the source is untouched

    def test_dropped_topics_leave_every_recording(self):
        self.packaged()
        res = bundle.build(self.case, self.dir / "recordings.jsonl", drop="camera")
        self.assertTrue(res["ok"], res["problems"])
        meta = json.loads((self.case / "bundle" / "sdk-upload" / "stack_1300.metadata.json").read_text())
        self.assertEqual(meta["backtest"]["dropped_topics"], ["/wrist_camera/image"])
        self.assertEqual(meta["backtest"]["messages"], 21)

    def test_planted_bad_file_fails_the_check(self):
        self.packaged()
        bundle.build(self.case, self.dir / "recordings.jsonl")
        (self.case / "bundle" / "sdk-upload" / "notes.md").write_text("x")
        res = bundle.check(self.case / "bundle")
        self.assertFalse(res["ok"])
        self.assertTrue(any("notes.md" in p for p in res["problems"]))

    def test_recording_without_a_sidecar_fails(self):
        self.packaged()
        bundle.build(self.case, self.dir / "recordings.jsonl")
        (self.case / "bundle" / "sdk-upload" / "stack_1300.metadata.json").unlink()
        self.assertFalse(bundle.check(self.case / "bundle")["ok"])

    def test_bundle_refuses_an_unpackaged_case(self):
        with self.assertRaises(SystemExit):
            bundle.build(self.case, self.dir / "recordings.jsonl")


class Discovery(Demo):
    def test_postmortem_naming_the_ticket_joins_it(self):
        rows = readiness.assess(self.records, self.recordings)
        top = rows[0]
        self.assertEqual(top["ref"], "ARM-7")
        self.assertTrue(top["eligible"])
        self.assertIn("Postmortem: cup drops on tall stacks", top["related"])

    def test_thin_history_gets_a_readiness_verdict_not_a_backtest(self):
        summ = readiness.readiness_summary(readiness.assess(self.records, self.recordings))
        self.assertIn("one-case pilot", summ["verdict"])


GOOD = {"scores": {"cause": 2, "evidence": 2, "fix": 2, "limits": 1, "cites": 1, "false_claims": 0},
        "reasons": {}, "outcome": "useful", "supports_claim": "yes"}


class Grading(Demo):
    def test_parse_takes_the_last_json_and_totals(self):
        out = grade.parse("notes {\"x\": 1}\n" + json.dumps(GOOD))
        self.assertEqual(out["total"], 8)

    def test_false_claims_subtract(self):
        g = json.loads(json.dumps(GOOD))
        g["scores"]["false_claims"] = 2
        self.assertEqual(grade.parse(json.dumps(g))["total"], 6)

    def test_out_of_range_score_is_refused(self):
        for k, v in (("cause", 3), ("limits", 2), ("cites", -1)):
            g = json.loads(json.dumps(GOOD))
            g["scores"][k] = v
            with self.assertRaises(ValueError):
                grade.parse(json.dumps(g))

    def test_unknown_outcome_is_refused(self):
        with self.assertRaises(ValueError):
            grade.parse(json.dumps(dict(GOOD, outcome="great")))

    def test_failing_grader_is_recorded_not_hidden(self):
        toml = self.dir / "graders.toml"
        toml.write_text('[graders.broken]\ncommand = ["python3", "-c", "import sys; sys.exit(3)"]\n')
        res = grade.run(self.case, toml, RUBRIC)
        self.assertFalse(res["broken"]["ok"])
        self.assertIn("exit 3", res["broken"]["error"])

    def test_stub_graders_run_and_agree(self):
        res = grade.run(self.case, FIX / "graders.toml", RUBRIC)
        self.assertEqual({r["outcome"] for r in res.values()}, {"useful"})
        row = report.case_summary(self.case, self.records)
        self.assertEqual(row["state"], "useful")
        self.assertIn("awaiting the engineer", row["basis"])


class Reporting(Demo):
    def rows(self):
        return [report.case_summary(self.case, self.records)]

    def test_no_headline_before_an_engineer_rules(self):
        grade.run(self.case, FIX / "graders.toml", RUBRIC)
        self.assertIn("no headline result", report.headline(self.rows()))

    def test_ruling_sets_the_outcome(self):
        grade.run(self.case, FIX / "graders.toml", RUBRIC)
        write_json(self.case / "rulings.json", {"by": "engineer", "outcome": "rightly_inconclusive"})
        row = self.rows()[0]
        self.assertEqual(row["state"], "rightly_inconclusive")
        self.assertIn("1 of 1", report.headline([row]))

    def test_blocked_case_is_a_state_not_a_zero(self):
        case = read_json(self.case / "case.json")
        write_json(self.case / "case.json", dict(case, status="blocked", status_reason="recording unreadable"))
        row = self.rows()[0]
        self.assertEqual(row["state"], "blocked")
        self.assertIn("0 of 0 completed cases; 1 more were blocked", report.headline([row]))

    def test_disagreeing_graders_make_a_dispute(self):
        for name, outcome in (("a", "useful"), ("b", "wrong")):
            write_json(self.case / "grades" / f"{name}.json", dict(GOOD, outcome=outcome, ok=True, total=8))
        self.assertEqual(self.rows()[0]["state"], "disputed")

    def test_archived_cases_are_labelled(self):
        write_json(self.case / "case.json", dict(read_json(self.case / "case.json"), mode="archived-regrade"))
        out, _ = report.write(self.dir / "cases", self.dir / "records.jsonl")
        self.assertIn("Archived regrade", Path(out).read_text())


class Citations(Demo):
    def test_the_four_questions(self):
        self.packaged()
        reply = (self.case / "reply.md").read_text() + "\nSee also ARM-9 and the Postmortem: cup drops on tall stacks.\n"
        c = citations.check(self.case, reply, self.records)
        by = {n["source"]: n for n in c["named"]}
        self.assertTrue(by["ARM-3"]["exists"] and by["ARM-3"]["in_snapshot"] and by["ARM-3"]["expected"])
        self.assertFalse(by["ARM-9"]["exists"])
        self.assertTrue(by["Postmortem: cup drops on tall stacks"]["exists"])
        self.assertFalse(by["Postmortem: cup drops on tall stacks"]["in_snapshot"])
        self.assertFalse(c["q1_all_exist"])
        self.assertFalse(c["q2_all_in_snapshot"])
        self.assertTrue(c["q4_found_older_knowledge"])
        self.assertEqual(sorted(c["expected_found"]), ["ARM-3", "Stacker overview"])


if __name__ == "__main__":
    unittest.main()

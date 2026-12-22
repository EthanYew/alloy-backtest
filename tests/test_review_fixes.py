"""Regressions for the findings of the outside review: approval binds what is delivered, the bundle refuses to
call itself complete without its recordings, key text can't ride in on the question or the metadata, and the
report shows what the engineer decided, on current grades, with synthetic runs labelled."""
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_backtest import FIX, RUBRIC, Demo  # noqa: E402

from backtest import bundle, citations, collect_git, cutoff, grade, leaks, mcapio, package, readiness, report, status  # noqa: E402
from backtest.common import order, read_json, read_jsonl, t, write_json, write_jsonl  # noqa: E402

KEYLINE = "The suction cup was worn, so on fast picks the seal formed after the 120 ms wait and the arm lifted without it."


class ApprovalBindsTheDelivery(Demo):
    def test_a_source_recording_replaced_after_approval_fails_verify(self):
        self.packaged()
        src = self.dir / "recordings" / "stack_1300" / "stack_1300.mcap"
        shutil.copy(self.dir / "recordings" / "stack_1510" / "stack_1510.mcap", src)
        self.assertIn("changed since approval: source:stack_1300:recording", package.verify(self.case))

    def test_a_sidecar_edited_after_approval_fails_verify(self):
        self.packaged()
        side = self.dir / "recordings" / "stack_1300" / "stack_1300.metadata.json"
        side.write_text(json.dumps({"commit": "fff0000"}))
        self.assertIn("changed since approval: source:stack_1300:sidecar", package.verify(self.case))

    def test_approval_needs_a_ready_bundle(self):
        self.keep_flags()
        package.build(self.case, self.records)
        with self.assertRaises(SystemExit):
            package.approve(self.case, "test")

    def test_a_payload_changed_after_the_bundle_is_refused(self):
        self.keep_flags()
        package.build(self.case, self.records)
        bundle.build(self.case, self.dir / "recordings.jsonl")
        with open(self.case / "ask" / "question.md", "a") as f:
            f.write("\n")
        with self.assertRaises(SystemExit):
            package.approve(self.case, "test")


class BundleCompleteness(Demo):
    def prepare(self):
        self.keep_flags()
        package.build(self.case, self.records)

    def test_a_missing_recording_blocks_approval(self):
        self.prepare()
        write_jsonl(self.dir / "recordings.jsonl", [x for x in self.recordings if x["id"] != "stack_1300"])
        res = bundle.build(self.case, self.dir / "recordings.jsonl")
        self.assertTrue(res["format_ok"])
        self.assertFalse(res["complete"])
        self.assertFalse(res["ready_for_approval"])
        self.assertTrue(any("stack_1300" in m for m in res["missing"]))

    def test_a_waiver_lets_it_through_and_is_recorded(self):
        self.prepare()
        write_jsonl(self.dir / "recordings.jsonl", [x for x in self.recordings if x["id"] != "stack_1300"])
        write_json(self.case / "case.json", dict(read_json(self.case / "case.json"), waivers={"stack_1300": "the 15:10 run shows the same drops"}))
        res = bundle.build(self.case, self.dir / "recordings.jsonl")
        self.assertTrue(res["ready_for_approval"], res)
        self.assertIn("stack_1300", read_json(self.case / "bundle" / "inputs.json")["waivers"])
        self.assertIn("waived recordings: stack_1300", (self.case / "review.md").read_text())

    def test_a_recording_that_grew_after_indexing_is_still_trimmed(self):
        self.prepare()
        src = self.dir / "recordings" / "stack_1300" / "stack_1300.mcap"
        lo = int(t("2027-03-09T13:00:00-07:00").timestamp()) * 10**9
        msgs = [("/vacuum", lo + i * 60 * 10**9, b"{}") for i in range(0, 200)]  # now runs to 16:19
        mcapio.write(src, lo, msgs, ["/vacuum"])
        res = bundle.build(self.case, self.dir / "recordings.jsonl")
        self.assertTrue(any("stack_1300: the file now runs past the decision time" in n for n in res["notes"]))
        end = mcapio.interval_ns(self.case / "bundle" / "sdk-upload" / "stack_1300.mcap")[1]
        self.assertLessEqual(end, int(t("2027-03-09T15:30:00-07:00").timestamp()) * 10**9)


class KeyTextCantRideAlong(Demo):
    def test_key_text_in_the_question_is_flagged_and_blocks_the_package(self):
        with open(self.case / "question.md", "a") as f:
            f.write("Could it be a worn suction cup?\n")
        leaks.run(self.case, self.records)
        q = [f for f in read_json(self.case / "leaks.json")["flags"] if f["record"] == "question.md"]
        self.assertTrue(q)
        self.assertEqual(q[0]["draft"]["decision"], "exclude")
        leaks.accept_drafts(self.case, "test")
        with self.assertRaises(SystemExit):
            package.build(self.case, self.records)

    def test_key_text_in_a_sidecar_is_flagged_and_stripped_on_exclude(self):
        side = self.dir / "recordings" / "stack_1510" / "stack_1510.metadata.json"
        side.write_text(json.dumps({"commit": "abc1234", "operator_note": "worn suction cup suspected"}))
        self.keep_flags()
        package.build(self.case, self.records)
        res = bundle.build(self.case, self.dir / "recordings.jsonl")
        self.assertIn("sidecar:stack_1510.metadata.json#operator_note", res["undecided_flags"])
        self.assertFalse(res["ready_for_approval"])
        leaks.accept_drafts(self.case, "test", only="exclude")
        d = read_json(self.case / "leaks.json")
        for f in d["flags"]:
            if f["record"].startswith("sidecar:"):
                f["decision"] = "exclude"
        write_json(self.case / "leaks.json", d)
        res = bundle.build(self.case, self.dir / "recordings.jsonl")
        self.assertTrue(res["ready_for_approval"], res)
        meta = json.loads((self.case / "bundle" / "sdk-upload" / "stack_1510.metadata.json").read_text())
        self.assertNotIn("operator_note", meta)

    def test_key_text_in_mcap_metadata_is_flagged(self):
        src = self.dir / "recordings" / "stack_1300" / "stack_1300.mcap"
        lo = int(t("2027-03-09T13:00:00-07:00").timestamp()) * 10**9
        mcapio.write(src, lo, [("/vacuum", lo, b"{}")], ["/vacuum"], meta=[("triage", {"note": "worn cup"})])
        self.keep_flags()
        package.build(self.case, self.records)
        res = bundle.build(self.case, self.dir / "recordings.jsonl")
        self.assertIn("mcap-metadata:stack_1300.mcap#triage", res["undecided_flags"])


class Availability(Demo):
    def test_a_record_excluded_in_leak_review_gets_no_credit(self):
        leaks.run(self.case, self.records)
        d = read_json(self.case / "leaks.json")
        for f in d["flags"]:
            f["decision"] = "keep"
        d["flags"].append(dict(record="jira:ARM-3", why="test", match="x", context="", decision="exclude", note="test"))
        write_json(self.case / "leaks.json", d)
        package.build(self.case, self.records)
        c = citations.check(self.case, (self.case / "reply.md").read_text(), self.records)
        by = {n["source"]: n for n in c["named"]}
        self.assertFalse(by["ARM-3"]["in_snapshot"])
        self.assertIn("ARM-3", c["expected_not_supplied"])

    def test_hash_number_resolves_to_the_issue_collected(self):
        recs = [dict(id="issue:o/r#12", ref="#12", kind="ticket", title="x")]
        self.assertEqual(citations.named("See #12.", recs)[0], ["#12"])
        recs.append(dict(id="pr:o/r#12", ref="PR-12", kind="pr", title="y"))
        self.assertIn("ambiguous", citations.named("See #12.", recs)[0][0])


class Times(Demo):
    def test_versions_are_ordered_by_instant_not_by_string(self):
        a = dict(id="a", latest="2027-03-09T10:00:00+09:00", version=2)  # 01:00 UTC
        b = dict(id="b", latest="2027-03-09T02:00:00+00:00", version=1)  # 02:00 UTC: the later one
        self.assertGreater(order(b), order(a))

    def test_qualified_ids_keep_repositories_apart(self):
        nodes = [dict(number=12, title="t", body="", createdAt="2027-03-01T00:00:00Z", comments={})]
        a = collect_git.issue_records(nodes, "+00:00", "o/one")[0]
        b = collect_git.issue_records(nodes, "+00:00", "o/two")[0]
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual((a["ref"], a["repo"]), ("#12", "o/one"))


class Results(Demo):
    def graded(self):
        self.packaged()
        grade.run(self.case, FIX / "graders.toml", RUBRIC)
        report.draft_rulings(self.dir / "cases")
        report.write(self.dir / "cases", self.dir / "records.jsonl")

    def fill(self):
        d = read_json(self.case / "rulings.draft.json")
        d.update(reason="Right mechanism, right first check.", accepted_action="Swap the cup and rerun a tall stack.")
        write_json(self.case / "rulings.draft.json", d)

    def test_rule_refreshes_the_report_and_brief(self):
        self.graded()
        self.fill()
        outcome, refreshed = report.rule(self.case, "dana")
        self.assertEqual(outcome, "useful")
        page = Path(refreshed).read_text()
        self.assertIn("Engineer's ruling (dana): useful", page)
        self.assertIn("Swap the cup", (self.dir / "cases" / "fde-brief.md").read_text())

    def test_a_draft_is_never_overwritten(self):
        self.graded()
        self.fill()
        report.draft_rulings(self.dir / "cases")
        self.assertEqual(read_json(self.case / "rulings.draft.json")["reason"], "Right mechanism, right first check.")

    def test_a_changed_grade_marks_the_draft_stale(self):
        self.graded()
        g = read_json(self.case / "grades" / "stub-a.json")
        g["scores"]["fix"] = 0
        write_json(self.case / "grades" / "stub-a.json", g)
        report.draft_rulings(self.dir / "cases")
        self.assertIn("stale", read_json(self.case / "rulings.draft.json"))
        self.fill()
        with self.assertRaises(SystemExit):
            report.rule(self.case, "dana")

    def test_regrading_keeps_history(self):
        self.graded()
        grade.run(self.case, FIX / "graders.toml", RUBRIC)
        self.assertTrue(list((self.case / "grades" / "history").glob("stub-a-*.json")))

    def test_a_grade_on_an_old_reply_is_stale(self):
        self.graded()
        with open(self.case / "reply.md", "a") as f:
            f.write("Edited later.\n")
        row = report.case_summary(self.case, self.records)
        self.assertEqual(row["state"], "stale")
        self.assertEqual(status.one(self.case)[0], "grades stale")

    def test_the_demo_is_labelled_synthetic_everywhere(self):
        self.graded()
        self.assertIn("Synthetic demonstration", (self.dir / "cases" / "report.html").read_text())
        self.assertIn("Synthetic demonstration", (self.dir / "cases" / "fde-brief.md").read_text())
        self.assertIn("Synthetic demonstration", (self.case / "review.md").read_text())

    def test_the_handoff_is_unverified_without_a_receipt(self):
        self.graded()
        self.fill()
        report.rule(self.case, "dana")
        self.assertIn("handoff to Alloy is unverified", report.headline([report.case_summary(self.case, self.records)]))
        self.assertTrue((self.case / "receipt.template.json").exists())

    def test_status_walks_the_states(self):
        self.assertEqual(status.one(self.case)[0], "needs leak review")
        self.graded()
        self.assertEqual(status.one(self.case)[0], "needs ruling")
        self.fill()
        report.rule(self.case, "dana")
        self.assertEqual(status.one(self.case)[0], "done")


class Readiness(Demo):
    def test_a_case_with_no_recordings_or_code_is_warned(self):
        rows = readiness.assess([r for r in self.records], [])
        top = next(r for r in rows if r["ref"] == "ARM-7")
        self.assertTrue(any("text only" in w for w in top.get("warnings", [])))


if __name__ == "__main__":
    unittest.main()

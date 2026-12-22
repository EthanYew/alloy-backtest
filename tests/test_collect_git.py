"""The git collector, on a throwaway repo with a branch, a merge, a doc edited twice and a note outside git."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backtest import collect_git, cutoff, readiness  # noqa: E402


def run(repo, *a, when):
    env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@example.com",
               GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@example.com")
    subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, env=env)


class CollectGit(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        r = self.repo
        run(r, "init", "-q", "-b", "main", when="2027-01-01T09:00:00+02:00")
        (r / "docs").mkdir()
        (r / "docs" / "notes.md").write_text("# Notes\n\nv1\n")
        run(r, "add", ".", when="2027-01-01T09:00:00+02:00")
        run(r, "commit", "-qm", "first", when="2027-01-01T09:00:00+02:00")
        run(r, "checkout", "-qb", "fix", when="2027-01-02T09:00:00+02:00")
        (r / "docs" / "notes.md").write_text("# Notes\n\nv2: the fix\n")
        run(r, "commit", "-qam", "branch work", when="2027-01-02T09:00:00+02:00")
        run(r, "checkout", "-q", "main", when="2027-01-03T09:00:00+02:00")
        run(r, "merge", "-q", "--no-ff", "fix", "-m", "Merge fix", when="2027-01-05T12:00:00+02:00")
        (r / "retros").mkdir()
        note = r / "retros" / "2027-01-02_drop.md"
        note.write_text("# Drops\n\nBecause the cup was worn. Fixed by replacing it.\n")
        t = time.mktime(time.strptime("2027-01-06 10:00", "%Y-%m-%d %H:%M"))
        os.utime(note, (t, t))
        self.recs = {x["id"]: x for x in collect_git.collect(r, "main", ["docs/*.md"], False, ["retros"], "+02:00")}

    def tearDown(self):
        shutil.rmtree(self.repo)

    def test_branch_work_counts_from_its_merge(self):
        merge = next(x for x in self.recs.values() if x["kind"] == "commit" and x["title"] == "Merge fix")
        self.assertTrue(merge["earliest"].startswith("2027-01-05T12:00:00"))
        self.assertIn("branch work", merge["text"])
        self.assertFalse(any(x["title"] == "branch work" for x in self.recs.values()))

    def test_each_doc_version_is_a_record_timed_when_it_landed(self):
        pages = sorted((x for x in self.recs.values() if x["ref"] == "docs/notes.md"), key=lambda x: x["version"])
        self.assertEqual([p["version"] for p in pages], [1, 2])
        self.assertTrue(pages[1]["earliest"].startswith("2027-01-05T12:00:00"))
        self.assertIn("v2", pages[1]["text"])

    def test_doc_cutoff_rolls_back_to_the_version_before_the_merge(self):
        case = {"decision_time": {"value": "2027-01-04T00:00:00+02:00"}, "recordings": []}
        out, _ = cutoff.admit(list(self.recs.values()), [], case)
        v = {x["version"]: out[x["id"]]["status"] for x in self.recs.values() if x["ref"] == "docs/notes.md"}
        self.assertEqual(v, {1: "admitted", 2: "excluded"})

    def test_note_outside_git_spans_its_name_date_to_its_last_change(self):
        n = self.recs["note:2027-01-02_drop.md"]
        self.assertTrue(n["earliest"].startswith("2027-01-02T00:00:00"))
        self.assertTrue(n["latest"].startswith("2027-01-06"))
        self.assertTrue(n["incident"])

    def test_note_edited_after_the_decision_is_held(self):
        case = {"decision_time": {"value": "2027-01-03T00:00:00+02:00"}, "recordings": []}
        out, _ = cutoff.admit(list(self.recs.values()), [], case)
        self.assertEqual(out["note:2027-01-02_drop.md"]["status"], "held")

    def test_marked_note_is_a_discovery_candidate(self):
        rows = readiness.assess(list(self.recs.values()), [])
        self.assertIn("note:2027-01-02_drop.md", [r["id"] for r in rows])


class DirtyCode(unittest.TestCase):
    def test_only_uncommitted_code_is_warned(self):
        root = dict(id="t", source="jira", kind="ticket", title="x", text="because. fixed.", earliest="2027-01-01T00:00:00+00:00",
                    latest="2027-01-01T00:00:00+00:00", time_basis="t")
        recs = [dict(id="r1", start="2027-01-01T01:00:00+00:00", commit="abc-dirty")]
        res = readiness.check(root, [root], recs)
        self.assertFalse(res["code_exact"])
        self.assertIn("uncommitted", res["warnings"][0])


if __name__ == "__main__":
    unittest.main()


class Sections(unittest.TestCase):
    def test_section_keeps_its_first_text_and_date(self):
        v = [dict(ref="d.md", source="github", earliest="2027-01-05T12:00:00+02:00", text="# D\n\n## Drops (2027-01-02)\nfirst\n"),
             dict(ref="d.md", source="github", earliest="2027-01-09T12:00:00+02:00", text="# D\n\n## Drops (2027-01-02)\nedited later\n## New\nx\n")]
        s = {x["title"]: x for x in collect_git.sections(v, "+02:00")}
        self.assertEqual(s["Drops (2027-01-02)"]["text"], "first")
        self.assertTrue(s["Drops (2027-01-02)"]["earliest"].startswith("2027-01-02T00:00:00"))
        self.assertEqual(s["Drops (2027-01-02)"]["latest"], "2027-01-05T12:00:00+02:00")
        self.assertEqual(s["New"]["earliest"], "2027-01-09T12:00:00+02:00")


ISSUE = {"number": 12, "title": "Gripper drops cups on the second stack", "body": "Seen twice today.\n\nRoot cause: worn pad (added later)",
         "url": "u", "createdAt": "2027-02-01T08:00:00Z", "lastEditedAt": "2027-02-09T08:00:00Z", "closedAt": "2027-02-09T09:00:00Z",
         "author": {"login": "a"}, "labels": {"nodes": [{"name": "type: bug"}]},
         "comments": {"totalCount": 1, "nodes": [{"body": "Same on arm 2.", "createdAt": "2027-02-01T09:00:00Z", "lastEditedAt": None,
                                                  "author": {"login": "b"}}]}}


class Issues(unittest.TestCase):
    def setUp(self):
        self.recs = collect_git.issue_records([ISSUE, dict(ISSUE, number=13, title="Add a dark theme", lastEditedAt=None,
                                                           labels={"nodes": [{"name": "enhancement"}]}, comments={})], "+02:00")

    def test_an_edited_body_spans_to_its_last_edit(self):
        issue = self.recs[0]
        self.assertEqual((issue["kind"], issue["ref"]), ("ticket", "#12"))
        self.assertTrue(issue["earliest"].startswith("2027-02-01T10:00:00"))
        self.assertTrue(issue["latest"].startswith("2027-02-09T10:00:00"))
        case = {"decision_time": {"value": "2027-02-02T00:00:00+02:00"}, "recordings": []}
        out, _ = cutoff.admit(self.recs, [], case)
        self.assertNotEqual(out["issue:12"]["status"], "admitted")
        self.assertEqual(out["issue:12/c1"]["status"], "held")  # its parent isn't admitted

    def test_comments_are_children(self):
        c = self.recs[1]
        self.assertEqual((c["kind"], c["parent"]), ("comment", "issue:12"))

    def test_feature_requests_are_not_candidates(self):
        rows = readiness.assess(self.recs, [])
        self.assertEqual([r["ref"] for r in rows], ["#12"])

    def test_a_commit_that_closes_the_issue_is_a_traceable_fix(self):
        fix = dict(id="git:1", source="github", kind="commit", ref="abc", title="Swap gripper pads", text="Fixes #12",
                   earliest="2027-02-09T10:00:00+02:00", latest="2027-02-09T10:00:00+02:00", time_basis="x")
        recs = [dict(r, text="Seen twice today.") if r["id"] == "issue:12" else r for r in self.recs]
        self.assertFalse(readiness.assess(recs, [])[0]["fix"])
        row = readiness.assess(recs + [fix], [])[0]
        self.assertTrue(row["fix"])
        self.assertEqual(row["fix_links"], ["git:1"])


class Profile(unittest.TestCase):
    def rec(self, text):
        return dict(id="t:1", source="jira", kind="ticket", ref="ARM-1", title="Arm stalls", text=text,
                    earliest="2027-02-01T10:00:00+02:00", latest="2027-02-01T10:00:00+02:00", time_basis="x")

    def test_team_words_add_to_the_defaults(self):
        r = self.rec("Gremlin in the CAN bus. Swapped the harness.")
        self.assertFalse(readiness.assess([r], [])[0]["cause"])
        prof = readiness.profile({"cause_words": ["gremlin in"], "fix_words": ["swapped"]})
        row = readiness.assess([r], [], prof)[0]
        self.assertTrue(row["cause"] and row["fix"])

    def test_a_tracker_key_in_a_commit_links_the_fix(self):
        fix = dict(self.rec("ARM-1: retune the stall current"), id="git:2", kind="commit", source="github", ref="def")
        self.assertEqual(readiness.assess([self.rec("Stalls"), fix], [])[0]["fix_links"], ["git:2"])

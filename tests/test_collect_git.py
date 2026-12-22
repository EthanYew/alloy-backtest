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

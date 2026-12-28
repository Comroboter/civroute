import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import lines

GOOD = "2026-12-28\t8.0\t-62\t-52\t2\t-2924,1810 -2442,1809"
FORM = "### Name\n\n{name}\n\n### Line data\n\n```text\n{line}\n```\n\n### Permission\n\n- [X] ok\n"


class Parsing(unittest.TestCase):
    def test_good_line(self):
        self.assertEqual(lines.parse(GOOD)["points"], [(-2924, 1810), (-2442, 1809)])

    def test_pipes_work_like_tabs(self):
        self.assertEqual(lines.parse(GOOD.replace("\t", " | ")), lines.parse(GOOD))

    def test_bad_lines(self):
        for bad in ("", GOOD + "\n" + GOOD, GOOD.replace("8.0", "900"), GOOD.replace("8.0", "nan"), GOOD.replace("-2442,1809", "-2442"),
                    GOOD.replace("-2442,1809", "99999,1"), GOOD.replace("-2442,1809", "-2920,1809"), GOOD.replace("1809", "$(id)"),
                    GOOD.replace("\t2\t", "\t7\t"), GOOD + " 1,2" * 500):
            with self.subTest(bad[:50]), self.assertRaises(lines.Problem):
                lines.parse(bad)

    def test_form(self):
        body = FORM.format(name="Cree to XRail", line=GOOD).replace("\n", "\r\n")
        self.assertEqual(lines.section(body, "Name"), "Cree to XRail")
        self.assertEqual(lines.section(body, "Line data"), GOOD)
        self.assertEqual(lines.section(FORM.format(name="_No response_", line=GOOD), "Name"), "")

    def test_names_are_harmless(self):
        self.assertEqual(lines.clean_name("A\tB\n<script>@everyone [x](y)"), "A Bscripteveryone xy".replace("A B", "AB"))
        self.assertLessEqual(len(lines.clean_name("x" * 200)), 40)

    def test_overlap(self):
        a = [(0, 0), (1000, 0)]
        self.assertEqual(lines.overlap([(0, 5), (1000, 5)], [a]), 1)
        self.assertLess(lines.overlap([(500, -500), (500, 500)], [a]), .1)


class Workflow(unittest.TestCase):
    def run_event(self, action, body, content="# header\n"):
        with tempfile.TemporaryDirectory() as d:
            event, file = pathlib.Path(d, "event.json"), pathlib.Path(d, "lines.txt")
            event.write_text(json.dumps({"action": action, "issue": {"number": 7, "body": body}}))
            file.write_text(content)
            with mock.patch.object(lines, "FILE", file), mock.patch.object(lines, "gh") as gh, mock.patch.object(lines, "git") as git, \
                    mock.patch.dict(os.environ, {"GITHUB_EVENT_PATH": str(event)}):
                lines.workflow()
                return file.read_text(), [" ".join(c.args) for c in gh.call_args_list], [" ".join(c.args) for c in git.call_args_list]

    def test_new_submission_changes_nothing(self):
        text, gh, git = self.run_event("opened", FORM.format(name="Cree", line=GOOD))
        self.assertEqual(text, "# header\n")
        self.assertEqual(git, [])
        self.assertTrue(any("waiting for approval" in c for c in gh))

    def test_approved_submission_is_added(self):
        text, gh, git = self.run_event("labeled", FORM.format(name="Cree", line=GOOD))
        self.assertIn("\tCree\t-2924,1810 -2442,1809\n", text)
        self.assertIn("push", git)
        self.assertTrue(any(c.startswith("issue close 7") for c in gh))

    def test_approving_garbage_or_a_copy_adds_nothing(self):
        known = "# header\n3\t2026-12-28\t8.0\t-62\t-52\t2\tOld\t-2924,1812 -2442,1812\n"
        for body, content in ((FORM.format(name="x", line="hello"), "# header\n"), (FORM.format(name="x", line=GOOD), known)):
            text, gh, git = self.run_event("labeled", body, content)
            self.assertEqual(text, content)
            self.assertEqual(git, [])
            self.assertTrue(any("needs fix" in c for c in gh))


if __name__ == "__main__":
    unittest.main()

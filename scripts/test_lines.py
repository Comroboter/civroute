import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import lines

GOOD = "2026-12-28\t8.0\t-62\t-52\t2\t-2924,1810 -2442,1809"
FORM = "### Name\n\n{name}\n\n### Line data\n\n```text\n{line}\n```\n\n### Permission\n\n- [X] ok\n"
# The start goes on by rail, at the end you get out and climb a ladder to the surface
DETAILS = "start:rail:-2960,1795,-3005,1780 end:stop in:-2442,-52,1809,-2460,71,1800,150:3,0,4.~0,100,0.-21,23,-13 dest:cree"
FULL = GOOD.replace("\t2\t", "\t26\t") + "\t" + DETAILS


def line(details="", ends=0, points="-2924,1810 -2442,1809"):
    return lines.parse(f"2026-12-28|8.0|-62|-52|{ends}|{points}|{details}")


class Parsing(unittest.TestCase):
    def test_good_line(self):
        self.assertEqual(lines.parse(GOOD)["points"], [(-2924, 1810), (-2442, 1809)])

    def test_pipes_work_like_tabs(self):
        for text in (GOOD, FULL):
            self.assertEqual(lines.parse(text.replace("\t", " | ")), lines.parse(text))
            self.assertEqual(lines.parse(text.replace("\t", "|")), lines.parse(text))

    def test_bad_lines(self):
        for bad in ("", GOOD + "\n" + GOOD, GOOD.replace("8.0", "900"), GOOD.replace("8.0", "nan"), GOOD.replace("-2442,1809", "-2442"),
                    GOOD.replace("-2442,1809", "99999,1"), GOOD.replace("-2442,1809", "-2920,1809"), GOOD.replace("1809", "$(id)"),
                    GOOD.replace("\t2\t", "\t64\t"), GOOD.replace("\t2\t", "\t-1\t"), GOOD + " 1,2" * 500, GOOD + "\t\tx"):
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


class Details(unittest.TestCase):
    def test_everything_is_read_and_written_back(self):
        full = lines.parse(FULL)
        self.assertEqual(full["next"], [("rail", -2960, 1795, -3005, 1780), ("stop",)])
        self.assertEqual(full["dest"], "cree")
        self.assertEqual(full["ways"][0][:7], (-2442, -52, 1809, -2460, 71, 1800, 150))
        self.assertEqual(full["ways"][0][7][1], (True, 0, 100, 0))
        self.assertEqual(lines.written(full), DETAILS)

    def test_lines_without_details_stay_as_they_are(self):
        old = {**lines.parse(GOOD), "id": 3, "date": "2026-12-28", "name": "Old"}
        self.assertEqual(lines.row(old), "3\t2026-12-28\t8.0\t-62\t-52\t2\tOld\t-2924,1810 -2442,1809")
        self.assertEqual(lines.parse(GOOD + "\t"), lines.parse(GOOD))

    def test_the_ends_fit_the_details(self):
        self.assertEqual(line("start:rail:-2960,1795,-3005,1780")["ends"], 16)
        self.assertEqual(line("end:stop", ends=32)["ends"], 8)
        self.assertEqual(line("end:walk:-2430,-52,1830,-2400,1830", ends=2 + 32)["ends"], 2 + 8)

    def test_bad_details(self):
        way = "in:-2442,-52,1809,-2460,71,1800,150"
        for bad in ("hello", "start:fly", "start:stop:1", "start:stop start:stop", "middle:stop", "start:rail:1,2,3,4", "start:rail:-2960,1795,-2900,1810", "start:rail:-2960,1795", "start:rail:-2960,1795,5,5",
                    "end:walk:-2430,-52,1830", "end:walk:-2430,900,1830,-2400,1830", "end:walk:0,0,0,0,0", "in:1,2,3", "in:0,0,0,0,0,0,50", way.replace("-2460", "2460"),
                    way.replace("150", "9999"), way + ":1,1", way + ":0,123,0.-18,0,-9", way + ":~-18,900,-9", way + ":3,0,4", way + ":" + ".".join(["0,1,1"] * 90),
                    " ".join(way for _ in range(7)), "start:rail:$(id),1,2,3", "dest:", "dest:a;b", "dest:`id`", "dest:[x](http://y)", "dest:@everyone", "dest:" + "x" * 101, "dest:\u202eabc"):
            with self.subTest(bad[:50]), self.assertRaises(lines.Problem):
                line(bad)

    def test_people_can_read_it(self):
        text = lines.described(lines.parse(FULL))
        for part in ("Start: goes on by rail", "End: the rails end here", "Way in at -2460, 71, 1800, 150 blocks to the rail at y -52, with the path", "`/dest cree`"):
            self.assertIn(part, text)
        self.assertIn("Start: nothing known yet", lines.described(line()))


class Merging(unittest.TestCase):
    def setUp(self):
        self.old = {**line(ends=8), "id": 5, "date": "2026-12-01", "name": "Cree"}

    def test_new_details_are_added(self):
        old, new = lines.update(lines.parse(FULL), [self.old])
        self.assertIs(old, self.old)
        self.assertEqual((new["id"], new["name"], new["date"]), (5, "Cree", "2026-12-01"))
        self.assertEqual(lines.written(new), DETAILS)
        self.assertEqual(new["ends"], 8 + 16 + 2)

    def test_nothing_new(self):
        self.assertEqual(lines.update(line(), [self.old]), (None, None))
        full = {**lines.parse(FULL), "id": 5, "date": "", "name": ""}
        self.assertEqual(lines.update(lines.parse(FULL), [full]), (None, None))
        self.assertEqual(lines.update(line(), [full]), (None, None))

    def test_the_other_direction(self):
        back = line("start:walk:-2430,-52,1830,-2400,1830 dest:notus", ends=1, points="-2443,1811 -2925,1811")
        new = lines.update(back, [self.old])[1]
        self.assertEqual(new["next"], [None, ("walk", -2430, -52, 1830, -2400, 1830)])
        self.assertEqual(new["ends"], 2 + 8)
        self.assertIsNone(new["dest"])

    def test_rails_that_go_on_somewhere_unknown(self):
        unknown, known = line("end:rail"), line("end:rail:-2400,1809,-2350,1809")
        self.assertEqual((unknown["next"][1], unknown["ends"], lines.written(unknown)), (("rail",), 32, "end:rail"))
        self.assertIn("not on the map", lines.described(unknown))
        a, b = ({**x, "id": 5, "date": "", "name": ""} for x in (unknown, known))
        self.assertEqual(lines.update(known, [a])[1]["next"][1], ("rail", -2400, 1809, -2350, 1809))
        self.assertEqual(lines.update(unknown, [b]), (None, None))

    def test_corrections_win(self):
        rail = {**line("end:rail:-2400,1809,-2350,1809"), "id": 5, "date": "", "name": ""}
        new = lines.update(line("end:stop"), [rail])[1]
        self.assertEqual((new["next"][1], new["ends"]), (("stop",), 8))
        self.assertEqual(lines.update(line("end:rail:-2400,1809,-2350,1809"), [{**new}])[1]["ends"], 8 + 32)

    def test_ways_in(self):
        a, b = "in:-2442,-52,1809,-2460,71,1800,150", "in:-2920,-60,1810,-2920,70,1790,200"
        old = {**line(a), "id": 5, "date": "", "name": ""}
        self.assertEqual(len(lines.update(line(b), [old])[1]["ways"]), 2)
        self.assertTrue(lines.update(line(a + ":3,0,4.~0,100,0.-21,23,-13"), [old])[1]["ways"][0][7])
        self.assertEqual(lines.update(line(a), [{**line(a + ":3,0,4.~0,100,0.-21,23,-13"), "id": 5, "date": "", "name": ""}]), (None, None))

    def test_another_line_is_left_alone(self):
        self.assertEqual(lines.update(line("end:stop", points="-2800,1810 -2442,1809"), [self.old]), (None, None))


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
        for data in (GOOD, FULL):
            text, gh, git = self.run_event("opened", FORM.format(name="Cree", line=data))
            self.assertEqual(text, "# header\n")
            self.assertEqual(git, [])
            self.assertTrue(any("waiting for approval" in c for c in gh))

    def test_approved_submission_is_added(self):
        text, gh, git = self.run_event("labeled", FORM.format(name="Cree", line=GOOD))
        self.assertIn("\tCree\t-2924,1810 -2442,1809\n", text)
        self.assertIn("push", git)
        self.assertTrue(any(c.startswith("issue close 7") for c in gh))

    def test_details_are_added_too(self):
        text, _, _ = self.run_event("labeled", FORM.format(name="Cree", line=FULL.replace("\t", "|")))
        self.assertTrue(text.endswith(f"\t26\tCree\t-2924,1810 -2442,1809\t{DETAILS}\n"), text)

    def test_details_for_a_known_line(self):
        known = "# header\n3\t2026-12-28\t8.0\t-62\t-52\t2\tOld\t-2924,1812 -2442,1812\n4\t2026-12-28\t8.0\t-62\t-52\t2\tOther\t0,0 500,0\n"
        body = FORM.format(name="Something else", line=FULL)
        text, gh, git = self.run_event("opened", body, known)
        self.assertEqual((text, git), (known, []))
        self.assertTrue(any("adds details to line #3 (Old)" in c and "goes on by rail through -2960, 1795 and -3005, 1780 **(new)**" in c and "~~Start: nothing known yet~~" in c for c in gh))
        text, gh, git = self.run_event("labeled", body, known)
        self.assertEqual(text, known.replace("\t2\tOld\t-2924,1812 -2442,1812", "\t26\tOld\t-2924,1812 -2442,1812\t" + DETAILS))
        self.assertIn("commit -m Add details from #7 to community line #3", git)
        self.assertTrue(any(c.startswith("issue close 7") for c in gh))

    def test_approving_garbage_or_a_copy_adds_nothing(self):
        known = "# header\n3\t2026-12-28\t8.0\t-62\t-52\t2\tOld\t-2924,1812 -2442,1812\n"
        for body, content in ((FORM.format(name="x", line="hello"), "# header\n"), (FORM.format(name="x", line=GOOD), known),
                              (FORM.format(name="x", line=GOOD + "\tdest:`rm`"), "# header\n")):
            text, gh, git = self.run_event("labeled", body, content)
            self.assertEqual(text, content)
            self.assertEqual(git, [])
            self.assertTrue(any("needs fix" in c for c in gh))


if __name__ == "__main__":
    unittest.main()

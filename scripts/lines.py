#!/usr/bin/env python3
"""Checks submitted rail lines and adds approved ones to community/lines.txt.

The text of an issue comes from strangers. It is only ever parsed here, never passed to a shell.
"""
import datetime
import json
import math
import os
import pathlib
import re
import subprocess
import sys

FILE = pathlib.Path(__file__).resolve().parent.parent / "community" / "lines.txt"
WORLD = 11000        # the CivMC world is a circle with a radius of about 10,800 blocks
KNOWN = 22           # closer than this counts as the same track
MAX_POINTS = 400


class Problem(Exception):
    """Something the sender can understand and fix."""


def section(body, title):
    match = re.search(r"^### " + re.escape(title) + r"\s*$(.*?)(?=^### |\Z)", body.replace("\r", ""), re.M | re.S)
    text = match.group(1).strip() if match else ""
    text = re.sub(r"^```\w*\s*|\s*```$", "", text).strip()
    return "" if text == "_No response_" else text


def clean_name(text):
    text = re.sub(r"[^\w '\-]", "", text, flags=re.UNICODE).replace("_", " ")
    return re.sub(r"\s+", " ", text).strip()[:40].strip()


def parse(text):
    """Line data from the mod: date, speed, height, height, stops, points."""
    rows = [r for r in text.splitlines() if r.strip() and not r.startswith("#")]
    if len(rows) != 1:
        raise Problem("Expected exactly one row of line data.")
    cells = re.split(r"\t|\s*\|\s*", rows[0].strip())
    if len(cells) != 6:
        raise Problem(f"Expected 6 values in the line data, found {len(cells)}.")
    try:
        speed, y0, y1, stops = float(cells[1]), int(cells[2]), int(cells[3]), int(cells[4])
        points = [tuple(int(v) for v in p.split(",")) for p in cells[5].split()]
    except ValueError:
        raise Problem("The line data contains something that is not a number.") from None
    if not 2 <= len(points) <= MAX_POINTS or any(len(p) != 2 for p in points):
        raise Problem(f"A line needs 2 to {MAX_POINTS} points with x and z.")
    if any(math.hypot(*p) > WORLD for p in points):
        raise Problem("A point is outside of the CivMC world.")
    if not math.isfinite(speed) or not 2 <= speed <= 35:
        raise Problem("The speed is not possible for a minecart.")
    if not (-64 <= y0 <= 320 and -64 <= y1 <= 320) or stops not in (0, 1, 2, 3):
        raise Problem("The heights or stops are not valid.")
    if not 50 <= length(points) <= 40000:
        raise Problem(f"The line is {length(points):.0f} blocks long. Allowed are 50 to 40,000.")
    return {"speed": round(speed, 1), "y0": y0, "y1": y1, "stops": stops, "points": points}


def length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def distance(p, points):
    best = math.inf
    for (ax, az), (bx, bz) in zip(points, points[1:]):
        dx, dz = bx - ax, bz - az
        n = dx * dx + dz * dz
        t = 0 if n == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - az) * dz) / n))
        best = min(best, math.hypot(ax + dx * t - p[0], az + dz * t - p[1]))
    return best


def samples(points, step=20):
    for a, b in zip(points, points[1:]):
        n = max(1, int(math.dist(a, b) / step))
        for i in range(n):
            yield a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n
    yield points[-1]


def overlap(points, others):
    """Share of the line that is already covered by other lines."""
    all_samples = list(samples(points))
    return sum(any(distance(p, o) < KNOWN for o in others) for p in all_samples) / len(all_samples)


def read_file():
    lines = []
    for row in FILE.read_text(encoding="utf-8").splitlines():
        if not row.strip() or row.startswith("#"):
            continue
        cells = row.split("\t")
        if len(cells) != 8:
            raise Problem(f"Broken row in {FILE.name}: {row[:60]}")
        line = parse("\t".join(cells[1:6] + cells[7:]))
        line.update(id=int(cells[0]), date=cells[1], name=cells[6])
        lines.append(line)
    return lines


def row(line):
    points = " ".join(f"{x},{z}" for x, z in line["points"])
    return "\t".join(str(v) for v in (line["id"], line["date"], line["speed"], line["y0"], line["y1"], line["stops"], line["name"], points))


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def git(*args):
    subprocess.run(["git", *args], check=True)


def workflow():
    event = json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    issue, number = event["issue"], str(event["issue"]["number"])
    approved = event["action"] == "labeled"
    for label, colour, text in (("approved", "2ea44f", "Add this line to the community map"), ("needs fix", "d93f0b", "The check found a problem")):
        gh("label", "create", label, "--color", colour, "--description", text, "--force")
    try:
        line = parse(section(issue["body"], "Line data"))
        known = read_file()
        if any(k["id"] == int(number) for k in known):
            raise Problem("This submission was already added.")
        share = overlap(line["points"], [k["points"] for k in known])
        if share > 0.8:
            raise Problem(f"{share:.0%} of this line is already on the community map.")
    except Problem as problem:
        gh("issue", "edit", number, "--add-label", "needs fix")
        gh("issue", "comment", number, "--body", f"This line can't be added yet: {problem}")
        return
    line.update(id=int(number), date=datetime.date.today().isoformat(), name=clean_name(section(issue["body"], "Name")))
    a, b = line["points"][0], line["points"][-1]
    facts = f"{length(line['points']):,.0f} blocks, about {line['speed']:.0f} blocks/s, from {a[0]}, {a[1]} to {b[0]}, {b[1]}"
    if not approved:
        gh("issue", "edit", number, "--remove-label", "needs fix")
        note = f" {share:.0%} of it is already known." if share > 0.2 else ""
        gh("issue", "comment", number, "--body", f"The data looks fine: {facts}.{note} It is waiting for approval.\n\nMaintainers: add the label `approved` to put it on the map, or close this issue to reject it.")
        return
    with FILE.open("a", encoding="utf-8") as f:
        f.write(row(line) + "\n")
    git("config", "user.name", "github-actions[bot]")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    git("add", str(FILE))
    git("commit", "-m", f"Add community line #{number}")
    git("push")
    gh("issue", "comment", number, "--body", f"Added: {facts}. Players will see it within a day. Thank you!")
    gh("issue", "close", number)


if __name__ == "__main__":
    if sys.argv[1:] == ["workflow"]:
        workflow()
    elif sys.argv[1:] == ["check-file"]:
        found = read_file()
        ids = [line["id"] for line in found]
        assert len(ids) == len(set(ids)), "An id is used twice"
        print(f"{len(found)} community lines, all valid")
    else:
        sys.exit("usage: lines.py workflow | check-file")

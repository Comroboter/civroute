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
MAX_WAYS_IN = 6
MAX_STEPS = 80       # of the path from a rail up to the open sky
# What the number in the column "ends" is made of, each for the start and the end
SURFACE, BOARD, RAIL = (1, 2), (4, 8), (16, 32)
ENDS = ("start", "end")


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
    """Line data from the mod: date, speed, height, height, ends, points, and since beta 22 the details."""
    rows = [r for r in text.splitlines() if r.strip() and not r.startswith("#")]
    if len(rows) != 1:
        raise Problem("Expected exactly one row of line data.")
    cells = re.split(r"\t|\s*\|\s*", rows[0].strip())
    if len(cells) not in (6, 7):
        raise Problem(f"Expected 6 or 7 values in the line data, found {len(cells)}.")
    try:
        speed, y0, y1, ends = float(cells[1]), int(cells[2]), int(cells[3]), int(cells[4])
        points = [tuple(int(v) for v in p.split(",")) for p in cells[5].split()]
    except ValueError:
        raise Problem("The line data contains something that is not a number.") from None
    if not 2 <= len(points) <= MAX_POINTS or any(len(p) != 2 for p in points):
        raise Problem(f"A line needs 2 to {MAX_POINTS} points with x and z.")
    if any(math.hypot(*p) > WORLD for p in points):
        raise Problem("A point is outside of the CivMC world.")
    if not math.isfinite(speed) or not 2 <= speed <= 35:
        raise Problem("The speed is not possible for a minecart.")
    if not (-64 <= y0 <= 320 and -64 <= y1 <= 320) or not 0 <= ends <= 63:
        raise Problem("The heights or ends are not valid.")
    if not 50 <= length(points) <= 40000:
        raise Problem(f"The line is {length(points):.0f} blocks long. Allowed are 50 to 40,000.")
    line = {"speed": round(speed, 1), "y0": y0, "y1": y1, "ends": ends, "points": points, "next": [None, None], "ways": [], "dest": None}
    details(line, cells[6] if len(cells) > 6 else "")
    return line


# ---- Details: how the ends connect, where to get in, which /dest was set

def details(line, text):
    """start:rail[:x,z,x,z]  start:walk:x,y,z,x,z  start:stop  in:x,y,z,x,y,z,blocks[:path]  dest:words   (start or end)"""
    text, found, dest = text.strip().partition("dest:")
    if found:
        if not re.fullmatch(r"[\w ,.+!'\-]{1,100}", dest.strip()):
            raise Problem("The /dest in the details is not valid.")
        line["dest"] = re.sub(r"\s+", " ", dest.strip())
    for token in text.split():
        kind, _, rest = token.partition(":")
        if kind == "in":
            line["ways"].append(way_in(line["points"], rest))
        elif kind in ENDS and line["next"][ENDS.index(kind)] is None:
            line["next"][ENDS.index(kind)] = connection(line, ENDS.index(kind), rest)
        else:
            raise Problem(f"Can't read this part of the details: {clean_name(token)}")
    if len(line["ways"]) > MAX_WAYS_IN:
        raise Problem(f"More than {MAX_WAYS_IN} ways in.")


def numbers(text, count):
    cells = text.split(",")
    if len(cells) != count or not all(re.fullmatch(r"-?\d{1,5}", c) for c in cells):
        raise Problem("The details contain something that is not a number.")
    return [int(c) for c in cells]


def connection(line, end, text):
    kind, _, rest = text.partition(":")
    x, z = line["points"][-1 if end else 0]
    if kind == "stop" and not rest:
        line["ends"] = line["ends"] & ~RAIL[end] | BOARD[end]
        return ("stop",)
    if kind == "rail" and not rest:              # on a track that is not on any map
        line["ends"] |= RAIL[end]
        return ("rail",)
    if kind == "rail":
        px, pz, fx, fz = numbers(rest, 4)
        if math.hypot(px - x, pz - z) > 150 or math.hypot(fx - x, fz - z) > 150 or distance((fx, fz), line["points"]) < 8:
            raise Problem(f"The rail that follows the {ENDS[end]} is not next to it.")
        line["ends"] |= RAIL[end]
        return ("rail", px, pz, fx, fz)
    if kind == "walk":
        nx, ny, nz, px, pz = numbers(rest, 5)
        if math.hypot(nx - x, nz - z) > 300 or not -64 <= ny <= 320 or math.hypot(px - nx, pz - nz) > 100:
            raise Problem(f"The rail to walk to from the {ENDS[end]} is not close to it.")
        line["ends"] = line["ends"] & ~RAIL[end] | BOARD[end]
        return ("walk", nx, ny, nz, px, pz)
    raise Problem(f"Can't read how the {ENDS[end]} connects.")


def way_in(points, text):
    head, _, path = text.partition(":")
    x, y, z, mx, my, mz, blocks = way = numbers(head, 7)
    if distance((x, z), points) > 16 or not (-64 <= y <= 320 and -64 <= my <= 320):
        raise Problem("A way in does not lead to this line.")
    if math.hypot(mx - x, mz - z) > 300 or not 3 <= blocks <= 450:
        raise Problem("A way in is too long.")
    steps = []
    for step in path.split(".") if path else ():
        climb, step = step.startswith("~"), numbers(step.removeprefix("~"), 3)
        flat, high = math.hypot(step[0], step[2]), abs(step[1])
        if flat > 64 or high > (380 if climb else 2 * flat + 3):
            raise Problem("The path of a way in has a step that nobody can walk.")
        steps.append((climb, *step))
    if len(steps) > MAX_STEPS:
        raise Problem(f"The path of a way in has more than {MAX_STEPS} steps.")
    if steps and math.dist([sum(s[i + 1] for s in steps) for i in range(3)], (mx - x, my - y, mz - z)) > 6:
        raise Problem("The path of a way in ends somewhere else.")
    return (*way, tuple(steps))


def written(line):
    """The details as they go into the file."""
    parts = [":".join((name, n[0], ",".join(map(str, n[1:])))).rstrip(":") for name, n in zip(ENDS, line["next"]) if n]
    for *way, steps in line["ways"]:
        path = ".".join(("~" if climb else "") + ",".join(map(str, step)) for climb, *step in steps)
        parts.append("in:" + ",".join(map(str, way)) + (":" + path if path else ""))
    return " ".join(parts + (["dest:" + line["dest"]] if line["dest"] else []))


def described(line):
    """The same for people."""
    out = []
    for i, name in enumerate(ENDS):
        n = line["next"][i]
        if n and n[0] == "walk":
            text = f"the rails end, walk to the next ones at {n[1]}, {n[2]}, {n[3]}"
        elif n and n[0] == "stop":
            text = "the rails end here"
        elif line["ends"] & RAIL[i]:
            text = "goes on by rail" + ("" if not n else f" through {n[1]}, {n[2]} and {n[3]}, {n[4]}" if n[1:] else ", on a track that is not on the map")
        elif line["ends"] & BOARD[i]:
            text = "get in or out here"
        else:
            text = "nothing known yet"
        out.append(f"{name.capitalize()}: {text}")
    for *way, steps in line["ways"]:
        out.append(f"Way in at {way[3]}, {way[4]}, {way[5]}, {way[6]} blocks to the rail at y {way[1]}" + (", with the path" if steps else ""))
    if line["dest"]:
        out.append("No /dest was set" if line["dest"] == "none" else f"Ridden with `/dest {line['dest']}`")
    return "\n".join("- " + o for o in out)


def changes(old, new):
    """What an update does, so that a reviewer sees what would be replaced."""
    before, after = described(old).split("\n"), described(new).split("\n")
    return "\n".join([a if a in before else f"{a} **(new)**" for a in after] + [f"- ~~{b[2:]}~~" for b in before if b not in after])


def turned(line):
    """The same line in the other direction. The /dest only counts for one of them."""
    swap = sum(b for a, b in ((1, 2), (2, 1), (4, 8), (8, 4), (16, 32), (32, 16)) if line["ends"] & a)
    return {**line, "points": line["points"][::-1], "y0": line["y1"], "y1": line["y0"], "ends": swap, "next": line["next"][::-1], "dest": None}


def same_line(new, old):
    """The new line as seen from an old one that runs between the same two places, otherwise None."""
    for line in (new, turned(new)):
        if all(math.dist(line["points"][i], old["points"][i]) < 40 for i in (0, -1)):
            return line
    return None


def merged(old, new):
    """What is known about a line, with the newer details on top."""
    line = {**old, "ends": old["ends"] | new["ends"], "next": list(old["next"]), "ways": list(old["ways"]), "dest": new["dest"] or old["dest"]}
    for i in (0, 1):
        n, o = new["next"][i], old["next"][i]
        if new["ends"] & RAIL[i]:
            line["next"][i] = o if o and o[0] == "rail" and not (n and n[1:]) else n
        elif n and not (n[0] == "stop" and o and o[0] == "walk"):
            line["next"][i] = n
            line["ends"] &= ~RAIL[i]
    for way in new["ways"]:
        same = [w for w in line["ways"] if math.hypot(w[0] - way[0], w[2] - way[2]) < 12 and abs(w[1] - way[1]) < 6]
        if not same:
            line["ways"].append(way)
        elif way[7] and not same[0][7] or math.dist(way[3:6], same[0][3:6]) > 30:      # now with the path, or another way in
            line["ways"][line["ways"].index(same[0])] = way
    line["ways"] = line["ways"][-MAX_WAYS_IN:]
    return line


def update(line, known):
    """If this is a known line and the sender knows more about it: that line and what it becomes."""
    for old in known:
        seen = same_line(line, old)
        if seen and overlap(line["points"], [old["points"]]) > 0.8 and row(merged(old, seen)) != row(old):
            return old, merged(old, seen)
    return None, None


# ---- Geometry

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


# ---- The file

def read_file():
    lines = []
    for row in FILE.read_text(encoding="utf-8").splitlines():
        if not row.strip() or row.startswith("#"):
            continue
        cells = row.split("\t")
        if len(cells) not in (8, 9):
            raise Problem(f"Broken row in {FILE.name}: {row[:60]}")
        line = parse("\t".join(cells[1:6] + cells[7:]))
        line.update(id=int(cells[0]), date=cells[1], name=cells[6])
        lines.append(line)
    return lines


def row(line):
    points = " ".join(f"{x},{z}" for x, z in line["points"])
    cells = [line["id"], line["date"], line["speed"], line["y0"], line["y1"], line["ends"], line["name"], points, written(line)]
    return "\t".join(map(str, cells)).rstrip("\t")


def save(line):
    """Adds the line, or replaces the row with the same number."""
    rows, new = FILE.read_text(encoding="utf-8").splitlines(), row(line)
    places = [i for i, r in enumerate(rows) if r.split("\t")[0] == str(line["id"])]
    if places:
        rows[places[0]] = new
    else:
        rows.append(new)
    FILE.write_text("\n".join(rows) + "\n", encoding="utf-8")


# ---- GitHub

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
    old = None
    try:
        line = parse(section(issue["body"], "Line data"))
        known = read_file()
        if any(k["id"] == int(number) for k in known):
            raise Problem("This submission was already added.")
        share = overlap(line["points"], [k["points"] for k in known])
        if share > 0.8:
            old, more = update(line, known)
            if not old:
                raise Problem(f"{share:.0%} of this line is already on the community map, without anything new about it.")
            line = more
    except Problem as problem:
        gh("issue", "edit", number, "--add-label", "needs fix")
        gh("issue", "comment", number, "--body", f"This line can't be added yet: {problem}")
        return
    if not old:
        line.update(id=int(number), date=datetime.date.today().isoformat(), name=clean_name(section(issue["body"], "Name")))
    a, b = line["points"][0], line["points"][-1]
    facts = f"{length(line['points']):,.0f} blocks, about {line['speed']:.0f} blocks/s, from {a[0]}, {a[1]} to {b[0]}, {b[1]}"
    if not approved:
        gh("issue", "edit", number, "--remove-label", "needs fix")
        if old:
            text = f"This adds details to line #{old['id']}{' (' + old['name'] + ')' if old['name'] else ''}. With them it looks like this:\n\n{changes(old, line)}\n\nIt is waiting for approval.\n\n"
        else:
            note = f" {share:.0%} of it is already known." if share > 0.2 else ""
            text = f"The data looks fine: {facts}.{note}\n\n{described(line)}\n\nIt is waiting for approval.\n\n"
        gh("issue", "comment", number, "--body", text + "Maintainers: add the label `approved` to put it on the map, or close this issue to reject it.")
        return
    save(line)
    git("config", "user.name", "github-actions[bot]")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    git("add", str(FILE))
    git("commit", "-m", f"Add details from #{number} to community line #{old['id']}" if old else f"Add community line #{number}")
    git("push")
    gh("issue", "comment", number, "--body", (f"Added the details to line #{old['id']}." if old else f"Added: {facts}.") + " Players will see it within a day. Thank you!")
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

"""Render a contribution-graph snake that grows as it eats and stays inside the grid.

Usage: python scripts/snake.py USER OUT_DIR   (needs GITHUB_TOKEN for the API)
       python scripts/snake.py --demo OUT_DIR (synthetic data, no network)
"""

import json
import os
import random
import sys
import urllib.request
from pathlib import Path

CELL, GAP, PAD = 11, 3, 12
STEP = 0.06  # seconds per move
PAUSE = 2.5  # seconds held at the end before the loop restarts
MAX_LEN = 60
MAX_STEPS = 1500
START_LEN = 3
GROW_EVERY = 4  # the snake gains one segment per this many cells eaten

THEMES = {
    "light": {
        "levels": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
        "snake": "#6f42c1",
        "head": "#4c2889",
    },
    "dark": {
        "levels": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
        "snake": "#a371f7",
        "head": "#d2a8ff",
    },
}
LEVEL = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}
QUERY = """query($login:String!){user(login:$login){contributionsCollection{
contributionCalendar{weeks{contributionDays{weekday contributionLevel}}}}}}"""


def fetch(login):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": "bearer " + os.environ["GITHUB_TOKEN"]},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return [
        {d["weekday"]: LEVEL[d["contributionLevel"]] for d in w["contributionDays"]}
        for w in weeks
    ]


def demo():
    rng = random.Random(7)
    weeks = [{d: (rng.choice([0, 0, 1, 2, 3, 4])) for d in range(7)} for _ in range(52)]
    weeks.append({d: rng.choice([0, 1, 2]) for d in range(3)})
    return weeks


def simulate(weeks, seed=11):
    """Walk the snake: hunt the nearest uneaten cell, never leave the grid, never hit itself.

    Returns (pos, lens, eaten_at): head cell per step, snake length per step,
    and {cell: step it was eaten}.
    """
    rng = random.Random(seed)
    levels = {(x, y): lvl for x, w in enumerate(weeks) for y, lvl in w.items()}
    left = {c for c, v in levels.items() if v}
    head = (0, min(weeks[0]))
    pos, lens, eaten_at = [head], [START_LEN], {}
    length, eaten = START_LEN, 0
    if head in left:
        left.discard(head)
        eaten_at[head] = 0

    def nbrs(c):
        x, y = c
        out = [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        rng.shuffle(out)
        return [n for n in out if n in levels]

    while left and len(pos) < MAX_STEPS:
        # A body cell that is j steps from the head (head = 1) is free again once
        # the snake has moved length - j + 1 times, because the tail follows.
        age = {c: j for j, c in enumerate(reversed(pos[-length:]), 1)}

        def blocked(c, d):
            return c in age and age[c] <= length - d

        parent, frontier, goal, d = {head: None}, [head], None, 0
        while frontier and goal is None:
            d += 1
            nxt = []
            for cur in frontier:
                for n in nbrs(cur):
                    if n in parent or blocked(n, d):
                        continue
                    parent[n] = cur
                    nxt.append(n)
            hits = [n for n in nxt if n in left]
            if hits:
                goal = rng.choice(hits)
            frontier = nxt
        if goal is None:  # boxed in: take any free neighbour, else stop
            free = [n for n in nbrs(head) if not blocked(n, 1)]
            if not free:
                break
            step = rng.choice(free)
        else:
            step = goal
            while parent[step] != head:
                step = parent[step]
        head = step
        pos.append(head)
        if head in left:
            left.discard(head)
            eaten += 1
            eaten_at[head] = len(pos) - 1
            if eaten % GROW_EVERY == 0:
                length = min(length + 1, MAX_LEN)
        lens.append(length)
    return pos, lens, eaten_at


def runs(flags):
    """Contiguous [start, end) index ranges where flags is true."""
    out, start = [], None
    for i, f in enumerate(flags):
        if f and start is None:
            start = i
        if not f and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(flags)))
    return out


def fmt(values):
    return ";".join(f"{v:.5f}".rstrip("0").rstrip(".") for v in values)


def anim(attr, total, intervals, on, off, n):
    """Discrete animation: value `on` during the step ranges, else `off`."""
    t, v = [0.0], [off]
    for a, b in intervals:
        ta, tb = a * STEP / total, b * STEP / total
        t += [ta, tb] if b < n else [ta]
        v += [on, off] if b < n else [on]
    if t[1:2] == [0.0]:  # range starts at step 0: collapse the leading off value
        t, v = t[1:], v[1:]
    return (
        f'<animate attributeName="{attr}" dur="{total}s" repeatCount="indefinite" '
        f'calcMode="discrete" keyTimes="{fmt(t)}" values="{";".join(v)}"/>'
    )


def render(weeks, theme, sim):
    pal = THEMES[theme]
    pos, lens, eaten_at = sim
    n = len(pos)
    total = n * STEP + PAUSE
    width = len(weeks) * (CELL + GAP) - GAP + 2 * PAD
    height = 7 * (CELL + GAP) - GAP + 2 * PAD
    cover, head_at = {}, {}
    for t in range(n):
        for c in pos[max(0, t - lens[t] + 1) : t + 1]:
            cover.setdefault(c, set()).add(t)
        head_at.setdefault(pos[t], set()).add(t)

    def xy(c):
        return PAD + c[0] * (CELL + GAP), PAD + c[1] * (CELL + GAP)

    def flags(steps):
        return [i in steps for i in range(n)]

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" '
        f'aria-label="Snake eating the contribution graph">'
    ]
    empty = pal["levels"][0]
    for x, week in enumerate(weeks):
        for y, lvl in week.items():
            px, py = xy((x, y))
            a = ""
            if (x, y) in eaten_at:  # turns empty once eaten, refills on loop
                t = eaten_at[(x, y)] * STEP / total
                a = (
                    f'<animate attributeName="fill" dur="{total}s" repeatCount="indefinite" '
                    f'calcMode="discrete" keyTimes="0;{t:.5f};1" '
                    f'values="{pal["levels"][lvl]};{empty};{empty}"/>'
                )
            out.append(
                f'<rect x="{px}" y="{py}" width="{CELL}" height="{CELL}" rx="2" '
                f'fill="{pal["levels"][lvl]}">{a}</rect>'
            )
    for c, steps in cover.items():
        px, py = xy(c)
        for colour, st in ((pal["snake"], steps), (pal["head"], head_at[c] if c in head_at else set())):
            if not st:
                continue
            a = anim("opacity", total, runs(flags(st)), "1", "0", n)
            out.append(
                f'<rect x="{px}" y="{py}" width="{CELL}" height="{CELL}" rx="3" '
                f'fill="{colour}" opacity="0">{a}</rect>'
            )
    out.append("</svg>")
    return "\n".join(out)


def main():
    if sys.argv[1] == "--demo":
        weeks, out_dir = demo(), Path(sys.argv[2])
    else:
        weeks, out_dir = fetch(sys.argv[1]), Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    sim = simulate(weeks)
    total = sum(1 for w in weeks for v in w.values() if v)
    print(f"steps={len(sim[0])} eaten={len(sim[2])}/{total} final_len={sim[1][-1]}")
    (out_dir / "github-snake.svg").write_text(render(weeks, "light", sim), encoding="utf-8")
    (out_dir / "github-snake-dark.svg").write_text(render(weeks, "dark", sim), encoding="utf-8")


if __name__ == "__main__":
    main()

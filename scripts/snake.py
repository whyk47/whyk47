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


def path_cells(weeks):
    """Boustrophedon walk over every existing cell: down one column, up the next."""
    cells = []
    for x, week in enumerate(weeks):
        rows = sorted(week)
        if x % 2:
            rows.reverse()
        cells += [(x, y, week[y]) for y in rows]
    return cells


def lengths(cells):
    """Snake length after each step: starts at 1, +1 per eaten cell, capped."""
    out, n, eaten = [], START_LEN, 0
    for _, _, lvl in cells:
        if lvl:
            eaten += 1
            if eaten % GROW_EVERY == 0:
                n = min(n + 1, MAX_LEN)
        out.append(n)
    return out


def interval(i, lens):
    """Steps [i, end) during which cell i is covered by the snake."""
    t = i
    while t < len(lens) and t - i < lens[t]:
        t += 1
    return i, t


def fmt(values):
    return ";".join(f"{v:.5f}".rstrip("0").rstrip(".") for v in values)


def render(weeks, theme):
    pal = THEMES[theme]
    cells = path_cells(weeks)
    lens = lengths(cells)
    n = len(cells)
    total = n * STEP + PAUSE
    width = len(weeks) * (CELL + GAP) - GAP + 2 * PAD
    height = 7 * (CELL + GAP) - GAP + 2 * PAD

    def timed(i0, i1, v0, v1, attr):
        """Discrete two-value animation: v0 before step i0, v1 from i0 to i1, v0 after."""
        t0, t1 = i0 * STEP / total, min(i1 * STEP, n * STEP) / total
        times, vals = [0, t0, t1, 1], [v0, v1, v0, v0]
        if i1 >= n:  # stays on until the loop restarts
            times, vals = [0, t0, 1], [v0, v1, v1]
            return (
                f'<animate attributeName="{attr}" dur="{total}s" repeatCount="indefinite" '
                f'calcMode="discrete" keyTimes="{fmt(times)}" values="{";".join(vals)}"/>'
            )
        return (
            f'<animate attributeName="{attr}" dur="{total}s" repeatCount="indefinite" '
            f'calcMode="discrete" keyTimes="{fmt(times)}" values="{";".join(vals)}"/>'
        )

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" '
        f'aria-label="Snake eating the contribution graph">'
    ]
    empty = pal["levels"][0]
    for i, (x, y, lvl) in enumerate(cells):
        px, py = PAD + x * (CELL + GAP), PAD + y * (CELL + GAP)
        anim = ""
        if lvl:  # contribution cell turns empty once eaten, then refills on loop
            t = i * STEP / total
            anim = (
                f'<animate attributeName="fill" dur="{total}s" repeatCount="indefinite" '
                f'calcMode="discrete" keyTimes="0;{t:.5f};1" '
                f'values="{pal["levels"][lvl]};{empty};{empty}"/>'
            )
        out.append(
            f'<rect x="{px}" y="{py}" width="{CELL}" height="{CELL}" rx="2" '
            f'fill="{pal["levels"][lvl]}">{anim}</rect>'
        )
    # snake body: one rect per cell, visible while the snake covers it
    for i, (x, y, _) in enumerate(cells):
        px, py = PAD + x * (CELL + GAP), PAD + y * (CELL + GAP)
        i0, i1 = interval(i, lens)
        head = i0  # the head occupies the cell at step i0 only
        a = timed(i0, i1, "0", "1", "opacity")
        h = timed(head, head + 1, "0", "1", "opacity")
        out.append(
            f'<rect x="{px}" y="{py}" width="{CELL}" height="{CELL}" rx="3" '
            f'fill="{pal["snake"]}" opacity="0">{a}</rect>'
        )
        out.append(
            f'<rect x="{px}" y="{py}" width="{CELL}" height="{CELL}" rx="3" '
            f'fill="{pal["head"]}" opacity="0">{h}</rect>'
        )
    out.append("</svg>")
    return "\n".join(out)


def main():
    if sys.argv[1] == "--demo":
        weeks, out_dir = demo(), Path(sys.argv[2])
    else:
        weeks, out_dir = fetch(sys.argv[1]), Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    cells = path_cells(weeks)
    print(f"cells={len(cells)} eaten={sum(1 for c in cells if c[2])} final_len={lengths(cells)[-1]}")
    (out_dir / "github-snake.svg").write_text(render(weeks, "light"), encoding="utf-8")
    (out_dir / "github-snake-dark.svg").write_text(render(weeks, "dark"), encoding="utf-8")


if __name__ == "__main__":
    main()

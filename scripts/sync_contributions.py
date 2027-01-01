#!/usr/bin/env python3
"""Sync assets/contributions.svg with live GitHub contribution data.

Needs a token in GH_TOKEN or GITHUB_TOKEN.
The script picks the year GitHub shows by default (the one with more
contributions between the current year and the previous year), rebuilds the
heatmap, and bumps ?v= in README.md (and preview.html if present) so GitHub
serves the new image.
"""
import datetime
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SVG_PATH = os.path.join(ROOT, "assets", "contributions.svg")
LOGIN = os.environ.get("GH_LOGIN", "BhaveshSab")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
API = "https://api.github.com/graphql"

PALETTE = {
    "NONE": "#161b22",
    "FIRST": "#0e4429",
    "SECOND": "#006d32",
    "THIRD": "#26a641",
    "FOURTH": "#39d353",
}
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
          "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

QUERY = """query($login:String!,$from:DateTime!,$to:DateTime!){
  user(login:$login){
    contributionsCollection(from:$from,to:$to){
      contributionCalendar{
        totalContributions
        weeks{ contributionDays{ date contributionCount contributionLevel } }
      }
    }
  }
}"""


def gql(query, variables):
    if not TOKEN:
        sys.exit("Missing GH_TOKEN or GITHUB_TOKEN")
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": "bearer " + TOKEN,
            "Content-Type": "application/json",
            "User-Agent": "contributions-sync",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if data.get("errors"):
        sys.exit("GraphQL error: " + json.dumps(data["errors"]))
    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return cal


def get_year(year):
    return gql(QUERY, {
        "login": LOGIN,
        "from": "%d-01-01T00:00:00Z" % year,
        "to": "%d-12-31T23:59:59Z" % year,
    })


def parse_date(s):
    return datetime.date.fromisoformat(s)


def build_svg(old_svg, year, cal):
    head = old_svg[: old_svg.index("</style>\n") + len("</style>\n")]
    total = cal["totalContributions"]
    weeks = cal["weeks"]

    days = []
    by_cell = {}
    for col, week in enumerate(weeks):
        for d in week["contributionDays"]:
            dt = parse_date(d["date"])
            row = (dt.weekday() + 1) % 7  # Sunday = 0
            by_cell[(col, row)] = d
            days.append(d)

    # Month labels at the first week of each month.
    first_col = {}
    for (col, row), d in sorted(by_cell.items()):
        m = int(d["date"][5:7])
        if m not in first_col:
            first_col[m] = col
    labels = []
    for m in sorted(first_col):
        x = 128 + 16.5 * first_col[m] + 1
        txt = MONTHS[m - 1].capitalize()
        labels.append(
            '<text x="%.1f" y="166" class="m" font-size="12" font-weight="600" '
            'fill="#8a96b4">%s</text>' % (x, txt)
        )

    # Heatmap cells, 7 rows per week column.
    cells = []
    for col in range(len(weeks)):
        for row in range(7):
            d = by_cell.get((col, row))
            x = 128 + 16.5 * col
            y = 178 + 16.5 * row
            delay = round(col * 0.016 + row * 0.01, 2)
            if d and d["contributionCount"] > 0:
                fill = PALETTE.get(d["contributionLevel"], PALETTE["THIRD"])
                hot = round(((col * 37 + row * 17) % 32) * 0.1, 2)
                cells.append(
                    '<rect x="%.1f" y="%.1f" width="14" height="14" rx="3" '
                    'fill="%s" class="cc hot" style="animation-delay:%.2fs,%.2fs"/>'
                    % (x, y, fill, delay, hot)
                )
            else:
                cells.append(
                    '<rect x="%.1f" y="%.1f" width="14" height="14" rx="3" '
                    'fill="%s" class="cc" style="animation-delay:%.2fs"/>'
                    % (x, y, PALETTE["NONE"], delay)
                )

    active = sum(1 for d in days if d["contributionCount"] > 0)
    best = max([d["contributionCount"] for d in days] or [0])
    d1 = parse_date(days[0]["date"])
    d2 = parse_date(days[-1]["date"])
    title = "%d CONTRIBUTIONS IN %d" % (total, year)
    span = "%d %s %d - %d %s %d" % (
        d1.day, MONTHS[d1.month - 1], d1.year, d2.day, MONTHS[d2.month - 1], d2.year
    )

    head = re.sub(
        r'aria-label="[^"]*"', 'aria-label="GitHub contribution graph: %s"' % title.lower(), head
    )
    head = re.sub(
        r"<title>[^<]*</title>", "<title>GitHub contribution graph: %s</title>" % title.lower(), head
    )

    body = [
        '<rect width="1120" height="414" fill="#070b16"/>',
        '<rect width="1120" height="414" fill="url(#cc-dots)"/>',
        '<circle cx="1080" cy="30" r="220" fill="#247bff" opacity="0.05"/>',
        '<text x="64" y="48" class="m" font-size="13" font-weight="600" fill="#7fb2ff" letter-spacing="2.6">04 / CONTRIBUTIONS</text>',
        '<g class="cc-title"><text x="64" y="100" font-size="40" font-weight="700" fill="#eef2fb" letter-spacing="-0.8">%s</text></g>' % title,
        '<rect x="64" y="114" width="58" height="4" rx="2" fill="#ff354f"/>',
        '<rect x="64" y="136" width="992" height="240" rx="18" fill="#0b1224" stroke="url(#cc-line)" stroke-width="1.4"/>',
        "".join(labels),
        '<text x="116" y="206" text-anchor="end" class="m" font-size="11.5" fill="#8a96b4">Mon</text>'
        '<text x="116" y="239" text-anchor="end" class="m" font-size="11.5" fill="#8a96b4">Wed</text>'
        '<text x="116" y="272" text-anchor="end" class="m" font-size="11.5" fill="#8a96b4">Fri</text>',
        "<g>" + "".join(cells) + "</g>",
        '<rect x="912" y="322" width="14" height="14" rx="3" fill="#161b22" class="lg" style="animation-delay:0.00s"/>'
        '<rect x="929" y="322" width="14" height="14" rx="3" fill="#0e4429" class="hot lg" style="animation-delay:0.20s"/>'
        '<rect x="946" y="322" width="14" height="14" rx="3" fill="#006d32" class="hot lg" style="animation-delay:0.40s"/>'
        '<rect x="963" y="322" width="14" height="14" rx="3" fill="#26a641" class="hot lg" style="animation-delay:0.60s"/>'
        '<rect x="980" y="322" width="14" height="14" rx="3" fill="#39d353" class="hot lg" style="animation-delay:0.80s"/>',
        '<text x="118" y="334" class="m" font-size="11.5" fill="#8a96b4">%d ACTIVE DAYS \u00b7 BEST DAY %d</text>' % (active, best),
        '<text x="874" y="334" text-anchor="end" class="m" font-size="11.5" fill="#8a96b4">Less</text>',
        '<text x="1014" y="334" text-anchor="start" class="m" font-size="11.5" fill="#8a96b4">More</text>',
        '<text x="64" y="398" class="m" font-size="10.5" fill="#5d6b8a" letter-spacing="1">SOURCE \u00b7 GITHUB CONTRIBUTION CALENDAR \u00b7 %s</text>' % span,
        "</svg>\n",
    ]
    return head + "\n".join(body), title, active, best


def bump_version(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    new, n = re.subn(
        r"(assets/contributions\.svg\?v=)(\d+)",
        lambda m: m.group(1) + str(int(m.group(2)) + 1),
        text,
    )
    if n:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(new)
    return n


def main():
    today = datetime.datetime.now(datetime.timezone.utc).date()
    prev = get_year(today.year - 1)
    curr = get_year(today.year)
    if curr["totalContributions"] > prev["totalContributions"]:
        year, cal = today.year, curr
    else:
        year, cal = today.year - 1, prev

    with open(SVG_PATH, encoding="utf-8", newline="") as f:
        old = f.read()
    svg, title, active, best = build_svg(old, year, cal)
    if svg == old:
        print("No change. %s (%d active days, best day %d)" % (title, active, best))
        return

    with open(SVG_PATH, "w", encoding="utf-8", newline="") as f:
        f.write(svg)
    readme_n = bump_version(os.path.join(ROOT, "README.md"))
    preview_n = bump_version(os.path.join(ROOT, "preview.html"))
    print("Updated: %s (%d active days, best day %d). Bumped README=%d preview=%d"
          % (title, active, best, readme_n or 0, preview_n or 0))


if __name__ == "__main__":
    main()

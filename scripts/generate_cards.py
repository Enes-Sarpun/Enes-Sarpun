"""Generates the profile stat cards (navy / cyan theme) as SVG files.

Runs in GitHub Actions with GITHUB_TOKEN. Writes into dist/:
  stats-dark.svg, stats-light.svg, langs-dark.svg, langs-light.svg
Set MOCK=1 to render with sample data (no network).
"""
import json
import os
import sys
import urllib.request
from html import escape

USER = os.environ.get("GH_USER", "Enes-Sarpun")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT_DIR", "dist")
# Notebooks carry outputs and dwarf every other language by bytes.
EXCLUDE_LANGS = {s.strip() for s in os.environ.get("EXCLUDE_LANGS", "Jupyter Notebook,HTML,CSS").split(",") if s.strip()}
TOP_N = 6

THEMES = {
    "dark": {
        "bg": "#0D1B2A", "border": "#1B3049", "title": "#00B4D8",
        "label": "#9FB3C8", "value": "#E6EDF3", "track": "#1B3049",
        "langs": ["#00B4D8", "#48CAE4", "#0096C7", "#90E0EF", "#0077B6", "#CAF0F8"],
    },
    "light": {
        "bg": "#FFFFFF", "border": "#D0DCE8", "title": "#0077B6",
        "label": "#4A5F75", "value": "#0D1B2A", "track": "#E3EBF3",
        "langs": ["#0077B6", "#00B4D8", "#023E8A", "#48CAE4", "#0096C7", "#90E0EF"],
    },
}
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
W, H = 400, 195


# ---------------------------------------------------------------- data
def _req(url, data=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-cards"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    body = json.dumps(data).encode() if data is not None else None
    with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=30) as r:
        return json.load(r)


def fetch():
    user = _req(f"https://api.github.com/users/{USER}")
    repos, page = [], 1
    while True:
        batch = _req(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner&page={page}")
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    own = [r for r in repos if not r["fork"]]

    langs = {}
    for r in own:
        try:
            for lang, size in _req(r["languages_url"]).items():
                langs[lang] = langs.get(lang, 0) + size
        except Exception as e:  # one bad repo should not break the card
            print(f"languages skipped for {r['name']}: {e}", file=sys.stderr)

    contrib = commits = None
    query = """query($login:String!){ user(login:$login){ contributionsCollection{
        totalCommitContributions restrictedContributionsCount
        contributionCalendar{ totalContributions } } } }"""
    try:
        res = _req("https://api.github.com/graphql", {"query": query, "variables": {"login": USER}})
        cc = res["data"]["user"]["contributionsCollection"]
        contrib = cc["contributionCalendar"]["totalContributions"]
        commits = cc["totalCommitContributions"] + cc["restrictedContributionsCount"]
    except Exception as e:
        print(f"contributions skipped: {e}", file=sys.stderr)

    return {
        "stars": sum(r["stargazers_count"] for r in own),
        "repos": len(own),
        "followers": user["followers"],
        "contrib": contrib,
        "commits": commits,
        "langs": langs,
    }


def mock():
    return {"stars": 42, "repos": 18, "followers": 27, "contrib": 812, "commits": 640,
            "langs": {"Python": 905000, "C++": 120000, "MATLAB": 64000, "Jupyter Notebook": 9e6,
                      "Dockerfile": 2100, "Shell": 9000, "C": 30000}}


# ---------------------------------------------------------------- svg
def fmt(n):
    if n is None:
        return "–"
    return f"{n / 1000:.1f}k" if n >= 10000 else f"{n:,}"


def frame(t, title, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(title)}">
<style>
  text {{ font-family: {FONT}; }}
  .title {{ font-size: 16px; font-weight: 600; fill: {t['title']}; }}
  .label {{ font-size: 13px; fill: {t['label']}; }}
  .value {{ font-size: 13px; font-weight: 600; fill: {t['value']}; }}
  .fade {{ opacity: 0; animation: in .5s ease-out forwards; }}
  @keyframes in {{ to {{ opacity: 1; }} }}
  @media (prefers-reduced-motion: reduce) {{ .fade {{ animation: none; opacity: 1; }} }}
</style>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="6" fill="{t['bg']}" stroke="{t['border']}"/>
<text x="25" y="35" class="title">{escape(title)}</text>
<rect x="25" y="45" width="28" height="2" rx="1" fill="{t['title']}"/>
{body}
</svg>"""


def stats_card(d, t):
    rows = [("Total Stars", d["stars"]), ("Public Repositories", d["repos"]),
            ("Commits (last 12 months)", d["commits"]), ("Contributions (last 12 months)", d["contrib"]),
            ("Followers", d["followers"])]
    body = []
    for i, (label, val) in enumerate(rows):
        y = 78 + i * 24
        body.append(
            f'<g class="fade" style="animation-delay:{150 + i * 100}ms">'
            f'<rect x="25" y="{y - 9}" width="4" height="4" rx="1" fill="{t["title"]}"/>'
            f'<text x="38" y="{y - 2}" class="label">{escape(label)}</text>'
            f'<text x="{W - 25}" y="{y - 2}" class="value" text-anchor="end">{fmt(val)}</text></g>')
    return frame(t, "GitHub Stats", "\n".join(body))


def langs_card(d, t):
    items = sorted(((k, v) for k, v in d["langs"].items() if k not in EXCLUDE_LANGS), key=lambda x: -x[1])
    total = sum(v for _, v in items) or 1
    top = items[:TOP_N]
    rest = sum(v for _, v in items[TOP_N:])
    if rest:
        top = top[:TOP_N - 1] + [("Other", rest + top[-1][1])] if len(top) == TOP_N else top + [("Other", rest)]

    bar_w = W - 50
    body = [f'<mask id="m"><rect x="25" y="62" width="{bar_w}" height="8" rx="4" fill="#fff"/></mask>',
            f'<rect x="25" y="62" width="{bar_w}" height="8" rx="4" fill="{t["track"]}"/>', '<g mask="url(#m)">']
    x = 25.0
    for i, (_, v) in enumerate(top):
        w = bar_w * v / total
        body.append(f'<rect x="{x:.2f}" y="62" width="{w + 0.5:.2f}" height="8" fill="{t["langs"][i % 6]}"/>')
        x += w
    body.append("</g>")
    for i, (name, v) in enumerate(top):
        col, row = i % 2, i // 2
        cx, cy = 25 + col * 180, 100 + row * 26
        body.append(
            f'<g class="fade" style="animation-delay:{150 + i * 80}ms">'
            f'<circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{t["langs"][i % 6]}"/>'
            f'<text x="{cx + 17}" y="{cy}" class="label">{escape(name)}</text>'
            f'<text x="{cx + 165}" y="{cy}" class="value" text-anchor="end">{100 * v / total:.1f}%</text></g>')
    if not top:
        body.append(f'<text x="25" y="105" class="label">No language data yet</text>')
    return frame(t, "Most Used Languages", "\n".join(body))


def main():
    data = mock() if os.environ.get("MOCK") else fetch()
    os.makedirs(OUT, exist_ok=True)
    for mode, t in THEMES.items():
        for name, fn in (("stats", stats_card), ("langs", langs_card)):
            with open(os.path.join(OUT, f"{name}-{mode}.svg"), "w", encoding="utf-8") as f:
                f.write(fn(data, t))
    print(json.dumps({k: v for k, v in data.items() if k != "langs"}))


if __name__ == "__main__":
    main()

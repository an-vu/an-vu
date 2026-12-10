#!/usr/bin/env python3
"""Draw the profile's language chart: one bar split by language, across every public repo.

Writes images/languages-light.svg and images/languages-dark.svg. The numbers are
GitHub's own language byte counts, summed over the owner's public, non-fork repos.

Run it with a token in GITHUB_TOKEN (the weekly workflow does), or locally with
the GitHub CLI signed in.
"""
import json
import os
import subprocess
import urllib.request
from html import escape

OWNER = "an-vu"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "images")

# Each language keeps its color even when the ranking changes. The order is the
# validated colorblind-safe order (light, dark). A language not listed here, or
# under MIN_SHARE, goes into Other.
COLORS = {
    "Python":     ("#257de0", "#338ced"),
    "JavaScript": ("#f47230", "#e76624"),
    "CSS":        ("#00b894", "#00a888"),
    "TypeScript": ("#f2a600", "#d28e05"),
    "HTML":       ("#ee7fac", "#e24d8b"),
    "Java":       ("#008a17", "#0aac23"),
    "C#":         ("#6a4ce2", "#9887ef"),
}
OTHER = ("#c2c2c2", "#5f5f5f")
MIN_SHARE = 0.01

THEMES = {
    "light": {"ink": "#191919", "ink2": "#666666", "i": 0},
    "dark":  {"ink": "#efefef", "ink2": "#9c9c9c", "i": 1},
}
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"

W, BAR_Y, BAR_H, GAP = 800, 58, 8, 2
LEGEND_Y, ROW_H, COLS = 96, 28, 4


def token():
    t = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if t:
        return t
    return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()


def get(url, tok):
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {tok}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-language-chart",
    })
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def totals():
    tok = token()
    repos, page = [], 1
    while True:
        batch = get(f"https://api.github.com/users/{OWNER}/repos?type=owner&per_page=100&page={page}", tok)
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    sums, counted = {}, 0
    for r in repos:
        if r["fork"] or r["private"] or r["name"] == OWNER:
            continue
        langs = get(r["languages_url"], tok)
        if langs:
            counted += 1
        for k, v in langs.items():
            sums[k] = sums.get(k, 0) + v
    return sums, counted


def parts(sums):
    total = sum(sums.values())
    shown = sorted(((k, v / total) for k, v in sums.items() if k in COLORS and v / total >= MIN_SHARE),
                   key=lambda kv: -kv[1])
    other = 1 - sum(s for _, s in shown)
    out = [(k, s, COLORS[k]) for k, s in shown]
    if other > 0.0005:
        out.append(("Other", other, OTHER))
    return out


def svg(items, repo_count, theme):
    t = THEMES[theme]
    rows = (len(items) + COLS - 1) // COLS
    height = LEGEND_Y + (rows - 1) * ROW_H + 12
    summary = ", ".join(f"{k} {s:.1%}" for k, s, _ in items)

    # Bar: segments laid end to end, 2px gaps, the whole bar clipped to round ends.
    usable = W - GAP * (len(items) - 1)
    x, segs = 0.0, []
    for _, s, c in items:
        w = usable * s
        segs.append(f'<rect x="{x:.2f}" y="{BAR_Y}" width="{w:.2f}" height="{BAR_H}" fill="{c[t["i"]]}"/>')
        x += w + GAP

    legend = []
    for n, (k, s, c) in enumerate(items):
        lx = (n % COLS) * (W / COLS)
        ly = LEGEND_Y + (n // COLS) * ROW_H
        legend.append(
            f'<circle cx="{lx + 5:.1f}" cy="{ly - 4.5}" r="5" fill="{c[t["i"]]}"/>'
            f'<text x="{lx + 18:.1f}" y="{ly}" fill="{t["ink"]}">{escape(k)}'
            f'<tspan dx="7" fill="{t["ink2"]}">{s * 100:.1f}%</tspan></text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" viewBox="0 0 {W} {height}" role="img" aria-labelledby="t d">
<title id="t">Languages across my repos</title>
<desc id="d">Share of code by size across {repo_count} public repos: {escape(summary)}.</desc>
<style>text {{ font-family: {FONT}; font-size: 14px; }}</style>
<defs><clipPath id="bar"><rect x="0" y="{BAR_Y}" width="{W}" height="{BAR_H}" rx="{BAR_H / 2}"/></clipPath></defs>
<text x="0" y="20" fill="{t["ink"]}" style="font-size:16px;font-weight:600">Languages across my repos</text>
<text x="0" y="40" fill="{t["ink2"]}" style="font-size:13px">Share of code by size across {repo_count} public repos</text>
<g clip-path="url(#bar)">{"".join(segs)}</g>
{"".join(legend)}
</svg>
'''


def main():
    sums, repo_count = totals()
    items = parts(sums)
    os.makedirs(OUT, exist_ok=True)
    for theme in THEMES:
        with open(os.path.join(OUT, f"languages-{theme}.svg"), "w") as f:
            f.write(svg(items, repo_count, theme))
    for k, s, _ in items:
        print(f"{k:12} {s:6.1%}")


if __name__ == "__main__":
    main()

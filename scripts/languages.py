#!/usr/bin/env python3
"""Draw the profile's language chart the way a repo's sidebar shows its languages.

Writes images/languages-light.svg and images/languages-dark.svg. The numbers are
GitHub's own language byte counts, summed over the owner's public, non-fork repos.
Colors come from GitHub Linguist, the list GitHub itself colors languages with.
It also stamps README.md's image links with a version (?v=...) that changes with
the chart, so browsers fetch the new chart instead of showing a saved copy.

Run it with a token in GITHUB_TOKEN (the weekly workflow does), or locally with
the GitHub CLI signed in.
"""
import hashlib
import json
import os
import re
import subprocess
import urllib.request
from html import escape

OWNER = "an-vu"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "images")
LINGUIST = "https://raw.githubusercontent.com/github-linguist/linguist/main/lib/linguist/languages.yml"

# Used only if Linguist can't be reached.
FALLBACK_COLORS = {
    "Python": "#3572A5", "JavaScript": "#f1e05a", "CSS": "#663399", "TypeScript": "#3178c6",
    "HTML": "#e34c26", "Java": "#b07219", "C#": "#7355dd", "C": "#555555",
}
OTHER_COLOR = "#ededed"   # GitHub's color for "Other"
NO_COLOR = "#8b949e"      # a language Linguist gives no color
TOP = 5                   # languages shown by name; the rest fold into Other

# GitHub's (Primer) text colors and the bar's track.
THEMES = {
    "light": {"fg": "#1f2328", "muted": "#59636e", "track": "#818b981f"},
    "dark":  {"fg": "#f0f6fc", "muted": "#9198a1", "track": "#656c7633"},
}
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"

# Sidebar layout, in px: 16px semibold heading, 16px gap, 8px bar, 8px gap, then
# 12px items, each a 16px dot icon, 8px gap, bold name, 4px gap, muted percent,
# and 16px before the next item, wrapping like inline text.
W = 800
HEAD_BASELINE = 17
BAR_Y, BAR_H, GAP = 40, 8, 2
LIST_Y, LINE_H, ITEM_GAP = 56, 21, 16

# Helvetica widths per 1000 em, to wrap the list (SVG text can't wrap itself).
_REG = dict(zip(" %+-.0123456789#", [278, 889, 584, 333, 278] + [556] * 10 + [556]))
_REG.update(zip("abcdefghijklmnopqrstuvwxyz",
                [556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500]))
_BOLD = dict(zip(" %+-.0123456789#", [278, 889, 584, 333, 278] + [556] * 10 + [556]))
_BOLD.update(zip("abcdefghijklmnopqrstuvwxyz",
                 [556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500]))
_CAPS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                 [722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611]))
_REG.update(_CAPS)
_BOLD.update(_CAPS)


def text_width(s, size, bold=False):
    table = _BOLD if bold else _REG
    return sum(table.get(ch, 600) for ch in s) * size / 1000


def token():
    t = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if t:
        return t
    return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()


def get(url, tok=None, raw=False):
    headers = {"User-Agent": "profile-language-chart"}
    if tok:
        headers.update({"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers)) as r:
        return r.read().decode() if raw else json.load(r)


def linguist_colors():
    try:
        yml = get(LINGUIST, raw=True)
    except Exception:
        return dict(FALLBACK_COLORS)
    colors, name = {}, None
    for line in yml.splitlines():
        top = re.match(r"""^(["']?)([^\s#].*?)\1:\s*$""", line)
        if top:
            name = top.group(2)
            continue
        m = re.match(r"""^\s+color:\s*["']?(#[0-9a-fA-F]{6})""", line)
        if m and name:
            colors[name] = m.group(1)
    return colors or dict(FALLBACK_COLORS)


def totals():
    tok = token()
    repos, page = [], 1
    while True:
        batch = get(f"https://api.github.com/users/{OWNER}/repos?type=owner&per_page=100&page={page}", tok)
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    sums = {}
    for r in repos:
        if r["fork"] or r["private"] or r["name"] == OWNER:
            continue
        for k, v in get(r["languages_url"], tok).items():
            sums[k] = sums.get(k, 0) + v
    return sums


def parts(sums, colors):
    total = sum(sums.values())
    shown = sorted(((k, v / total) for k, v in sums.items()), key=lambda kv: -kv[1])[:TOP]
    out = [(k, s, colors.get(k, NO_COLOR)) for k, s in shown]
    other = 1 - sum(s for _, s in shown)
    if other > 0.0005:
        out.append(("Other", other, OTHER_COLOR))
    return out


def svg(items, theme):
    t = THEMES[theme]

    usable = W - GAP * (len(items) - 1)
    x, segs = 0.0, []
    for _, s, c in items:
        w = usable * s
        segs.append(f'<rect x="{x:.2f}" y="{BAR_Y}" width="{w:.2f}" height="{BAR_H}" fill="{c}"/>')
        x += w + GAP

    x, line, legend = 0.0, 0, []
    for k, s, c in items:
        pct = f"{s * 100:.1f}%"
        width = 16 + 8 + text_width(k, 12, bold=True) + 4 + text_width(pct, 12)
        if x > 0 and x + width > W:
            x, line = 0.0, line + 1
        cy = LIST_Y + line * LINE_H + LINE_H / 2
        legend.append(
            f'<circle cx="{x + 8:.1f}" cy="{cy:.1f}" r="4" fill="{c}"/>'
            f'<text x="{x + 24:.1f}" y="{cy + 4:.1f}" fill="{t["fg"]}" font-weight="600">{escape(k)}'
            f'<tspan dx="4" fill="{t["muted"]}" font-weight="400">{pct}</tspan></text>'
        )
        x += width + ITEM_GAP

    height = LIST_Y + (line + 1) * LINE_H
    summary = ", ".join(f"{k} {s:.1%}" for k, s, _ in items)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" viewBox="0 0 {W} {height}" role="img" aria-labelledby="t d">
<title id="t">Languages</title>
<desc id="d">{escape(summary)}</desc>
<style>text {{ font-family: {FONT}; font-size: 12px; }}</style>
<defs><clipPath id="bar"><rect x="0" y="{BAR_Y}" width="{W}" height="{BAR_H}" rx="{BAR_H / 2}"/></clipPath></defs>
<text x="0" y="{HEAD_BASELINE}" fill="{t["fg"]}" style="font-size:16px;font-weight:600">Languages</text>
<g clip-path="url(#bar)"><rect x="0" y="{BAR_Y}" width="{W}" height="{BAR_H}" fill="{t["track"]}"/>{"".join(segs)}</g>
{"".join(legend)}
</svg>
'''


def stamp_readme(version):
    path = os.path.join(os.path.dirname(OUT), "README.md")
    with open(path) as f:
        text = f.read()
    text = re.sub(r"(images/languages-(?:light|dark)\.svg)(\?v=[0-9a-f]+)?", rf"\1?v={version}", text)
    with open(path, "w") as f:
        f.write(text)


def main():
    items = parts(totals(), linguist_colors())
    os.makedirs(OUT, exist_ok=True)
    drawn = {theme: svg(items, theme) for theme in THEMES}
    for theme, content in drawn.items():
        with open(os.path.join(OUT, f"languages-{theme}.svg"), "w") as f:
            f.write(content)
    stamp_readme(hashlib.sha1("".join(drawn.values()).encode()).hexdigest()[:8])
    for k, s, c in items:
        print(f"{k:12} {s:6.1%}  {c}")


if __name__ == "__main__":
    main()

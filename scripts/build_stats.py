"""Build img/github-stats.svg from public GitHub data.

Runs daily in .github/workflows/stats.yml. Uses only public data, so the card
is the same whichever token runs it. Needs GITHUB_TOKEN in the environment.
Exits non-zero on any API error, so a broken card is never written.
"""

import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

LOGIN = "sujeet121696"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "img" / "github-stats.svg"
FONT_SOURCE = ROOT / "img" / "projects.svg"
# Notebook files store their outputs, so their byte counts do not reflect code.
EXCLUDED_LANGUAGES = {"Jupyter Notebook"}
TOP_LANGUAGES = 5
# Card palette, in rank order; distinct enough to tell neighbours apart.
PALETTE = ["#00b0ff", "#00c853", "#d1c4e9", "#ffb300", "#ff7043"]
OTHER_COLOR = "#5b6370"

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      nodes {
        stargazerCount
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
    contributionsCollection {
      contributionCalendar { totalContributions }
      commitContributionsByRepository(maxRepositories: 100) {
        repository { isPrivate }
        contributions { totalCount }
      }
      pullRequestContributionsByRepository(maxRepositories: 100) {
        repository { isPrivate }
        contributions { totalCount }
      }
    }
  }
}
"""


def fetch():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is not set")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-stats-card"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if body.get("errors") or not (body.get("data") or {}).get("user"):
        sys.exit(f"GitHub API error: {body.get('errors')}")
    return body["data"]["user"]


def public_total(by_repo):
    return sum(r["contributions"]["totalCount"] for r in by_repo if not r["repository"]["isPrivate"])


def summarise(user):
    repos = user["repositories"]["nodes"]
    cc = user["contributionsCollection"]
    sizes = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in EXCLUDED_LANGUAGES:
                continue
            sizes[name] = sizes.get(name, 0) + edge["size"]
    total = sum(sizes.values()) or 1
    ranked = sorted(sizes.items(), key=lambda kv: (-kv[1], kv[0]))
    langs = [(n, s / total, PALETTE[i]) for i, (n, s) in enumerate(ranked[:TOP_LANGUAGES])]
    rest = sum(s for _, s in ranked[TOP_LANGUAGES:])
    if rest:
        langs.append(("Other", rest / total, OTHER_COLOR))
    stats = [
        ("CONTRIBUTIONS · LAST YEAR", cc["contributionCalendar"]["totalContributions"]),
        ("PUBLIC COMMITS · LAST YEAR", public_total(cc["commitContributionsByRepository"])),
        ("PUBLIC PRS · LAST YEAR", public_total(cc["pullRequestContributionsByRepository"])),
        ("STARS EARNED", sum(r["stargazerCount"] for r in repos)),
    ]
    return stats, langs


def font_css():
    src = FONT_SOURCE.read_text(encoding="utf-8")
    faces = re.findall(r"@font-face\{[^}]*\}", src)
    if len(faces) < 2:
        sys.exit(f"Could not read embedded fonts from {FONT_SOURCE.name}")
    return "\n".join(faces)


def render(stats, langs):
    W, H = 1200, 350
    out = []
    a = out.append
    a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="stats-t stats-d">')
    a('<title id="stats-t">Sujeet Singh - GitHub activity</title>')
    desc = "; ".join(f"{label.title()}: {value:,}" for label, value in stats)
    desc += ". Top languages in public repositories: " + ", ".join(f"{n} {p:.1%}" for n, p, _ in langs) + "."
    a(f'<desc id="stats-d">{escape(desc)}</desc>')
    a("<style>" + font_css() + "\n"
      "text{font-family:Display,sans-serif;font-weight:700;fill:#e6e8eb}.mono{font-family:Mono,monospace;font-weight:400}"
      "</style>")
    a('<defs><linearGradient id="stats-hair"><stop stop-color="#00b0ff" stop-opacity=".7"/><stop offset=".5" stop-color="#2b2f36" stop-opacity=".4"/><stop offset="1" stop-color="#00c853" stop-opacity=".6"/></linearGradient>'
      '<radialGradient id="stats-halo"><stop stop-color="#0077b6" stop-opacity=".35"/><stop offset="1" stop-color="#0077b6" stop-opacity="0"/></radialGradient>'
      '<pattern id="stats-dots" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".7" fill="#9aa2ad" opacity=".14"/></pattern>'
      f'<clipPath id="stats-clip"><rect x="1" y="1" width="{W-2}" height="{H-2}" rx="24"/></clipPath>'
      f'<clipPath id="stats-bar"><rect x="632" y="188" width="500" height="10" rx="5"/></clipPath></defs>')
    a('<g clip-path="url(#stats-clip)">')
    a(f'<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="22" fill="#14161a" stroke="url(#stats-hair)"/>')
    a(f'<rect x="2" y="2" width="{W-4}" height="{H-4}" rx="21" fill="url(#stats-dots)"/>')
    a('<ellipse cx="1100" cy="40" rx="320" ry="260" fill="url(#stats-halo)"/>')
    a('<text x="44" y="48" font-size="12" style="fill:#00b0ff" class="mono" letter-spacing="1.8">GITHUB / ACTIVITY</text>')
    a('<text x="44" y="92" font-size="38" style="fill:#e6e8eb" letter-spacing="1">BY THE NUMBERS.</text>')
    a('<path d="M44 112 H1156" stroke="#2b2f36" stroke-width="1.5"/>')

    accents = ["#00b0ff", "#00c853", "#d1c4e9", "#00b0ff"]
    a('<g>')
    for i, (label, value) in enumerate(stats):
        x = 44 + (i % 2) * 282
        y = 140 + (i // 2) * 88
        a(f'<rect x="{x}" y="{y}" width="266" height="72" rx="14" fill="#1a1d22" stroke="#2b2f36"/>')
        a(f'<text x="{x+20}" y="{y+26}" font-size="10.5" style="fill:{accents[i]}" class="mono" letter-spacing="1.2">{escape(label)}</text>')
        a(f'<text x="{x+20}" y="{y+60}" font-size="30" style="fill:#e6e8eb" letter-spacing="1">{value:,}</text>')
    a("</g>")

    a('<g>')
    a('<rect x="608" y="140" width="548" height="160" rx="14" fill="#1a1d22" stroke="#2b2f36"/>')
    a('<text x="632" y="170" font-size="10.5" style="fill:#00b0ff" class="mono" letter-spacing="1.2">TOP LANGUAGES · PUBLIC REPOS</text>')
    a('<g clip-path="url(#stats-bar)">')
    bx = 632.0
    for name, pct, color in langs:
        w = 500 * pct
        a(f'<rect x="{bx:.2f}" y="188" width="{w + 0.5:.2f}" height="10" fill="{color}"/>')
        bx += w
    a("</g>")
    for i, (name, pct, color) in enumerate(langs):
        x = 632 + (i // 3) * 170
        y = 230 + (i % 3) * 24
        a(f'<circle cx="{x+5}" cy="{y-4}" r="5" fill="{color}"/>')
        a(f'<text x="{x+18}" y="{y}" font-size="12" style="fill:#e6e8eb" class="mono">{escape(name)}</text>')
        a(f'<text x="{x+158}" y="{y}" font-size="12" style="fill:#9aa2ad" class="mono" text-anchor="end">{pct:.1%}</text>')
    a("</g>")

    note = "Public data from the GitHub API, refreshed daily. Jupyter notebooks are left out of the language chart."
    a(f'<text x="44" y="330" font-size="11" style="fill:#9aa2ad" class="mono">{escape(note)}</text>')
    a("</g></svg>")
    return "".join(out)


def main():
    stats, langs = summarise(fetch())
    OUT.write_text(render(stats, langs), encoding="utf-8", newline="\n")
    for label, value in stats:
        print(f"{label}: {value}")
    for name, pct, _ in langs:
        print(f"{name}: {pct:.1%}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Render the profile's GitHub activity and language cards.

Reads public data through the GitHub GraphQL API (GITHUB_TOKEN, USERNAME).
Runs daily from .github/workflows/stats.yml, so the cards never depend on a
third-party image service being up.
"""
import json
import os
import pathlib
import urllib.request
from html import escape

USER = os.environ.get("USERNAME", "SU4G3")
TOKEN = os.environ["GITHUB_TOKEN"]
ASSETS = pathlib.Path(__file__).resolve().parent.parent / "assets"

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    contributionsCollection { totalCommitContributions }
    pullRequests { totalCount }
    issues { totalCount }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE]) { totalCount }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        isFork
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""

W, H = 400, 244
STYLE = (
    "text{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}"
    ".t{fill:#f4f7f8;font-size:20px;font-weight:700}"
    ".k{fill:#c0cbd0;font-size:16px}"
    ".v{fill:#67efff;font-size:16px;font-weight:600}"
)


def graphql(after=None):
    body = json.dumps({"query": QUERY, "variables": {"login": USER, "after": after}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if "errors" in data:
        raise SystemExit(f"GraphQL errors: {data['errors']}")
    return data["data"]["user"]


def fetch():
    user = graphql()
    repos = list(user["repositories"]["nodes"])
    page = user["repositories"]["pageInfo"]
    while page["hasNextPage"]:
        more = graphql(page["endCursor"])["repositories"]
        repos += more["nodes"]
        page = more["pageInfo"]
    langs = {}
    # Forks count for languages only once they have stars of their own (a maintained
    # fork such as OpSec-Enhanced), not a fork made to send one pull request upstream.
    for repo in repos:
        if repo["isFork"] and not repo["stargazerCount"]:
            continue
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            size, color = langs.get(name, (0, edge["node"]["color"] or "#8b8b94"))
            langs[name] = (size + edge["size"], color)
    c = user["contributionsCollection"]
    return {
        "stars": sum(r["stargazerCount"] for r in repos),
        "commits": c["totalCommitContributions"],
        "prs": user["pullRequests"]["totalCount"],
        "issues": user["issues"]["totalCount"],
        "contributed": user["repositoriesContributedTo"]["totalCount"],
    }, sorted(langs.items(), key=lambda kv: -kv[1][0])[:6]


def card(title, inner):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
        f"<style>{STYLE}</style>"
        f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="12" fill="#0c1012" stroke="#264149"/>'
        f'<path d="M24 55H{W - 24}" stroke="#264149"/>'
        f'<text class="t" x="24" y="36">{escape(title)}</text>{inner}</svg>\n'
    )


def stats_svg(s):
    rows = [
        ("Total stars", s["stars"]),
        ("Commit contributions", s["commits"]),
        ("Pull requests", s["prs"]),
        ("Issues", s["issues"]),
        ("Repositories contributed to", s["contributed"]),
    ]
    inner = ""
    for i, (key, value) in enumerate(rows):
        y = 88 + i * 30
        inner += f'<text class="k" x="24" y="{y}">{key}</text>'
        inner += f'<text class="v" x="{W - 24}" y="{y}" text-anchor="end">{value:,}</text>'
    return card("GitHub activity", inner)


def langs_svg(langs):
    total = sum(size for _, (size, _) in langs) or 1
    bar_w, x = W - 48, 24.0
    inner = f'<clipPath id="bar"><rect x="24" y="69" width="{bar_w}" height="8" rx="4"/></clipPath>'
    inner += '<g clip-path="url(#bar)">'
    for _, (size, color) in langs:
        w = bar_w * size / total
        inner += f'<rect x="{x:.1f}" y="69" width="{w + 0.5:.1f}" height="8" fill="{color}"/>'
        x += w
    inner += "</g>"
    for i, (name, (size, color)) in enumerate(langs):
        y = 102 + i * 23
        inner += f'<circle cx="29" cy="{y - 5}" r="5" fill="{color}"/>'
        inner += f'<text class="k" x="42" y="{y}">{escape(name)}</text>'
        inner += f'<text class="v" x="{W - 24}" y="{y}" text-anchor="end">{100 * size / total:.1f}%</text>'
    return card("Repository languages", inner)


def main():
    stats, langs = fetch()
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "stats.svg").write_text(stats_svg(stats))
    (ASSETS / "langs.svg").write_text(langs_svg(langs))
    print(json.dumps(stats), [name for name, _ in langs])


if __name__ == "__main__":
    main()

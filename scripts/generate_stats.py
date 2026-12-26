import json
import os
import re
import sys
import urllib.request

USERNAME = "senthalan2"
EXCLUDED_REPOS = {"MuPdf_IOS_Configuration_Files", "World_Time_App_Flutter", "senthalan2"}
EXCLUDED_LANGS = {"CMake", "Makefile", "Batchfile", "Ruby", "Starlark", "Shell", "HTML", "CSS"}

NPM_PACKAGES = [
    "react-native-patternlock-authentication",
    "react-native-smart-gplaces",
    "react-native-sticky-notification",
    "react-native-allinone-upi",
    "react-native-rdservice-fingerprintscanner",
    "react-native-emoji-container",
    "react-native-advanced-spin-wheel",
    "react-native-pdf-annotation",
    "react-native-pinned-mode",
    "react-native-paysprint-onboarding",
    "react-native-finosuvidha-account",
]

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "title": "#e6edf3",
        "label": "#8b949e",
        "value": "#f0f6fc",
        "accent": "#58a6ff",
        "tile": "#161b22",
        "muted": "#6e7681",
    },
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "title": "#1f2328",
        "label": "#656d76",
        "value": "#1f2328",
        "accent": "#0969da",
        "tile": "#f6f8fa",
        "muted": "#8c959f",
    },
}

def fetch_graphql(token):
    query = """
    query($login: String!) {
      user(login: $login) {
        followers { totalCount }
        repositories(first: 100, privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER) {
          totalCount
          nodes {
            name
            stargazerCount
            forkCount
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges { size node { name color } }
            }
          }
        }
        contributionsCollection {
          totalCommitContributions
          totalPullRequestContributions
          totalRepositoryContributions
        }
      }
    }
    """
    body = json.dumps({"query": query, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "senthalan2-profile-stats",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))

def fetch_npm_downloads():
    bulk_url = f"https://api.npmjs.org/downloads/point/last-month/{','.join(NPM_PACKAGES)}"
    req = urllib.request.Request(bulk_url, headers={"User-Agent": "senthalan2-profile-stats"})
    counts = {}
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for pkg in NPM_PACKAGES:
            entry = data.get(pkg) or {}
            counts[pkg] = int(entry.get("downloads") or 0)
    except Exception as exc:
        print(f"Bulk npm fetch failed ({exc}); falling back to per-package requests")
        for pkg in NPM_PACKAGES:
            url = f"https://api.npmjs.org/downloads/point/last-month/{pkg}"
            try:
                preq = urllib.request.Request(url, headers={"User-Agent": "senthalan2-profile-stats"})
                with urllib.request.urlopen(preq, timeout=20) as resp:
                    entry = json.loads(resp.read().decode("utf-8"))
                counts[pkg] = int(entry.get("downloads") or 0)
            except Exception as pexc:
                print(f"Failed npm fetch for {pkg}: {pexc}")
                return None
    return counts

def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def build_stats_svg(stats, theme):
    t = THEMES[theme]
    items = [
        ("Commits (12m)", f"{stats['commits']:,}"),
        ("Pull Requests", f"{stats['prs']:,}"),
        ("Public Repos", f"{stats['repos']:,}"),
        ("Total Stars", f"{stats['stars']:,}"),
        ("Total Forks", f"{stats['forks']:,}"),
        ("Followers", f"{stats['followers']:,}"),
    ]
    tiles = []
    for i, (label, val) in enumerate(items):
        col = i % 3
        row = i // 3
        x = 20 + col * 128
        y = 54 + row * 54
        tiles.append(
            f'<rect x="{x}" y="{y}" width="118" height="44" rx="8" fill="{t["tile"]}" stroke="{t["border"]}" stroke-width="0.75"/>'
            f'<text x="{x + 12}" y="{y + 18}" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" font-size="10.5" fill="{t["label"]}">{esc(label)}</text>'
            f'<text x="{x + 12}" y="{y + 35}" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" font-size="16" font-weight="700" fill="{t["value"]}">{esc(val)}</text>'
        )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="414" height="184" viewBox="0 0 414 184" role="img" aria-label="GitHub Activity Stats for {USERNAME}">
  <rect x="0.75" y="0.75" width="412.5" height="182.5" rx="10" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1"/>
  <circle cx="28" cy="29" r="5" fill="{t["accent"]}"/>
  <text x="41" y="34" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" font-size="15" font-weight="700" fill="{t["title"]}">GitHub Activity</text>
  <text x="394" y="33" text-anchor="end" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" font-size="11" fill="{t["muted"]}">@{USERNAME}</text>
  {"".join(tiles)}
  <text x="20" y="172" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" font-size="10" fill="{t["muted"]}">Public &amp; contribution stats · auto-updated daily</text>
</svg>
'''

def build_langs_svg(top_langs, theme):
    t = THEMES[theme]
    total = sum(sz for _, sz, _ in top_langs) or 1
    bar_x, bar_y, bar_w, bar_h = 20, 56, 374, 11
    segments = []
    cur_x = bar_x
    for i, (name, sz, color) in enumerate(top_langs):
        seg_w = (sz / total) * bar_w
        if i == len(top_langs) - 1:
            seg_w = (bar_x + bar_w) - cur_x
        segments.append(f'<rect x="{cur_x:.2f}" y="{bar_y}" width="{max(seg_w, 0):.2f}" height="{bar_h}" fill="{esc(color)}"/>')
        cur_x += seg_w

    legend = []
    for i, (name, sz, color) in enumerate(top_langs):
        col = i % 2
        row = i // 2
        x = 20 + col * 195
        y = 92 + row * 26
        pct = sz / total * 100
        legend.append(
            f'<circle cx="{x + 5}" cy="{y - 4}" r="4.5" fill="{esc(color)}"/>'
            f'<text x="{x + 16}" y="{y}" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" font-size="12" font-weight="600" fill="{t["title"]}">{esc(name)}</text>'
            f'<text x="{x + 178}" y="{y}" text-anchor="end" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" font-size="11.5" fill="{t["label"]}">{pct:.1f}%</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="414" height="184" viewBox="0 0 414 184" role="img" aria-label="Top Languages for {USERNAME}">
  <defs>
    <clipPath id="bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5.5"/>
    </clipPath>
  </defs>
  <rect x="0.75" y="0.75" width="412.5" height="182.5" rx="10" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1"/>
  <circle cx="28" cy="29" r="5" fill="{t["accent"]}"/>
  <text x="41" y="34" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" font-size="15" font-weight="700" fill="{t["title"]}">Top Languages</text>
  <text x="394" y="33" text-anchor="end" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" font-size="10.5" fill="{t["muted"]}">by repo size</text>
  <g clip-path="url(#bar-clip)">{"".join(segments)}</g>
  {"".join(legend)}
  <text x="20" y="172" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" font-size="10" fill="{t["muted"]}">Excludes vendored libraries &amp; build scripts</text>
</svg>
'''

def update_readme_npm_count(total_downloads):
    if not os.path.exists("README.md"):
        return
    formatted = f"{total_downloads:,}"
    with open("README.md", "r", encoding="utf-8") as f:
        content = f.read()
    updated = re.sub(
        r"<!-- NPM_DOWNLOADS -->.*?<!-- /NPM_DOWNLOADS -->",
        f"<!-- NPM_DOWNLOADS -->{formatted}<!-- /NPM_DOWNLOADS -->",
        content,
    )
    if updated != content:
        with open("README.md", "w", encoding="utf-8") as f:
            f.write(updated)
        print(f"Updated README.md npm count to {formatted}")

def main():
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        raw = open(sys.argv[1], "r", encoding="utf-8").read()
        data = json.loads(raw[raw.index("{"):])
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("Provide a JSON file path or set GITHUB_TOKEN")
        data = fetch_graphql(token)

    user = data["data"]["user"]
    repos = user["repositories"]["nodes"]
    contrib = user["contributionsCollection"]

    stats = {
        "commits": contrib["totalCommitContributions"],
        "prs": contrib["totalPullRequestContributions"],
        "repos": user["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "forks": sum(r["forkCount"] for r in repos),
        "followers": user["followers"]["totalCount"],
    }

    lang_totals = {}
    for r in repos:
        if r["name"] in EXCLUDED_REPOS:
            continue
        for edge in r["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in EXCLUDED_LANGS:
                continue
            color = edge["node"].get("color") or "#8b949e"
            prev_sz = lang_totals.get(name, (0, color))[0]
            lang_totals[name] = (prev_sz + edge["size"], color)

    top_langs = sorted(
        [(n, sz, col) for n, (sz, col) in lang_totals.items()],
        key=lambda x: -x[1],
    )[:6]

    os.makedirs("assets", exist_ok=True)
    for theme in ("dark", "light"):
        with open(f"assets/stats-{theme}.svg", "w", encoding="utf-8") as f:
            f.write(build_stats_svg(stats, theme))
        with open(f"assets/langs-{theme}.svg", "w", encoding="utf-8") as f:
            f.write(build_langs_svg(top_langs, theme))
    print("Generated 4 SVGs:", stats, [(n, sz) for n, sz, _ in top_langs])

    if not (len(sys.argv) > 1 and os.path.exists(sys.argv[1])):
        counts = fetch_npm_downloads()
        if counts is not None:
            total = sum(counts.values())
            with open("assets/npm-stats.json", "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "schemaVersion": 1,
                        "label": "npm downloads (30d)",
                        "message": f"{total:,}",
                        "color": "CB3837",
                        "total": total,
                        "packages": counts,
                    },
                    f,
                    indent=2,
                )
            update_readme_npm_count(total)
            print(f"Live npm downloads (last 30d): {total:,}", counts)

if __name__ == "__main__":
    main()

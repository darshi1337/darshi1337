#!/usr/bin/env python3
"""Generate minimal light/dark stats strip & animated contribution snake SVGs for darshi1337.

Zero third-party Python dependencies (stdlib only).
Usage:
  GITHUB_TOKEN=... python3 scripts/generate_stats.py
  python3 scripts/generate_stats.py --input path/to/github_data.json
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

USERNAME = "darshi1337"
OUT_DIR = Path(__file__).resolve().parent.parent / "assets"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        forkCount
        primaryLanguage { name color }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""

THEMES = {
    "light": {
        # Solid white ensures readability in dark-mode editors that ignore <picture>,
        # while blending seamlessly on GitHub's light profile background.
        "bg": "#ffffff",
        "text": "#1f2328",
        "muted": "#656d76",
        "rule": "#e6e8eb",
        "heat": ["#ebedf0", "#e9c5c4", "#cf8886", "#9f4240", "#660000"],
        "snake": "#1f2328",
        "snake_eye": "#ffffff",
    },
    "dark": {
        "bg": "none",
        "text": "#e6edf3",
        "muted": "#8d96a0",
        "rule": "#2a3038",
        "heat": ["#1c2128", "#4a272a", "#7e4042", "#b36564", "#e0928c"],
        "snake": "#e6edf3",
        "snake_eye": "#0d1117",
    },
}

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"


def fetch_github_data(login: str, token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "darshi1337-profile-stats",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API HTTP {exc.code}: {body}") from exc
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def heat_level(count: int) -> int:
    if count == 0:
        return 0
    if count <= 3:
        return 1
    if count <= 8:
        return 2
    if count <= 18:
        return 3
    return 4


def compute_stats(raw: dict) -> dict:
    user = raw["data"]["user"]
    repos = user["repositories"]["nodes"]
    cc = user["contributionsCollection"]
    weeks = cc["contributionCalendar"]["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]

    max_streak = 0
    temp = 0
    for d in days:
        if d["contributionCount"] > 0:
            temp += 1
            if temp > max_streak:
                max_streak = temp
        else:
            temp = 0

    lang_counts = Counter()
    lang_colors: dict[str, str] = {}
    for r in repos:
        pl = r.get("primaryLanguage")
        if pl and pl.get("name"):
            lang_counts[pl["name"]] += 1
            lang_colors[pl["name"]] = pl.get("color") or "#6e7681"

    return {
        "login": user["login"],
        "followers": user["followers"]["totalCount"],
        "total_stars": sum(r.get("stargazerCount", 0) for r in repos),
        "total_contributions": cc["contributionCalendar"]["totalContributions"],
        "commits": cc.get("totalCommitContributions", 0),
        "prs": cc.get("totalPullRequestContributions", 0),
        "max_streak": max_streak,
        "active_days": sum(1 for d in days if d["contributionCount"] > 0),
        "top_langs": [(name, count, lang_colors[name]) for name, count in lang_counts.most_common()],
        "weeks": weeks,
    }


def render_stats(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    W, H = 800, 124
    pad = 12

    metrics = [
        (f"{stats['total_contributions']:,}", "contributions (1y)"),
        (f"{stats['commits']:,}", f"commits · {stats['prs']} PRs"),
        (f"{stats['max_streak']}d", f"longest streak · {stats['active_days']}d active"),
        (f"{stats['total_stars']:,}", f"stars · {stats['followers']} followers"),
    ]
    col_w = (W - 2 * pad) / len(metrics)
    metric_svg = []
    for i, (value, label) in enumerate(metrics):
        x = pad + i * col_w
        if i > 0:
            metric_svg.append(
                f'<line x1="{x - 16:.1f}" y1="18" x2="{x - 16:.1f}" y2="62" stroke="{t["rule"]}" stroke-width="1"/>'
            )
        metric_svg.append(
            f'<text x="{x:.1f}" y="44" font-family="{SANS}" font-size="30" font-weight="600" letter-spacing="-0.03em" fill="{t["text"]}">{esc(value)}</text>'
            f'<text x="{x:.1f}" y="63" font-family="{SANS}" font-size="11.5" fill="{t["muted"]}">{esc(label)}</text>'
        )

    lang_y = 104
    lang_items = []
    lx = float(pad)
    for name, count, color in stats["top_langs"][:8]:
        short = (
            "Jupyter" if name == "Jupyter Notebook"
            else "JS" if name == "JavaScript"
            else "TS" if name == "TypeScript"
            else name
        )
        label = f"{short} {count}"
        lang_items.append(
            f'<circle cx="{lx + 3.5:.1f}" cy="{lang_y - 3.5:.1f}" r="3" fill="{color}"/>'
            f'<text x="{lx + 11:.1f}" y="{lang_y:.1f}" font-family="{SANS}" font-size="11" fill="{t["muted"]}">{esc(label)}</text>'
        )
        lx += 11 + len(label) * 6.0 + 18

    bg_rect = f'<rect width="{W}" height="{H}" rx="8" fill="{t["bg"]}"/>' if t["bg"] != "none" else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(stats['login'])} GitHub stats">
  {bg_rect}
  {"".join(metric_svg)}
  <line x1="{pad}" y1="81" x2="{W - pad}" y2="81" stroke="{t["rule"]}" stroke-width="1"/>
  {"".join(lang_items)}
</svg>
'''


def build_snake_path(weeks: list[dict]) -> tuple[list[tuple[int, int]], dict[tuple[int, int], int]]:
    """Build a smooth boustrophedon snake tour across the contribution grid."""
    n_weeks = len(weeks)
    levels: dict[tuple[int, int], int] = {}
    for x, w in enumerate(weeks):
        for y, d in enumerate(w["contributionDays"]):
            levels[(x, y)] = heat_level(d["contributionCount"])

    # Sweep top-to-bottom on even columns, bottom-to-top on odd columns so every
    # active cell is eaten in one continuous, predictable path with no teleporting.
    path: list[tuple[int, int]] = []
    for x in range(n_weeks):
        col_len = len(weeks[x]["contributionDays"])
        ys = range(col_len) if x % 2 == 0 else range(col_len - 1, -1, -1)
        for y in ys:
            path.append((x, y))
    return path, levels


def render_snake(stats: dict, theme_name: str) -> str:
    """Render a smooth pure-SVG (CSS + SMIL-free? CSS keyframes!) contribution snake."""
    t = THEMES[theme_name]
    weeks = stats["weeks"]
    n_weeks = max(1, len(weeks))

    W, H = 800, 152
    pad = 12
    gap = 3.2
    cell = (W - 2 * pad - gap * (n_weeks - 1)) / n_weeks
    step = cell + gap
    grid_y = 14

    path, levels = build_snake_path(weeks)
    total_steps = max(1, len(path))
    duration_s = 28.0  # calm, readable full-year loop

    # Map each eaten non-zero cell to the fractional time it gets consumed.
    eat_times: dict[tuple[int, int], float] = {}
    eaten_order: list[int] = []
    for i, pos in enumerate(path):
        if levels.get(pos, 0) > 0:
            eat_times[pos] = i / total_steps
            eaten_order.append(levels[pos])

    # Build CSS rules for each cell fading smoothly to empty when eaten.
    css_parts = [
        f".c-base {{ fill: {t['heat'][0]}; }}",
    ]
    cell_rects = []
    eaten_idx = 0
    for x, w in enumerate(weeks):
        for y, d in enumerate(w["contributionDays"]):
            cx = pad + x * step
            cy = grid_y + y * step
            lvl = levels.get((x, y), 0)
            if lvl == 0:
                cell_rects.append(
                    f'<rect class="c-base" x="{cx:.2f}" y="{cy:.2f}" width="{cell:.2f}" height="{cell:.2f}" rx="2.4"/>'
                )
            else:
                tp = eat_times[(x, y)] * 100.0
                tp_end = min(98.5, tp + 0.35)
                col = t["heat"][lvl]
                cls = f"e{eaten_idx}"
                eaten_idx += 1
                css_parts.append(
                    f"@keyframes k{cls} {{"
                    f"0%,{tp:.2f}%{{fill:{col}}}"
                    f"{tp_end:.2f}%,96%{{fill:{t['heat'][0]}}}"
                    f"99%,100%{{fill:{col}}}"
                    f"}}"
                    f".{cls}{{fill:{col};animation:k{cls} {duration_s:.1f}s linear infinite;}}"
                )
                cell_rects.append(
                    f'<rect class="{cls}" x="{cx:.2f}" y="{cy:.2f}" width="{cell:.2f}" height="{cell:.2f}" rx="2.4"/>'
                )

    # Snake body: 4 smoothly trailing rounded segments moving along the exact path.
    def center_of(pos: tuple[int, int]) -> tuple[float, float]:
        return pad + pos[0] * step + cell / 2, grid_y + pos[1] * step + cell / 2

    seg_count = 4
    snake_svgs = []
    for s in range(seg_count):
        # s=0 is head (largest), tail segments taper gently.
        sz = cell * (1.06 - s * 0.12)
        op = 1.0 - s * 0.16
        kf_lines = []
        # Sample keyframes cleanly (at every step) for exact grid-aligned motion.
        for i, pos in enumerate(path):
            src_idx = max(0, i - s)
            px, py = center_of(path[src_idx])
            pct = (i / total_steps) * 100.0
            kf_lines.append(f"{pct:.2f}%{{transform:translate({px - sz/2:.2f}px,{py - sz/2:.2f}px)}}")
        px_end, py_end = center_of(path[max(0, total_steps - 1 - s)])
        kf_lines.append(f"100%{{transform:translate({px_end - sz/2:.2f}px,{py_end - sz/2:.2f}px)}}")
        px0, py0 = center_of(path[0])
        css_parts.append(
            f"@keyframes sn{s} {{{''.join(kf_lines)}}}"
            f".sn{s}{{animation:sn{s} {duration_s:.1f}s linear infinite;}}"
        )
        snake_svgs.append(
            f'<rect class="sn{s}" transform="translate({px0 - sz/2:.2f} {py0 - sz/2:.2f})" width="{sz:.2f}" height="{sz:.2f}" rx="{sz*0.32:.2f}" fill="{t["snake"]}" opacity="{op:.2f}"/>'
        )

    # Progress bar along the bottom showing eaten contribution colors in order.
    bar_y = grid_y + 7 * step + 14
    bar_w = W - 2 * pad
    bar_h = 8
    total_eaten = max(1, len(eaten_order))
    seg_w = bar_w / total_eaten
    # Group contiguous same-level runs to keep SVG compact.
    bar_rects = []
    run_lvl = eaten_order[0] if eaten_order else 1
    run_start = 0
    for i in range(1, len(eaten_order) + 1):
        if i == len(eaten_order) or eaten_order[i] != run_lvl:
            rx = pad + run_start * seg_w
            rw = (i - run_start) * seg_w
            bar_rects.append(
                f'<rect x="{rx:.2f}" y="{bar_y:.1f}" width="{rw + 0.4:.2f}" height="{bar_h}" fill="{t["heat"][run_lvl]}"/>'
            )
            if i < len(eaten_order):
                run_lvl = eaten_order[i]
                run_start = i

    css_parts.append(
        f"@keyframes prog {{0%{{width:0px}}96%,99%{{width:{bar_w:.1f}px}}100%{{width:0px}}}}"
        f".prog-mask{{animation:prog {duration_s:.1f}s linear infinite;}}"
    )

    bg_rect = f'<rect width="{W}" height="{H}" rx="8" fill="{t["bg"]}"/>' if t["bg"] != "none" else ""

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(stats['login'])} contribution snake">
  <defs>
    <clipPath id="barTrack-{theme_name}">
      <rect x="{pad}" y="{bar_y:.1f}" width="{bar_w:.1f}" height="{bar_h}" rx="4"/>
    </clipPath>
    <clipPath id="barReveal-{theme_name}">
      <rect class="prog-mask" x="{pad}" y="{bar_y:.1f}" width="{bar_w:.1f}" height="{bar_h}" rx="4"/>
    </clipPath>
  </defs>
  <style>{"".join(css_parts)}</style>
  {bg_rect}
  {"".join(cell_rects)}
  {"".join(reversed(snake_svgs))}
  <rect x="{pad}" y="{bar_y:.1f}" width="{bar_w:.1f}" height="{bar_h}" rx="4" fill="{t['heat'][0]}"/>
  <g clip-path="url(#barTrack-{theme_name})">
    <g clip-path="url(#barReveal-{theme_name})">
      {"".join(bar_rects)}
    </g>
  </g>
</svg>
'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, help="Read GraphQL JSON from file instead of querying API")
    parser.add_argument("--login", default=USERNAME, help="GitHub username")
    args = parser.parse_args()

    if args.input:
        raw = json.loads(args.input.read_text(encoding="utf-8"))
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("ERROR: set GITHUB_TOKEN or pass --input <file>", file=sys.stderr)
            return 1
        raw = fetch_github_data(args.login, token)

    stats = compute_stats(raw)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for theme_name in ("light", "dark"):
        (OUT_DIR / f"stats-{theme_name}.svg").write_text(
            render_stats(stats, theme_name), encoding="utf-8"
        )
        (OUT_DIR / f"snake-{theme_name}.svg").write_text(
            render_snake(stats, theme_name), encoding="utf-8"
        )
    print(f"Generated stats + animated snake SVGs in {OUT_DIR} for @{stats['login']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

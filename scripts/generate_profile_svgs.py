import datetime
import html
import json
import os
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "mmohibali")
TOKEN = os.environ["GITHUB_TOKEN"]
OUT_DIR = "dist"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

LEVEL_COLORS = {
    "NONE": "#111827",
    "FIRST_QUARTILE": "#0E4B5A",
    "SECOND_QUARTILE": "#0D9488",
    "THIRD_QUARTILE": "#10B981",
    "FOURTH_QUARTILE": "#34D399",
}


def fetch_github_data():
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "profile-svg-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]


def format_short_date(iso_date):
    if not iso_date:
        return "—"
    dt = datetime.date.fromisoformat(iso_date)
    return dt.strftime("%b %d")


def compute_streaks(days):
    longest = 0
    longest_range = (None, None)
    run = 0
    run_start = None
    active_days = 0

    for d in days:
        if d["contributionCount"] > 0:
            active_days += 1
            if run == 0:
                run_start = d["date"]
            run += 1
            if run >= longest:
                longest = run
                longest_range = (run_start, d["date"])
        else:
            run = 0
            run_start = None

    idx = len(days) - 1
    if idx >= 0 and days[idx]["contributionCount"] == 0:
        idx -= 1

    current = 0
    curr_end = days[idx]["date"] if idx >= 0 and days[idx]["contributionCount"] > 0 else None
    curr_start = curr_end
    while idx >= 0 and days[idx]["contributionCount"] > 0:
        current += 1
        curr_start = days[idx]["date"]
        idx -= 1

    return {
        "current": current,
        "current_range": f"{format_short_date(curr_start)} – {format_short_date(curr_end)}" if current else "Ready to ignite",
        "longest": longest,
        "longest_range": f"{format_short_date(longest_range[0])} – {format_short_date(longest_range[1])}" if longest else "—",
        "active_days": active_days,
    }


def compute_languages(repo_nodes):
    totals = {}
    colors = {}
    for repo in repo_nodes:
        for edge in repo["languages"]["edges"]:
            lang = edge["node"]["name"]
            totals[lang] = totals.get(lang, 0) + edge["size"]
            colors[lang] = edge["node"]["color"] or "#00F2FE"

    grand_total = sum(totals.values()) or 1
    ranked = sorted(totals.items(), key=lambda item: item[1], reverse=True)[:5]
    return [
        {"name": name, "pct": (size / grand_total) * 100.0, "color": colors[name]}
        for name, size in ranked
    ]


def build_commit_invaders_svg(weeks, total_contributions):
    weeks = weeks[-53:]
    cell = 11
    gap = 4
    step = cell + gap
    grid_x = 54
    grid_y = 52
    ship_y = 172

    active_cols = []
    for c_idx, week in enumerate(weeks):
        active_rows = []
        for r_idx, day in enumerate(week["contributionDays"]):
            if day["contributionCount"] > 0:
                active_rows.append((r_idx, day["contributionLevel"], day["contributionCount"]))
        if active_rows:
            active_cols.append((c_idx, active_rows))

    num_active_cols = len(active_cols)
    active_cell_count = sum(len(rows) for _, rows in active_cols)
    duration = round(max(12.0, min(28.0, num_active_cols * 0.72 + 3.5)), 2)

    base_cells = []
    for c_idx, week in enumerate(weeks):
        x = grid_x + c_idx * step
        for r_idx in range(len(week["contributionDays"])):
            y = grid_y + r_idx * step
            base_cells.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="#111827" stroke="#1E293B" stroke-width="0.6"/>'
            )

    css_rules = []
    active_rects = []
    laser_rects = []
    flash_rects = []
    ship_frames = []

    if num_active_cols == 0:
        ship_frames.append("0%, 100% { transform: translateX(450px); }")
    else:
        sweep_pct = 86.0
        slot = sweep_pct / num_active_cols
        first_cx = round(grid_x + active_cols[0][0] * step + cell / 2.0, 1)
        ship_frames.append(f"0% {{ transform: translateX({first_cx}px); }}")

        for i, (c_idx, rows) in enumerate(active_cols):
            cx = round(grid_x + c_idx * step + cell / 2.0, 1)
            x = grid_x + c_idx * step
            p_arr = i * slot
            p_hold = p_arr + slot * 0.74

            ship_frames.append(f"{p_arr:.2f}% {{ transform: translateX({cx}px); }}")
            ship_frames.append(f"{p_hold:.2f}% {{ transform: translateX({cx}px); }}")

            rows_bottom_up = sorted(rows, key=lambda item: item[0], reverse=True)
            top_row = rows_bottom_up[-1][0]
            beam_top = grid_y + top_row * step + 4
            beam_height = max(12, ship_y - beam_top)

            beam_start = p_arr + slot * 0.14
            beam_end = p_arr + slot * 0.70
            css_rules.append(
                f"@keyframes l{c_idx} {{"
                f" 0%, {max(0.0, beam_start - 0.15):.2f}% {{ opacity: 0; }}"
                f" {beam_start:.2f}%, {beam_end:.2f}% {{ opacity: 0.92; }}"
                f" {min(99.9, beam_end + 0.25):.2f}%, 100% {{ opacity: 0; }}"
                f" }}"
                f" .l{c_idx} {{ animation: l{c_idx} {duration}s linear infinite; }}"
            )
            laser_rects.append(
                f'<rect x="{cx - 1.2:.1f}" y="{beam_top}" width="2.4" height="{beam_height}" rx="1.2" fill="#00F2FE" filter="url(#neon)" class="l{c_idx}" opacity="0"/>'
            )

            m = len(rows_bottom_up)
            for k, (r_idx, level, _cnt) in enumerate(rows_bottom_up):
                y = grid_y + r_idx * step
                color = LEVEL_COLORS.get(level, "#10B981")
                p_hit = p_arr + slot * (0.20 + (0.48 * k / max(1, m)))
                p_gone = min(90.0, p_hit + 0.55)
                cid = f"c{c_idx}_{r_idx}"

                css_rules.append(
                    f"@keyframes {cid} {{"
                    f" 0%, {p_hit:.2f}% {{ opacity: 1; }}"
                    f" {p_gone:.2f}%, 92.50% {{ opacity: 0; }}"
                    f" 98.00%, 100% {{ opacity: 1; }}"
                    f" }}"
                    f" .{cid} {{ animation: {cid} {duration}s linear infinite; }}"
                )
                active_rects.append(
                    f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{color}" class="{cid}"/>'
                )

                fid = f"f{c_idx}_{r_idx}"
                css_rules.append(
                    f"@keyframes {fid} {{"
                    f" 0%, {max(0.0, p_hit - 0.15):.2f}% {{ opacity: 0; }}"
                    f" {p_hit + 0.15:.2f}% {{ opacity: 1; }}"
                    f" {min(92.0, p_hit + 1.0):.2f}%, 100% {{ opacity: 0; }}"
                    f" }}"
                    f" .{fid} {{ animation: {fid} {duration}s linear infinite; }}"
                )
                flash_rects.append(
                    f'<rect x="{x - 1}" y="{y - 1}" width="{cell + 2}" height="{cell + 2}" rx="3" fill="#FFFFFF" filter="url(#neon)" class="{fid}" opacity="0"/>'
                )

        ship_frames.append(f"91.00% {{ transform: translateX({first_cx}px); }}")
        ship_frames.append(f"100% {{ transform: translateX({first_cx}px); }}")

    ship_css = "@keyframes shipPatrol {\n  " + "\n  ".join(ship_frames) + "\n}"
    all_css = ship_css + "\n" + "\n".join(css_rules)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 218" width="900" height="218" role="img" aria-label="Commit Invaders - Live GitHub Contribution Arcade">
  <defs>
    <linearGradient id="arcadeBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070B14"/>
      <stop offset="100%" stop-color="#0B1120"/>
    </linearGradient>
    <filter id="neon" x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation="2.2" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, Menlo, Consolas, monospace; }}
      .ship {{ animation: shipPatrol {duration}s linear infinite; }}
      .thruster {{ animation: thrust 0.25s steps(2, end) infinite; }}
      @keyframes thrust {{ 0% {{ opacity: 1; }} 100% {{ opacity: 0.35; }} }}
      {all_css}
    </style>
  </defs>

  <rect x="1" y="1" width="898" height="216" rx="14" fill="url(#arcadeBg)" stroke="#1E293B" stroke-width="1.2"/>

  <circle cx="26" cy="25" r="4" fill="#00F2FE" filter="url(#neon)"/>
  <text x="38" y="29" fill="#E2E8F0" font-size="11.5" font-weight="700" letter-spacing="1.4" class="mono">COMMIT INVADERS // LIVE 53-WEEK GRID</text>
  <text x="874" y="29" text-anchor="end" fill="#94A3B8" font-size="11" letter-spacing="1" class="mono">TARGETS: <tspan fill="#34D399" font-weight="700">{active_cell_count}</tspan> DAYS  ·  SCORE: <tspan fill="#00F2FE" font-weight="700">{total_contributions}</tspan></text>
  <line x1="20" y1="40" x2="880" y2="40" stroke="#1E293B" stroke-width="1"/>

  <g>{"".join(base_cells)}</g>
  <g>{"".join(laser_rects)}</g>
  <g>{"".join(active_rects)}</g>
  <g>{"".join(flash_rects)}</g>

  <line x1="54" y1="198" x2="846" y2="198" stroke="#1E293B" stroke-width="1" stroke-dasharray="4 6"/>

  <g transform="translate(0, {ship_y})">
    <g class="ship">
      <rect x="-1.5" y="-3" width="3" height="4" fill="#00F2FE" filter="url(#neon)"/>
      <rect x="-4.5" y="1" width="9" height="4" fill="#E2E8F0"/>
      <rect x="-1.5" y="2" width="3" height="3" fill="#818CF8"/>
      <rect x="-10.5" y="5" width="21" height="4" fill="#CBD5E1"/>
      <rect x="-10.5" y="5" width="3" height="4" fill="#00F2FE"/>
      <rect x="7.5" y="5" width="3" height="4" fill="#00F2FE"/>
      <rect x="-13.5" y="9" width="27" height="3" fill="#818CF8"/>
      <rect x="-4.5" y="9" width="9" height="4" fill="#E2E8F0"/>
      <rect x="-8.5" y="12" width="3" height="5" fill="#34D399" class="thruster"/>
      <rect x="5.5" y="12" width="3" height="5" fill="#34D399" class="thruster"/>
    </g>
  </g>
</svg>"""


def build_telemetry_stats_svg(user, streaks, languages, days):
    contrib = user["contributionsCollection"]
    total_contribs = contrib["contributionCalendar"]["totalContributions"]
    total_commits = contrib["totalCommitContributions"] + contrib["restrictedContributionsCount"]
    total_prs = contrib["totalPullRequestContributions"]
    total_stars = sum(r["stargazerCount"] for r in user["repositories"]["nodes"])
    public_repos = user["repositories"]["totalCount"]

    circumference = 2 * 3.14159 * 34
    progress = min(1.0, streaks["current"] / 30.0) if streaks["current"] > 0 else 0.04
    dash_offset = round(circumference * (1.0 - progress), 2)

    bar_x = 616
    bar_y = 68
    bar_w = 252
    cursor_x = bar_x
    lang_bars = []
    lang_legend = []

    for idx, lang in enumerate(languages):
        seg_w = max(4.0, (lang["pct"] / 100.0) * bar_w)
        if idx == len(languages) - 1:
            seg_w = max(0.0, (bar_x + bar_w) - cursor_x)
        lang_bars.append(
            f'<rect x="{cursor_x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="8" fill="{lang["color"]}"/>'
        )
        cursor_x += seg_w

        col_offset = (idx % 2) * 128
        row_offset = (idx // 2) * 20
        lx = bar_x + col_offset
        ly = 95 + row_offset
        safe_name = html.escape(lang["name"])
        lang_legend.append(
            f'<circle cx="{lx + 4}" cy="{ly - 4}" r="3.5" fill="{lang["color"]}"/>'
            f'<text x="{lx + 13}" y="{ly}" fill="#CBD5E1" font-size="10.5" class="mono">{safe_name}</text>'
            f'<text x="{lx + 118}" y="{ly}" text-anchor="end" fill="#64748B" font-size="10" class="mono">{lang["pct"]:.1f}%</text>'
        )

    last_30 = days[-30:] if len(days) >= 30 else days
    max_val = max((d["contributionCount"] for d in last_30), default=1) or 1
    sp_x, sp_y, sp_w, sp_h = 616, 164, 252, 42
    pts = []
    n_pts = max(1, len(last_30) - 1)
    for i, d in enumerate(last_30):
        px = sp_x + (i / n_pts) * sp_w
        py = sp_y + sp_h - (d["contributionCount"] / max_val) * (sp_h - 4)
        pts.append((round(px, 1), round(py, 1)))

    poly_points = " ".join(f"{x},{y}" for x, y in pts)
    area_points = f"{sp_x},{sp_y + sp_h} {poly_points} {sp_x + sp_w},{sp_y + sp_h}"
    last_30_total = sum(d["contributionCount"] for d in last_30)

    updated_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 232" width="900" height="232" role="img" aria-label="Mohib Ali Live GitHub Telemetry">
  <defs>
    <linearGradient id="statBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070B14"/>
      <stop offset="100%" stop-color="#0B1120"/>
    </linearGradient>
    <linearGradient id="sparkFill" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#00F2FE" stop-opacity="0.30"/>
      <stop offset="100%" stop-color="#00F2FE" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="langBarClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="8" rx="4"/>
    </clipPath>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, Menlo, Consolas, monospace; }}
      .sans {{ font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }}
      .ring-pulse {{ animation: ringGlow 3s ease-in-out infinite; }}
      @keyframes ringGlow {{ 0%, 100% {{ opacity: 0.85; }} 50% {{ opacity: 1; }} }}
    </style>
  </defs>

  <rect x="1" y="1" width="898" height="230" rx="14" fill="url(#statBg)" stroke="#1E293B" stroke-width="1.2"/>

  <text x="26" y="29" fill="#00F2FE" font-size="11" font-weight="700" letter-spacing="1.5" class="mono">GITHUB TELEMETRY // SELF-HOSTED GRAPHQL PIPELINE</text>
  <text x="874" y="29" text-anchor="end" fill="#475569" font-size="10" class="mono">SYNCED {updated_utc}</text>
  <line x1="20" y1="40" x2="880" y2="40" stroke="#1E293B" stroke-width="1"/>

  <g>
    <text x="26" y="64" fill="#94A3B8" font-size="10.5" letter-spacing="1.2" class="mono">ENGINEERING OUTPUT (12 MO)</text>

    <rect x="26" y="76" width="122" height="62" rx="8" fill="#0C1426" stroke="#1E293B"/>
    <text x="38" y="96" fill="#64748B" font-size="10" class="mono">CONTRIBUTIONS</text>
    <text x="38" y="124" fill="#FFFFFF" font-size="24" font-weight="800" class="sans">{total_contribs}</text>

    <rect x="158" y="76" width="122" height="62" rx="8" fill="#0C1426" stroke="#1E293B"/>
    <text x="170" y="96" fill="#64748B" font-size="10" class="mono">COMMITS</text>
    <text x="170" y="124" fill="#00F2FE" font-size="24" font-weight="800" class="sans">{total_commits}</text>

    <rect x="26" y="148" width="80" height="62" rx="8" fill="#0C1426" stroke="#1E293B"/>
    <text x="36" y="168" fill="#64748B" font-size="9.5" class="mono">REPOS</text>
    <text x="36" y="195" fill="#E2E8F0" font-size="20" font-weight="700" class="sans">{public_repos}</text>

    <rect x="113" y="148" width="80" height="62" rx="8" fill="#0C1426" stroke="#1E293B"/>
    <text x="123" y="168" fill="#64748B" font-size="9.5" class="mono">STARS</text>
    <text x="123" y="195" fill="#FBBF24" font-size="20" font-weight="700" class="sans">{total_stars}</text>

    <rect x="200" y="148" width="80" height="62" rx="8" fill="#0C1426" stroke="#1E293B"/>
    <text x="210" y="168" fill="#64748B" font-size="9.5" class="mono">PRs</text>
    <text x="210" y="195" fill="#818CF8" font-size="20" font-weight="700" class="sans">{total_prs}</text>
  </g>

  <line x1="302" y1="54" x2="302" y2="212" stroke="#1E293B" stroke-width="1"/>

  <g>
    <text x="448" y="64" text-anchor="middle" fill="#94A3B8" font-size="10.5" letter-spacing="1.2" class="mono">STREAK ENGINE</text>

    <circle cx="448" cy="116" r="34" fill="none" stroke="#1E293B" stroke-width="6"/>
    <circle cx="448" cy="116" r="34" fill="none" stroke="#00F2FE" stroke-width="6"
            stroke-linecap="round" stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{dash_offset}"
            transform="rotate(-90 448 116)" class="ring-pulse"/>
    <text x="448" y="120" text-anchor="middle" fill="#FFFFFF" font-size="22" font-weight="800" class="sans">{streaks["current"]}</text>
    <text x="448" y="135" text-anchor="middle" fill="#00F2FE" font-size="9" letter-spacing="1" class="mono">CURRENT</text>
    <text x="448" y="165" text-anchor="middle" fill="#64748B" font-size="9.5" class="mono">{html.escape(streaks["current_range"])}</text>

    <rect x="322" y="176" width="120" height="34" rx="7" fill="#0C1426" stroke="#1E293B"/>
    <text x="382" y="191" text-anchor="middle" fill="#64748B" font-size="8.5" class="mono">LONGEST STREAK</text>
    <text x="382" y="204" text-anchor="middle" fill="#818CF8" font-size="11.5" font-weight="700" class="mono">{streaks["longest"]} DAYS</text>

    <rect x="454" y="176" width="120" height="34" rx="7" fill="#0C1426" stroke="#1E293B"/>
    <text x="514" y="191" text-anchor="middle" fill="#64748B" font-size="8.5" class="mono">ACTIVE DAYS</text>
    <text x="514" y="204" text-anchor="middle" fill="#34D399" font-size="11.5" font-weight="700" class="mono">{streaks["active_days"]} / 365</text>
  </g>

  <line x1="594" y1="54" x2="594" y2="212" stroke="#1E293B" stroke-width="1"/>

  <g>
    <text x="616" y="61" fill="#94A3B8" font-size="10.5" letter-spacing="1.2" class="mono">TOP LANGUAGES</text>
    <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="8" rx="4" fill="#1E293B"/>
    <g clip-path="url(#langBarClip)">{"".join(lang_bars)}</g>
    <g>{"".join(lang_legend)}</g>

    <text x="616" y="156" fill="#94A3B8" font-size="10" letter-spacing="1.1" class="mono">30-DAY MOMENTUM</text>
    <text x="868" y="156" text-anchor="end" fill="#00F2FE" font-size="10" font-weight="700" class="mono">{last_30_total} contribs</text>
    <polygon points="{area_points}" fill="url(#sparkFill)"/>
    <polyline points="{poly_points}" fill="none" stroke="#00F2FE" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
</svg>"""


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    user = fetch_github_data()
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    total_contribs = user["contributionsCollection"]["contributionCalendar"]["totalContributions"]

    streaks = compute_streaks(days)
    languages = compute_languages(user["repositories"]["nodes"])

    with open(os.path.join(OUT_DIR, "commit-invaders.svg"), "w", encoding="utf-8") as f:
        f.write(build_commit_invaders_svg(weeks, total_contribs))

    with open(os.path.join(OUT_DIR, "telemetry-stats.svg"), "w", encoding="utf-8") as f:
        f.write(build_telemetry_stats_svg(user, streaks, languages, days))

    print("Generated dist/commit-invaders.svg and dist/telemetry-stats.svg successfully.")


if __name__ == "__main__":
    main()

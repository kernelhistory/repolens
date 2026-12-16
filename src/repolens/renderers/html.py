"""Self-contained single-file HTML report renderer with inline SVG charts."""

from __future__ import annotations

from html import escape

from repolens.analyzer import WEEKDAY_NAMES
from repolens.models import AnalysisReport, HeatmapStats


def _svg_heatmap(hm: HeatmapStats) -> str:
    """Generate an inline SVG GitHub-style contribution heatmap."""
    weeks = hm.calendar_weeks
    if not weeks:
        return ""
    cell = 13
    gap = 3
    left_pad = 30
    top_pad = 8
    width = left_pad + len(weeks) * (cell + gap) + 8
    height = top_pad + 7 * (cell + gap) + 8
    max_c = hm.most_active_day_commits

    rects: list[str] = []
    for row_idx in (0, 2, 4, 6):
        y = top_pad + row_idx * (cell + gap) + 10
        rects.append(
            f'<text x="0" y="{y}" class="svg-label">{WEEKDAY_NAMES[row_idx]}</text>'
        )

    for w_idx, week in enumerate(weeks):
        x = left_pad + w_idx * (cell + gap)
        for d_idx, (iso_day, count) in enumerate(week):
            y = top_pad + d_idx * (cell + gap)
            if count == 0 or max_c == 0:
                lvl = 0
            else:
                r = count / max_c
                lvl = 1 if r <= 0.25 else (2 if r <= 0.5 else (3 if r <= 0.75 else 4))
            rects.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" '
                f'class="heat-{lvl}"><title>{escape(iso_day)}: {count} commit(s)</title></rect>'
            )

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" class="heatmap-svg" '
        f'role="img" aria-label="Commit activity heatmap">'
        + "".join(rects)
        + "</svg>"
    )


def _svg_hours(hour_counts: list[int]) -> str:
    """Generate an inline SVG 24-hour commit activity bar chart."""
    peak = max(hour_counts) if hour_counts else 0
    bar_w = 18
    gap = 4
    chart_h = 84
    width = 24 * (bar_w + gap) + 8
    height = chart_h + 24

    parts: list[str] = []
    for h, count in enumerate(hour_counts):
        x = 4 + h * (bar_w + gap)
        bh = int(round((count / peak) * (chart_h - 8))) if peak > 0 else 0
        bh = max(2, bh) if count > 0 else 1
        y = chart_h - bh
        parts.append(
            f'<rect x="{x}" y="{y}" width="{bar_w}" height="{bh}" rx="3" class="bar-accent">'
            f"<title>{h:02d}:00 — {count} commit(s)</title></rect>"
        )
        if h % 3 == 0:
            parts.append(
                f'<text x="{x + bar_w / 2:.1f}" y="{chart_h + 16}" text-anchor="middle" '
                f'class="svg-label">{h:02d}</text>'
            )

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" class="hours-svg" '
        f'role="img" aria-label="Commits by hour of day">'
        + "".join(parts)
        + "</svg>"
    )


def render_html(report: AnalysisReport) -> str:
    """Render an AnalysisReport as a standalone HTML document with dark/light toggle."""
    repo_name = escape(report.repo.name)
    branch = escape(report.repo.branch)
    generated = escape(report.generated_at)

    sections_html: list[str] = []

    # 1. Summary KPIs
    if report.summary is not None:
        sm = report.summary
        net_sign = "+" if sm.net_lines >= 0 else ""
        sections_html.append(
            f"""
            <section class="card">
              <h2>Repository Summary</h2>
              <div class="kpi-grid">
                <div class="kpi"><span class="kpi-val">{sm.total_commits:,}</span><span class="kpi-lbl">Commits</span></div>
                <div class="kpi"><span class="kpi-val">{sm.total_authors:,}</span><span class="kpi-lbl">Contributors</span></div>
                <div class="kpi"><span class="kpi-val">{sm.total_files_touched:,}</span><span class="kpi-lbl">Files Touched</span></div>
                <div class="kpi"><span class="kpi-val">{sm.active_days:,}</span><span class="kpi-lbl">Active Days ({sm.avg_commits_per_active_day}/day)</span></div>
                <div class="kpi"><span class="kpi-val"><span class="pos">+{sm.total_insertions:,}</span> / <span class="neg">-{sm.total_deletions:,}</span></span><span class="kpi-lbl">Net {net_sign}{sm.net_lines:,} lines</span></div>
                <div class="kpi"><span class="kpi-val">{escape(sm.first_commit_date or 'n/a')}</span><span class="kpi-lbl">→ {escape(sm.last_commit_date or 'n/a')} ({sm.repo_age_days}d)</span></div>
              </div>
            </section>
            """
        )

    # 2. Heatmap
    if report.heatmap is not None:
        hm = report.heatmap
        max_wd = max(hm.weekday_counts) if hm.weekday_counts else 1
        wd_rows = "".join(
            f'<div class="bar-row"><span class="bar-name">{WEEKDAY_NAMES[i]}</span>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{(hm.weekday_counts[i] / max(1, max_wd)) * 100:.1f}%"></div></div>'
            f'<span class="bar-num">{hm.weekday_counts[i]}</span></div>'
            for i in range(7)
        )
        sections_html.append(
            f"""
            <section class="card">
              <h2>Activity Heatmap</h2>
              <div class="meta-pills">
                <span>Longest streak: <strong>{hm.longest_streak}d</strong></span>
                <span>Current streak: <strong>{hm.current_streak}d</strong></span>
                <span>Peak day: <strong>{escape(hm.most_active_day or 'n/a')} ({hm.most_active_day_commits})</strong></span>
                <span>Peak hour: <strong>{f'{hm.most_active_hour:02d}:00' if hm.most_active_hour is not None else 'n/a'}</strong></span>
              </div>
              <div class="svg-wrap">{_svg_heatmap(hm)}</div>
              <div class="two-col">
                <div><h3>By Weekday</h3>{wd_rows}</div>
                <div><h3>By Hour of Day</h3>{_svg_hours(hm.hour_counts)}</div>
              </div>
            </section>
            """
        )

    # 3. Hotspots
    if report.hotspots is not None:
        hs = report.hotspots
        file_rows = "".join(
            f"<tr><td class='mono'>{escape(f.path)}</td><td class='num'>{f.commits}</td>"
            f"<td class='num pos'>+{f.insertions:,}</td><td class='num neg'>-{f.deletions:,}</td>"
            f"<td class='num'>{f.churn:,}</td><td class='num'>{f.authors}</td></tr>"
            for f in hs.top_files
        )
        ext_rows = "".join(
            f"<tr><td class='mono'>{escape(e.extension)}</td><td class='num'>{e.files}</td>"
            f"<td class='num'>{e.commits}</td><td class='num'>{e.churn:,}</td></tr>"
            for e in hs.extensions
        )
        sections_html.append(
            f"""
            <section class="card">
              <h2>Code Hotspots &amp; Churn</h2>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>File</th><th class="num">Commits</th><th class="num">Added</th><th class="num">Removed</th><th class="num">Churn</th><th class="num">Authors</th></tr></thead>
                  <tbody>{file_rows or '<tr><td colspan="6" class="muted">No file changes recorded.</td></tr>'}</tbody>
                </table>
              </div>
              <h3>Top Extensions</h3>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Extension</th><th class="num">Files</th><th class="num">Commits</th><th class="num">Churn</th></tr></thead>
                  <tbody>{ext_rows or '<tr><td colspan="4" class="muted">No extensions recorded.</td></tr>'}</tbody>
                </table>
              </div>
            </section>
            """
        )

    # 4. Contributors & Bus Factor
    if report.contributors is not None:
        ct = report.contributors
        risk_cls = f"badge-{ct.risk_level}"
        author_rows = "".join(
            f"<tr><td>{escape(a.name)}</td><td class='num'>{a.commits:,}</td>"
            f"<td class='num'>{a.share_pct:.1f}%</td>"
            f"<td class='num pos'>+{a.insertions:,}</td><td class='num neg'>-{a.deletions:,}</td>"
            f"<td class='num'>{a.active_days}</td></tr>"
            for a in ct.authors
        )
        sections_html.append(
            f"""
            <section class="card">
              <div class="card-head">
                <h2>Contributors &amp; Bus Factor</h2>
                <span class="badge {risk_cls}">Bus Factor: {ct.bus_factor} ({ct.risk_level.upper()})</span>
              </div>
              <p class="muted">≥{ct.bus_factor_threshold_pct}% of commits authored by: <strong>{escape(', '.join(ct.bus_factor_authors) or 'n/a')}</strong> · Concentration (HHI): <code>{ct.concentration_index}</code></p>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>Contributor</th><th class="num">Commits</th><th class="num">Share</th><th class="num">Added</th><th class="num">Removed</th><th class="num">Active Days</th></tr></thead>
                  <tbody>{author_rows or '<tr><td colspan="6" class="muted">No contributors.</td></tr>'}</tbody>
                </table>
              </div>
            </section>
            """
        )

    # 5. Commit Patterns
    if report.patterns is not None:
        pt = report.patterns
        max_b = max(pt.size_buckets.values()) if pt.size_buckets else 1
        bucket_rows = "".join(
            f'<div class="bar-row"><span class="bar-name">{escape(lbl)}</span>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{(cnt / max(1, max_b)) * 100:.1f}%"></div></div>'
            f'<span class="bar-num">{cnt}</span></div>'
            for lbl, cnt in pt.size_buckets.items()
        )
        types_pills = "".join(
            f"<span class='type-pill'><code>{escape(k)}</code> {v}</span>"
            for k, v in pt.type_counts.items()
        )
        sections_html.append(
            f"""
            <section class="card">
              <h2>Commit Patterns &amp; Hygiene</h2>
              <div class="meta-pills">
                <span>Conventional Commits: <strong>{pt.conventional_pct:.1f}%</strong> ({pt.conventional_count})</span>
                <span>Breaking: <strong>{pt.breaking_changes}</strong></span>
                <span>Merges: <strong>{pt.merge_count} ({pt.merge_pct:.1f}%)</strong></span>
                <span>Fixes: <strong>{pt.fix_count}</strong></span>
                <span>Reverts: <strong>{pt.revert_count}</strong></span>
                <span>Avg size: <strong>{pt.avg_lines_per_commit} lines</strong> (median {pt.median_lines_per_commit:.0f})</span>
              </div>
              <div class="two-col">
                <div><h3>Commit Size Distribution</h3>{bucket_rows}</div>
                <div><h3>Conventional Types</h3><div class="type-list">{types_pills or '<span class="muted">No Conventional Commits detected.</span>'}</div></div>
              </div>
            </section>
            """
        )

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>RepoLens · {repo_name}</title>
  <style>
    :root {{
      --bg: #0d1117; --surface: #161b22; --border: #30363d; --text: #e6edf3;
      --muted: #8b949e; --accent: #58a6ff; --pos: #3fb950; --neg: #f85149;
      --warn: #d29922; --h0: #1b222c; --h1: #0e4429; --h2: #006d32; --h3: #26a641; --h4: #39d353;
    }}
    [data-theme="light"] {{
      --bg: #f6f8fa; --surface: #ffffff; --border: #d0d7de; --text: #1f2328;
      --muted: #656d76; --accent: #0969da; --pos: #1a7f37; --neg: #cf222e;
      --warn: #9a6700; --h0: #ebedf0; --h1: #9be9a8; --h2: #40c463; --h3: #30a14e; --h4: #216e39;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg); color: var(--text); line-height: 1.5;
    }}
    .container {{ max-width: 1080px; margin: 0 auto; padding: 28px 20px 60px; }}
    header {{
      display: flex; justify-content: space-between; align-items: center; gap: 16px;
      margin-bottom: 24px; flex-wrap: wrap;
    }}
    h1 {{ margin: 0; font-size: 1.7rem; letter-spacing: -0.02em; }}
    h2 {{ margin: 0 0 14px; font-size: 1.15rem; }}
    h3 {{ margin: 16px 0 10px; font-size: 0.92rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
    .sub {{ color: var(--muted); font-size: 0.9rem; margin-top: 4px; }}
    .theme-btn {{
      background: var(--surface); color: var(--text); border: 1px solid var(--border);
      padding: 8px 14px; border-radius: 8px; cursor: pointer; font-size: 0.85rem;
    }}
    .card {{
      background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
      padding: 20px; margin-bottom: 18px;
    }}
    .card-head {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }}
    .kpi {{ background: var(--bg); border: 1px solid var(--border); border-radius: 10px; padding: 14px; }}
    .kpi-val {{ display: block; font-size: 1.25rem; font-weight: 700; }}
    .kpi-lbl {{ display: block; font-size: 0.8rem; color: var(--muted); margin-top: 2px; }}
    .pos {{ color: var(--pos); }} .neg {{ color: var(--neg); }} .muted {{ color: var(--muted); }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.85rem; }}
    .meta-pills {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; font-size: 0.86rem; color: var(--muted); }}
    .meta-pills span {{ background: var(--bg); border: 1px solid var(--border); padding: 4px 10px; border-radius: 999px; }}
    .meta-pills strong {{ color: var(--text); }}
    .svg-wrap {{ overflow-x: auto; padding: 6px 0; }}
    .svg-label {{ fill: var(--muted); font-size: 10px; font-family: ui-monospace, monospace; }}
    .heat-0 {{ fill: var(--h0); }} .heat-1 {{ fill: var(--h1); }} .heat-2 {{ fill: var(--h2); }}
    .heat-3 {{ fill: var(--h3); }} .heat-4 {{ fill: var(--h4); }}
    .bar-accent {{ fill: var(--accent); }}
    .two-col {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 20px; margin-top: 10px; }}
    .bar-row {{ display: grid; grid-template-columns: 92px 1fr 44px; align-items: center; gap: 8px; margin-bottom: 7px; font-size: 0.85rem; }}
    .bar-track {{ height: 10px; background: var(--bg); border-radius: 6px; overflow: hidden; border: 1px solid var(--border); }}
    .bar-fill {{ height: 100%; background: var(--accent); border-radius: 6px; }}
    .bar-num {{ text-align: right; color: var(--muted); font-variant-numeric: tabular-nums; }}
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
    th {{ color: var(--muted); font-weight: 600; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
    .badge {{ padding: 4px 10px; border-radius: 999px; font-size: 0.78rem; font-weight: 700; }}
    .badge-critical {{ background: rgba(248, 81, 73, 0.16); color: var(--neg); border: 1px solid var(--neg); }}
    .badge-moderate {{ background: rgba(210, 153, 34, 0.16); color: var(--warn); border: 1px solid var(--warn); }}
    .badge-healthy {{ background: rgba(63, 185, 80, 0.16); color: var(--pos); border: 1px solid var(--pos); }}
    .type-list {{ display: flex; flex-wrap: wrap; gap: 8px; }}
    .type-pill {{ background: var(--bg); border: 1px solid var(--border); padding: 4px 10px; border-radius: 8px; font-size: 0.85rem; }}
    footer {{ text-align: center; color: var(--muted); font-size: 0.8rem; margin-top: 28px; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>RepoLens · {repo_name}</h1>
        <div class="sub">Branch: <code>{branch}</code> · Branches: {report.repo.total_branches} · Tags: {report.repo.total_tags} · Generated: {generated}</div>
      </div>
      <button class="theme-btn" id="themeToggle" type="button">Toggle Light / Dark</button>
    </header>
    {''.join(sections_html)}
    <footer>Generated by <strong>RepoLens</strong> — Zero-dependency Git repository analytics</footer>
  </div>
  <script>
    document.getElementById('themeToggle').addEventListener('click', function () {{
      const root = document.documentElement;
      root.setAttribute('data-theme', root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
    }});
  </script>
</body>
</html>
"""

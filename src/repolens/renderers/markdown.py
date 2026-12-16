"""GitHub-Flavored Markdown renderer for RepoLens."""

from __future__ import annotations

from repolens.analyzer import WEEKDAY_NAMES
from repolens.models import AnalysisReport


def _md_bar(value: float, max_value: float, width: int = 12) -> str:
    if max_value <= 0 or value <= 0:
        return "░" * width
    filled = max(1, min(width, int(round((value / max_value) * width))))
    return "█" * filled + "░" * (width - filled)


def render_markdown(report: AnalysisReport) -> str:
    """Render an AnalysisReport as GitHub-Flavored Markdown."""
    out: list[str] = []
    out.append(f"# RepoLens Report: `{report.repo.name}`")
    out.append("")
    out.append(
        f"> **Branch:** `{report.repo.branch}` · "
        f"**Branches:** {report.repo.total_branches} · "
        f"**Tags:** {report.repo.total_tags} · "
        f"**Generated:** `{report.generated_at}`"
    )
    out.append("")

    if report.summary is not None:
        sm = report.summary
        out.append("## Summary")
        out.append("")
        out.append("| Metric | Value |")
        out.append("| --- | ---: |")
        out.append(f"| Total commits | {sm.total_commits:,} |")
        out.append(f"| Contributors | {sm.total_authors:,} |")
        out.append(f"| Files touched | {sm.total_files_touched:,} |")
        out.append(f"| Lines added / removed | +{sm.total_insertions:,} / -{sm.total_deletions:,} |")
        out.append(f"| Net lines | {sm.net_lines:+,} |")
        out.append(f"| Date span | {sm.first_commit_date or 'n/a'} → {sm.last_commit_date or 'n/a'} |")
        out.append(f"| Active days | {sm.active_days:,} ({sm.avg_commits_per_active_day}/day) |")
        out.append("")

    if report.heatmap is not None:
        hm = report.heatmap
        out.append("## Activity Heatmap")
        out.append("")
        out.append(
            f"- **Longest streak:** {hm.longest_streak} days  \n"
            f"- **Current streak:** {hm.current_streak} days  \n"
            f"- **Most active day:** {hm.most_active_day or 'n/a'} ({hm.most_active_day_commits} commits)  \n"
            f"- **Peak weekday / hour:** {hm.most_active_weekday or 'n/a'} / "
            f"{f'{hm.most_active_hour:02d}:00' if hm.most_active_hour is not None else 'n/a'}"
        )
        out.append("")
        max_wd = max(hm.weekday_counts) if hm.weekday_counts else 0
        out.append("| Weekday | Activity | Commits |")
        out.append("| --- | --- | ---: |")
        for idx, name in enumerate(WEEKDAY_NAMES):
            cnt = hm.weekday_counts[idx]
            out.append(f"| {name} | `{_md_bar(cnt, max_wd)}` | {cnt} |")
        out.append("")

    if report.hotspots is not None:
        hs = report.hotspots
        out.append("## Code Hotspots & Churn")
        out.append("")
        if hs.top_files:
            out.append("| File | Commits | Insertions | Deletions | Churn | Authors |")
            out.append("| --- | ---: | ---: | ---: | ---: | ---: |")
            for f in hs.top_files:
                out.append(
                    f"| `{f.path}` | {f.commits} | +{f.insertions:,} | -{f.deletions:,} | "
                    f"{f.churn:,} | {f.authors} |"
                )
            out.append("")
        if hs.extensions:
            out.append("### Top Extensions")
            out.append("")
            out.append("| Extension | Files | Commits | Churn |")
            out.append("| --- | ---: | ---: | ---: |")
            for e in hs.extensions:
                out.append(f"| `{e.extension}` | {e.files} | {e.commits} | {e.churn:,} |")
            out.append("")

    if report.contributors is not None:
        ct = report.contributors
        out.append("## Contributors & Bus Factor")
        out.append("")
        out.append(
            f"- **Bus Factor:** `{ct.bus_factor}` (**{ct.risk_level.upper()}**) — "
            f"≥{ct.bus_factor_threshold_pct}% of commits authored by: "
            f"{', '.join(ct.bus_factor_authors) or 'n/a'}  \n"
            f"- **Concentration Index (HHI):** `{ct.concentration_index}`"
        )
        out.append("")
        if ct.authors:
            out.append("| Contributor | Commits | Share | Insertions | Deletions | Active Days |")
            out.append("| --- | ---: | ---: | ---: | ---: | ---: |")
            for a in ct.authors:
                out.append(
                    f"| {a.name} | {a.commits:,} | {a.share_pct:.1f}% | "
                    f"+{a.insertions:,} | -{a.deletions:,} | {a.active_days} |"
                )
            out.append("")

    if report.patterns is not None:
        pt = report.patterns
        out.append("## Commit Patterns & Hygiene")
        out.append("")
        out.append(
            f"- **Conventional Commits:** {pt.conventional_pct:.1f}% "
            f"({pt.conventional_count} commits, {pt.breaking_changes} breaking)  \n"
            f"- **Merges:** {pt.merge_count} ({pt.merge_pct:.1f}%) · "
            f"**Fixes:** {pt.fix_count} · **Reverts:** {pt.revert_count}  \n"
            f"- **Average commit size:** {pt.avg_lines_per_commit} lines "
            f"(median {pt.median_lines_per_commit:.0f}), {pt.avg_files_per_commit} files/commit"
        )
        out.append("")
        out.append("| Size Bucket | Commits |")
        out.append("| --- | ---: |")
        for label, count in pt.size_buckets.items():
            out.append(f"| {label} | {count} |")
        out.append("")

    return "\n".join(out)

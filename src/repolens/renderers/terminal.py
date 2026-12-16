"""ANSI + Unicode terminal renderer with automatic NO_COLOR fallback."""

from __future__ import annotations

import os
import sys

from repolens.analyzer import WEEKDAY_NAMES
from repolens.models import AnalysisReport

SPARK_CHARS = " ▁▂▃▄▅▆▇█"
MONO_HEAT = ("·", "░", "▒", "▓", "█")


class _Style:
    """Tiny zero-dependency ANSI color helper."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def wrap(self, text: str, code: str) -> str:
        if not self.enabled:
            return text
        return f"\033[{code}m{text}\033[0m"

    def bold(self, text: str) -> str:
        return self.wrap(text, "1")

    def dim(self, text: str) -> str:
        return self.wrap(text, "2")

    def cyan(self, text: str) -> str:
        return self.wrap(text, "36")

    def green(self, text: str) -> str:
        return self.wrap(text, "32")

    def red(self, text: str) -> str:
        return self.wrap(text, "31")

    def yellow(self, text: str) -> str:
        return self.wrap(text, "33")

    def magenta(self, text: str) -> str:
        return self.wrap(text, "35")

    def blue(self, text: str) -> str:
        return self.wrap(text, "34")

    def heat_cell(self, level: int) -> str:
        level = max(0, min(4, level))
        if not self.enabled:
            return MONO_HEAT[level]
        # 256-color GitHub-inspired green ramp
        palette = ("238", "22", "28", "34", "46")
        char = "▪" if level == 0 else "■"
        return f"\033[38;5;{palette[level]}m{char}\033[0m"


def _bar(value: float, max_value: float, width: int = 20, fill: str = "█", empty: str = "░") -> str:
    if max_value <= 0 or value <= 0:
        return empty * width
    filled = int(round((value / max_value) * width))
    filled = max(1 if value > 0 else 0, min(width, filled))
    return (fill * filled) + (empty * (width - filled))


def _sparkline(values: list[int]) -> str:
    if not values:
        return ""
    peak = max(values)
    if peak == 0:
        return "▁" * len(values)
    out: list[str] = []
    for v in values:
        idx = int(round((v / peak) * (len(SPARK_CHARS) - 1)))
        out.append(SPARK_CHARS[max(0, min(len(SPARK_CHARS) - 1, idx))])
    return "".join(out)


def _heat_level(count: int, max_count: int) -> int:
    if count <= 0 or max_count <= 0:
        return 0
    ratio = count / max_count
    if ratio <= 0.25:
        return 1
    if ratio <= 0.50:
        return 2
    if ratio <= 0.75:
        return 3
    return 4


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    if max_len <= 3:
        return text[:max_len]
    return "…" + text[-(max_len - 1) :]


def _fmt_num(n: int) -> str:
    return f"{n:,}"


def _section_header(title: str, s: _Style) -> str:
    line = "─" * max(4, 62 - len(title))
    return f"\n{s.bold(s.cyan(f'▸ {title}'))} {s.dim(line)}"


def should_use_color(no_color: bool = False) -> bool:
    """Determine whether ANSI colors should be emitted."""
    if no_color or os.environ.get("NO_COLOR") is not None:
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return sys.stdout.isatty()


def render_terminal(report: AnalysisReport, *, color: bool = True) -> str:
    """Render an AnalysisReport as a styled ANSI/Unicode terminal report."""
    s = _Style(color)
    lines: list[str] = []

    # Header Banner
    title = f" RepoLens · {report.repo.name} "
    meta = (
        f"branch: {report.repo.branch}  |  "
        f"branches: {report.repo.total_branches}  |  "
        f"tags: {report.repo.total_tags}"
    )
    box_w = max(64, len(title) + 4, len(meta) + 4)
    lines.append(s.cyan("╭" + "─" * (box_w - 2) + "╮"))
    lines.append(
        s.cyan("│")
        + " "
        + s.bold(title.strip()).ljust(box_w - 3 + (len(s.bold("")) if color else 0))
        + s.cyan("│")
    )
    lines.append(
        s.cyan("│")
        + " "
        + s.dim(meta).ljust(box_w - 3 + (len(s.dim("")) if color else 0))
        + s.cyan("│")
    )
    lines.append(s.cyan("╰" + "─" * (box_w - 2) + "╯"))

    active_filters = {k: v for k, v in report.filters.items() if v}
    if active_filters:
        f_str = ", ".join(f"{k}={v}" for k, v in active_filters.items())
        lines.append(s.dim(f"Filters: {f_str}"))

    # 1. Summary
    if report.summary is not None:
        sm = report.summary
        lines.append(_section_header("Repository Summary", s))
        if sm.total_commits == 0:
            lines.append(s.yellow("  No commits matched the current criteria."))
        else:
            net_sign = "+" if sm.net_lines >= 0 else ""
            lines.append(
                f"  Commits: {s.bold(_fmt_num(sm.total_commits)):<12}  "
                f"Authors: {s.bold(_fmt_num(sm.total_authors)):<8}  "
                f"Files touched: {s.bold(_fmt_num(sm.total_files_touched))}"
            )
            lines.append(
                f"  Lines:   {s.green('+' + _fmt_num(sm.total_insertions))} / "
                f"{s.red('-' + _fmt_num(sm.total_deletions))} "
                f"{s.dim(f'(net {net_sign}{_fmt_num(sm.net_lines)})')}"
            )
            lines.append(
                f"  Span:    {sm.first_commit_date} → {sm.last_commit_date} "
                f"{s.dim(f'({sm.repo_age_days}d span, {sm.active_days} active days, {sm.avg_commits_per_active_day}/day)')}"
            )

    # 2. Activity Heatmap
    if report.heatmap is not None:
        hm = report.heatmap
        lines.append(_section_header("Activity Heatmap", s))
        max_day = hm.most_active_day_commits

        if hm.calendar_weeks:
            # 7 rows (Mon..Sun), N week columns
            for row_idx in range(7):
                day_label = WEEKDAY_NAMES[row_idx] if row_idx in (0, 2, 4, 6) else "   "
                cells = " ".join(
                    s.heat_cell(_heat_level(week[row_idx][1], max_day))
                    for week in hm.calendar_weeks
                )
                lines.append(f"  {s.dim(day_label)} {cells}")

            legend = " ".join(s.heat_cell(lvl) for lvl in range(5))
            lines.append(f"      {s.dim('Less')} {legend} {s.dim('More')}")

        peak_day_info = (
            f"{hm.most_active_day} ({hm.most_active_day_commits})"
            if hm.most_active_day
            else "n/a"
        )
        peak_hour_info = f"{hm.most_active_hour:02d}:00" if hm.most_active_hour is not None else "n/a"
        lines.append(
            f"  Streaks: longest {s.bold(f'{hm.longest_streak}d')}  |  "
            f"current {s.bold(f'{hm.current_streak}d')}  |  "
            f"peak day: {s.bold(peak_day_info)}"
        )

        # Weekday bars
        max_wd = max(hm.weekday_counts) if hm.weekday_counts else 0
        lines.append(s.dim("  By weekday:"))
        for i, wd in enumerate(WEEKDAY_NAMES):
            cnt = hm.weekday_counts[i]
            bar = s.cyan(_bar(cnt, max_wd, width=18))
            lines.append(f"    {wd}  {bar}  {cnt}")

        # Hourly sparkline
        spark = _sparkline(hm.hour_counts)
        lines.append(
            f"  By hour (00–23): {s.green(spark)}  {s.dim(f'(peak {peak_hour_info})')}"
        )

    # 3. Hotspots & Churn
    if report.hotspots is not None:
        hs = report.hotspots
        lines.append(_section_header("Code Hotspots & Churn", s))
        if not hs.top_files:
            lines.append(s.dim("  No file changes recorded."))
        else:
            max_commits = max(f.commits for f in hs.top_files)
            lines.append(
                s.dim(f"  {'File':<34} {'Commits':>7}  {'Churn':<16} {'+/-':<15} {'Devs':>4}")
            )
            for f in hs.top_files:
                short = _truncate(f.path, 34)
                bar = s.yellow(_bar(f.commits, max_commits, width=12))
                delta = f"{s.green('+' + str(f.insertions))}/{s.red('-' + str(f.deletions))}"
                lines.append(f"  {short:<34} {f.commits:>7}  {bar}  {delta:<15} {f.authors:>4}")

        if hs.extensions:
            lines.append(s.dim("\n  Top extensions by churn:"))
            max_ext = max((e.churn for e in hs.extensions), default=1)
            for e in hs.extensions[:6]:
                bar = s.magenta(_bar(e.churn, max_ext, width=14))
                lines.append(
                    f"    {e.extension:<12} {bar}  {_fmt_num(e.churn):>8} lines  "
                    f"{s.dim(f'({e.files} files, {e.commits} commits)')}"
                )

    # 4. Contributors & Bus Factor
    if report.contributors is not None:
        ct = report.contributors
        lines.append(_section_header("Contributors & Bus Factor", s))
        if not ct.authors:
            lines.append(s.dim("  No contributor data available."))
        else:
            if ct.risk_level == "critical":
                badge = s.red(f"BUS FACTOR: {ct.bus_factor} (CRITICAL)")
            elif ct.risk_level == "moderate":
                badge = s.yellow(f"BUS FACTOR: {ct.bus_factor} (MODERATE)")
            else:
                badge = s.green(f"BUS FACTOR: {ct.bus_factor} (HEALTHY)")

            key_people = ", ".join(ct.bus_factor_authors)
            lines.append(
                f"  {s.bold(badge)}  "
                f"{s.dim(f'(>={ct.bus_factor_threshold_pct}% commits by: {key_people} | HHI={ct.concentration_index})')}"
            )
            max_a = max(a.commits for a in ct.authors)
            for a in ct.authors:
                bar = s.blue(_bar(a.commits, max_a, width=16))
                lines.append(
                    f"  {_truncate(a.name, 22):<22} {bar}  "
                    f"{a.commits:>5} ({a.share_pct:>5.1f}%)  "
                    f"{s.green('+' + _fmt_num(a.insertions))}/{s.red('-' + _fmt_num(a.deletions))}"
                )

    # 5. Commit Patterns & Hygiene
    if report.patterns is not None:
        pt = report.patterns
        lines.append(_section_header("Commit Patterns & Hygiene", s))
        conv_bar = s.green(_bar(pt.conventional_pct, 100.0, width=20))
        lines.append(
            f"  Conventional Commits: {conv_bar} {s.bold(f'{pt.conventional_pct:.1f}%')} "
            f"{s.dim(f'({pt.conventional_count} commits, {pt.breaking_changes} breaking)')}"
        )
        lines.append(
            f"  Merges: {pt.merge_count} ({pt.merge_pct:.1f}%)  |  "
            f"Fixes: {pt.fix_count}  |  "
            f"Reverts: {pt.revert_count}"
        )
        lines.append(
            f"  Commit size: avg {pt.avg_lines_per_commit} lines "
            f"(median {pt.median_lines_per_commit:.0f}), "
            f"avg {pt.avg_files_per_commit} files/commit"
        )

        if pt.type_counts:
            types_str = ", ".join(f"{k}:{v}" for k, v in list(pt.type_counts.items())[:8])
            lines.append(f"  Types: {s.dim(types_str)}")

        max_bucket = max(pt.size_buckets.values()) if pt.size_buckets else 0
        if max_bucket > 0:
            lines.append(s.dim("  Size distribution:"))
            for label, count in pt.size_buckets.items():
                bar = s.cyan(_bar(count, max_bucket, width=16))
                lines.append(f"    {label:<12} {bar}  {count}")

    lines.append("")
    return "\n".join(lines)

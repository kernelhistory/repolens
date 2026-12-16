"""Core analytics engine computing all RepoLens repository metrics."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import PurePosixPath
from statistics import median
from typing import Any

from repolens.models import (
    AnalysisReport,
    AuthorStat,
    Commit,
    CommitPatternStats,
    ContributorStats,
    DirectoryStat,
    ExtensionStat,
    FileHotspot,
    HeatmapStats,
    HotspotStats,
    RepoInfo,
    SummaryStats,
)

WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

CONVENTIONAL_RE = re.compile(
    r"^(?P<type>feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(?:\([^)]+\))?(?P<breaking>!)?:\s+.+",
    re.IGNORECASE,
)

ALL_SECTIONS = ("summary", "heatmap", "hotspots", "contributors", "patterns")


def compute_summary(commits: list[Commit]) -> SummaryStats:
    """Compute high-level summary statistics."""
    if not commits:
        return SummaryStats(
            total_commits=0,
            total_authors=0,
            total_files_touched=0,
            total_insertions=0,
            total_deletions=0,
            net_lines=0,
            first_commit_date=None,
            last_commit_date=None,
            active_days=0,
            repo_age_days=0,
            avg_commits_per_active_day=0.0,
        )

    authors = {c.author_email or c.author_name.lower() for c in commits}
    files_touched = {f.path for c in commits for f in c.files}
    total_ins = sum(c.insertions for c in commits)
    total_del = sum(c.deletions for c in commits)

    dates = [c.timestamp.date() for c in commits]
    first_d = min(dates)
    last_d = max(dates)
    active_days = len(set(dates))
    age_days = max(1, (last_d - first_d).days + 1)

    return SummaryStats(
        total_commits=len(commits),
        total_authors=len(authors),
        total_files_touched=len(files_touched),
        total_insertions=total_ins,
        total_deletions=total_del,
        net_lines=total_ins - total_del,
        first_commit_date=first_d.isoformat(),
        last_commit_date=last_d.isoformat(),
        active_days=active_days,
        repo_age_days=age_days,
        avg_commits_per_active_day=round(len(commits) / active_days, 2),
    )


def compute_heatmap(
    commits: list[Commit],
    *,
    weeks: int = 26,
    reference_date: date | None = None,
) -> HeatmapStats:
    """Compute daily calendar heatmap, weekday/hour distributions, and streaks."""
    daily: Counter[str] = Counter()
    weekday_counts = [0] * 7
    hour_counts = [0] * 24

    unique_dates: set[date] = set()
    for c in commits:
        d = c.timestamp.date()
        unique_dates.add(d)
        daily[d.isoformat()] += 1
        weekday_counts[c.timestamp.weekday()] += 1
        hour_counts[c.timestamp.hour] += 1

    # Compute streaks
    sorted_dates = sorted(unique_dates)
    longest_streak = 0
    current_streak = 0

    if sorted_dates:
        run = 1
        longest_streak = 1
        for prev, curr in zip(sorted_dates, sorted_dates[1:]):
            if (curr - prev).days == 1:
                run += 1
                if run > longest_streak:
                    longest_streak = run
            else:
                run = 1

        # Current streak ending at the latest commit date if within 1 day of reference_date
        ref = reference_date or max(sorted_dates[-1], date.today())
        if (ref - sorted_dates[-1]).days <= 1:
            current_streak = 1
            for idx in range(len(sorted_dates) - 1, 0, -1):
                if (sorted_dates[idx] - sorted_dates[idx - 1]).days == 1:
                    current_streak += 1
                else:
                    break

    most_active_day = None
    most_active_day_commits = 0
    if daily:
        most_active_day, most_active_day_commits = daily.most_common(1)[0]

    most_active_weekday = None
    if any(weekday_counts):
        max_wd = max(range(7), key=lambda i: weekday_counts[i])
        most_active_weekday = WEEKDAY_NAMES[max_wd]

    most_active_hour = None
    if any(hour_counts):
        most_active_hour = max(range(24), key=lambda h: hour_counts[h])

    # Build calendar weeks grid ending at the Sunday of the reference week
    end_ref = reference_date or (sorted_dates[-1] if sorted_dates else date.today())
    days_until_sunday = 6 - end_ref.weekday()
    grid_end = end_ref + timedelta(days=days_until_sunday)
    grid_start = grid_end - timedelta(days=weeks * 7 - 1)

    calendar_weeks: list[list[tuple[str, int]]] = []
    cursor = grid_start
    for _ in range(weeks):
        week_cells: list[tuple[str, int]] = []
        for _ in range(7):
            iso = cursor.isoformat()
            week_cells.append((iso, daily.get(iso, 0)))
            cursor += timedelta(days=1)
        calendar_weeks.append(week_cells)

    return HeatmapStats(
        daily_counts=dict(sorted(daily.items())),
        weekday_counts=weekday_counts,
        hour_counts=hour_counts,
        longest_streak=longest_streak,
        current_streak=current_streak,
        most_active_day=most_active_day,
        most_active_day_commits=most_active_day_commits,
        most_active_weekday=most_active_weekday,
        most_active_hour=most_active_hour,
        calendar_weeks=calendar_weeks,
    )


def _extract_extension(path: str) -> str:
    p = PurePosixPath(path)
    suffix = p.suffix.lower()
    if suffix:
        return suffix
    name = p.name.lower()
    if name in {"dockerfile", "makefile", "license", "readme"}:
        return name
    return "(no ext)"


def _extract_top_dir(path: str) -> str:
    parts = PurePosixPath(path).parts
    if len(parts) <= 1:
        return "(root)"
    return parts[0] + "/"


def compute_hotspots(commits: list[Commit], *, top_n: int = 10) -> HotspotStats:
    """Compute most frequently changed files, extensions, and directories."""
    file_commits: Counter[str] = Counter()
    file_ins: Counter[str] = Counter()
    file_del: Counter[str] = Counter()
    file_authors: dict[str, set[str]] = defaultdict(set)

    ext_files: dict[str, set[str]] = defaultdict(set)
    ext_commits: Counter[str] = Counter()
    ext_churn: Counter[str] = Counter()

    dir_commits: Counter[str] = Counter()
    dir_churn: Counter[str] = Counter()

    for c in commits:
        author_key = c.author_email or c.author_name.lower()
        seen_exts_in_commit: set[str] = set()
        seen_dirs_in_commit: set[str] = set()

        for f in c.files:
            file_commits[f.path] += 1
            file_ins[f.path] += f.insertions
            file_del[f.path] += f.deletions
            file_authors[f.path].add(author_key)

            ext = _extract_extension(f.path)
            ext_files[ext].add(f.path)
            ext_churn[ext] += f.churn
            seen_exts_in_commit.add(ext)

            top_dir = _extract_top_dir(f.path)
            dir_churn[top_dir] += f.churn
            seen_dirs_in_commit.add(top_dir)

        for ext in seen_exts_in_commit:
            ext_commits[ext] += 1
        for top_dir in seen_dirs_in_commit:
            dir_commits[top_dir] += 1

    top_files = [
        FileHotspot(
            path=path,
            commits=count,
            insertions=file_ins[path],
            deletions=file_del[path],
            churn=file_ins[path] + file_del[path],
            authors=len(file_authors[path]),
        )
        for path, count in sorted(
            file_commits.items(),
            key=lambda kv: (-kv[1], -(file_ins[kv[0]] + file_del[kv[0]]), kv[0]),
        )[:top_n]
    ]

    extensions = [
        ExtensionStat(
            extension=ext,
            files=len(ext_files[ext]),
            commits=ext_commits[ext],
            churn=ext_churn[ext],
        )
        for ext in sorted(
            ext_commits.keys(),
            key=lambda e: (-ext_churn[e], -ext_commits[e], e),
        )[:top_n]
    ]

    directories = [
        DirectoryStat(
            directory=d,
            commits=dir_commits[d],
            churn=dir_churn[d],
        )
        for d in sorted(
            dir_commits.keys(),
            key=lambda d: (-dir_commits[d], -dir_churn[d], d),
        )[:top_n]
    ]

    return HotspotStats(top_files=top_files, extensions=extensions, directories=directories)


def compute_contributors(
    commits: list[Commit],
    *,
    top_n: int = 10,
    bus_factor_threshold_pct: int = 50,
) -> ContributorStats:
    """Compute contributor breakdown and Bus Factor risk."""
    if not commits:
        return ContributorStats(
            authors=[],
            bus_factor=0,
            bus_factor_threshold_pct=bus_factor_threshold_pct,
            bus_factor_authors=[],
            risk_level="critical",
            concentration_index=0.0,
        )

    # Group by email (fallback to lowercased name)
    grouped: dict[str, list[Commit]] = defaultdict(list)
    display_names: dict[str, Counter[str]] = defaultdict(Counter)
    emails: dict[str, str] = {}

    for c in commits:
        key = c.author_email or c.author_name.lower()
        grouped[key].append(c)
        display_names[key][c.author_name] += 1
        emails[key] = c.author_email

    total = len(commits)
    all_authors: list[AuthorStat] = []

    for key, author_commits in grouped.items():
        name = display_names[key].most_common(1)[0][0]
        count = len(author_commits)
        share = round((count / total) * 100.0, 2)
        ins = sum(c.insertions for c in author_commits)
        dels = sum(c.deletions for c in author_commits)
        days = {c.timestamp.date() for c in author_commits}
        all_authors.append(
            AuthorStat(
                name=name,
                email=emails[key],
                commits=count,
                share_pct=share,
                insertions=ins,
                deletions=dels,
                active_days=len(days),
                first_commit=min(days).isoformat(),
                last_commit=max(days).isoformat(),
            )
        )

    all_authors.sort(key=lambda a: (-a.commits, -(a.insertions + a.deletions), a.name.lower()))

    # Bus factor: fewest authors covering >= threshold% of commits
    cumulative = 0.0
    bus_factor = 0
    bus_authors: list[str] = []
    for author in all_authors:
        cumulative += (author.commits / total) * 100.0
        bus_factor += 1
        bus_authors.append(author.name)
        if cumulative >= bus_factor_threshold_pct:
            break

    # Herfindahl-Hirschman Index (HHI) in [0, 1]
    hhi = round(sum((a.commits / total) ** 2 for a in all_authors), 4)

    if bus_factor <= 1:
        risk_level = "critical"
    elif bus_factor == 2:
        risk_level = "moderate"
    else:
        risk_level = "healthy"

    return ContributorStats(
        authors=all_authors[:top_n],
        bus_factor=bus_factor,
        bus_factor_threshold_pct=bus_factor_threshold_pct,
        bus_factor_authors=bus_authors,
        risk_level=risk_level,
        concentration_index=hhi,
    )


def compute_commit_patterns(commits: list[Commit]) -> CommitPatternStats:
    """Analyze commit sizes, Conventional Commits usage, merges, reverts, and fixes."""
    size_buckets = {
        "XS (<=10)": 0,
        "S (11-50)": 0,
        "M (51-200)": 0,
        "L (201-500)": 0,
        "XL (>500)": 0,
    }
    if not commits:
        return CommitPatternStats(
            conventional_count=0,
            conventional_pct=0.0,
            type_counts={},
            breaking_changes=0,
            merge_count=0,
            merge_pct=0.0,
            revert_count=0,
            fix_count=0,
            size_buckets=size_buckets,
            avg_files_per_commit=0.0,
            avg_lines_per_commit=0.0,
            median_lines_per_commit=0.0,
        )

    type_counts: Counter[str] = Counter()
    conventional_count = 0
    breaking_changes = 0
    merge_count = 0
    revert_count = 0
    fix_count = 0
    files_per_commit: list[int] = []
    lines_per_commit: list[int] = []

    for c in commits:
        subj = c.subject
        subj_lower = subj.lower()

        if c.is_merge or subj_lower.startswith("merge "):
            merge_count += 1
        if subj_lower.startswith("revert ") or subj_lower.startswith("revert:"):
            revert_count += 1

        match = CONVENTIONAL_RE.match(subj)
        if match:
            conventional_count += 1
            ctype = match.group("type").lower()
            type_counts[ctype] += 1
            if match.group("breaking"):
                breaking_changes += 1
            if ctype == "fix":
                fix_count += 1
        elif any(tok in subj_lower for tok in ("fix ", "bugfix", "hotfix", "fixes #")):
            fix_count += 1

        files_per_commit.append(len(c.files))
        churn = c.churn
        lines_per_commit.append(churn)

        if churn <= 10:
            size_buckets["XS (<=10)"] += 1
        elif churn <= 50:
            size_buckets["S (11-50)"] += 1
        elif churn <= 200:
            size_buckets["M (51-200)"] += 1
        elif churn <= 500:
            size_buckets["L (201-500)"] += 1
        else:
            size_buckets["XL (>500)"] += 1

    total = len(commits)
    return CommitPatternStats(
        conventional_count=conventional_count,
        conventional_pct=round((conventional_count / total) * 100.0, 1),
        type_counts=dict(type_counts.most_common()),
        breaking_changes=breaking_changes,
        merge_count=merge_count,
        merge_pct=round((merge_count / total) * 100.0, 1),
        revert_count=revert_count,
        fix_count=fix_count,
        size_buckets=size_buckets,
        avg_files_per_commit=round(sum(files_per_commit) / total, 2),
        avg_lines_per_commit=round(sum(lines_per_commit) / total, 1),
        median_lines_per_commit=float(median(lines_per_commit)),
    )


def analyze_repository(
    repo: RepoInfo,
    commits: list[Commit],
    *,
    sections: tuple[str, ...] = ALL_SECTIONS,
    top_n: int = 10,
    weeks: int = 26,
    filters: dict[str, Any] | None = None,
    reference_date: date | None = None,
) -> AnalysisReport:
    """Build an AnalysisReport containing the requested analytical sections."""
    selected = set(sections)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return AnalysisReport(
        repo=repo,
        generated_at=generated_at,
        filters=filters or {},
        summary=compute_summary(commits) if "summary" in selected else None,
        heatmap=compute_heatmap(commits, weeks=weeks, reference_date=reference_date)
        if "heatmap" in selected
        else None,
        hotspots=compute_hotspots(commits, top_n=top_n) if "hotspots" in selected else None,
        contributors=compute_contributors(commits, top_n=top_n)
        if "contributors" in selected
        else None,
        patterns=compute_commit_patterns(commits) if "patterns" in selected else None,
    )

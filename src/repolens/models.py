"""Data models for RepoLens git parsing and analytics."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class FileChange:
    """Single file modification within a commit."""

    path: str
    insertions: int
    deletions: int
    is_binary: bool = False

    @property
    def churn(self) -> int:
        return self.insertions + self.deletions


@dataclass(frozen=True)
class Commit:
    """Parsed git commit with file-level numstat changes."""

    sha: str
    author_name: str
    author_email: str
    timestamp: datetime
    subject: str
    is_merge: bool
    files: tuple[FileChange, ...] = ()

    @property
    def insertions(self) -> int:
        return sum(f.insertions for f in self.files)

    @property
    def deletions(self) -> int:
        return sum(f.deletions for f in self.files)

    @property
    def churn(self) -> int:
        return self.insertions + self.deletions


@dataclass(frozen=True)
class RepoInfo:
    """Basic metadata about the analyzed Git repository."""

    name: str
    path: str
    branch: str
    total_branches: int
    total_tags: int


@dataclass(frozen=True)
class SummaryStats:
    """High-level repository summary metrics."""

    total_commits: int
    total_authors: int
    total_files_touched: int
    total_insertions: int
    total_deletions: int
    net_lines: int
    first_commit_date: str | None
    last_commit_date: str | None
    active_days: int
    repo_age_days: int
    avg_commits_per_active_day: float


@dataclass(frozen=True)
class HeatmapStats:
    """Commit activity distribution over calendar days, weekdays, and hours."""

    daily_counts: dict[str, int]
    weekday_counts: list[int]  # Mon=0 .. Sun=6
    hour_counts: list[int]  # 0 .. 23
    longest_streak: int
    current_streak: int
    most_active_day: str | None
    most_active_day_commits: int
    most_active_weekday: str | None
    most_active_hour: int | None
    calendar_weeks: list[list[tuple[str, int]]]  # 52/26 weeks x 7 days (Mon..Sun)


@dataclass(frozen=True)
class FileHotspot:
    """Frequently modified file with churn and author diversity."""

    path: str
    commits: int
    insertions: int
    deletions: int
    churn: int
    authors: int


@dataclass(frozen=True)
class ExtensionStat:
    """Aggregated churn and commit counts by file extension."""

    extension: str
    files: int
    commits: int
    churn: int


@dataclass(frozen=True)
class DirectoryStat:
    """Aggregated churn and commit counts by top-level directory."""

    directory: str
    commits: int
    churn: int


@dataclass(frozen=True)
class HotspotStats:
    """Hot files, extensions, and directories."""

    top_files: list[FileHotspot]
    extensions: list[ExtensionStat]
    directories: list[DirectoryStat]


@dataclass(frozen=True)
class AuthorStat:
    """Per-contributor metrics."""

    name: str
    email: str
    commits: int
    share_pct: float
    insertions: int
    deletions: int
    active_days: int
    first_commit: str
    last_commit: str


@dataclass(frozen=True)
class ContributorStats:
    """Contributor rankings and Bus Factor risk assessment."""

    authors: list[AuthorStat]
    bus_factor: int
    bus_factor_threshold_pct: int
    bus_factor_authors: list[str]
    risk_level: str  # "critical", "moderate", "healthy"
    concentration_index: float  # HHI in [0, 1]


@dataclass(frozen=True)
class CommitPatternStats:
    """Commit hygiene, size distribution, and Conventional Commits adoption."""

    conventional_count: int
    conventional_pct: float
    type_counts: dict[str, int]
    breaking_changes: int
    merge_count: int
    merge_pct: float
    revert_count: int
    fix_count: int
    size_buckets: dict[str, int]
    avg_files_per_commit: float
    avg_lines_per_commit: float
    median_lines_per_commit: float


@dataclass
class AnalysisReport:
    """Complete analysis output passed to all renderers."""

    repo: RepoInfo
    generated_at: str
    filters: dict[str, Any] = field(default_factory=dict)
    summary: SummaryStats | None = None
    heatmap: HeatmapStats | None = None
    hotspots: HotspotStats | None = None
    contributors: ContributorStats | None = None
    patterns: CommitPatternStats | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert the entire report into a JSON-serializable dictionary."""
        return asdict(self)

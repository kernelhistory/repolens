"""Unit tests for the RepoLens analytics engine."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timezone

from repolens.analyzer import (
    analyze_repository,
    compute_commit_patterns,
    compute_contributors,
    compute_heatmap,
    compute_hotspots,
    compute_summary,
)
from repolens.models import Commit, FileChange, RepoInfo


def _make_commit(
    sha: str,
    author: str,
    email: str,
    iso: str,
    subject: str,
    files: list[tuple[str, int, int]] | None = None,
    is_merge: bool = False,
) -> Commit:
    fc = tuple(FileChange(path=p, insertions=i, deletions=d) for p, i, d in (files or []))
    return Commit(
        sha=sha,
        author_name=author,
        author_email=email,
        timestamp=datetime.fromisoformat(iso),
        subject=subject,
        is_merge=is_merge,
        files=fc,
    )


class TestAnalyzer(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoInfo(
            name="demo",
            path="/tmp/demo",
            branch="main",
            total_branches=2,
            total_tags=1,
        )
        self.commits = [
            _make_commit(
                "1",
                "Alice",
                "alice@example.com",
                "2026-03-01T09:00:00+00:00",
                "feat: initial engine",
                [("src/engine.py", 120, 0), ("README.md", 20, 0)],
            ),
            _make_commit(
                "2",
                "Alice",
                "alice@example.com",
                "2026-03-02T14:00:00+00:00",
                "fix(engine)!: handle edge case",
                [("src/engine.py", 15, 10)],
            ),
            _make_commit(
                "3",
                "Bob",
                "bob@example.com",
                "2026-03-03T14:30:00+00:00",
                "docs: add usage guide",
                [("README.md", 30, 5)],
            ),
            _make_commit(
                "4",
                "Carol",
                "carol@example.com",
                "2026-03-05T18:00:00+00:00",
                "Merge branch 'feature'",
                [],
                is_merge=True,
            ),
            _make_commit(
                "5",
                "Dave",
                "dave@example.com",
                "2026-03-06T18:15:00+00:00",
                "Revert \"old change\"",
                [("src/engine.py", 2, 8)],
            ),
        ]

    def test_summary_metrics(self) -> None:
        sm = compute_summary(self.commits)
        self.assertEqual(sm.total_commits, 5)
        self.assertEqual(sm.total_authors, 4)
        self.assertEqual(sm.total_files_touched, 2)
        self.assertEqual(sm.total_insertions, 187)
        self.assertEqual(sm.total_deletions, 23)
        self.assertEqual(sm.net_lines, 164)
        self.assertEqual(sm.first_commit_date, "2026-03-01")
        self.assertEqual(sm.last_commit_date, "2026-03-06")
        self.assertEqual(sm.active_days, 5)

    def test_heatmap_streaks_and_grid(self) -> None:
        hm = compute_heatmap(self.commits, weeks=4, reference_date=date(2026, 3, 6))
        self.assertEqual(hm.longest_streak, 3)  # Mar 1, 2, 3
        self.assertEqual(hm.current_streak, 2)  # Mar 5, 6
        self.assertEqual(len(hm.calendar_weeks), 4)
        self.assertTrue(all(len(w) == 7 for w in hm.calendar_weeks))
        self.assertEqual(hm.hour_counts[14], 2)
        self.assertEqual(hm.hour_counts[18], 2)

    def test_hotspots(self) -> None:
        hs = compute_hotspots(self.commits, top_n=5)
        self.assertEqual(hs.top_files[0].path, "src/engine.py")
        self.assertEqual(hs.top_files[0].commits, 3)
        self.assertEqual(hs.top_files[0].authors, 2)  # Alice & Dave
        self.assertEqual(hs.extensions[0].extension, ".py")
        self.assertEqual(hs.directories[0].directory, "src/")

    def test_contributors_and_bus_factor(self) -> None:
        ct = compute_contributors(self.commits)
        # Alice has 2/5 (40%), Bob/Carol/Dave have 1/5 (20%) each -> 2 authors reach 60% >= 50%
        self.assertEqual(ct.bus_factor, 2)
        self.assertEqual(ct.risk_level, "moderate")
        self.assertEqual(ct.authors[0].name, "Alice")

    def test_single_author_critical_bus_factor(self) -> None:
        solo = [self.commits[0], self.commits[1]]
        ct = compute_contributors(solo)
        self.assertEqual(ct.bus_factor, 1)
        self.assertEqual(ct.risk_level, "critical")
        self.assertEqual(ct.concentration_index, 1.0)

    def test_commit_patterns(self) -> None:
        pt = compute_commit_patterns(self.commits)
        self.assertEqual(pt.conventional_count, 3)
        self.assertAlmostEqual(pt.conventional_pct, 60.0)
        self.assertEqual(pt.breaking_changes, 1)
        self.assertEqual(pt.merge_count, 1)
        self.assertEqual(pt.revert_count, 1)
        self.assertEqual(pt.fix_count, 1)
        self.assertEqual(pt.type_counts["feat"], 1)
        self.assertEqual(pt.type_counts["fix"], 1)
        self.assertEqual(pt.type_counts["docs"], 1)

    def test_empty_commits_report(self) -> None:
        report = analyze_repository(self.repo, [])
        self.assertIsNotNone(report.summary)
        assert report.summary is not None
        self.assertEqual(report.summary.total_commits, 0)
        assert report.contributors is not None
        self.assertEqual(report.contributors.bus_factor, 0)
        assert report.patterns is not None
        self.assertEqual(report.patterns.conventional_pct, 0.0)


if __name__ == "__main__":
    unittest.main()

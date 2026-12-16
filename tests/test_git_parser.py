"""Tests for git_parser against real temporary Git repositories."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from repolens.git_parser import GitError, get_repo_info, normalize_numstat_path, parse_git_log


def _git(cwd: Path, *args: str, env_extra: dict[str, str] | None = None) -> None:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "Alice")
    env.setdefault("GIT_AUTHOR_EMAIL", "alice@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "Alice")
    env.setdefault("GIT_COMMITTER_EMAIL", "alice@example.com")
    if env_extra:
        env.update(env_extra)
    subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )


class TestNormalizeNumstatPath(unittest.TestCase):
    def test_plain_path(self) -> None:
        self.assertEqual(normalize_numstat_path("src/app.py"), "src/app.py")

    def test_simple_rename(self) -> None:
        self.assertEqual(normalize_numstat_path("old.py => new.py"), "new.py")

    def test_brace_rename(self) -> None:
        self.assertEqual(
            normalize_numstat_path("src/{legacy => core}/engine.py"),
            "src/core/engine.py",
        )

    def test_brace_rename_to_empty_segment(self) -> None:
        self.assertEqual(
            normalize_numstat_path("src/{old => }/engine.py"),
            "src/engine.py",
        )


class TestGitParser(unittest.TestCase):
    def test_non_git_directory_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(GitError):
                get_repo_info(tmp)

    def test_empty_repository(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _git(repo, "init", "-b", "main")
            info = get_repo_info(repo)
            self.assertEqual(info.name, repo.name)
            self.assertEqual(info.branch, "main")
            commits = parse_git_log(repo)
            self.assertEqual(commits, [])

    def test_parse_commits_files_binary_and_filters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _git(repo, "init", "-b", "main")

            (repo / "app.py").write_text("print('hello')\nprint('world')\n", encoding="utf-8")
            _git(repo, "add", "app.py")
            _git(
                repo,
                "commit",
                "-m",
                "feat: initial app",
                env_extra={
                    "GIT_AUTHOR_DATE": "2026-01-10T10:00:00+00:00",
                    "GIT_COMMITTER_DATE": "2026-01-10T10:00:00+00:00",
                },
            )

            # Binary file + second author
            (repo / "logo.bin").write_bytes(b"\x00\x01\x02\xff\xfe")
            (repo / "app.py").write_text("print('updated')\n", encoding="utf-8")
            _git(repo, "add", "logo.bin", "app.py")
            _git(
                repo,
                "commit",
                "-m",
                "fix(core): update output and add binary asset",
                env_extra={
                    "GIT_AUTHOR_NAME": "Bob",
                    "GIT_AUTHOR_EMAIL": "bob@example.com",
                    "GIT_COMMITTER_NAME": "Bob",
                    "GIT_COMMITTER_EMAIL": "bob@example.com",
                    "GIT_AUTHOR_DATE": "2026-01-11T15:30:00+00:00",
                    "GIT_COMMITTER_DATE": "2026-01-11T15:30:00+00:00",
                },
            )

            info = get_repo_info(repo)
            self.assertEqual(info.branch, "main")
            self.assertEqual(info.total_branches, 1)

            commits = parse_git_log(repo)
            self.assertEqual(len(commits), 2)
            latest = commits[0]
            self.assertEqual(latest.author_name, "Bob")
            self.assertEqual(latest.subject, "fix(core): update output and add binary asset")
            by_path = {f.path: f for f in latest.files}
            self.assertTrue(by_path["logo.bin"].is_binary)
            self.assertEqual(by_path["app.py"].insertions, 1)
            self.assertEqual(by_path["app.py"].deletions, 2)

            # Author filter
            alice_only = parse_git_log(repo, author="Alice")
            self.assertEqual(len(alice_only), 1)
            self.assertEqual(alice_only[0].author_name, "Alice")

            # Max commits filter
            one = parse_git_log(repo, max_commits=1)
            self.assertEqual(len(one), 1)


if __name__ == "__main__":
    unittest.main()

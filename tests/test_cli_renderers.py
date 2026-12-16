"""End-to-end CLI and renderer tests for RepoLens."""

from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from repolens.cli import main


def _init_sample_repo(path: Path) -> None:
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "Alice & Bob",
            "GIT_AUTHOR_EMAIL": "alice@example.com",
            "GIT_COMMITTER_NAME": "Alice & Bob",
            "GIT_COMMITTER_EMAIL": "alice@example.com",
            "GIT_AUTHOR_DATE": "2026-04-01T12:00:00+00:00",
            "GIT_COMMITTER_DATE": "2026-04-01T12:00:00+00:00",
        }
    )
    subprocess.run(["git", "-C", str(path), "init", "-b", "main"], check=True, capture_output=True)
    (path / "main.py").write_text("def hello():\n    return 42\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(path), "add", "main.py"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(path), "commit", "-m", "feat: add hello()"],
        check=True,
        capture_output=True,
        env=env,
    )


class TestCLIRenderers(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "sample-repo"
        self.repo.mkdir()
        _init_sample_repo(self.repo)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run_cli(self, args: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(args)
        return code, out.getvalue(), err.getvalue()

    def test_terminal_no_color(self) -> None:
        code, stdout, stderr = self._run_cli([str(self.repo), "--no-color"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("RepoLens", stdout)
        self.assertIn("Repository Summary", stdout)
        self.assertIn("Activity Heatmap", stdout)
        self.assertIn("Code Hotspots", stdout)
        self.assertIn("Contributors & Bus Factor", stdout)
        self.assertIn("Commit Patterns", stdout)
        self.assertNotIn("\033[", stdout)

    def test_json_output_and_section_filter(self) -> None:
        code, stdout, stderr = self._run_cli(
            [str(self.repo), "--format", "json", "--only", "summary,patterns"]
        )
        self.assertEqual(code, 0, stderr)
        data = json.loads(stdout)
        self.assertEqual(data["repo"]["name"], "sample-repo")
        self.assertIsNotNone(data["summary"])
        self.assertIsNotNone(data["patterns"])
        self.assertIsNone(data["heatmap"])
        self.assertIsNone(data["hotspots"])
        self.assertIsNone(data["contributors"])

    def test_markdown_output(self) -> None:
        code, stdout, stderr = self._run_cli([str(self.repo), "--format", "markdown"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("# RepoLens Report: `sample-repo`", stdout)
        self.assertIn("## Summary", stdout)
        self.assertIn("## Contributors & Bus Factor", stdout)

    def test_html_output_to_file_and_xss_escaping(self) -> None:
        out_file = Path(self._tmp.name) / "reports" / "report.html"
        code, stdout, stderr = self._run_cli(
            [str(self.repo), "--format", "html", "-o", str(out_file)]
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(stdout, "")
        self.assertTrue(out_file.exists())
        html = out_file.read_text(encoding="utf-8")
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("<svg", html)
        self.assertIn("Alice &amp; Bob", html)
        self.assertNotIn("Alice & Bob", html)

    def test_invalid_repo_returns_nonzero(self) -> None:
        not_a_repo = Path(self._tmp.name) / "plain-dir"
        not_a_repo.mkdir()
        code, _, stderr = self._run_cli([str(not_a_repo)])
        self.assertEqual(code, 1)
        self.assertIn("repolens: error:", stderr)


if __name__ == "__main__":
    unittest.main()

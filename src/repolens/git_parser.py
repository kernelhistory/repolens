"""Fast single-pass Git log parser using only the Python standard library."""

from __future__ import annotations

import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

from repolens.models import Commit, FileChange, RepoInfo

RECORD_SEP = "\x1e"
FIELD_SEP = "\x1f"

# Matches git numstat rename patterns like:
#   "src/{old.py => new.py}" or "old/path.py => new/path.py"
_BRACE_RENAME_RE = re.compile(r"\{[^{}]* => ([^{}]*)\}")


class GitError(RuntimeError):
    """Raised when a git command fails or the target path is not a git repo."""


def _run_git(repo_path: str | Path, args: list[str]) -> str:
    """Execute a git command in repo_path and return stdout."""
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_path), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitError("Git executable not found in PATH.") from exc

    if proc.returncode != 0:
        msg = proc.stderr.strip() or proc.stdout.strip() or f"git {' '.join(args)} failed"
        raise GitError(msg)
    return proc.stdout


def normalize_numstat_path(raw_path: str) -> str:
    """Normalize git --numstat rename notation to the destination file path."""
    path = raw_path.strip()
    if " => " not in path:
        return path

    if "{" in path and "}" in path:
        normalized = _BRACE_RENAME_RE.sub(r"\1", path)
        # Clean up double slashes when a segment was renamed to/from empty
        while "//" in normalized:
            normalized = normalized.replace("//", "/")
        return normalized.strip("/")

    _, new_path = path.split(" => ", 1)
    return new_path.strip()


def get_repo_info(path: str | Path, branch_override: str | None = None) -> RepoInfo:
    """Inspect basic metadata for the Git repository at path."""
    target = Path(path).resolve()
    if not target.exists():
        raise GitError(f"Path does not exist: {target}")

    root_str = _run_git(target, ["rev-parse", "--show-toplevel"]).strip()
    root = Path(root_str)
    name = root.name

    if branch_override:
        branch = branch_override
    else:
        try:
            branch = _run_git(root, ["symbolic-ref", "--short", "HEAD"]).strip()
        except GitError:
            try:
                branch = _run_git(root, ["rev-parse", "--short", "HEAD"]).strip()
            except GitError:
                branch = "(empty)"

    try:
        branches_out = _run_git(root, ["branch", "--list", "--format=%(refname:short)"])
        total_branches = len([b for b in branches_out.splitlines() if b.strip()])
    except GitError:
        total_branches = 0

    try:
        tags_out = _run_git(root, ["tag", "--list"])
        total_tags = len([t for t in tags_out.splitlines() if t.strip()])
    except GitError:
        total_tags = 0

    return RepoInfo(
        name=name,
        path=os.fspath(root),
        branch=branch,
        total_branches=total_branches,
        total_tags=total_tags,
    )


def parse_git_log(
    repo_path: str | Path,
    *,
    since: str | None = None,
    until: str | None = None,
    branch: str | None = None,
    author: str | None = None,
    no_merges: bool = False,
    max_commits: int | None = None,
) -> list[Commit]:
    """Parse commits and numstat file changes in a single `git log` invocation."""
    fmt = (
        f"{RECORD_SEP}%H{FIELD_SEP}%aN{FIELD_SEP}%aE{FIELD_SEP}"
        f"%aI{FIELD_SEP}%P{FIELD_SEP}%s"
    )
    cmd = ["log", "--numstat", f"--format={fmt}"]

    if since:
        cmd.append(f"--since={since}")
    if until:
        cmd.append(f"--until={until}")
    if author:
        cmd.append(f"--author={author}")
    if no_merges:
        cmd.append("--no-merges")
    if max_commits is not None and max_commits > 0:
        cmd.extend(["-n", str(max_commits)])
    if branch:
        cmd.append(branch)

    try:
        raw = _run_git(repo_path, cmd)
    except GitError as exc:
        # Empty repository with no commits yet
        lower = str(exc).lower()
        if "does not have any commits yet" in lower or "unknown revision" in lower and not branch:
            return []
        raise

    if not raw.strip():
        return []

    commits: list[Commit] = []
    for record in raw.split(RECORD_SEP):
        if not record.strip():
            continue

        lines = record.splitlines()
        header = lines[0]
        parts = header.split(FIELD_SEP)
        if len(parts) < 6:
            continue

        sha, author_name, author_email, iso_date, parents, subject = parts[:6]
        try:
            timestamp = datetime.fromisoformat(iso_date)
        except ValueError:
            continue

        parent_list = parents.split()
        is_merge = len(parent_list) > 1

        file_changes: list[FileChange] = []
        for stat_line in lines[1:]:
            if not stat_line.strip():
                continue
            cols = stat_line.split("\t", 2)
            if len(cols) != 3:
                continue
            ins_s, del_s, raw_path = cols
            path = normalize_numstat_path(raw_path)
            if ins_s == "-" or del_s == "-":
                file_changes.append(FileChange(path=path, insertions=0, deletions=0, is_binary=True))
            else:
                try:
                    ins_val = int(ins_s)
                    del_val = int(del_s)
                except ValueError:
                    continue
                file_changes.append(
                    FileChange(path=path, insertions=ins_val, deletions=del_val, is_binary=False)
                )

        commits.append(
            Commit(
                sha=sha,
                author_name=author_name.strip() or "Unknown",
                author_email=author_email.strip().lower(),
                timestamp=timestamp,
                subject=subject.strip(),
                is_merge=is_merge,
                files=tuple(file_changes),
            )
        )

    return commits

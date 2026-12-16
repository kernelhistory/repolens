"""Command-line interface for RepoLens."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from repolens import __version__
from repolens.analyzer import ALL_SECTIONS, analyze_repository
from repolens.git_parser import GitError, get_repo_info, parse_git_log
from repolens.renderers import render_html, render_json, render_markdown, render_terminal
from repolens.renderers.terminal import should_use_color


def _parse_sections(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return ALL_SECTIONS
    items = [part.strip().lower() for part in raw.split(",") if part.strip()]
    if not items:
        return ALL_SECTIONS
    invalid = [item for item in items if item not in ALL_SECTIONS]
    if invalid:
        valid_list = ", ".join(ALL_SECTIONS)
        raise argparse.ArgumentTypeError(
            f"Unknown section(s): {', '.join(invalid)}. Valid sections: {valid_list}"
        )
    # Preserve order while deduplicating
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    return tuple(ordered)


def build_parser() -> argparse.ArgumentParser:
    """Create the RepoLens CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="repolens",
        description=(
            "Zero-dependency Git repository analytics CLI: activity heatmaps, "
            "code hotspots, Bus Factor, commit patterns, and Markdown/JSON/HTML reports."
        ),
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Path to the Git repository (default: current directory).",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("terminal", "markdown", "json", "html"),
        default="terminal",
        help="Output format (default: terminal).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Write the report to a file instead of stdout.",
    )
    parser.add_argument(
        "--sections",
        "--only",
        dest="sections",
        default=None,
        help=(
            "Comma-separated sections to include: "
            f"{','.join(ALL_SECTIONS)} (default: all)."
        ),
    )
    parser.add_argument(
        "--since",
        default=None,
        help='Analyze commits more recent than a specific date (e.g. "2025-01-01", "90 days ago").',
    )
    parser.add_argument(
        "--until",
        default=None,
        help='Analyze commits older than a specific date (e.g. "2026-01-01").',
    )
    parser.add_argument(
        "--branch",
        default=None,
        help="Analyze a specific branch, tag, or revision range.",
    )
    parser.add_argument(
        "--author",
        default=None,
        help="Filter commits by author name or email pattern.",
    )
    parser.add_argument(
        "--no-merges",
        action="store_true",
        help="Exclude merge commits from analysis.",
    )
    parser.add_argument(
        "--max-commits",
        type=int,
        default=None,
        help="Limit analysis to the most recent N commits.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=10,
        help="Number of top files, extensions, and contributors to display (default: 10).",
    )
    parser.add_argument(
        "--weeks",
        type=int,
        default=26,
        help="Number of weeks shown in the calendar heatmap (default: 26).",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI colors in terminal output.",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point returning a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        sections = _parse_sections(args.sections)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))
        return 2

    if args.top < 1:
        parser.error("--top must be >= 1")
        return 2
    if args.weeks < 1 or args.weeks > 104:
        parser.error("--weeks must be between 1 and 104")
        return 2

    try:
        repo_info = get_repo_info(args.path, branch_override=args.branch)
        commits = parse_git_log(
            repo_info.path,
            since=args.since,
            until=args.until,
            branch=args.branch,
            author=args.author,
            no_merges=args.no_merges,
            max_commits=args.max_commits,
        )
    except GitError as exc:
        print(f"repolens: error: {exc}", file=sys.stderr)
        return 1

    filters = {
        "since": args.since,
        "until": args.until,
        "branch": args.branch,
        "author": args.author,
        "no_merges": args.no_merges,
        "max_commits": args.max_commits,
    }

    report = analyze_repository(
        repo_info,
        commits,
        sections=sections,
        top_n=args.top,
        weeks=args.weeks,
        filters=filters,
    )

    if args.format == "terminal":
        use_color = False if args.output else should_use_color(args.no_color)
        rendered = render_terminal(report, color=use_color)
    elif args.format == "markdown":
        rendered = render_markdown(report)
    elif args.format == "json":
        rendered = render_json(report)
    elif args.format == "html":
        rendered = render_html(report)
    else:
        print(f"repolens: unsupported format: {args.format}", file=sys.stderr)
        return 2

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(f"Report written to {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(rendered)

    return 0


if __name__ == "__main__":
    sys.exit(main())

# RepoLens

[![CI](https://github.com/kernelhistory/repolens/actions/workflows/ci.yml/badge.svg)](https://github.com/kernelhistory/repolens/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Zero Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

**Zero-dependency Git repository analytics CLI.**  
Inspect commit activity heatmaps, code hotspots & churn, contributor Bus Factor, and commit hygiene directly in your terminal — or export clean **Markdown**, **JSON**, and self-contained **HTML** reports.

---

## Features

- **Zero External Dependencies** — Built purely on the Python 3.10+ standard library and `git`. Fast, portable, and ready to run anywhere.
- **Repository Summary** — Total commits, contributors, files touched, insertions/deletions, net line delta, active days, and commit velocity.
- **Activity Heatmap** — GitHub-style calendar heatmap right in the terminal (with automatic `NO_COLOR` fallback), longest & current streaks, weekday bars, and a 24-hour Unicode sparkline.
- **Code Hotspots & Churn** — Identify the most frequently modified files, author overlap, top file extensions, and hottest directories.
- **Contributors & Bus Factor** — Contributor leaderboard with share bars, Herfindahl–Hirschman concentration index (HHI), and automatic Bus Factor risk rating (`CRITICAL` / `MODERATE` / `HEALTHY`).
- **Commit Patterns & Hygiene** — Conventional Commits adoption rate, type breakdown (`feat`, `fix`, `refactor`, etc.), breaking changes, merge/revert/fix counts, and commit size distribution (`XS` → `XL`).
- **Multi-Format Export** — Output to styled ANSI **terminal**, **Markdown**, **JSON**, or a standalone single-file **HTML** dashboard with inline SVG charts and a dark/light theme toggle.

---

## Installation

### From source (editable or standard)

```bash
git clone https://github.com/kernelhistory/repolens.git
cd repolens
pip install .
```

Or run directly without installing:

```bash
PYTHONPATH=src python3 -m repolens /path/to/your/repo
```

---

## Quick Start

Analyze the current repository:

```bash
repolens
```

Analyze another repository over the last 90 days, excluding merge commits:

```bash
repolens /path/to/repo --since "90 days ago" --no-merges
```

Show only hotspots and contributor Bus Factor:

```bash
repolens --only hotspots,contributors --top 15
```

Export a self-contained HTML dashboard:

```bash
repolens --format html -o report.html
```

Export Markdown or JSON for CI pipelines and docs:

```bash
repolens --format markdown -o STATS.md
repolens --format json | jq '.contributors.bus_factor'
```

---

## CLI Reference

| Option | Description |
| --- | --- |
| `path` | Path to a Git repository (default: `.`) |
| `-f, --format` | Output format: `terminal`, `markdown`, `json`, `html` (default: `terminal`) |
| `-o, --output FILE` | Write report to `FILE` instead of stdout |
| `--sections, --only LIST` | Comma-separated sections: `summary,heatmap,hotspots,contributors,patterns` |
| `--since DATE` | Include commits more recent than a date (e.g. `2025-01-01`, `"6 months ago"`) |
| `--until DATE` | Include commits older than a date |
| `--branch REF` | Analyze a specific branch, tag, or revision range |
| `--author PATTERN` | Filter commits by author name or email |
| `--no-merges` | Exclude merge commits |
| `--max-commits N` | Limit analysis to the most recent `N` commits |
| `--top N` | Number of top files, extensions, and contributors to display (default: `10`) |
| `--weeks N` | Number of weeks shown in the calendar heatmap (default: `26`) |
| `--no-color` | Disable ANSI colors in terminal output (also respects `NO_COLOR`) |
| `-v, --version` | Print version and exit |

---

## Project Structure

```text
repolens/
├── .github/workflows/ci.yml
├── pyproject.toml
├── src/repolens/
│   ├── cli.py           # Argument parsing & output routing
│   ├── git_parser.py    # Single-pass `git log --numstat` parser
│   ├── analyzer.py      # Metrics, streaks, hotspots, Bus Factor, patterns
│   ├── models.py        # Typed dataclasses & JSON serialization
│   └── renderers/
│       ├── terminal.py  # ANSI 256-color & Unicode terminal UI
│       ├── markdown.py  # GitHub-Flavored Markdown export
│       ├── json_fmt.py  # Structured JSON export
│       └── html.py      # Standalone HTML + inline SVG charts
└── tests/
    ├── test_git_parser.py
    ├── test_analyzer.py
    └── test_cli_renderers.py
```

---

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

---

## License

MIT © [kernelhistory](https://github.com/kernelhistory)

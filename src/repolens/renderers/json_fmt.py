"""Structured JSON renderer for RepoLens."""

from __future__ import annotations

import json

from repolens.models import AnalysisReport


def render_json(report: AnalysisReport, *, indent: int = 2) -> str:
    """Serialize an AnalysisReport into pretty-printed JSON."""
    return json.dumps(report.to_dict(), indent=indent, ensure_ascii=False) + "\n"

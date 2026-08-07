"""Dry-run entity resolution pass over a provider query queue.

Applies :class:`~src.geo.provider_adapter.DryRunProviderAdapter` to every row
in a query queue and returns resolution fields to merge back in. In
``LOCAL_ONLY`` mode this is a pure bookkeeping pass: it never mutates
``resolutionStatus`` away from ``NOT_QUERIED`` and never invents a
coordinate, provider entity ID, or canonical name.
"""
from __future__ import annotations

from typing import Any

from src.geo.provider_adapter import DryRunProviderAdapter


def resolve_queue_dry_run(query_rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Return (resolved_rows, provider_calls_made). provider_calls_made must be 0."""
    adapter = DryRunProviderAdapter()
    resolved = []
    for row in query_rows:
        resolution = adapter.resolve(
            row["queryId"], row["queryText"], region_hint=row.get("regionHint"), category_hint=row.get("categoryHint")
        )
        merged = dict(row)
        merged["resolutionStatus"] = resolution.resolutionStatus
        merged["resolutionMode"] = resolution.resolutionMode
        resolved.append(merged)
    return resolved, adapter.calls_made

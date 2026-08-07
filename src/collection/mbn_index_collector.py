"""Incremental, date-bounded MBN section-index collection.

This adapter deliberately reuses :func:`parse_list_page` from the frozen
baseline parser.  It only adds bounded pagination, retry provenance, and a
serializable survey shape so historical collection has the same identity
contract as the baseline life/culture source surveys.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any

from src.collection.http_client import fetch_with_retry
from src.parsing.mbn_index_parser import extract_bracket_label, parse_list_page


INDEX_COLLECTION_VERSION = "mbn_index_collector_incremental@1"
APPROVED_SECTIONS = ("life", "culture")


def collect_section_index(
    section: str,
    *,
    period_start: str,
    period_end: str,
    max_pages: int = 180,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Collect one chronological MBN section interval without source expansion.

    Returns ``(articles, page_records, attempts)``. ``articles`` are unique
    by MBN numeric article id and sorted descending by published timestamp.
    The index endpoint's timestamp string is lexical ISO-like, so inclusive
    date range comparison is deterministic after parser validation.
    """
    if section not in APPROVED_SECTIONS:
        raise ValueError(f"unsupported MBN section: {section}")
    try:
        start = datetime.fromisoformat(period_start)
        end = datetime.fromisoformat(period_end)
    except ValueError as exc:
        raise ValueError("period bounds must be ISO-like timestamps") from exc
    if start > end:
        raise ValueError("period_start must be no later than period_end")

    seen: set[str] = set()
    articles: list[dict[str, Any]] = []
    pages: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    lower = period_start.replace("T", " ")[:16]
    upper = period_end.replace("T", " ")[:16]

    for page_no in range(1, max_pages + 1):
        url = f"https://www.mbn.co.kr/news/{section}/?page={page_no}&category={section}"
        result = fetch_with_retry(url)
        attempts.extend(
            [
                {"section": section, "pageNo": page_no, **asdict(attempt)}
                for attempt in result.attempts
            ]
        )
        if not result.ok or result.text is None:
            pages.append(
                {
                    "section": section,
                    "pageNo": page_no,
                    "url": url,
                    "ok": False,
                    "httpStatus": result.statusCode,
                    "itemCount": 0,
                    "oldestPublishedAt": None,
                    "failureReason": result.failureReason,
                    "html": None,
                }
            )
            # A source transport failure must be explicit; silently skipping a
            # page could create an apparently complete chronological corpus.
            raise RuntimeError(f"index collection failed for {section} page {page_no}: {result.failureReason}")

        items = parse_list_page(result.text)
        oldest = items[-1]["date"] if items else None
        pages.append(
            {
                "section": section,
                "pageNo": page_no,
                "url": url,
                "ok": True,
                "httpStatus": result.statusCode,
                "itemCount": len(items),
                "oldestPublishedAt": oldest,
                "failureReason": None,
                "html": result.text,
            }
        )
        if not items:
            break

        for item in items:
            article_id = str(item["id"])
            if article_id in seen:
                continue
            seen.add(article_id)
            published_at = item["date"]
            if lower <= published_at <= upper:
                articles.append(
                    {
                        "category": section,
                        "id": article_id,
                        "date": published_at,
                        "label": extract_bracket_label(item["title"]),
                        "title": item["title"],
                        "url": f"https://www.mbn.co.kr/news/{section}/{article_id}",
                    }
                )
        if oldest is not None and oldest < lower:
            break
    else:
        raise RuntimeError(f"{section} reached max_pages={max_pages} before period lower bound")

    articles.sort(key=lambda row: (row["date"], row["id"]), reverse=True)
    return articles, pages, attempts

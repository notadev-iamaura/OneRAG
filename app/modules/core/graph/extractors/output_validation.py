"""Validate model-generated graph records before inserting them into a store."""

from __future__ import annotations

import json
import math
from collections.abc import Iterator
from typing import Any


def graph_rows(response: str) -> Iterator[dict[str, Any]]:
    """Read one JSON array, allowing prose or a Markdown fence around it."""
    start = response.find("[")
    if start < 0 or "{" in response[:start]:
        return
    rows, end = json.JSONDecoder().raw_decode(response, start)
    if not isinstance(rows, list) or any(ch in response[end:] for ch in "[]{}"):
        return
    for row in rows:
        if isinstance(row, dict):
            yield row


def label(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def properties(row: dict[str, Any]) -> dict[str, str | int | float | bool]:
    """Retain scalar attributes. Relation identifiers and offsets require local validation."""
    raw = row.get("properties")
    if not isinstance(raw, dict):
        return {}
    return {
        key: value for key, value in raw.items()
        if key != "relation_id" and not key.startswith("evidence_")
        and (isinstance(value, (str, int)) or (isinstance(value, float) and math.isfinite(value)))
    }


def relation_properties(row: dict[str, Any], text: str) -> dict[str, str | int | float | bool]:
    """Accept a verbatim quote at verified offsets, or locate it if unambiguous."""
    attrs = properties(row)
    fields: dict[str, Any] = {}
    for source in (row.get("properties"), row.get("evidence"), row):
        if isinstance(source, dict):
            fields.update(source)
    quote = fields.get("evidence_text")
    if not isinstance(quote, str) or not quote.strip() or len(quote) > 2000:
        return attrs
    start = fields.get("evidence_char_start")
    end = fields.get("evidence_char_end")
    if not (type(start) is int and type(end) is int and 0 <= start < end <= len(text)
            and text[start:end] == quote):
        start = text.find(quote)
        if start < 0 or text.find(quote, start + 1) >= 0:
            return attrs
        end = start + len(quote)
    attrs.update(evidence_text=quote, evidence_char_start=start, evidence_char_end=end)
    return attrs

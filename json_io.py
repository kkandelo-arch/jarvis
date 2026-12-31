"""Atomic, standards-compliant JSON persistence utilities for Jarvis.

- Sanitizes non-standard float values (NaN, Infinity, -Infinity) to None so
  browsers and strict JSON parsers never fail.
- Writes to a sibling temporary file and atomically replaces the target via
  os.replace(), preventing zero-byte or truncated files on crash.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any


def sanitize_json_value(value: Any) -> Any:
    """Recursively replace NaN/Infinity floats (and numpy/pandas scalars) with None."""
    if value is None or isinstance(value, (bool, str, int)):
        return value
    if isinstance(value, float):
        return None if (math.isnan(value) or math.isinf(value)) else value
    if isinstance(value, dict):
        return {k: sanitize_json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_json_value(v) for v in value]
    # Handle numpy/pandas scalar types safely without importing numpy/pandas
    item_method = getattr(value, "item", None)
    if callable(item_method):
        try:
            return sanitize_json_value(item_method())
        except Exception:
            pass
    return value


def atomic_write_json(
    path: str | os.PathLike[str],
    payload: Any,
    *,
    indent: int | None = 2,
    separators: tuple[str, str] | None = None,
    ensure_ascii: bool = False,
    newline: str | None = None,
) -> Path:
    """Atomically write strict RFC 8259 JSON (allow_nan=False) to *path*."""
    target = Path(path)
    if target.parent and str(target.parent) not in ("", "."):
        target.parent.mkdir(parents=True, exist_ok=True)
    clean = sanitize_json_value(payload)
    temp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    try:
        open_kwargs: dict[str, Any] = {"encoding": "utf-8"}
        if newline is not None:
            open_kwargs["newline"] = newline
        with open(temp, "w", **open_kwargs) as fh:
            dump_kwargs: dict[str, Any] = {
                "ensure_ascii": ensure_ascii,
                "allow_nan": False,
            }
            if indent is not None:
                dump_kwargs["indent"] = indent
            if separators is not None:
                dump_kwargs["separators"] = separators
            json.dump(clean, fh, **dump_kwargs)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temp, target)
    except Exception:
        try:
            if temp.exists():
                temp.unlink()
        except OSError:
            pass
        raise
    return target
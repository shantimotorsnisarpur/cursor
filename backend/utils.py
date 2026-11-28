from __future__ import annotations

from datetime import datetime
from typing import Any


def parse_aw_date_iso(value: Any) -> str | None:
    """Convert AutoWheel dd/MM/yyyy or dd-MM-yyyy string into ISO yyyy-MM-dd."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%y"):
        try:
            return datetime.strptime(s[:10], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def safe_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def safe_int(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def clean_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def full_bill_no(prefix: Any, number: Any) -> str:
    p = clean_str(prefix)
    n = clean_str(number)
    if p and n:
        if p.endswith("/") or p.endswith("-"):
            return f"{p}{n}"
        return f"{p} {n}"
    return n or p

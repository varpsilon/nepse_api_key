"""Extract JSON payloads embedded in ShareHub RSC (React Server Component) HTML."""
from __future__ import annotations

import json
import re


def _rsc_stream(html: str) -> str:
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', html, re.S)
    return "".join(json.loads('"' + c + '"') for c in chunks)


def _skip_string(stream: str, i: int) -> int:
    if i >= len(stream) or stream[i] != '"':
        return i
    esc = False
    j = i + 1
    while j < len(stream):
        ch = stream[j]
        if esc:
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == '"':
            return j + 1
        j += 1
    return j


def _match_bracket(stream: str, start: int) -> int:
    open_ch = stream[start]
    close_ch = "}" if open_ch == "{" else "]"
    depth = 0
    i = start
    while i < len(stream):
        ch = stream[i]
        if ch == '"':
            i = _skip_string(stream, i)
            continue
        if ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return -1


def extract_value(stream: str, key_path: list[str]):
    """Return the JSON value for the first occurrence of `"key":` in `stream`."""
    idx = stream.find('"' + key_path[0] + '":')
    if idx < 0:
        return None
    i = idx + len(key_path[0]) + 3
    while i < len(stream) and stream[i] in " \t\r\n":
        i += 1
    if not (stream[i] in "{["):
        # scalar value — read a short span and try json.loads
        j = i
        while j < len(stream) and stream[j] not in ",}]":
            j += 1
        try:
            return json.loads(stream[i:j])
        except Exception:
            return None
    end = _match_bracket(stream, i)
    if end < 0:
        return None
    try:
        return json.loads(stream[i:end])
    except Exception:
        return None


def extract_initial_data(html: str, marker: str = '"initialData":'):
    full = _rsc_stream(html)
    idx = full.find(marker)
    if idx < 0:
        return None
    j = full.find("{", idx)
    if j < 0:
        return None
    end = _match_bracket(full, j)
    if end < 0:
        return None
    try:
        return json.loads(full[j:end])
    except Exception:
        return None


def extract_company_payload(html: str) -> dict | None:
    """Return the {todaysPriceData, securityData, generalInfo, faqs, ...} payload."""
    full = _rsc_stream(html)
    idx = full.find('{"todaysPriceData":')
    if idx < 0:
        # tolerate some prefix noise
        idx = full.find('"todaysPriceData":')
        if idx < 0:
            return None
        idx = full.find("{", idx)
    end = _match_bracket(full, idx)
    if end < 0:
        return None
    try:
        return json.loads(full[idx:end])
    except Exception:
        return None


def extract_nested(value, dotted: str):
    """Fetch `value['key'][...]` generically."""
    parts = dotted.split(".")
    cur = value
    for p in parts:
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur

"""Cache-Control directive parsing, merging and freshness decisions.

The module treats one header field value as an ordered list of directives.
A directive is a name plus an optional raw value; quotes are part of the
value so callers can tell ``max-age=60`` from ``max-age="60"``.
"""

from __future__ import annotations

import re
from typing import Dict, List, Mapping, Optional

_HEADER = "cache-control"
_DIGITS_RE = re.compile(r"\A[0-9]+\Z")

_FLAG_DIRECTIVES = (
    "public",
    "private",
    "no-store",
    "no-cache",
    "must-revalidate",
    "proxy-revalidate",
)
_TTL_DIRECTIVES = ("max-age", "s-maxage")


def _split_directives(value: str) -> List[str]:
    """Split a field value on commas that are outside quoted strings."""
    chunks: List[str] = []
    current: List[str] = []
    in_quotes = False
    index = 0
    while index < len(value):
        char = value[index]
        if char == "\\" and in_quotes and index + 1 < len(value):
            current.append(char)
            current.append(value[index + 1])
            index += 2
            continue
        if char == '"':
            in_quotes = not in_quotes
            current.append(char)
            index += 1
            continue
        if char == "," and not in_quotes:
            chunk = "".join(current).strip()
            if chunk:
                chunks.append(chunk)
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    chunk = "".join(current).strip()
    if chunk:
        chunks.append(chunk)
    return chunks


def parse(value: Optional[str]) -> Dict[str, Optional[str]]:
    """Return the directives of one Cache-Control field value."""
    if value is None:
        return {}
    directives: Dict[str, Optional[str]] = {}
    for chunk in _split_directives(value):
        name, separated, raw = chunk.partition("=")
        name = name.strip().lower()
        if not name:
            continue
        if not separated:
            directives.setdefault(name, None)
            continue
        directives.setdefault(name, raw.strip())
    return directives


def _seconds(value: Optional[str]) -> Optional[int]:
    """Return the integer seconds of a delta-seconds value, or ``None``."""
    if value is None:
        return None
    text = value.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        text = text[1:-1]
    if not _DIGITS_RE.match(text):
        return None
    return int(text)


def _lifetime_text(entries: List[str]) -> Optional[str]:
    """Return the smallest numeric value among ``entries``, or ``None``."""
    numbers = [number for number in (_seconds(entry) for entry in entries) if number is not None]
    if not numbers:
        return None
    return str(min(numbers))


def _keep(collected: Dict[str, Optional[str]], name: str, value: Optional[str]) -> None:
    """Record one directive in the mapping."""
    if name not in collected:
        collected[name] = value


def merge(*values: Optional[str]) -> Dict[str, Optional[str]]:
    """Merge several Cache-Control field values into one directive mapping."""
    collected: Dict[str, Optional[str]] = {}
    ages: Dict[str, List[str]] = {name: [] for name in _TTL_DIRECTIVES}
    for value in values:
        for name, directive_value in parse(value).items():
            _keep(collected, name, directive_value)
            if name in ages and directive_value is not None:
                ages[name].append(directive_value)
    if "no-store" in collected:
        return {"no-store": None}
    if "private" in collected:
        collected.pop("public", None)
    for name, entries in ages.items():
        if entries:
            lifetime = _lifetime_text(entries)
            if lifetime is not None:
                collected[name] = lifetime
    return collected


def _directives(headers: Mapping[str, str]) -> Dict[str, Optional[str]]:
    value: Optional[str] = None
    for key, field_value in headers.items():
        if isinstance(key, str) and key.lower() == _HEADER:
            value = field_value
            break
    return parse(value)


def is_cacheable(headers: Mapping[str, str]) -> bool:
    """Return whether the response may be stored by any cache."""
    directives = _directives(headers)
    return "no-store" not in directives


def effective_ttl(headers: Mapping[str, str], shared: bool = False) -> int:
    """Return the freshness lifetime that applies to the given cache kind."""
    directives = _directives(headers)
    if "no-store" in directives:
        return 0
    if "no-cache" in directives:
        return 0
    if shared:
        value = _seconds(directives.get("s-maxage"))
        if value is not None:
            return value
    if "max-age" in directives:
        lifetime = _seconds(directives["max-age"])
        if lifetime is not None:
            return lifetime
    return 0


def _render(directives: Mapping[str, Optional[str]]) -> str:
    parts: List[str] = []
    for name, value in directives.items():
        if value is None:
            parts.append(name)
        else:
            parts.append(name + "=" + value)
    return ", ".join(parts)


def strip_private(headers: Mapping[str, str]) -> Dict[str, str]:
    """Return a copy of ``headers`` without the ``private`` directive."""
    result = dict(headers)
    for key in list(result):
        if not isinstance(key, str) or key.lower() != _HEADER:
            continue
        directives = parse(result[key])
        if "private" not in directives:
            continue
        directives.pop("private")
        result[key] = _render(directives)
    return result
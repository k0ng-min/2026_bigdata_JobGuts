"""Parse technology input while preserving multi-word canonical names."""
from __future__ import annotations

import re
from collections.abc import Iterable


def parse_techs(raw: str, known_names: Iterable[str] = ()) -> list[str]:
    """Preserve explicit items; split legacy whitespace input only when known.

    Commas/newlines are the documented separators.  For backward compatibility,
    a whitespace-only input is greedily segmented using known dictionary names.
    Unknown multi-word names are kept intact for dictionary feedback.  Explicit
    comma/newline items are never guessed into multiple whitespace-separated items.
    """
    known = {str(name).strip().casefold() for name in known_names if str(name).strip()}

    explicit = bool(re.search(r"[,\r\n]", raw))

    def split_chunk(chunk: str) -> list[str]:
        chunk = chunk.strip()
        if not chunk:
            return []
        if chunk.casefold() in known:
            return [chunk]
        # Only split slash shorthand if every component is a known name.
        if "/" in chunk and chunk.casefold() not in known:
            sections = [part.strip() for part in chunk.split("/")]
            if all(part.casefold() in known for part in sections):
                return sections
            return [chunk]
        if explicit:
            return [chunk]
        words = chunk.split()
        if len(words) < 2:
            return words
        out, i = [], 0
        while i < len(words):
            for end in range(len(words), i, -1):
                candidate = " ".join(words[i:end])
                if candidate.casefold() in known:
                    out.append(candidate)
                    i = end
                    break
            else:
                return [chunk]
        return out

    return [part for chunk in re.split(r"[,\r\n]+", raw) for part in split_chunk(chunk)]

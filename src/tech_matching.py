"""Safe, shared text matching rules for technology names."""
from __future__ import annotations

import re


_PROTECTED_SUFFIXES = {
    "java": r"[\s-]*script(?![A-Za-z0-9])",
    "react": r"[\s-]*native(?![A-Za-z0-9])",
    "spring": r"[\s-]*boot(?![A-Za-z0-9])",
}
_CASE_SENSITIVE_SHORT_NAMES = {"r"}


def text_pattern(name: str) -> re.Pattern:
    """Compile a literal technology-name matcher with conservative boundaries.

    User/data values are escaped before compilation.  Case-insensitive matching
    is retained except for the traditionally case-sensitive one-letter C and R.
    Ambiguous words such as Go need contextual review; capitalization cannot
    establish whether a word denotes a programming language.
    """
    term = str(name).strip()
    if not term:
        raise ValueError("technology name must not be empty")
    low = term.lower()
    escaped = re.escape(term)
    flags = 0 if low in _CASE_SENSITIVE_SHORT_NAMES else re.IGNORECASE

    if low == "c":
        return re.compile(r"(?<![A-Za-z0-9])C(?![A-Za-z0-9+#])")

    suffix = _PROTECTED_SUFFIXES.get(low)
    protected = f"(?!{suffix})" if suffix else ""
    # Apply boundaries even to punctuation-heavy names (.NET, C++, C#).
    # Hyphens commonly delimit stack lists (Java-Spring), so do not reject
    # every hyphenated mention.  Exclude the explicit adjectival '-like' case.
    return re.compile(r"(?<![A-Za-z0-9_+#.])" + escaped + protected
                      + r"(?![A-Za-z0-9_+#]|-like\b)", flags)

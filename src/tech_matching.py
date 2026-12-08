"""Safe, shared text matching rules for technology names."""
from __future__ import annotations

import re


_PROTECTED_SUFFIXES = {
    "자바": r"\s*스크립트",
    "스프링": r"\s*부트",
    "리액트": r"\s*네이티브",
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


# jobkorea의 raw_text는 페이지 전체를 긁은 것이라 하단에 다른 회사 추천공고·태그
# 내비게이션이 붙어 있다(예: 추천공고의 '경력10년↑', 태그 목록의 '데이터사이언티스트').
# 직무·경력 신호 추출에는 이 boilerplate 이후를 제거한 텍스트를 사용한다.
# (저장 결과의 raw_text는 원본 그대로 보존한다.)
BODY_TRUNCATE_MARKERS = ["관련 태그", "본 채용정보는", "무단전재"]


def posting_body(raw_text: str) -> str:
    text = raw_text or ""
    cut = len(text)
    for marker in BODY_TRUNCATE_MARKERS:
        i = text.find(marker)
        if i != -1:
            cut = min(cut, i)
    return text[:cut]

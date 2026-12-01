"""
원래 함께 쓰는 기술 묶음 판정 (src/bundles.py)
=============================================
정의: 기술 A, B에 대해 'A → B'와 'B → A' 규칙이 모두 있고, 두 방향의 Interest가 모두
기준값(기본 0.3) 이상이면 A–B를 '원래 함께 쓰는 묶음'으로 본다.
  예) HTML–CSS, Prometheus–Grafana, Confluence–Jira

한쪽 방향만 강한 관계(예: Java → Spring Boot는 Interest 0.21, 반대도 기준 미만)는 묶음이 아니다.
사람이 만든 사전 없이 데이터만으로 정하므로 기준값에 따라 묶음 수가 달라진다
(0.3 → 17쌍, 0.4 → 5쌍, 0.5 → 3쌍, exp8_bundles.csv).

쓰임
  - 추천 표·에이전트: 추천 기술이 보유 기술과 묶음이면 표시(새로운 발견이 아니라 원래 같이 쓰는 도구)
  - exp8: Interest 상위 규칙 중 묶음 관계가 차지하는 비율
"""
from __future__ import annotations

BUNDLE_THRESHOLD = 0.3


def mutual_pairs(rules: list[dict], threshold: float = BUNDLE_THRESHOLD) -> set[frozenset]:
    """조건 1개·결과 1개 규칙에서 양방향 Interest가 모두 threshold 이상인 기술 쌍."""
    interest = {(r["antecedent"][0], r["consequent"][0]): r["interest"]
                for r in rules if len(r["antecedent"]) == 1 and len(r["consequent"]) == 1}
    return {frozenset((a, b)) for (a, b), v in interest.items()
            if a < b and v >= threshold and interest.get((b, a), float("-inf")) >= threshold}


def bundle_partners(tech: str, owned, pairs: set[frozenset]) -> list[str]:
    """보유 기술 중 tech와 묶음인 기술(정렬)."""
    return sorted(o for o in owned if frozenset((o, tech)) in pairs)


def rule_in_bundle(rule: dict, pairs: set[frozenset]) -> bool:
    """규칙의 결과 기술이 조건 기술 중 하나와 묶음이면 True(결과 1개 규칙 기준)."""
    if len(rule["consequent"]) != 1:
        return False
    c = rule["consequent"][0]
    return any(frozenset((a, c)) in pairs for a in rule["antecedent"])

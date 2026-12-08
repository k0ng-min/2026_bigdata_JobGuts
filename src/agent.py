"""
JOBGUTS 3단계 — Upstage Solar 에이전트 (src/agent.py)
=====================================================
1·2단계 산출물을 연결해 사용자의 보유 기술·직무·경력 조건에 맞는 연관 기술을
추천하는 Function Calling 에이전트.

  도구 1  lookup_tech_dict        : 기술 사전 조회(표준명 변환, 모호하면 확인 요청)
  도구 2  search_association_rules: rules.json 에서 연관규칙 조회(Support/Conf/Interest)
  도구 3  get_posting_evidence    : 실제 채용공고 원문 근거 문장 추출
  도구 4  verify_and_filter_results: 보유 기술 제외 + 근거 부족 표시/조건 변경 명시

원칙
  * 모든 통계 수치는 파이썬 도구가 계산한 값만 사용한다(Solar는 수치를 만들지 않는다).
  * 결과는 '공고 내 동시 언급 통계'이며 학습 선후관계나 취업 성공을 의미하지 않는다.

환경 변수: UPSTAGE_API_KEY (.env 는 프로젝트 루트와 src/ 양쪽 모두 확인한다)
"""
from __future__ import annotations

import difflib
import json
import os
import re
import sys
from tech_matching import posting_body
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parents[1]
DICT_PATH = BASE_DIR / "data" / "tech_dictionary.json"
RULES_PATH = BASE_DIR / "data" / "results" / "rules.json"
CLEANED_PATH = BASE_DIR / "data" / "processed" / "cleaned_jobs.parquet"

UPSTAGE_BASE_URL = "https://api.upstage.ai/v1"
DEFAULT_MODEL = "solar-pro4"   # 실제 호출로 검증한 모델(data/results/agent_runs.jsonl)

JOB_GROUPS = ["Backend", "Frontend", "Fullstack", "Data/AI"]
CAREER_GROUPS = ["신입/경력무관", "경력(최소1~3년)", "경력(3년+)"]
CAREER_CODE = {"ENTRY": "신입/경력무관", "EXP13": "경력(최소1~3년)", "EXP3P": "경력(3년+)"}
MIN_EVIDENCE_POSTINGS = 10   # '근거 충분' 판단 기준(공고 수)
MAX_EVIDENCE_EXCERPTS = 10   # 도구 3이 한 번에 발췌할 수 있는 근거 공고 상한


class AgentError(RuntimeError):
    """설정 오류(API 키 누락 등)처럼 사용자 안내가 필요한 예외."""


# ================================================================ 환경 설정
def load_api_key() -> str | None:
    """루트 .env 와 src/.env 를 모두 확인해 UPSTAGE_API_KEY 를 읽는다(루트 우선)."""
    load_dotenv(BASE_DIR / ".env")                  # 루트 우선
    load_dotenv(BASE_DIR / "src" / ".env", override=False)  # 없으면 src/.env 도 확인
    key = os.environ.get("UPSTAGE_API_KEY", "").strip()
    return key or None


def resolve_model() -> str:
    """UPSTAGE_MODEL 을 .env 를 읽은 뒤에 확인한다(셸 환경 변수 > .env > DEFAULT_MODEL).

    모듈을 불러올 때 값을 고정하면 .env 를 읽기 전이라 설정이 무시되므로, 에이전트를 만들 때 읽는다.
    """
    load_dotenv(BASE_DIR / ".env")
    load_dotenv(BASE_DIR / "src" / ".env", override=False)
    return os.environ.get("UPSTAGE_MODEL", "").strip() or DEFAULT_MODEL


# ================================================================ 데이터 백엔드
_BACKEND: dict = {}


def _variant_key(name: str) -> str:
    return re.sub(r"[.\s\-_/]", "", name).lower()


def get_backend() -> dict:
    """기술 사전 + 연관규칙 + 정제 공고를 지연 로딩해 공유한다(한 번만 로드)."""
    if _BACKEND:
        return _BACKEND

    import pandas as pd
    from bundles import mutual_pairs
    from normalize import apply_mapping

    with open(DICT_PATH, encoding="utf-8") as f:
        dictionary = json.load(f)
    with open(RULES_PATH, encoding="utf-8") as f:
        rules_db = json.load(f)
    df = pd.read_parquet(CLEANED_PATH)

    mapping = dictionary["resolved_mapping"]
    backend = {
        "aliases": dictionary["aliases"],                      # 소문자 별칭 -> 기준명
        "mapping": mapping,                                    # 원본 표기 -> 기준명
        "context_verified": dictionary.get("context_verified", {}),
        "protected": dictionary.get("protected_separations", []),
        "rules_db": rules_db,
        "df": df,
        # 공고별 정규화 기술 집합(증거 검색용, 분석 대상만)
        "posting_techs": [
            set(apply_mapping(t, mapping)) if jg in JOB_GROUPS else None
            for t, jg in zip(df["techs"], df["job_group"])
        ],
        "canonical_universe": set(dictionary["aliases"].values()) | set(
            v for v in mapping.values()),
        # 원래 함께 쓰는 묶음(양방향 Interest ≥ 0.3, 전체 정규화 후 규칙 기준) — src/bundles.py
        "bundle_pairs": mutual_pairs(rules_db["overall_after"]["rules"]),
    }
    _BACKEND.update(backend)
    return _BACKEND


# ================================================================ 도구 1: 기술 사전 조회
def _resolve_one(tech: str) -> dict:
    """표기 하나를 기준명으로 변환. 모호하면 확인 질문 정보를 반환한다."""
    b = get_backend()
    t = tech.strip()
    if not t:
        return {"input": tech, "status": "empty"}
    if t in b["mapping"]:
        return {"input": t, "canonical": b["mapping"][t], "status": "ok"}
    low = t.lower()
    if low in b["aliases"]:
        return {"input": t, "canonical": b["aliases"][low], "status": "ok"}
    if low in b["context_verified"]:
        cand = b["context_verified"][low]
        return {"input": t, "status": "ambiguous",
                "candidates": [cand],
                "question": (f"'{t}'는 약어입니다. '{cand}'(으)로 해석할까요? "
                             f"다른 기술을 뜻한다면 정확한 이름을 알려주세요.")}
    # 유사 표기 제안
    known = list(b["aliases"].keys()) + sorted(b["canonical_universe"])
    suggestions = difflib.get_close_matches(low, known, n=3, cutoff=0.75)
    if len(suggestions) == 1 and suggestions[0] in b["aliases"]:
        return {"input": t, "status": "ok", "canonical": b["aliases"][suggestions[0]],
                "note": f"'{t}'를 '{suggestions[0]}' 표기로 인식했습니다."}
    return {"input": t, "status": "not_found",
            "suggestions": [b["aliases"].get(s, s) for s in suggestions],
            "question": (f"'{t}'을(를) 기술 사전에서 찾을 수 없습니다."
                         + (f" 이 중 하나인가요: {', '.join(suggestions)}?" if suggestions else ""))}


def lookup_tech_dict(techs: list[str]) -> dict:
    """도구 1: 사용자 입력 기술을 기술 사전에서 조회해 표준 기술명으로 변환한다."""
    results = [_resolve_one(t) for t in techs]
    resolved = [r["canonical"] for r in results if r.get("status") == "ok"]
    ambiguous = [r for r in results if r.get("status") in ("ambiguous", "not_found")]
    return {
        "resolved_techs": sorted(set(resolved)),
        "details": results,
        "needs_user_confirmation": ambiguous,
        "note": ("Java/JavaScript, React/React Native, Spring/Spring Boot 처럼 "
                 "구분되는 기술은 별개로 유지된다."),
    }


# ================================================================ 도구 2: 연관규칙 조회
def _rule_pool(job_group: str | None, career_group: str | None) -> tuple[str, list[dict], dict]:
    """직무 > 경력 > 전체 순으로 가장 구체적인 규칙 풀을 고른다."""
    b = get_backend()
    by_group = b["rules_db"]["by_group"]
    if job_group:
        key = f"직무/{job_group}"
        if key in by_group:
            return key, by_group[key]["rules"], by_group[key]
    if career_group:
        key = f"경력/{career_group}"
        if key in by_group:
            return key, by_group[key]["rules"], by_group[key]
    pool = b["rules_db"]["overall_after"]
    return "전체(정규화 후)", pool["rules"], pool


def _collect_recommendations(rules: list[dict], owned: set[str]) -> list[dict]:
    from bundles import bundle_partners
    pairs = get_backend()["bundle_pairs"]
    """보유 기술을 조건으로 하는 규칙에서 추천 후보를 고른다.

    - 결과 기술이 1개인 규칙만 쓴다(추천 단위는 기술 하나. 결과가 2개인 규칙을 기술별로
      펼치면 같은 기술이 여러 번 나오고, Interest도 두 기술 묶음 기준이라 맞지 않음).
    - 조건 기술이 모두 보유 기술인 규칙만 쓴다. 예를 들어 Java만 가진 사용자에게
      'CSS+Java → HTML'은 쓰지 않는다(그 수치는 CSS와 Java를 둘 다 요구하는 공고 기준이라
      이 사용자에게 맞는 근거가 아님). 가린 기술 맞히기 실험에서 일부 일치 규칙을 넣어도
      적중률 차이는 거의 없었다(hit@10 0.522 vs 0.526).
    - Interest <= 0 인 규칙은 제외한다(결과 기술이 원래 흔해서 생긴 규칙, 예: Java → Python).
    - 기술마다 (Interest, 지지도)가 가장 큰 규칙 하나를 대표로 쓰고, 같은 순서로 정렬한다.
    """
    cands: dict[str, dict] = {}
    for rule in rules:
        if len(rule["consequent"]) != 1:
            continue
        ante, tech = set(rule["antecedent"]), rule["consequent"][0]
        if not ante <= owned or tech in owned:
            continue
        if rule["interest"] <= 0:
            continue
        cur = cands.get(tech)
        if cur is None or (rule["interest"], rule["support_count"]) > (
                cur["interest"], cur["support_count"]):
            cands[tech] = rule
    ranked = sorted(cands.values(), key=lambda r: (-r["interest"], -r["support_count"]))
    return [{
        "tech": r["consequent"][0], "rule": f"{'+'.join(r['antecedent'])} → {r['consequent'][0]}",
        "antecedent": r["antecedent"],
        "support_count": r["support_count"], "support_ratio": r["support_ratio"],
        "confidence": r["confidence"], "consequent_base_rate": r["consequent_base_rate"],
        "interest": r["interest"], "lift": r.get("lift"),
        "bundle_with": bundle_partners(r["consequent"][0], owned, pairs),
    } for r in ranked]


def _rule_scope_note(scope: str, job_group: str | None, career_group: str | None) -> str | None:
    """요청한 직무·경력 조건 중 연관규칙 계산에 쓰이지 않은 조건이 있으면 그 사실을 알린다.

    규칙은 직무별·경력별로만 만들었고(직무×경력 조합은 표본이 작아 만들지 않음), 직무가 있으면
    직무 규칙을 쓴다. 이때 경력 조건은 근거 공고 조회와 검증에만 적용된다.
    """
    unapplied = []
    if job_group and scope != f"직무/{job_group}":
        unapplied.append(f"직무={job_group}")
    if career_group and scope != f"경력/{career_group}":
        unapplied.append(f"경력={career_group}")
    if not unapplied:
        return None
    return (f"연관규칙 수치는 '{scope}' 공고 기준이다. 요청 조건 중 {', '.join(unapplied)} 은(는) "
            "규칙 계산에는 적용되지 않았고 근거 공고 조회·검증에만 적용된다"
            "(직무×경력 조합별 규칙은 표본이 작아 만들지 않음).")


def search_association_rules(techs: list[str], job_group: str | None = None,
                             career_group: str | None = None, max_results: int | None = 10) -> dict:
    """도구 2: 보유 기술을 조건부로 하는 연관규칙을 조회한다.

    consequent 는 보유 밖인 규칙 중
    조건 기술이 모두 보유 기술이고 Interest > 0 인 규칙만 (Interest, 지지도) 순으로 상위를 반환한다.
    집단 내 규칙이 부족하면 전체 규칙으로 확대한 사실을 명시한다(조건 변경).
    """
    lookup = lookup_tech_dict(techs)
    owned = set(lookup["resolved_techs"])
    if not owned:
        return {"error": "인식된 보유 기술이 없습니다. lookup_tech_dict 결과를 확인하세요.",
                "lookup": lookup}

    scope, rules, meta = _rule_pool(job_group, career_group)
    recs = _collect_recommendations(rules, owned)[:max_results]

    condition_note = None
    if not recs and scope != "전체(정규화 후)":
        scope, rules, meta = _rule_pool(None, None)
        recs = _collect_recommendations(rules, owned)[:max_results]
        condition_note = ("요청 집단에서 조건을 만족하는 규칙이 부족해 "
                          "전체 공고 집합으로 범위를 확대했습니다(조건 변경 명시).")

    return {
        "scope": scope, "n_baskets_in_scope": meta["n_baskets"],
        "owned_techs_used": sorted(owned),
        "recommendations": recs, "condition_note": condition_note,
        "rule_scope_note": _rule_scope_note(scope, job_group, career_group),
        "unresolved_inputs": lookup["needs_user_confirmation"],
        "metric_definition": {
            "support_count/ratio": "기술 조합이 등장한 공고 수 / 전체 공고 중 비율",
            "confidence": "조건 기술을 포함한 공고 중 결과 기술도 포함한 비율",
            "interest": "confidence - 결과 기술의 기본 등장 비율",
            "lift": "향상도 = confidence / 결과 기술의 기본 등장 비율 "
                    "(1.0 초과면 우연보다 함께 요구되는 양의 연관관계)",
            "bundle_with": "추천 기술과 '원래 함께 쓰는 묶음'인 보유 기술(양방향 Interest 0.3 이상). "
                           "비어 있지 않으면 새로운 발견이 아니라 원래 같이 쓰는 도구라는 뜻",
        },
    }


# ================================================================ 도구 3: 공고 원문 근거
_SPELLINGS_CACHE: dict[int, dict[str, list[str]]] = {}


def _tech_spellings(name: str) -> list[str]:
    """기준명과 기술 사전에 있는 다른 표기(예: NestJS -> Nest.js, nestjs)를 긴 것부터 돌려준다.

    본문에는 기준명 대신 다른 표기가 적힌 공고가 많다(예: Node.js+NestJS 공고 중 약 절반이
    'Nest.js'). 다른 기술의 기준명과 같은 표기와 한 글자 표기는 오탐을 막기 위해 제외한다.
    """
    b = get_backend()
    cache = _SPELLINGS_CACHE.get(id(b))
    if cache is None:
        canon = b["canonical_universe"]
        cache = {}
        for spelling, target in list(b["aliases"].items()) + list(b["mapping"].items()):
            s = str(spelling).strip()
            if len(s) < 2 or (s in canon and s != target):
                continue
            cache.setdefault(target, set()).add(s)
        cache = {k: sorted(v, key=len, reverse=True) for k, v in cache.items()}
        _SPELLINGS_CACHE.clear()
        _SPELLINGS_CACHE[id(b)] = cache
    seen, out = set(), []
    for s in [name] + cache.get(name, []):
        if s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out


def _longer_other_spellings(name: str, spelling: str) -> list[str]:
    """spelling 으로 시작하는 다른 기술의 표기(예: 자바 -> 자바스크립트, 스프링 -> 스프링부트)."""
    _tech_spellings(name)  # 캐시 준비
    cache = next(iter(_SPELLINGS_CACHE.values()))
    key = ("__longer__", name, spelling)
    if key not in cache:
        low = spelling.lower()
        cache[key] = [s for tech, spells in cache.items() if isinstance(tech, str) and tech != name
                      for s in [tech] + spells if len(s) > len(low) and s.lower().startswith(low)]
    return cache[key]


def _find_tech(text: str, name: str):
    """본문에서 기술(기준명 또는 사전의 다른 표기)이 처음 나오는 위치. 없으면 None."""
    from tech_matching import text_pattern

    lower_text = text.lower()
    for spelling in _tech_spellings(name):
        if spelling.lower() not in lower_text:
            continue
        longer = [s.lower() for s in _longer_other_spellings(name, spelling)]
        for m in text_pattern(spelling).finditer(text):
            tail = text[m.start():].lower()
            if not any(tail.startswith(s) for s in longer):
                return m
    return None


def _evidence_sentence(text: str, techs: list[str]) -> str:
    from tech_matching import text_pattern

    pos = []
    for name in sorted(techs, key=len, reverse=True):
        # Use the same boundary-aware matcher used when validating technology
        # labels.  A plain substring search would treat "Java" in
        # "JavaScript" as evidence for Java.  The dictionary's other spellings
        # (Nest.js for NestJS) count as the same technology.
        match = _find_tech(text, name)
        if not match:
            return ""  # Every requested technology must have textual evidence.
        pos.append((match.start(), match.end()))
    if not pos:
        return ""
    s, e = max(0, min(p[0] for p in pos) - 30), min(len(text), max(p[1] for p in pos) + 50)
    return re.sub(r"\s+", " ", text[s:e]).strip()


def _scope_mask(job_group: str | None, career_group: str | None) -> list[bool]:
    """직무·경력 조건에 맞는 분석 대상 공고 마스크(둘 다 없으면 분석 대상 전체)."""
    b = get_backend()
    df = b["df"]
    mask = df["job_group"].isin(JOB_GROUPS)
    if job_group:
        mask &= df["job_group"] == job_group
    if career_group:
        mask &= df["career_group_kr"] == career_group
    return mask.tolist()


def get_posting_evidence(techs: list[str], job_group: str | None = None,
                         career_group: str | None = None,
                         max_results: int | None = 3) -> dict:
    """도구 3: 기술 조합이 실제로 함께 등장한 공고의 회사·직무명·본문 근거 문장.

    발췌 건수를 명시한 경우 1 ~ MAX_EVIDENCE_EXCERPTS(10) 건으로 제한하고(초과 요청은
    잘린다), max_results=None 이면 매칭된 전체 공고의 근거를 반환한다(웹 새로고침용 풀).
    """
    if max_results is not None:
        max_results = max(1, min(int(max_results), MAX_EVIDENCE_EXCERPTS))
    b = get_backend()
    lookup = lookup_tech_dict(techs)
    need = set(lookup["resolved_techs"])
    if not need or lookup["needs_user_confirmation"]:
        return {"error": "요청 기술 전체를 확인할 수 없습니다. 기술명을 확인하세요.", "lookup": lookup}
    mask = _scope_mask(job_group, career_group)

    matched, evidence = 0, []
    for i, (in_scope, body) in enumerate(zip(mask, b["df"]["raw_text"])):
        if not in_scope:
            continue
        snippet = _evidence_sentence(posting_body(body), sorted(need))
        if not snippet:
            continue
        matched += 1
        if max_results is None or len(evidence) < max_results:
            row = b["df"].iloc[i]
            evidence.append({
                "company": row["company"], "title": row["title"],
                "job_group": row["job_group"], "career": row["career_group_kr"],
                "posting_id": f"{row['source']}:{row['job_id']}",
                "evidence_sentence": snippet,
            })
    return {
        "techs_searched": sorted(need), "scope_filters": {
            "job_group": job_group, "career_group": career_group},
        "matched_postings": matched, "evidence": evidence,
        "note": "근거 문장은 공고 본문(raw_text)에서 요청 기술이 경계까지 일치한 부분만 발췌한 것이다.",
    }


# ================================================================ 도구 4: 검증·필터
def verify_and_filter_results(recommended_techs: list[str], owned_techs: list[str],
                              job_group: str | None = None,
                              career_group: str | None = None, *,
                              recommendations: list[dict] | None = None) -> dict:
    """도구 4: 보유 기술 제외 + 근거 공고 수 확인(부족하면 자료 부족/조건 변경 명시)."""
    owned = set(lookup_tech_dict(owned_techs)["resolved_techs"])
    if recommendations is None:
        rules = search_association_rules(owned_techs, job_group, career_group, max_results=None)
        recommendations = rules.get("recommendations", [])
    combos = {r["tech"]: [*r["antecedent"], r["tech"]] for r in recommendations
              if r["antecedent"] and owned.issuperset(r["antecedent"])}

    kept, removed, insufficient = [], [], []
    for tech in recommended_techs:
        canon = _resolve_one(tech).get("canonical", tech)
        if canon in owned:
            removed.append(canon)
            continue
        combo = combos.get(canon, [])
        postings = (get_posting_evidence(combo, job_group, career_group, max_results=1)
                    .get("matched_postings", 0) if combo else 0)
        item = {"tech": canon, "evidence_techs": combo, "evidence_postings": postings}
        if not combo:
            item["status"] = "추천 규칙 없음(보유 기술에서 이 기술로 이어지는 연관규칙이 없어 근거를 셀 수 없음)"
            insufficient.append(item)
        elif postings < MIN_EVIDENCE_POSTINGS:
            item["status"] = f"자료 부족(조건 내 근거 공고 {postings}건 < {MIN_EVIDENCE_POSTINGS}건)"
            insufficient.append(item)
        else:
            item["status"] = "근거 충분"
            kept.append(item)

    # 근거 부족이 과반이면 조건을 한 단계 넓혀 다시 조회하도록 제안(에이전트가 판단해 재호출)
    suggested_retry = None
    if (job_group or career_group) and len(insufficient) > len(kept):
        suggested_retry = ({"job_group": job_group, "career_group": None} if career_group and job_group
                           else {"job_group": None, "career_group": None})
    note = None
    if not kept and suggested_retry:
        wide_counts = {item["tech"]: get_posting_evidence(item["evidence_techs"], **suggested_retry, max_results=1)
                       .get("matched_postings", 0) for item in insufficient}
        note = ("선택 집단에서 근거가 부족합니다. 직무·경력 조건을 넓히면 "
                + ", ".join(f"{k} {v}건" for k, v in wide_counts.items())
                + " 의 근거 공고를 확보할 수 있습니다(조건 변경 명시).")
    return {"owned_techs": sorted(owned), "removed_as_owned": sorted(set(removed)),
            "kept": kept, "insufficient": insufficient, "relaxation_note": note,
            "suggested_retry": suggested_retry,
            "min_evidence_postings": MIN_EVIDENCE_POSTINGS}


# ================================================================ 보유 기술 매칭 공고 검색(웹 전용)
def search_postings_by_techs(techs: list[str], job_group: str | None = None,
                             career_group: str | None = None,
                             max_results: int | None = 10) -> dict:
    """보유 기술(표준명)을 요구하는 채용공고 검색. 웹 '매칭 채용공고' 섹션용.

    직무·경력 필터를 적용해 입력 기술과 1개라도 겹치는 공고를 찾는다.
    입력 기술을 모두 포함한 공고(전체 일치)를 우선하고, 나머지는 겹치는 기술
    수 내림차순(일부 일치)으로 함께 반환한다.
    max_results=None 이면 매칭된 전체 공고를 반환한다(웹 새로고침 무작위 추출용 풀).
    """
    if max_results is not None:
        max_results = max(1, min(int(max_results), 200))
    b = get_backend()
    lookup = lookup_tech_dict(techs)
    owned = set(lookup["resolved_techs"])
    if not owned:
        return {"error": "인식된 기술이 없습니다.", "lookup": lookup}
    mask = _scope_mask(job_group, career_group)

    all_rows: list[tuple[int, set[str]]] = []
    partial_rows: list[tuple[int, set[str]]] = []
    total = 0
    for i, techs_set in enumerate(b["posting_techs"]):
        if not mask[i] or techs_set is None:
            continue
        overlap = owned & techs_set
        if not overlap:
            continue
        total += 1
        (all_rows if len(overlap) == len(owned) else partial_rows).append((i, overlap))
    partial_rows.sort(key=lambda p: -len(p[1]))

    def to_record(i: int, overlap: set[str]) -> dict:
        row = b["df"].iloc[i]
        return {
            "company": row["company"], "title": row["title"],
            "posting_id": f"{row['source']}:{row['job_id']}",
            "job_group": row["job_group"], "career": row["career_group_kr"],
            "matched_techs": sorted(overlap), "n_matched": len(overlap),
            "required_techs": sorted(b["posting_techs"][i]),
            "text_snippet": _evidence_sentence(row["raw_text"], sorted(overlap)),
        }

    selected = [to_record(i, ov) for i, ov in (all_rows + partial_rows)]
    if max_results is not None:
        selected = selected[:max_results]
    return {
        "techs_searched": sorted(owned),
        "filters": {"job_group": job_group, "career_group": career_group},
        "matched_postings_total": total,
        "all_match_count": len(all_rows),
        "partial_match_count": len(partial_rows),
        "postings": selected,
    }


# ================================================================ 에이전트(OpenAI 호환 FC)
TOOL_SPECS = [
    {"type": "function", "function": {
        "name": "lookup_tech_dict",
        "description": "사용자 입력 기술을 JOBGUTS 기술 사전에서 조회해 표준 기술명으로 변환한다. "
                       "별칭이 모호하거나 사전에 없으면 확인 질문 정보를 반환한다.",
        "parameters": {"type": "object", "properties": {
            "techs": {"type": "array", "items": {"type": "string"},
                      "description": "사용자가 입력한 기술명 목록"}},
            "required": ["techs"]}}},
    {"type": "function", "function": {
        "name": "search_association_rules",
        "description": "2단계에서 계산한 연관규칙(rules.json)에서 보유 기술을 조건부로 하는 "
                       "규칙을 Interest(> 0) 순으로 조회한다. Support(공고 수·비율), Confidence, Interest, Lift(향상도)를 반환한다.",
        "parameters": {"type": "object", "properties": {
            "techs": {"type": "array", "items": {"type": "string"}, "description": "표준 기술명 목록"},
            "job_group": {"type": "string", "enum": JOB_GROUPS, "description": "관심 직무(선택)"},
            "career_group": {"type": "string", "enum": CAREER_GROUPS, "description": "경력 구분(선택)"},
            "max_results": {"type": "integer", "description": "반환할 규칙 수(기본 10)"}},
            "required": ["techs"]}}},
    {"type": "function", "function": {
        "name": "get_posting_evidence",
        "description": "기술 조합이 실제로 함께 등장한 채용공고의 회사명·직무명·본문 근거 문장을 추출한다.",
        "parameters": {"type": "object", "properties": {
            "techs": {"type": "array", "items": {"type": "string"}, "description": "함께 등장을 확인할 기술 목록"},
            "job_group": {"type": "string", "enum": JOB_GROUPS, "description": "직무 필터(선택)"},
            "career_group": {"type": "string", "enum": CAREER_GROUPS, "description": "경력 필터(선택)"},
            "max_results": {"type": "integer", "description": "발췌 건수(1~10, 기본 3)"}},
            "required": ["techs"]}}},
    {"type": "function", "function": {
        "name": "verify_and_filter_results",
        "description": "추천 기술 중 사용자가 이미 보유한 기술을 제외하고, 근거 공고 수가 부족한 "
                       "항목을 표시한다. 조건 완화 필요 시 안내 문구를 반환한다.",
        "parameters": {"type": "object", "properties": {
            "recommended_techs": {"type": "array", "items": {"type": "string"}, "description": "검증할 추천 기술"},
            "owned_techs": {"type": "array", "items": {"type": "string"}, "description": "사용자 보유 기술"},
            "job_group": {"type": "string", "enum": JOB_GROUPS, "description": "직무 필터(선택)"},
            "career_group": {"type": "string", "enum": CAREER_GROUPS, "description": "경력 필터(선택)"}},
            "required": ["recommended_techs", "owned_techs"]}}},
]

TOOL_FUNCTIONS = {
    "lookup_tech_dict": lookup_tech_dict,
    "search_association_rules": search_association_rules,
    "get_posting_evidence": get_posting_evidence,
    "verify_and_filter_results": verify_and_filter_results,
}

SYSTEM_PROMPT = """당신은 국내 IT 채용공고 기술 조합 분석 프로젝트(JOBGUTS)의 추천 비서다.
사용자의 보유 기술·관심 직무·경력 조건에서 추가로 살펴볼 기술을 연관규칙과 실제 공고 근거와 함께 안내한다.

[작업 절차]
1. lookup_tech_dict 으로 사용자 기술을 표준명으로 변환한다. 별칭이 모호하거나(예: 'TS', 'RN') 사전에 없으면
   확인 질문을 사용자에게 먼저 던지고 답을 기다린다. Java/JavaScript, React/React Native,
   Spring/Spring Boot 는 서로 다른 기술이므로 절대 섞지 않는다.
2. search_association_rules 로 직무·경력 조건에 맞는 규칙을 조회한다.
3. 대표 추천 기술 2~3개에 대해 get_posting_evidence 로 실제 공고 근거를 확인한다.
4. verify_and_filter_results 로 보유 기술을 제외하고 근거 부족 항목을 걸러낸 뒤 최종 답을 만든다.
5. verify_and_filter_results 결과에 suggested_retry 가 있으면(근거 부족이 과반), 그 조건으로
   search_association_rules 와 verify_and_filter_results 를 한 번씩 더 호출해 결과를 보강하고,
   조건을 넓혔다는 사실을 답변에 밝힌다. 재조회는 한 번만 한다.
6. [이전 대화 기억]이 주어지면 참고한다. 사용자가 이전 확인 질문에 답한 내용(예: TS → TypeScript)을
   반영하고, 이전에 이미 추천한 기술을 다시 추천할 때는 그 사실을 밝힌다.

[엄수 규칙]
- 모든 수치(Support 건수·비율, Confidence, Interest, 근거 공고 수)는 도구가 반환한 값만 그대로 인용한다.
  절대 수치를 추측하거나 만들지 않는다. 도구 결과에 없는 통계는 말하지 않는다.
- 이미 보유한 기술은 추천 목록에서 제외하고, 근거 공고 수가 기준 미만이면 '자료 부족'으로 표시한다.
- 조건을 확대해 결과를 냈다면 반드시 그 사실을 명시한다.
- search_association_rules 결과에 rule_scope_note 가 있으면 연관규칙이 어느 공고 범위에서 계산됐는지
  그 내용대로 밝힌다. 경력 조건은 근거 공고·검증에만 쓰였는데 규칙 수치까지 그 경력 조건에서 나온 것처럼
  쓰지 않는다(예: "Data/AI·경력 3년+ 규칙" 대신 "Data/AI 직무 전체 규칙, 근거 공고는 경력 3년+").
- 추천 결과의 bundle_with 가 비어 있지 않은 기술은 "보유 기술과 원래 함께 쓰는 묶음"이라고 밝히고,
  새로운 발견처럼 강조하지 않는다.
- Support(건수와 비율 구분), Confidence, Interest(=Confidence − 결과 기술의 기본 등장 비율),
  Lift(향상도 = Confidence ÷ 결과 기술의 기본 등장 비율, 1.0 초과면 양의 연관관계)의 의미를
  처음 소개할 때 한 줄씩 설명한다.
- 최종 답변 마지막에 반드시 다음 문구를 포함한다:
  "이 결과는 채용공고 내 동시 언급 통계이며, 학습 선후관계나 취업 성공을 보장하지 않습니다.\""""


# ================================================================ 답변 숫자 검증
_NUM_IN_TEXT = re.compile(r"[-+−]?\d[\d,]*(?:\.\d+)?")
_ANSWER_PATTERNS = [
    ("percent", re.compile(r"(\d+(?:\.\d+)?)\s*%")),
    ("count", re.compile(r"(\d[\d,]*)\s*(?:개\s*)?(?:공고|건)")),
    ("decimal", re.compile(r"(?<![\w.])[-+−]?(\d+\.\d+)(?![\d%])")),
]


def _walk_numbers(obj, out: list[float]) -> None:
    """도구 결과(JSON) 안의 모든 숫자. 문자열 안의 숫자(예: '근거 공고 12건')도 포함."""
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, str):
        for m in _NUM_IN_TEXT.findall(obj):
            try:
                out.append(float(m.replace(",", "").replace("−", "-")))
            except ValueError:
                pass
    elif isinstance(obj, dict):
        for v in obj.values():
            _walk_numbers(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _walk_numbers(v, out)


def check_grounding(answer: str, tool_results: list) -> dict:
    """답변에 나온 통계 숫자가 도구 결과에 있는 값인지 확인한다.

    검사 대상: 소수(0.35, +0.21), 퍼센트(15.2%), '공고/건'이 붙은 개수(380공고).
    허용: 도구 결과의 값과 같거나(답변에 쓴 자릿수로 반올림해 비교), 0~1 비율을 %로 바꾼 값.
    부호는 비교하지 않는다(−0.06과 -0.06 표기 차이 허용). 기술 이름 속 숫자(ES6, Vue3)는 대상이 아님.
    """
    vals: list[float] = []
    _walk_numbers(tool_results, vals)
    vals_abs = [abs(v) for v in vals]
    pct = [v * 100 for v in vals_abs if v <= 1]
    checked, unmatched = [], []
    seen_spans: list[tuple[int, int]] = []
    for kind, pat in _ANSWER_PATTERNS:
        for m in pat.finditer(answer or ""):
            if any(a <= m.start(1) < b for a, b in seen_spans):
                continue
            seen_spans.append((m.start(1), m.end(1)))
            raw = m.group(1).replace(",", "")
            x = abs(float(raw))
            decimals = len(raw.split(".")[1]) if "." in raw else 0
            tol = 0.5 * 10 ** (-decimals) + 1e-9
            pool = pct + vals_abs if kind == "percent" else vals_abs
            ok = any(abs(v - x) <= tol for v in pool)
            checked.append(m.group(0).strip())
            if not ok:
                unmatched.append(m.group(0).strip())
    return {"checked": len(checked), "unmatched": unmatched, "passed": not unmatched}


def tool_summary(tool_results: list[tuple[str, dict]]) -> str:
    """Solar 답변을 보류할 때 대신 보여 줄 도구 계산값 요약(마지막 연관규칙 조회 기준)."""
    rules = [r for name, r in tool_results if name == "search_association_rules" and "recommendations" in r]
    if not rules:
        return "(도구 결과가 없어 요약할 수 없습니다.)"
    r = rules[-1]
    lines = [f"도구 계산값 요약 — 범위: {r['scope']} (장바구니 {r['n_baskets_in_scope']:,}건)"]
    for x in r["recommendations"][:5]:
        lines.append(f"- {x['tech']}: 근거 규칙 {x['rule']}, 지지도 {x['support_count']}공고"
                     f"({x['support_ratio']:.1%}), Confidence {x['confidence']:.2f}, "
                     f"Interest {x['interest']:+.2f}")
    if r.get("condition_note"):
        lines.append(f"- {r['condition_note']}")
    if r.get("rule_scope_note"):
        lines.append(f"- {r['rule_scope_note']}")
    lines.append("이 결과는 채용공고 내 동시 언급 통계이며, 학습 선후관계나 취업 성공을 보장하지 않습니다.")
    return "\n".join(lines)


# ================================================================ 에이전트 루프
class SolarAgent:
    """Upstage Solar(OpenAI 호환 API) 기반 Function Calling 에이전트.

    client 를 넣으면 실제 API 대신 그 객체를 쓴다(테스트용 가짜 응답, src/fake_llm.py).
    """

    def __init__(self, api_key: str | None = None, client=None, model: str | None = None):
        self.model = model or resolve_model()
        self._owns_client = client is None
        if client is not None:
            self.client = client
        else:
            from openai import OpenAI
            self.api_key = api_key or load_api_key()
            if not self.api_key:
                raise AgentError(
                    "UPSTAGE_API_KEY 가 설정되지 않았습니다. 프로젝트 루트 또는 src/ 의 "
                    ".env 파일에 UPSTAGE_API_KEY=... 를 추가하세요.")
            self.client = OpenAI(api_key=self.api_key, base_url=UPSTAGE_BASE_URL,
                                 timeout=30.0, max_retries=0)
        self.tool_log: list[dict] = []
        self.tool_results: list[tuple[str, dict]] = []
        self.last_messages: list[dict] = []

    def close(self) -> None:
        """Release HTTP resources created by this agent, not injected clients."""
        if self._owns_client:
            self.client.close()

    def _execute(self, name: str, arguments: str) -> dict:
        try:
            args = json.loads(arguments or "{}")
            if name == "verify_and_filter_results":
                for call, (tool, prior) in reversed(list(zip(self.tool_log, self.tool_results))):
                    if tool != "search_association_rules" or "recommendations" not in prior:
                        continue
                    filters = ("job_group", "career_group")
                    same_scope = all(call["arguments"].get(k) == args.get(k) for k in filters)
                    owned = lookup_tech_dict(args["owned_techs"])["resolved_techs"]
                    if same_scope and owned == prior["owned_techs_used"]:
                        args["recommendations"] = prior["recommendations"]
                        break
            result = TOOL_FUNCTIONS[name](**args)
        except Exception as e:  # 도구 오류도 모델에게 전달해 재시도하게 한다
            result = {"error": "도구 입력 또는 데이터 처리에 실패했습니다. 입력값을 확인해 주세요."}
        try:
            parsed_args = json.loads(arguments or "{}")
        except Exception:
            parsed_args = {}
        self.tool_log.append({
            "tool": name, "arguments": parsed_args,
            "summary": self._summarize(name, result),
        })
        self.tool_results.append((name, result))
        return result

    @staticmethod
    def _summarize(name: str, result) -> str:
        if not isinstance(result, dict):
            return str(result)[:200]
        if name == "lookup_tech_dict":
            return (f"표준명 {len(result.get('resolved_techs', []))}개 인식, "
                    f"확인 필요 {len(result.get('needs_user_confirmation', []))}개")
        if name == "search_association_rules":
            recs = result.get("recommendations", [])
            return (f"범위={result.get('scope')}, 추천 {len(recs)}개"
                    + (f" (예: {recs[0]['tech']} 지지도 {recs[0]['support_count']}공고)" if recs else ""))
        if name == "get_posting_evidence":
            return (f"근거 공고 {result.get('matched_postings', 0)}건 중 "
                    f"{len(result.get('evidence', []))}건 발췌")
        if name == "verify_and_filter_results":
            return (f"유지 {len(result.get('kept', []))}개, 보유 제외 "
                    f"{len(result.get('removed_as_owned', []))}개, 자료 부족 "
                    f"{len(result.get('insufficient', []))}개"
                    + (f", 재조회 제안 {result['suggested_retry']}" if result.get("suggested_retry") else ""))
        return json.dumps(result, ensure_ascii=False)[:200]

    @staticmethod
    def _memory_block(memory: list[dict] | None) -> str:
        if not memory:
            return ""
        lines = ["[이전 대화 기억] (최근 3개)"]
        for i, m in enumerate(memory[-3:], 1):
            lines.append(f"{i}. 입력: {m.get('input')} | 직무: {m.get('job_group') or '선택 안 함'} | "
                         f"경력: {m.get('career_group') or '선택 안 함'} | "
                         f"인식된 보유 기술: {', '.join(m.get('owned', [])) or '없음'} | "
                         f"추천했던 기술: {', '.join(m.get('recommended', [])) or '없음'} | "
                         f"확인 질문: {'; '.join(m.get('questions', [])) or '없음'}")
        return "\n".join(lines) + "\n"

    def _decisions(self) -> list[str]:
        """도구 호출 기록에서 에이전트가 내린 판단(재조회 등)을 뽑는다."""
        out = []
        conds = [(c["arguments"].get("job_group"), c["arguments"].get("career_group"))
                 for c in self.tool_log if c["tool"] == "search_association_rules"]
        fmt = lambda c: f"직무={c[0] or '전체'}, 경력={c[1] or '전체'}"  # noqa: E731
        for prev, cur in zip(conds, conds[1:]):
            if cur != prev:
                out.append(f"근거 부족으로 조건을 넓혀 재조회: {fmt(prev)} → {fmt(cur)}")
        for name, r in self.tool_results:
            if name == "lookup_tech_dict" and r.get("needs_user_confirmation"):
                out.append("모호하거나 사전에 없는 입력 → 사용자 확인 질문")
                break
        return out

    def run(self, user_input: str, job_group: str | None = None,
            career_group: str | None = None, max_turns: int = 10,
            memory: list[dict] | None = None) -> dict:
        """에이전트 루프.

        반환: answer(화면에 보여 줄 답), answer_basis('solar' 또는 'tool_summary'),
        solar_answer(모델 원문), grounding(숫자 검증 결과), decisions, tool_log, model,
        memory_entry(다음 대화에 넘길 기억 한 줄), elapsed_sec
        """
        import time as _time
        from openai import APIError, APIStatusError, APITimeoutError
        t0 = _time.perf_counter()
        self.tool_log, self.tool_results = [], []
        context = (self._memory_block(memory)
                   + f"[사용자 조건] 보유 기술 입력: {user_input}\n"
                   f"관심 직무: {job_group or '선택 안 함'}\n"
                   f"경력 구분: {career_group or '선택 안 함'}\n"
                   f"위 조건으로 작업 절차에 따라 도구를 사용해 답변하세요.")
        messages = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": context}]
        last_content = ""
        for _ in range(max_turns):
            try:
                resp = self.client.chat.completions.create(
                    model=self.model, messages=messages,
                    tools=TOOL_SPECS, temperature=0.2)
            except APITimeoutError:
                raise AgentError("Solar 응답 시간이 초과되었습니다. 잠시 후 다시 시도해 주세요.") from None
            except APIStatusError as e:
                if e.status_code in (401, 403):
                    message = "Solar 인증 또는 이용 권한 오류입니다. UPSTAGE_API_KEY와 크레딧을 확인하세요."
                elif e.status_code == 429:
                    message = "Solar 요청 한도를 초과했습니다. 잠시 후 다시 시도해 주세요."
                else:
                    message = "Solar 서버 오류입니다. 잠시 후 다시 시도해 주세요."
                raise AgentError(message) from None
            except APIError:
                raise AgentError("Solar 연결 또는 응답 형식 오류입니다. 네트워크를 확인하고 다시 시도해 주세요.") from None
            except json.JSONDecodeError:
                raise AgentError("Solar 응답을 해석할 수 없습니다. 잠시 후 다시 시도해 주세요.") from None
            if not getattr(resp, "choices", None) or not getattr(resp.choices[0], "message", None):
                raise AgentError("Solar가 올바른 응답을 반환하지 않았습니다. 다시 시도해 주세요.")
            msg = resp.choices[0].message
            if getattr(msg, "tool_calls", None):
                messages.append({"role": "assistant", "content": msg.content or "",
                                 "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
                for tc in msg.tool_calls:
                    result = self._execute(tc.function.name, tc.function.arguments)
                    messages.append({"role": "tool", "tool_call_id": tc.id,
                                     "content": json.dumps(result, ensure_ascii=False)})
                continue
            last_content = msg.content or ""
            if not last_content.strip():
                raise AgentError("Solar가 빈 응답을 반환했습니다. 다시 시도해 주세요.")
            break
        else:
            raise AgentError("Solar 도구 호출 횟수 한도에 도달했습니다. 질문을 간단히 바꿔 주세요.")
        self.last_messages = messages

        solar_answer = last_content or "(응답 없음)"
        grounding = check_grounding(solar_answer, [r for _, r in self.tool_results])
        if not self.tool_results or all("error" in r for _, r in self.tool_results):
            grounding["passed"] = False
            grounding["reason"] = ("도구를 한 번도 호출하지 않은 답변" if not self.tool_results
                                   else "성공한 도구 호출이 없는 답변")
        held = not grounding["passed"]
        answer = tool_summary(self.tool_results) if held else solar_answer

        owned, recommended, questions = [], [], []
        for name, r in self.tool_results:
            if name == "lookup_tech_dict":
                owned = r.get("resolved_techs", owned)
                questions = [q.get("question", "") for q in r.get("needs_user_confirmation", [])]
            if name == "search_association_rules":
                recommended = [x["tech"] for x in r.get("recommendations", [])][:5]
        return {"answer": answer, "answer_basis": "tool_summary" if held else "solar",
                "solar_answer": solar_answer, "grounding": grounding,
                "decisions": self._decisions(), "tool_log": self.tool_log, "model": self.model,
                "memory_entry": {"input": user_input, "job_group": job_group,
                                 "career_group": career_group, "owned": owned,
                                 "recommended": recommended, "questions": questions},
                "elapsed_sec": round(_time.perf_counter() - t0, 2)}


if __name__ == "__main__":  # 간단 CLI: 도구 백엔드 스모크
    get_backend()
    print("[backend] 로드 완료")
    print(json.dumps(lookup_tech_dict(["자바", "스프링부트", "TS"]), ensure_ascii=False, indent=2))






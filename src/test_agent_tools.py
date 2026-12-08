"""에이전트 도구 단위 테스트 (LLM 호출 없이 4개 도구 검증)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import agent

ok = True


def check(name, cond, detail=""):
    global ok
    status = "PASS" if cond else "FAIL"
    if not cond:
        ok = False
    print(f"[{status}] {name} {detail}")


agent.get_backend()
check("backend 로드", True)

# The evidence extractor must not use JavaScript as textual evidence for Java.
check("evidence Java/JavaScript 경계", agent._evidence_sentence("JavaScript 개발", ["Java"]) == "")
check("evidence 정확한 기술 발췌", "Java 개발" in agent._evidence_sentence("Java 개발 및 Spring 사용", ["Java"]))

# --- 도구 1: lookup_tech_dict ---
r = agent.lookup_tech_dict(["자바", "스프링부트", "Javascript", "리액트"])
check("lookup 한글/별칭 변환", r["resolved_techs"] == ["Java", "JavaScript", "React", "Spring Boot"],
      str(r["resolved_techs"]))
r = agent.lookup_tech_dict(["TS"])
check("lookup 모호 약어 → 확인 요청", r["needs_user_confirmation"] and
      r["needs_user_confirmation"][0]["status"] == "ambiguous")
r = agent.lookup_tech_dict(["아무기술123"])
check("lookup 미등록 → not_found", r["needs_user_confirmation"][0]["status"] == "not_found")

# --- 도구 2: search_association_rules ---
r = agent.search_association_rules(["Java", "Spring"], job_group="Backend", max_results=5)
check("rules 백엔드 조회", len(r["recommendations"]) >= 3 and r["scope"] == "직무/Backend",
      f"scope={r['scope']}, 추천 {len(r['recommendations'])}개")
top = r["recommendations"][0]
check("rules 지표 포함", all(k in top for k in
      ["support_count", "support_ratio", "confidence", "consequent_base_rate", "interest", "lift"]))
if top.get("lift") is not None and top["consequent_base_rate"] > 0:
    check("rules lift 공식(=conf/base)",
          abs(top["lift"] * top["consequent_base_rate"] - top["confidence"]) <= 0.05,
          f"lift={top['lift']}x")
check("rules 보유기술 미포함", "Java" not in [x["tech"] for x in r["recommendations"]])
r = agent.search_association_rules(["PyTorch"], career_group="신입/경력무관")
check("rules 경력 스코프", r["scope"] == "경력/신입/경력무관", r["scope"])
check("rules 범위 안내: 조건이 모두 적용되면 없음", r["rule_scope_note"] is None, str(r["rule_scope_note"]))
r = agent.search_association_rules(["Java", "Spring"], job_group="Backend", career_group="신입/경력무관")
note = r["rule_scope_note"] or ""
check("rules 범위 안내: 직무+경력이면 경력은 규칙에 미적용이라고 밝힘",
      r["scope"] == "직무/Backend" and "경력=신입/경력무관" in note and "근거 공고" in note, note)
s = agent.tool_summary([("search_association_rules", r)])
check("보류 요약에도 범위 안내 포함", note in s)
r = agent.search_association_rules(["Java"])
recs = r["recommendations"]
check("rules Interest>0만 추천", all(x["interest"] > 0 for x in recs),
      str([(x["tech"], x["interest"]) for x in recs if x["interest"] <= 0]))
check("rules 흔한 기술 착시 제외(Java→Python)", "Python" not in [x["tech"] for x in recs])
check("rules 추천 기술 중복 없음", len({x["tech"] for x in recs}) == len(recs))
check("rules 조건 기술은 모두 보유 기술", all(set(x["antecedent"]) <= {"Java"} for x in recs),
      str([x["rule"] for x in recs if not set(x["antecedent"]) <= {"Java"}]))
check("rules Interest 내림차순",
      [x["interest"] for x in recs] == sorted((x["interest"] for x in recs), reverse=True))
r = agent.search_association_rules(["React"])
ts = {x["tech"]: x for x in r["recommendations"]}
check("묶음 표시: React→TypeScript는 묶음", ts.get("TypeScript", {}).get("bundle_with") == ["React"],
      str(ts.get("TypeScript", {}).get("bundle_with")))
r = agent.search_association_rules(["Java"])
check("묶음 표시: Java 추천(Spring Boot 등)은 묶음 아님",
      all(x["bundle_with"] == [] for x in r["recommendations"][:3]),
      str([(x["tech"], x["bundle_with"]) for x in r["recommendations"][:3]]))
import bundles  # noqa: E402
toy = [{"antecedent": ["A"], "consequent": ["B"], "interest": 0.5},
       {"antecedent": ["B"], "consequent": ["A"], "interest": 0.4},
       {"antecedent": ["A"], "consequent": ["C"], "interest": 0.6},
       {"antecedent": ["C"], "consequent": ["A"], "interest": 0.1}]
check("묶음 판정: 양방향 모두 기준 이상만", bundles.mutual_pairs(toy, 0.3) == {frozenset("AB")}
      and bundles.mutual_pairs(toy, 0.45) == set())

# --- 도구 3: get_posting_evidence ---
r = agent.get_posting_evidence(["Java", "Spring Boot"], job_group="Backend", max_results=2)
check("evidence 근거 추출", r["matched_postings"] > 0 and len(r["evidence"]) == 2,
      f"매칭 {r['matched_postings']}건")
ev = r["evidence"][0]
check("evidence 필드", all(k in ev for k in ["company", "title", "posting_id", "evidence_sentence"]))
check("evidence 문장에 기술 언급", "java" in ev["evidence_sentence"].lower()
      or "spring" in ev["evidence_sentence"].lower())

r = agent.get_posting_evidence(["Java"], job_group="Backend", max_results=10)
check("evidence 최대 10건 발췌", len(r["evidence"]) == 10, f"{len(r['evidence'])}건")
r = agent.get_posting_evidence(["Java"], job_group="Backend", max_results=99)
check("evidence 상한 클램프(99→10)", len(r["evidence"]) <= 10, f"{len(r['evidence'])}건")

# --- 도구 4: verify_and_filter_results ---
r = agent.verify_and_filter_results(
    ["Spring Boot", "Docker", "Java"], ["Java", "Spring"], job_group="Backend")
check("verify 보유 제외", "Java" in r["removed_as_owned"], str(r["removed_as_owned"]))
check("verify 근거 확인", all("status" in x for x in r["kept"] + r["insufficient"]))
techs_kept = {x["tech"]: x for x in r["kept"]}
check("verify 추천 규칙 조합(Java+Spring Boot)이 본문에 함께 나온 공고로 근거 충분",
      "Spring Boot" in techs_kept and techs_kept["Spring Boot"]["evidence_postings"] >= 10
      and techs_kept["Spring Boot"]["evidence_techs"] == ["Java", "Spring Boot"],
      str(techs_kept.get("Spring Boot")))
docker = next(x for x in r["insufficient"] if x["tech"] == "Docker")
check("verify 추천 규칙이 없는 기술은 '추천 규칙 없음'으로 표시",
      docker["evidence_techs"] == [] and docker["status"].startswith("추천 규칙 없음"), docker["status"])

# --- 보유 기술 매칭 공고 검색 ---
r = agent.search_postings_by_techs(["Java"], job_group="Backend", max_results=5)
check("match 총계", r["matched_postings_total"] > 0, f"{r['matched_postings_total']}건")
check("match 카드 필드", all(k in r["postings"][0] for k in
      ["company", "title", "posting_id", "job_group", "career",
       "matched_techs", "required_techs", "text_snippet"]))
check("match 최대건수 제한", len(r["postings"]) <= 5)
check("match 포함 확인", all("Java" in p["matched_techs"] for p in r["postings"]))
r = agent.search_postings_by_techs(["Java", "Spring"], job_group="Backend", max_results=10)
check("match 전체일치 우선", r["all_match_count"] == 0 or r["postings"][0]["n_matched"] == 2,
      f"전체일치 {r['all_match_count']}건")
nms = [p["n_matched"] for p in r["postings"]]
check("match 일치수 내림차순", nms == sorted(nms, reverse=True), str(nms[:6]))
r = agent.search_postings_by_techs(["Java"], job_group="Backend", max_results=None)
check("match 풀 전체 반환(None)", len(r["postings"]) == r["matched_postings_total"],
      f"{len(r['postings'])}/{r['matched_postings_total']}")
r = agent.get_posting_evidence(["Java", "Spring Boot"], job_group="Backend",
                                max_results=None)
check("evidence 풀 전체 반환(None)", len(r["evidence"]) == r["matched_postings"],
      f"{len(r['evidence'])}/{r['matched_postings']}")

# --- 근거 문장: 기술 사전의 다른 표기도 같은 기술로 인정 ---
check("근거: 본문 'Nest.js'를 NestJS 근거로 인정",
      "Nest.js" in agent._evidence_sentence("스택: TypeScript, Nest.js, TypeORM", ["NestJS"]))
check("근거: 다른 표기가 있어도 Java와 JavaScript는 구분",
      agent._evidence_sentence("JavaScript 개발자 모집", ["Java"]) == "")
check("근거: 한글 표기도 구분(자바스크립트는 Java 근거 아님, 스프링부트는 Spring 근거 아님)",
      agent._evidence_sentence("자바스크립트 개발자", ["Java"]) == ""
      and agent._evidence_sentence("스프링부트 경험", ["Spring"]) == ""
      and agent._evidence_sentence("자바, 스프링 경험", ["Java", "Spring"]) != "")
r = agent.get_posting_evidence(["Node.js", "NestJS"])
check("근거: Node.js+NestJS 근거 공고 수가 다른 표기 포함으로 회복(60건 이상)",
      r["matched_postings"] >= 60, str(r["matched_postings"]))

# --- env 로더 ---
key = agent.load_api_key()
if key:
    check("env 키 로드(.env)", key.startswith("up_"), "키 형식만 확인")
else:
    print("[SKIP] env 키 로드(.env) — UPSTAGE_API_KEY 없음(키가 없는 환경에서는 건너뜀)")

print()
print("AGENT TOOLS:", "ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

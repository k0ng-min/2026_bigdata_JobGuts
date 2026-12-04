"""에이전트 루프 테스트 (가짜 응답, Solar API·크레딧 불필요).

확인하는 것
  - 도구 4개를 순서대로 호출하고, 숫자가 맞는 답변은 그대로 채택
  - 숫자를 틀리게 쓴 답변은 보류하고 도구 계산값 요약으로 대체
  - 도구를 쓰지 않은 답변은 보류
  - 근거 부족이 과반이면 조건을 넓혀 재조회·재검증하고 그 판단을 기록
  - 모호한 약어는 확인 질문 판단을 기록, 이전 대화 기억이 다음 프롬프트에 들어감
  - 숫자 검증 함수 단위 동작, 연결 테스트(ping) 흐름
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import agent  # noqa: E402
from fake_llm import FakeChatClient  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")
    ok &= bool(cond)


def run(inp, job=None, career=None, mode="normal", memory=None):
    ag = agent.SolarAgent(client=FakeChatClient(mode), model="fake-llm")
    return ag, ag.run(inp, job, career, memory=memory)


# 1. 기본 흐름
ag, out = run("Java, Spring", "Backend", "신입/경력무관")
tools = [c["tool"] for c in out["tool_log"]]
check("도구 4종 호출", {"lookup_tech_dict", "search_association_rules", "get_posting_evidence",
                       "verify_and_filter_results"} <= set(tools), str(tools))
check("도구 순서(사전 조회가 처음, 검증이 마지막)", tools[0] == "lookup_tech_dict"
      and tools[-1] == "verify_and_filter_results")
check("숫자가 맞는 답변 채택", out["answer_basis"] == "solar" and out["grounding"]["passed"],
      str(out["grounding"]))
check("숫자 검증이 실제로 숫자를 검사", out["grounding"]["checked"] >= 5, str(out["grounding"]["checked"]))
check("기억 항목 생성", out["memory_entry"]["owned"] == ["Java", "Spring"]
      and len(out["memory_entry"]["recommended"]) > 0, str(out["memory_entry"]))

# 2. 틀린 숫자 → 보류
_, bad = run("Java", "Backend", mode="bad_number")
check("틀린 숫자 답변 보류", bad["answer_basis"] == "tool_summary" and not bad["grounding"]["passed"],
      str(bad["grounding"]["unmatched"]))
check("보류 시 도구 계산값 요약 표시", bad["answer"].startswith("도구 계산값 요약"))
check("보류해도 모델 원문은 보관", "Confidence" in bad["solar_answer"])

# 3. 도구 미사용 → 보류
_, nt = run("Java", mode="no_tools")
check("도구 없이 답하면 보류", nt["answer_basis"] == "tool_summary"
      and nt["grounding"].get("reason") == "도구를 한 번도 호출하지 않은 답변")

# 4. 근거 부족 → 재조회
_, rt = run("Vue.js", "Data/AI", "경력(3년+)")
rtools = [c["tool"] for c in rt["tool_log"]]
check("근거 부족 시 연관규칙 재조회", rtools.count("search_association_rules") == 2, str(rtools))
check("넓힌 조건으로 재검증", rtools.count("verify_and_filter_results") == 2)
check("재조회 판단 기록", any("재조회" in d for d in rt["decisions"]), str(rt["decisions"]))
last_verify = [c for c in rt["tool_log"] if c["tool"] == "verify_and_filter_results"][-1]
check("재조회는 경력 조건만 넓힘", last_verify["arguments"].get("job_group") == "Data/AI"
      and "career_group" not in last_verify["arguments"], str(last_verify["arguments"]))

# 5. 모호한 약어 + 기억
_, q5 = run("TS, React", "Frontend")
check("모호한 약어 → 확인 질문 판단", any("확인 질문" in d for d in q5["decisions"]), str(q5["decisions"]))
check("확인 질문이 기억에 남음", any("TS" in q for q in q5["memory_entry"]["questions"]))
ag6, q6 = run("TypeScript, React", "Frontend", memory=[q5["memory_entry"]])
prompt = ag6.last_messages[1]["content"]
check("이전 대화 기억이 프롬프트에 포함", "[이전 대화 기억]" in prompt and "TS, React" in prompt)
check("기억이 없으면 기억 블록 없음", agent.SolarAgent._memory_block(None) == "")

# 6. 숫자 검증 함수 단위
res = [agent.search_association_rules(["Java"], "Backend")]
spring = next(x for x in res[0]["recommendations"] if x["tech"] == "Spring")
good = (f"Spring은 지지도 {spring['support_count']}공고({spring['support_ratio']:.1%}), "
        f"Confidence {spring['confidence']:.2f}, Interest {spring['interest']:+.2f}, Lift {spring['lift']}배")
g = agent.check_grounding(good, res)
check("검증: 도구 값 그대로면 통과(개수·%·Confidence·Interest·Lift 5개)", g["passed"] and g["checked"] == 5, str(g))
g = agent.check_grounding("Spring Confidence 0.91, 전체의 45%", res)
check("검증: 없는 값은 불일치", not g["passed"] and set(g["unmatched"]) == {"0.91", "45%"}, str(g))
g = agent.check_grounding("Vue3, ES6, C++ 를 함께 보세요.", res)
check("검증: 기술 이름 속 숫자는 검사하지 않음", g["passed"] and g["checked"] == 0, str(g))
g = agent.check_grounding(f"Interest −{abs(spring['interest']):.2f}", res)
check("검증: 부호 표기(−, -) 차이 허용", g["passed"], str(g))

# 7. 모델 설정: 셸 환경 변수 > .env > 기본값(.env 는 에이전트를 만들 때 읽는다)
import tempfile  # noqa: E402
_saved_env, _saved_base = os.environ.pop("UPSTAGE_MODEL", None), agent.BASE_DIR
try:
    with tempfile.TemporaryDirectory() as tmp:
        agent.BASE_DIR = Path(tmp)
        check("모델: .env 가 없으면 기본값", agent.resolve_model() == agent.DEFAULT_MODEL == "solar-pro4")
        (Path(tmp) / ".env").write_text("UPSTAGE_MODEL=model-from-dotenv\n", encoding="utf-8")
        check("모델: 불러온 뒤에 .env 를 읽어 반영", agent.resolve_model() == "model-from-dotenv")
        os.environ["UPSTAGE_MODEL"] = "model-from-shell"
        check("모델: 셸 환경 변수가 .env 보다 우선", agent.resolve_model() == "model-from-shell")
        check("모델: 에이전트가 설정값 사용", agent.SolarAgent(client=FakeChatClient()).model == "model-from-shell")
finally:
    agent.BASE_DIR = _saved_base
    os.environ.pop("UPSTAGE_MODEL", None)
    if _saved_env is not None:
        os.environ["UPSTAGE_MODEL"] = _saved_env

# 8. 연결 테스트 흐름
import run_agent  # noqa: E402
rec = run_agent.ping(run_agent.make_agent(True), True)
check("연결 테스트(가짜): 일반 대화 + 도구 호출", rec["ok"] and rec["plain_ok"] and rec["tool_call_ok"], str(rec))

print()
print("AGENT LOOP:", "ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

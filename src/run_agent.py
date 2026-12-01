"""
Solar 에이전트 연결 테스트·시연 질문 실행 (src/run_agent.py)
============================================================
    python src/run_agent.py --ping           # 연결 테스트: 일반 대화 1회 + 도구 호출 1회
    python src/run_agent.py --demo           # 시연 질문 7개(data/demo_questions.json) 실행
    python src/run_agent.py --demo --fake    # 가짜 응답(src/fake_llm.py)으로 흐름만 확인, API 호출 없음

기록 파일(한 줄 = 한 번 실행, JSON Lines)
  - 실제 API: data/results/agent_runs.jsonl      ← 커밋해 보고서·발표 근거로 사용
  - 가짜 응답: data/results/agent_runs_fake.jsonl ← 커밋하지 않음(.gitignore)
실제 API 실행에는 .env 의 UPSTAGE_API_KEY 와 크레딧이 필요하다. 시연 질문 7개는 Solar 호출이
질문당 4~7번 정도라, 무료 크레딧으로 충분하지만 반복 실행은 줄이는 것이 좋다.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import agent  # noqa: E402

BASE_DIR = Path(__file__).resolve().parents[1]
QUESTIONS_PATH = BASE_DIR / "data" / "demo_questions.json"
LOG_REAL = BASE_DIR / "data" / "results" / "agent_runs.jsonl"
LOG_FAKE = BASE_DIR / "data" / "results" / "agent_runs_fake.jsonl"


def _commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=BASE_DIR,
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "unknown"


def _append(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def make_agent(fake: bool, mode: str = "normal") -> agent.SolarAgent:
    if fake:
        from fake_llm import FakeChatClient
        return agent.SolarAgent(client=FakeChatClient(mode), model="fake-llm")
    return agent.SolarAgent()


def ping(ag: agent.SolarAgent, fake: bool) -> dict:
    """연결 테스트. 일반 대화가 되는지, 도구 호출(function calling)이 되는지 각각 확인."""
    rec = {"method": "ping", "time": datetime.now().isoformat(timespec="seconds"),
           "commit": _commit(), "fake": fake, "model_requested": ag.model}
    t0 = time.perf_counter()
    try:
        r = ag.client.chat.completions.create(
            model=ag.model, temperature=0,
            messages=[{"role": "user", "content": "연결 테스트입니다. 'ok' 한 단어로만 답하세요."}])
        rec["plain_reply"] = (r.choices[0].message.content or "").strip()[:50]
        rec["model_served"] = getattr(r, "model", None)
        rec["plain_ok"] = bool(rec["plain_reply"])
    except Exception as e:
        rec["plain_ok"], rec["error"] = False, f"{type(e).__name__}: {e}"[:300]
    rec["plain_sec"] = round(time.perf_counter() - t0, 2)
    if rec["plain_ok"]:
        t1 = time.perf_counter()
        try:
            r = ag.client.chat.completions.create(
                model=ag.model, temperature=0, tools=agent.TOOL_SPECS,
                messages=[{"role": "system", "content": "사용자 기술을 표준명으로 바꿀 때는 반드시 도구를 쓴다."},
                          {"role": "user", "content": "보유 기술 입력: 자바, 스프링부트"}])
            calls = r.choices[0].message.tool_calls or []
            rec["tool_calls"] = [{"tool": c.function.name, "args": c.function.arguments} for c in calls]
            rec["tool_call_ok"] = any(c.function.name == "lookup_tech_dict" for c in calls)
        except Exception as e:
            rec["tool_call_ok"], rec["error"] = False, f"{type(e).__name__}: {e}"[:300]
        rec["tool_sec"] = round(time.perf_counter() - t1, 2)
    rec["ok"] = bool(rec.get("plain_ok") and rec.get("tool_call_ok"))
    return rec


def demo(fake: bool) -> list[dict]:
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    memory_by_id: dict[str, dict] = {}
    records = []
    for q in questions:
        ag = make_agent(fake)
        mem = [memory_by_id[q["use_memory_from"]]] if q.get("use_memory_from") in memory_by_id else None
        rec = {"method": "demo", "id": q["id"], "purpose": q["purpose"],
               "time": datetime.now().isoformat(timespec="seconds"), "commit": _commit(), "fake": fake,
               "input": q["input"], "job_group": q["job_group"], "career_group": q["career_group"],
               "used_memory": bool(mem)}
        try:
            out = ag.run(q["input"], q["job_group"], q["career_group"], memory=mem)
            memory_by_id[q["id"]] = out["memory_entry"]
            rec.update({k: out[k] for k in ("answer_basis", "grounding", "decisions", "model",
                                             "elapsed_sec", "answer", "solar_answer")})
            rec["tools"] = [c["tool"] for c in out["tool_log"]]
            rec["ok"] = out["answer_basis"] == "solar"
        except Exception as e:
            rec["ok"], rec["error"] = False, f"{type(e).__name__}: {e}"[:300]
        records.append(rec)
        status = ("통과" if rec["ok"] else "보류/오류")
        print(f"  {q['id']} [{status}] {q['purpose']} — 도구 {len(rec.get('tools', []))}회, "
              f"숫자 {rec.get('grounding', {}).get('checked', 0)}개 검사, "
              f"불일치 {len(rec.get('grounding', {}).get('unmatched', []))}개, "
              f"{rec.get('elapsed_sec', '-')}초"
              + (f", 판단: {'; '.join(rec['decisions'])}" if rec.get("decisions") else "")
              + (f", 오류: {rec['error']}" if rec.get("error") else ""))
    return records


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ping", action="store_true", help="연결 테스트")
    ap.add_argument("--demo", action="store_true", help="시연 질문 실행")
    ap.add_argument("--fake", action="store_true", help="가짜 응답 사용(API 호출 없음)")
    a = ap.parse_args()
    if not (a.ping or a.demo):
        ap.print_help()
        return 1
    log = LOG_FAKE if a.fake else LOG_REAL
    try:
        ag = make_agent(a.fake)
    except agent.AgentError as e:
        print(f"[중단] {e}")
        return 1
    if a.ping:
        rec = ping(ag, a.fake)
        _append(log, rec)
        print(f"[ping] {'성공' if rec['ok'] else '실패'} — 일반 대화 {rec.get('plain_ok')} "
              f"({rec.get('plain_sec')}초), 도구 호출 {rec.get('tool_call_ok')} ({rec.get('tool_sec', '-')}초)"
              + (f", 오류: {rec['error']}" if rec.get("error") else ""))
    if a.demo:
        print(f"[demo] {'가짜 응답' if a.fake else 'Solar API'}로 시연 질문 실행")
        recs = demo(a.fake)
        for r in recs:
            _append(log, r)
        n_ok = sum(r["ok"] for r in recs)
        n_num = sum(r.get("grounding", {}).get("checked", 0) for r in recs)
        n_bad = sum(len(r.get("grounding", {}).get("unmatched", [])) for r in recs)
        print(f"[demo] 답변 채택 {n_ok}/{len(recs)}, 답변 속 숫자 {n_num}개 중 도구 값과 불일치 {n_bad}개")
    print(f"기록: {log.relative_to(BASE_DIR)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

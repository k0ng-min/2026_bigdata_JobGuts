"""웹 앱의 에이전트 화면 테스트 (가짜 응답 모드, Solar API·크레딧 불필요).

JOBGUTS_FAKE_LLM=1 로 앱을 띄워, 에이전트가 정상 응답할 때의 화면을 확인한다.
  - 추천 답변과 '숫자 대조 — 모두 일치' 표시
  - 가짜 응답 모드 경고 표시(실제 Solar 답변으로 오해하지 않게)
  - 이어서 묻기: 이전 대화 기억 사용, 기억 개수 증가, 기억 지우기
"""
import os
import sys
from pathlib import Path

os.environ["JOBGUTS_FAKE_LLM"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from streamlit.testing.v1 import AppTest  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")
    ok &= bool(cond)


at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=180)
at.run()
check("가짜 응답 모드 경고 표시", any("가짜 응답 모드" in w.value for w in at.warning))

at.text_input[0].set_value("TS, React")
at.selectbox[0].select("Frontend")
at.run()
at.button[0].click()
at.run()
check("분석 실행 예외 없음", not at.exception, str(at.exception))
headers = [h.value for h in at.subheader]
check("에이전트 답변 섹션", any("에이전트 추천 답변" in h for h in headers), str(headers))
caps = " ".join(c.value for c in at.caption)
check("숫자 대조 결과 표시", "모두 일치" in caps)
check("확인 질문 판단 표시", "확인 질문" in caps)
check("이어서 묻기 섹션", any("이어서 묻기" in h for h in headers))

follow = next(t for t in at.text_input if t.key == "followup_input")
follow.set_value("TypeScript, React")
at.run()
next(b for b in at.button if b.key == "followup_btn").click()
at.run()
check("이어서 묻기 예외 없음", not at.exception, str(at.exception))
md = " ".join(m.value for m in at.markdown)
check("후속 질문과 답변 표시", "🙋 TypeScript, React" in md)
check("대화 기억 2개", any("에이전트 대화 기억 (2개)" in e.label for e in at.expander),
      str([e.label for e in at.expander][-3:]))

next(b for b in at.button if b.key == "memory_reset").click()
at.run()
check("기억 지우기", any("에이전트 대화 기억 (0개)" in e.label for e in at.expander))

print()
print("APP AGENT TEST:", "ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)

"""
JOBGUTS 전체 파이프라인 한 번에 실행 (run_all.py)
=================================================
깨끗한 checkout에서 아래 한 줄로 보고서의 모든 결과 파일을 다시 만든다.

    python run_all.py            # 데이터 확인 → 1단계 → 2단계 → 실험 → 검증·테스트
    python run_all.py --no-tests # 결과 파일만 다시 만들기
    python run_all.py --skip-exp9 # 비교 실험 exp9(약 3~6분)만 건너뛰기(시연·빠른 확인용)

각 단계는 별도 프로세스로 실행하고, 하나라도 실패하면 그 자리에서 멈춘다.
Solar API를 호출하는 단계는 포함하지 않는다(키·크레딧이 필요하고 결과가 매번 달라질 수 있음).
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

PIPELINE = [
    ("데이터 다운로드·버전 확인", "src/download_raw.py"),
    ("1단계 전처리", "src/preprocess.py"),
    ("2단계 기술명 정규화", "src/normalize.py"),
    ("2단계 Apriori 연관규칙", "src/apriori_analysis.py"),
    ("분석 보강 실험 exp1~8", "src/experiments.py"),
    ("비교 실험 exp9(결측 공고 포함, 약 3분)", "src/exp9_keep_incomplete.py"),
]
CHECKS = [
    ("1단계 스모크 테스트", "src/test_preprocess_smoke.py"),
    ("1단계 산출물 검증", "src/verify_outputs.py"),
    ("2단계 산출물 검증", "src/verify_stage2.py"),
    ("3단계 도구 테스트", "src/test_agent_tools.py"),
    ("3단계 웹 앱 테스트", "src/test_app.py"),
    ("3단계 에이전트 루프 테스트(가짜 응답)", "src/test_agent_loop.py"),
    ("3단계 에이전트 화면 테스트(가짜 응답)", "src/test_app_agent.py"),
    ("회귀 테스트(입력·매처·다운로드)", "src/test_regressions.py"),
    ("Solar HTTP 계약 테스트(로컬 mock)", "src/test_solar_http.py"),
    ("fixture 파이프라인·화면 오류 통합", "src/test_integration.py"),
]


def run(label: str, script: str) -> float:
    print(f"\n{'=' * 74}\n▶ {label}: python {script}\n{'=' * 74}", flush=True)
    t0 = time.perf_counter()
    code = subprocess.call([sys.executable, str(ROOT / script)], cwd=ROOT)
    sec = time.perf_counter() - t0
    if code != 0:
        print(f"\n✖ 실패: {label} (exit {code}, {sec:.1f}s) — 여기서 멈춥니다.")
        sys.exit(code)
    return sec


def main() -> int:
    steps = PIPELINE + ([] if "--no-tests" in sys.argv else CHECKS)
    if "--skip-exp9" in sys.argv:
        steps = [s for s in steps if not s[1].endswith("exp9_keep_incomplete.py")]
        print("exp9(결측 공고 포함 비교)는 건너뜁니다. 결과는 저장소의 "
              "data/results/exp9_keep_incomplete.csv 를 참고하세요.")
    timings = [(label, run(label, script)) for label, script in steps]
    print(f"\n{'=' * 74}\n전체 완료 — 단계별 소요 시간\n{'=' * 74}")
    for label, sec in timings:
        print(f"  {label:<24} {sec:6.1f}s")
    print(f"  {'합계':<24} {sum(s for _, s in timings):6.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# 작업 완료 상세 보고서

기준 커밋 `50778eb` 이후의 변경을 검토·수정하고, 로컬 검증 가능한 범위의 파이프라인과 Streamlit 통합을 실제 실행했다.

## 작업 범위와 기준

- 기준 커밋: `50778eb`
- 최종 커밋: `27fd797`(현재 main). 이 문서는 `50778eb` 이후의 변경을 다루며, 그 뒤 작업은 아래 '후속 수정', '정비호 제안 반영', '깨끗한 clone 재현 확인'에 이어 적었다
- 대상: Python 데이터 파이프라인, Streamlit UI, Solar(OpenAI 호환) 에이전트, 테스트·문서·의존성

## 실제로 완료한 작업

- 공식 원본 데이터 다운로드 및 SHA-256 검증
- 전처리, 정규화, Apriori 규칙 생성, exp1~8 실행
- 기술 입력 파싱 및 기술 근거 매칭 개선
- Java/JavaScript, React/React Native, Spring/Spring Boot 등 경계 오탐 회귀 방지
- 다운로드 임시 파일, 해시 검증, 원자적 교체, 동시 실행 안전성 보강
- Solar 클라이언트의 타임아웃·인증·429·서버 오류·빈 응답 처리 보강
- API 키가 없을 때 Streamlit이 traceback 대신 안전한 안내를 표시하도록 수정
- HTTP mock 기반 Solar tool-calling 통합 테스트 추가
- 임시 fixture 기반 다운로드→전처리→분석→앱 로딩 end-to-end 테스트 추가
- 실제 Streamlit 서버 기동 및 health endpoint 확인

### 실행 환경과 데이터

- 프로젝트 `.venv`를 만들고 `requirements.txt`에 맞는 의존성을 설치했다.
- `pip check`로 의존성 충돌이 없음을 확인했다.
- 공식 원본을 다운로드하고 파일 크기와 SHA-256을 검증했다.
- cleaned 11,024행, analysis basket 2,499개, 전체 규칙 4,423개를 생성했다.
- 원본·대형 산출물은 `.gitignore` 정책에 따라 커밋하지 않았다.

### 파서·매칭·다운로드

- `src/input_parser.py`에서 쉼표·줄바꿈 입력은 항목을 보존하고, 기존 공백 입력은 알려진 기술일 때만 호환성 있게 분리한다.
- `src/tech_matching.py`에서 입력을 `re.escape`한 리터럴로 매칭해 정규식 주입과 Java/JavaScript·React/React Native·Spring/Spring Boot 경계 오탐을 방지했다.
- `src/normalize.py`, `src/preprocess.py`, `src/agent.py`가 공통 매칭 규칙을 사용한다.
- 다운로드는 고유 `.part` 파일에 스트리밍하고 길이·SHA-256 검증 후에만 `os.replace()`한다. 실패 시 기존 파일을 보존하고 임시 파일을 정리한다.

### Solar·Streamlit·테스트

- `src/agent.py`에 30초 timeout, 재시도 0회, 401/403·429·5xx·timeout·빈 응답·잘못된 JSON 처리를 추가했다.
- `app.py`는 mutable `SolarAgent` 캐시를 제거하고 요청 단위로 생성·종료한다. 데이터/API 키가 없을 때 traceback 대신 안전한 안내를 표시한다.
- `src/test_solar_http.py`에서 실제 OpenAI 호환 SDK와 로컬 HTTP 서버로 일반 응답, 단일·연속 tool call, 오류 응답을 검증했다.
- `src/test_integration.py`에서 임시 fixture 다운로드→전처리→분석→Streamlit 로딩을 검증했다.
- `run_all.py`에 회귀·Solar mock·E2E 테스트를 포함했다.

## 검증 결과

- `python run_all.py` (프로젝트 `.venv`): 통과, 16개 단계(exp9 포함), exit code 0. `--skip-exp9`로 실행하면 15개 단계
- `python -m compileall -q .`: 통과
- `pip check`: 통과
- `git diff --check`: 통과
- Streamlit health endpoint: HTTP 200
- Solar mock 통합: 통과
- 실제 Solar API: 이 작업 환경에는 키가 없어 실행하지 않음. 실제 호출 검증은 PR #5(2026-12-04)에서 처음 완료했고, PR #6·#7 이후에도 다시 실행했다(누적 시연 질문 7개 × 5회, 35회 모두 Solar 답변 채택, 답변 속 숫자 937개 중 불일치 0, 기록 `data/results/agent_runs.jsonl`)

실행 명령은 `.venv\\Scripts\\python.exe run_all.py`, `-m compileall -q .`, `-m pip check`, `git diff --check`이며 모두 통과했다. `Streamlit /_stcore/health`도 HTTP 200이었다.

## 생성·수정된 주요 파일

핵심 수정은 `app.py`, `src/agent.py`, `src/download_raw.py`, `src/preprocess.py`, `src/normalize.py`, `run_all.py`, `requirements.txt`이며, 공통 파서·매처와 회귀/통합 테스트를 `src/input_parser.py`, `src/tech_matching.py`, `src/test_*.py`에 추가했다.

미해결 항목과 다음 담당자에게 전달할 정확한 조치는 `docs/UNRESOLVED_HANDOFF.md`에 복사 가능한 형태로 정리했다.

## 후속 수정 (improve/handoff-fix)

- 근거 문장·근거 공고 수: 본문에 기준명 대신 기술 사전의 다른 표기(예: NestJS → Nest.js)가 적힌 공고도 근거로 인정한다. 한글 표기는 더 긴 다른 기술 표기와 겹치면 제외한다(자바스크립트는 Java 근거 아님, 스프링부트는 Spring 근거 아님). 예: 전체 공고 Node.js+NestJS 근거 41건 → 70건
- 본문에 기술 이름이 아예 없는 공고(기술 목록에만 있는 공고)는 계속 근거에서 제외한다. 그래서 근거 공고 수는 연관규칙의 지지도(기술 목록 기준)보다 작을 수 있다
- 실제 Solar 검증 상태를 바로잡음(위 '검증 결과', `docs/UNRESOLVED_HANDOFF.md` 1번)

## 정비호 제안 반영 (improve/evidence-exp9)

- 추천 근거 판정: 추천 기술 하나의 등장 공고 수 대신, 대표 규칙의 조건 기술과 추천 기술이 모두 같은 공고 본문에 나온 공고 수로 판정한다(10건 이상이면 근거 충분, 조건을 넓혀 다시 조회할 때도 같은 조합). 보유 기술에서 이어지는 규칙이 없는 기술은 '추천 규칙 없음'으로 표시한다
- 본문 boilerplate(하단 추천공고·태그) 제거 함수를 `tech_matching.posting_body`로 옮겨 전처리와 근거 조회가 함께 쓴다
- 회사명·제목 결측 공고 보존은 본 분석에 넣지 않고 비교 실험 exp9로 제시한다(`preprocess.KEEP_INCOMPLETE`, 기본값 False). 본 분석 결과 파일은 바뀌지 않는다. 비교 결과와 판단 근거는 `docs/analysis_questions.md`의 '버린 것이 결과에 주는 영향'

## 깨끗한 clone 재현 확인 (2026-12-08, main `0f36f89`)

- 환경: Linux, Python 3.13.18, 새 venv에 `requirements.txt` 설치, `.env` 없음(API 키 없이 실행)
- 데이터: `master_merged_v5.json` 크기·SHA-256 일치
- `python run_all.py --skip-exp9`: 15개 단계 모두 통과, 85.9초
- `python src/exp9_keep_incomplete.py`: 155.5초
- 결과: 파이프라인이 다시 쓰는 커밋 파일 16개(`data/results/`의 CSV 15개와 `data/tech_dictionary.json`) 중 15개가 커밋본과 바이트 단위로 같다. 다른 것은 `exp4_apriori_cost.csv`의 실행 시간 한 줄(커밋본 0.420초, 이 환경 0.219초)뿐이며, 실행 환경에 따라 달라지는 값이다
- `src/test_regressions.py`는 깨끗한 clone에서 단독으로 실행하면 `data/results/rules.json`이 없어 실패했다. 검사 2개가 가짜 데이터 블록 밖에서 실제 파일을 읽고 있었기 때문이다. `run_all.py` 안에서는 그 시점에 rules.json이 이미 만들어져 있어 통과했으므로 드러나지 않았다. 두 검사를 가짜 데이터 블록 안으로 옮겨, 데이터 없이 단독 실행해도 전부 통과한다

# 미해결 항목 상세 인수인계

아래 내용은 그대로 복사해 다음 담당자에게 전달할 수 있다.

## 1. 실제 Solar API function-calling 검증 — 완료

### 현재 상태

해결됨. 이 문서를 쓴 작업 환경에는 `UPSTAGE_API_KEY`가 없어 실제 호출을 하지 못했지만, 실제 호출 검증은 이미 PR #5(2026-12-04)에서 키를 가진 팀원(김경선)의 환경으로 완료했다.

- 모델: `solar-pro4`(실제 제공 모델 `solar-pro4-260806`), 일반 응답·tool call 왕복 모두 성공
- 시연 질문 7개 × 3회: 21회 모두 Solar 답변 채택, 답변 속 숫자 512개 중 도구 값과 불일치 0
- 모호한 표기 확인 질문, 대화 기억, 근거 부족 시 재조회가 실제 호출에서 동작
- 크레딧 부족 403 실패 기록부터 성공 기록까지 `data/results/agent_runs.jsonl`에 보관(키 미포함 확인)
- 이 문서의 변경(타임아웃·오류 처리) 이후의 재검증 결과도 같은 기록 파일에 추가한다

### 키가 없는 환경에서 확인하는 방법

`src/test_solar_http.py`(실제 OpenAI 호환 SDK + 로컬 HTTP mock)와 `src/test_agent_loop.py`·`src/test_app_agent.py`(가짜 응답)로 일반 응답, 단일·연속 tool call, 잘못된 인자·빈 응답·잘못된 JSON, 401/403/429/500, timeout을 확인할 수 있다. 키는 팀원끼리 공유하지 않고, 실제 호출은 키를 가진 팀원이 `python src/run_agent.py --ping` / `--demo`로 실행한다.

## 2. 실제 운영 데이터 재현성

공식 원본으로 로컬 실행은 성공했지만 원본과 대형 산출물은 Git에 넣지 않았다. 재현 환경에서 `python run_all.py`를 실행하고 DNS·프록시·방화벽·디스크를 확인한다. 다운로드 후 지정 SHA-256이 일치할 때만 사용한다.

## 3. 운영 배포 확인

로컬 `streamlit run app.py`와 `/_stcore/health` HTTP 200은 확인했으나, 실제 배포 플랫폼의 Secret 주입, reverse proxy, TLS, 포트, 메모리 제한은 확인하지 않았다. 배포 후 health endpoint와 데이터 없음/API 키 없음/Solar 오류 화면을 각각 확인한다.

## 4. 아직 실행하지 않은 운영 검증

- 실제 다중 사용자 Streamlit 부하
- 운영 계정의 Solar rate limit·월별 비용
- CI 서버의 Windows/Linux 패키지 차이
- 장시간 실행 시 메모리 증가와 대형 데이터 성능

이는 로컬 재현 버그가 아니라 운영 환경과 부하 조건이 필요한 검증이다. 배포 전 별도 부하 테스트와 smoke test가 필요하다.

## 금지사항

- API 키를 메시지·이슈·커밋·스크린샷에 공유하지 않는다.
- 실제 사용자 개인정보를 smoke test 요청으로 보내지 않는다.
- 데이터 부재를 숨기려고 fixture를 운영 데이터 경로에 저장하지 않는다.

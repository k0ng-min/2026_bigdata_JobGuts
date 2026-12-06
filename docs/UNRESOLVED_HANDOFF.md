# 미해결 항목 상세 인수인계

아래 내용은 그대로 복사해 다음 담당자에게 전달할 수 있다.

## 1. 실제 Solar API function-calling 검증

### 현재 상태

실제 Upstage Solar 서버에 요청하지 않았다. 작업 환경에 `UPSTAGE_API_KEY`가 없었기 때문이다. 따라서 실제 계정의 인증 성공, 모델 접근 권한, 서버의 실제 tool-call 형식은 아직 확인되지 않았다.

### 이미 검증한 범위

`src/test_solar_http.py`는 실제 OpenAI 호환 SDK 클라이언트와 로컬 HTTP mock을 사용한다. 일반 응답, 단일 tool call, 연속 tool call, 잘못된 tool 인자 JSON, 빈 응답, 잘못된 JSON, 401/403/429/500, timeout, 클라이언트 종료를 검증했다. 미해결 범위는 실제 계정·네트워크뿐이다.

### 해결 절차

1. 키를 채팅에 보내지 말고 프로젝트 로컬 `.env` 또는 배포 Secret에 `UPSTAGE_API_KEY`를 설정한다.
2. `git check-ignore .env`로 Git 추적 대상이 아닌지 확인한다.
3. 사용자 데이터가 아닌 단순 기술 질의 한 건으로 `SolarAgent`를 호출한다.
4. tool 호출이 필요한 질의에서 도구 실행 후 최종 응답까지 확인한다.
5. 401/403은 키·계정 권한, 모델 오류는 `UPSTAGE_MODEL`을 확인한다. 429는 rate limit·과금 한도를 확인한다.
6. 로그에는 성공 여부와 상태 코드만 남기고 키·Authorization 헤더·사용자 원문을 남기지 않는다.

완료 기준은 단일 실제 요청과 tool-call 왕복 성공, 실패 시 안전한 401/429/timeout 메시지 표시다.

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

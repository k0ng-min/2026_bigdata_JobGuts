"""
테스트 전용 가짜 LLM (src/fake_llm.py)
======================================
Solar API(크레딧 필요) 없이 에이전트 루프를 끝까지 시험하기 위한 가짜 클라이언트.
OpenAI SDK의 client.chat.completions.create(...) 와 같은 모양으로 응답한다.

정해진 규칙대로 움직인다(실제 모델이 아님 — 화면이나 보고서에 'Solar 답변'으로 쓰지 말 것):
  1) 기술 사전 조회 → 2) 연관규칙 조회 → 3) 상위 2개 기술 근거 조회 → 4) 검증·필터
  5) 검증 결과에 suggested_retry 가 있으면 그 조건으로 연관규칙 조회와 검증을 한 번씩 더
  6) 최종 답변: 도구 결과 숫자로 문장 작성
     mode="bad_number" 이면 일부 숫자를 일부러 틀리게 써서 숫자 검증이 잡아내는지 본다
     mode="no_tools" 이면 도구 없이 바로 답한다
  사용자 입력에 모호한 약어가 있어 확인이 필요하면, 최종 답변에서 확인 질문을 한다.
"""
from __future__ import annotations

import json
import re
from types import SimpleNamespace


class _ToolCall:
    def __init__(self, i: int, name: str, args: dict):
        self.id = f"call_{i}"
        self.type = "function"
        self.function = SimpleNamespace(name=name, arguments=json.dumps(args, ensure_ascii=False))

    def model_dump(self) -> dict:
        return {"id": self.id, "type": self.type,
                "function": {"name": self.function.name, "arguments": self.function.arguments}}


def _reply(content: str = "", tool_calls=None):
    msg = SimpleNamespace(content=content, tool_calls=tool_calls or None)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


class FakeChatClient:
    def __init__(self, mode: str = "normal"):
        self.mode = mode
        self.calls = 0
        self.seen_messages: list[list[dict]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    # -- 대화 기록에서 필요한 정보 읽기
    @staticmethod
    def _parse_techs(raw: str) -> list[str]:
        from input_parser import parse_techs
        from normalize import ALIASES
        return parse_techs(raw, set(ALIASES) | set(ALIASES.values()))

    @staticmethod
    def _user_conditions(messages: list[dict]) -> dict:
        text = next(m["content"] for m in messages if m["role"] == "user")
        get = lambda key: re.search(rf"{key}: (.*)", text).group(1).strip()  # noqa: E731
        techs = FakeChatClient._parse_techs(get("보유 기술 입력"))
        job, career = get("관심 직무"), get("경력 구분")
        return {"techs": techs, "job_group": None if job == "선택 안 함" else job,
                "career_group": None if career == "선택 안 함" else career, "text": text}

    @staticmethod
    def _tool_results(messages: list[dict]) -> list[tuple[str, dict]]:
        names = {}
        for m in messages:
            if m["role"] == "assistant" and m.get("tool_calls"):
                for tc in m["tool_calls"]:
                    names[tc["id"]] = tc["function"]["name"]
        return [(names[m["tool_call_id"]], json.loads(m["content"]))
                for m in messages if m["role"] == "tool"]

    def _create(self, model, messages, tools=None, temperature=None, **_):
        self.calls += 1
        self.seen_messages.append(messages)
        first_user = next(m["content"] for m in messages if m["role"] == "user")
        if "[사용자 조건]" not in first_user:  # 연결 테스트(run_agent.py --ping)
            m = re.search(r"보유 기술 입력: (.*)", first_user)
            if tools and m:
                techs = self._parse_techs(m.group(1))
                return _reply("", [_ToolCall(0, "lookup_tech_dict", {"techs": techs})])
            return _reply("ok")
        cond = self._user_conditions(messages)
        done = self._tool_results(messages)
        names = [n for n, _ in done]
        i = len(done)
        scope = {k: cond[k] for k in ("job_group", "career_group") if cond[k]}

        if self.mode == "no_tools":
            return _reply("Spring Boot를 추천합니다. Interest +0.50입니다.")
        if "lookup_tech_dict" not in names:
            return _reply("사용자 기술을 표준명으로 바꾼다.",
                          [_ToolCall(i, "lookup_tech_dict", {"techs": cond["techs"]})])
        lookup = next(r for n, r in done if n == "lookup_tech_dict")
        owned = lookup.get("resolved_techs", [])
        if not owned:
            q = "; ".join(x.get("question", "") for x in lookup.get("needs_user_confirmation", []))
            return _reply(f"확인이 필요합니다: {q}")
        if "search_association_rules" not in names:
            return _reply("조건에 맞는 연관규칙을 조회한다.",
                          [_ToolCall(i, "search_association_rules", {"techs": owned, **scope})])
        rules = [r for n, r in done if n == "search_association_rules"]
        recs = rules[-1].get("recommendations", [])
        if "get_posting_evidence" not in names and recs:
            return _reply("상위 추천 기술의 실제 공고 근거를 확인한다.",
                          [_ToolCall(i + k, "get_posting_evidence",
                                     {"techs": owned + [x["tech"]], **scope, "max_results": 2})
                           for k, x in enumerate(recs[:2])])
        if "verify_and_filter_results" not in names:
            return _reply("보유 기술 제외와 근거 수를 검증한다.",
                          [_ToolCall(i, "verify_and_filter_results",
                                     {"recommended_techs": [x["tech"] for x in recs],
                                      "owned_techs": owned, **scope})])
        verifies = [r for n, r in done if n == "verify_and_filter_results"]
        retry = verifies[0].get("suggested_retry")
        if retry is not None and len(rules) == 1:
            args = {"techs": owned, **{k: v for k, v in retry.items() if v}}
            return _reply("근거 부족이 과반이라 조건을 넓혀 다시 조회한다.",
                          [_ToolCall(i, "search_association_rules", args)])
        if retry is not None and len(verifies) == 1:
            args = {"recommended_techs": [x["tech"] for x in recs], "owned_techs": owned,
                    **{k: v for k, v in retry.items() if v}}
            return _reply("넓힌 조건으로 근거 수를 다시 검증한다.",
                          [_ToolCall(i, "verify_and_filter_results", args)])
        return _reply(self._final_answer(lookup, rules[-1], verifies[-1], len(rules) > 1))

    def _final_answer(self, lookup, rules, verify, widened: bool) -> str:
        recs = rules.get("recommendations", [])[:3]
        lines = []
        if lookup.get("needs_user_confirmation"):
            lines.append("확인 질문: " + "; ".join(x.get("question", "")
                                                for x in lookup["needs_user_confirmation"]))
        if widened:
            lines.append(f"근거가 부족해 조건을 넓혀 다시 조회했습니다(범위: {rules['scope']}).")
        for k, x in enumerate(recs):
            conf, inter = x["confidence"], x["interest"]
            if self.mode == "bad_number" and k == 0:
                conf, inter = conf + 0.2, inter + 0.15  # 일부러 틀린 숫자
            lines.append(f"- {x['tech']}: 지지도 {x['support_count']}공고({x['support_ratio']:.1%}), "
                         f"Confidence {conf:.2f}, Interest {inter:+.2f}")
        lines.append(f"근거 공고가 {verify.get('min_evidence_postings', 10)}건 미만이면 자료 부족으로 표시합니다.")
        lines.append("이 결과는 채용공고 내 동시 언급 통계이며, 학습 선후관계나 취업 성공을 보장하지 않습니다.")
        return "\n".join(lines)

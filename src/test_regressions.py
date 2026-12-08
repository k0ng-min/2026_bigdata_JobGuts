"""Fast regression tests for input, text matching, and pinned downloads.

Uses installed runtime dependencies with a tiny in-memory backend.  No network,
Solar API, or production dataset is used.
"""
from __future__ import annotations

import hashlib
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import download_raw
from input_parser import parse_techs
from tech_matching import text_pattern


def check(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)
    print(f"[PASS] {name}")


def test_input_parser() -> None:
    known = {"java", "spring", "spring boot", "react native", "sql server", "ci/cd", "html", "css",
             "c++", "c#", ".net", "node.js"}
    check("comma and CRLF preserve multi-word names",
          parse_techs(" Spring Boot,\r\nReact Native ", known) == ["Spring Boot", "React Native"])
    check("legacy whitespace input remains supported",
          parse_techs("Java Spring", known) == ["Java", "Spring"])
    check("known multi-word whitespace input remains one item",
          parse_techs("SQL Server", known) == ["SQL Server"])
    check("slash separates only an unknown combined item",
          parse_techs("HTML/CSS, CI/CD", known) == ["HTML", "CSS", "CI/CD"])
    check("punctuation-heavy names are preserved",
          parse_techs("C++ C# .NET Node.js", known) == ["C++", "C#", ".NET", "Node.js"])
    check("unknown multi-word names remain intact",
          parse_techs("New Vector Engine", known) == ["New Vector Engine"])
    check("explicit items are not greedily rewritten",
          parse_techs("Java Spring, New Vector Engine, ACME/Engine", known)
          == ["Java Spring", "New Vector Engine", "ACME/Engine"])
    check("partially known long names remain intact",
          parse_techs("Java Custom Engine", known) == ["Java Custom Engine"])
    check("empty separators are ignored", parse_techs(", ,\r\n", known) == [])


def test_matcher() -> None:
    cases = [
        ("Java", "Java 개발", True), ("Java", "JavaScript 개발", False),
        ("Java", "JavaFX", False), ("Java", "Java-like", False),
        ("React", "React Native", False), ("React", "React, Vue", True),
        ("Spring", "Spring Boot", False), ("C", "C++ 및 C#", False),
        ("C", "C 언어", True), ("Go", "go 개발", True), ("Go", "Go 언어", True),
        ("AI", "ai 기반", True), ("AI", "AI 기반", True),
        ("C++", "ABC++", False), ("C#", "ABC#", False),
        (".NET", "ASP.NET", False), (".NET", "(.net) 개발", True),
        ("Node.js", "NodeXjs", False), ("Node.js", "<li>node.js</li>", True),
        ("React Native", "React Native와 함께", True),
        ("Spring Boot", "(Spring Boot)/SQL", True),
        ("Java", "Java-Spring", True), ("Java", "Java EE", True),
        ("React", "React-Native", False), ("Spring", "Spring-Boot", False),
        ("SQL", "MySQL", False), ("SQL", "SQL/Java", True),
        ("R", "R 분석", True), ("R", "REST", False), ("ML", "ml 모델", True),
        ("AI", "RAIL", False), ("C++", "(c++)", True), ("C#", "C#으로 개발", True),
    ]
    for tech, text, expected in cases:
        check(f"matcher {tech!r} in {text!r}", bool(text_pattern(tech).search(text)) is expected)


class _Response:
    def __init__(self, chunks: list[bytes], content_length: int | None = None, encoding: str = "identity"):
        self.chunks = chunks
        self.headers = {} if content_length is None else {"content-length": str(content_length)}
        self.headers["content-encoding"] = encoding

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def raise_for_status(self):
        return None

    def iter_content(self, chunk_size: int):
        yield from self.chunks


def test_atomic_download() -> None:
    payload = b"verified payload"
    digest = hashlib.sha256(payload).hexdigest()
    with tempfile.TemporaryDirectory() as directory:
        dest = Path(directory) / "dataset.json"
        dest.write_bytes(b"old verified data")
        old = (download_raw.DEST, download_raw.EXPECTED_BYTES, download_raw.EXPECTED_SHA256)
        try:
            download_raw.DEST = dest
            download_raw.EXPECTED_BYTES = len(payload)
            download_raw.EXPECTED_SHA256 = digest
            with mock.patch.object(download_raw.requests, "get", return_value=_Response([payload], len(payload))):
                check("corrupt destination is replaced only after verification", download_raw.ensure_download() == dest)
            check("replacement contains verified bytes", dest.read_bytes() == payload)
            with mock.patch.object(download_raw.requests, "get", side_effect=AssertionError("unexpected network")):
                check("valid destination skips network", download_raw.ensure_download() == dest)

            for response in (_Response([payload]), _Response([payload], 5, "gzip")):
                dest.unlink()
                with mock.patch.object(download_raw.requests, "get", return_value=response):
                    download_raw.ensure_download()
                check("chunked or decoded compressed response verifies", dest.read_bytes() == payload)

            dest.write_bytes(b"keep this file")
            with mock.patch.object(download_raw.requests, "get", return_value=_Response([b"bad"], 3)):
                try:
                    download_raw.ensure_download()
                except RuntimeError:
                    pass
                else:
                    raise AssertionError("hash mismatch must fail")
            check("failed replacement preserves prior destination", dest.read_bytes() == b"keep this file")
            check("failed download cleans unique partial files", not list(Path(directory).glob("*.part")))

            with mock.patch.object(download_raw.requests, "get", return_value=_Response([payload], 99)):
                try:
                    download_raw.ensure_download()
                except RuntimeError:
                    pass
                else:
                    raise AssertionError("content-length mismatch must fail")
            check("content-length mismatch preserves destination", dest.read_bytes() == b"keep this file")
            for response in (_Response([]), _Response([b""])):
                with mock.patch.object(download_raw.requests, "get", return_value=response):
                    try:
                        download_raw.ensure_download()
                    except RuntimeError:
                        pass
                    else:
                        raise AssertionError("empty response must fail")
                check("empty response preserves destination", dest.read_bytes() == b"keep this file")

            with mock.patch.object(download_raw.requests, "get", side_effect=download_raw.requests.Timeout("offline")):
                try:
                    download_raw.ensure_download()
                except download_raw.requests.Timeout:
                    pass
                else:
                    raise AssertionError("timeout must propagate")
            check("timeout cleans partial file", not list(Path(directory).glob("*.part")))

            with mock.patch.object(download_raw.requests, "get", return_value=_Response([payload])), \
                    mock.patch.object(download_raw.os, "replace", side_effect=PermissionError("locked")):
                try:
                    download_raw.ensure_download()
                except PermissionError:
                    pass
                else:
                    raise AssertionError("replace failure must propagate")
            check("replace failure preserves destination and cleans partial",
                  dest.read_bytes() == b"keep this file" and not list(Path(directory).glob("*.part")))

            download_raw.EXPECTED_SHA256 = "invalid"
            with mock.patch.object(download_raw.requests, "get") as request:
                try:
                    download_raw.ensure_download()
                except ValueError:
                    pass
                else:
                    raise AssertionError("invalid pin must fail")
                check("invalid pin rejected before network", not request.called)
            download_raw.EXPECTED_SHA256 = digest.upper()
            dest.write_bytes(payload)
            check("uppercase digest accepted", download_raw.verify(dest))

            dest.unlink()
            barrier = threading.Barrier(2)

            class ConcurrentResponse(_Response):
                def iter_content(self, chunk_size):
                    barrier.wait(timeout=5)
                    yield payload

            with mock.patch.object(download_raw.requests, "get", side_effect=lambda *a, **kw: ConcurrentResponse([])):
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(download_raw.ensure_download) for _ in range(2)]
                    check("concurrent downloads both succeed", all(f.result(timeout=10) == dest for f in futures))
            check("concurrent downloads leave verified file and no partials",
                  dest.read_bytes() == payload and not list(Path(directory).glob("*.part")))
        finally:
            download_raw.DEST, download_raw.EXPECTED_BYTES, download_raw.EXPECTED_SHA256 = old


def test_evidence() -> None:
    import agent
    import pandas as pd

    backend = {
        "mapping": {"Java": "Java", "Spring": "Spring"},
        "aliases": {"java": "Java", "spring": "Spring"},
        "context_verified": {}, "canonical_universe": {"Java", "Spring"},
        "posting_techs": [{"Java", "Spring"}, {"Java", "Spring"}],
        "df": pd.DataFrame([
            {"source": "test", "job_id": str(i), "company": "test", "title": "test",
             "job_group": "Backend", "career_group_kr": "test", "raw_text": text}
            for i, text in enumerate(("JavaScript and Spring", "Java and Spring"))
        ]),
    }
    with mock.patch.object(agent, "get_backend", return_value=backend):
        check("partial textual evidence is rejected",
              agent._evidence_sentence("JavaScript and Spring", ["Java", "Spring"]) == "")
        check("all requested technologies are excerpted",
              "Java and Spring" in agent._evidence_sentence("Java and Spring", ["Java", "Spring"]))
        result = agent.get_posting_evidence(["Java", "Spring"], max_results=None)
        check("evidence counts exclude list-only matches",
              result["matched_postings"] == len(result["evidence"]) == 1
              and result["evidence"][0]["posting_id"] == "test:1")
        check("unknown requested item cannot silently narrow the query",
              "error" in agent.get_posting_evidence(["Java", "New Unknown Engine"]))

        rules = {"recommendations": [{"tech": "Spring", "antecedent": ["Java"]}]}
        paired = backend["df"].iloc[[1]]
        for n in (9, 10):
            rows = pd.concat([paired] * n, ignore_index=True)
            distractors = pd.concat([
                paired.assign(raw_text="JavaScript and Spring"),
                paired.assign(raw_text="Java 관련 태그 Spring"),
                paired.assign(job_group="Frontend"),
                paired.assign(career_group_kr="another"),
            ])
            backend["df"] = pd.concat([rows, distractors], ignore_index=True)
            verified = agent.verify_and_filter_results(
                ["Spring"], ["Java", "unrelated"], "Backend", "test",
                recommendations=rules["recommendations"])
            if n == 9:
                check("broader scope keeps the job filter and rule combination",
                      "Spring 10건" in verified["relaxation_note"])
            group = "kept" if n == 10 else "insufficient"
            item, = verified[group]
            evidence = agent.get_posting_evidence(item["evidence_techs"], "Backend", "test",
                                                  max_results=None)
            check(f"representative rule evidence threshold {n}",
                  item["evidence_techs"] == ["Java", "Spring"]
                  and n == item["evidence_postings"] == len(evidence["evidence"]))


def test_fake_input_and_client_lifecycle() -> None:
    import sys
    import agent
    from fake_llm import FakeChatClient

    reply = FakeChatClient().chat.completions.create(
        model="fake", tools=[{}],
        messages=[{"role": "user", "content": "보유 기술 입력: Spring Boot, React Native"}])
    import json
    check("fake model preserves multi-word tool arguments",
          json.loads(reply.choices[0].message.tool_calls[0].function.arguments)["techs"]
          == ["Spring Boot", "React Native"])
    client = mock.Mock()
    with mock.patch.dict(sys.modules, {"openai": mock.Mock(OpenAI=mock.Mock(return_value=client))}):
        instance = agent.SolarAgent(api_key="test-only", model="test")
        instance.close()
        check("owned HTTP client is closed", client.close.call_count == 1)
    external = mock.Mock()
    agent.SolarAgent(client=external, model="test").close()
    check("injected client lifetime belongs to caller", not external.close.called)


if __name__ == "__main__":
    test_input_parser()
    test_matcher()
    test_atomic_download()
    test_evidence()
    test_fake_input_and_client_lifecycle()
    print("REGRESSION TESTS: ALL PASS")

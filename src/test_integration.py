"""Isolated fixture pipeline and Streamlit error-path integration tests."""
import hashlib
import json
import os
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

import agent
import apriori_analysis as aa
import download_raw as dl
import normalize as norm
import preprocess as pp
from test_regressions import _Response
from test_solar_http import reply, server

APP = str(Path(__file__).resolve().parents[1] / "app.py")


class IntegrationTests(unittest.TestCase):
    def tearDown(self):
        st.cache_resource.clear()

    def test_fixture_pipeline_and_ui(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            base = Path(directory)
            raw, processed, results = base / "raw.json", base / "processed", base / "results"
            dictionary = base / "dictionary.json"
            payload = json.dumps([
                {"source": "fixture", "job_id": str(i), "company": "Fixture Co", "title": "백엔드 개발자",
                 "raw_text": f"경력무관 백엔드 개발자. {' '.join(techs)} 기술로 개발합니다. 테스트 공고 번호 {i}.",
                 "experience_level": "경력무관", "location": "fixture",
                 "final_techs": techs, "hard_skills": techs}
                for i in range(48)
                for techs in [["Java", "Spring"] if i < 24 else ["Python", "Django"]]
            ], ensure_ascii=False).encode()
            changes = [
                (dl, "DEST", raw), (dl, "EXPECTED_BYTES", len(payload)),
                (dl, "EXPECTED_SHA256", hashlib.sha256(payload).hexdigest()),
                (pp, "RAW_PATH", raw), (pp, "PROCESSED_DIR", processed),
                (pp, "CLEANED_PATH", processed / "cleaned_jobs.parquet"),
                (pp, "REVIEW_PATH", processed / "review_needed.csv"),
                (norm, "CLEANED_PATH", processed / "cleaned_jobs.parquet"),
                (norm, "DICT_PATH", dictionary), (norm, "PENDING_PATH", processed / "pending.csv"),
                (aa, "CLEANED_PATH", processed / "cleaned_jobs.parquet"),
                (aa, "DICT_PATH", dictionary), (aa, "RESULTS_DIR", results),
                (agent, "CLEANED_PATH", processed / "cleaned_jobs.parquet"),
                (agent, "DICT_PATH", dictionary), (agent, "RULES_PATH", results / "rules.json"),
                (agent, "_BACKEND", {}),
            ]
            for module, name, value in changes:
                stack.enter_context(patch.object(module, name, value))
            stack.enter_context(patch.object(dl.requests, "get", return_value=_Response([payload])))
            self.assertEqual(pp.main(), 0)
            self.assertEqual(norm.main(), 0)
            self.assertEqual(aa.main(), 0)
            self.assertEqual(len(agent.get_backend()["df"]), 48)
            self.assertTrue(agent.search_association_rules(["Java"])["recommendations"])
            self.assertEqual(agent.get_posting_evidence(["Java", "Spring"])["matched_postings"], 24)
            st.cache_resource.clear()
            stack.enter_context(patch.dict(os.environ, {"JOBGUTS_FAKE_LLM": "1"}))
            app = AppTest.from_file(APP, default_timeout=60).run()
            self.assertFalse(app.exception)
            app.text_input[0].set_value("Java")
            app.run().button[0].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.dataframe)

    def test_missing_and_invalid_data_messages(self):
        with tempfile.TemporaryDirectory() as directory:
            for name in ("DICT_PATH", "RULES_PATH", "CLEANED_PATH"):
                st.cache_resource.clear()
                with self.subTest(name=name), patch.object(agent, "_BACKEND", {}), \
                        patch.object(agent, name, Path(directory) / "missing"):
                    # Reproduce the actual data error before checking UI handling.
                    with self.assertRaises(FileNotFoundError):
                        agent.get_backend()
                    app = AppTest.from_file(APP).run()
                    self.assertFalse(app.exception)
                    self.assertTrue(any("분석 데이터" in e.value for e in app.error))
                    self.assertIn("python run_all.py", app.code[0].value)
                    self.assertNotIn(directory, " ".join(e.value for e in app.error))
            invalid = Path(directory) / "invalid.json"
            invalid.write_text("{invalid", encoding="utf-8")
            st.cache_resource.clear()
            with patch.object(agent, "_BACKEND", {}), patch.object(agent, "RULES_PATH", invalid):
                app = AppTest.from_file(APP).run()
                self.assertFalse(app.exception)
                self.assertTrue(app.error)

    def test_http_errors_and_missing_key_keep_local_results(self):
        for status, body in [(s, {"error": {"message": "private-test-body"}}) for s in (401, 429, 500)] + [(200, reply(content="")), (200, b"not-json")]:
            st.cache_resource.clear()
            with self.subTest(status=status), server([(status, body, 0)]) as (url, calls), \
                    patch.object(agent, "UPSTAGE_BASE_URL", url), \
                    patch.object(agent, "load_api_key", return_value="local-test-key"), \
                    patch.dict(os.environ, {"JOBGUTS_FAKE_LLM": "0"}):
                app = AppTest.from_file(APP, default_timeout=60).run()
                app.text_input[0].set_value("Java, Spring")
                app.run().button[0].click().run()
                self.assertFalse(app.exception)
                self.assertTrue(app.dataframe)
                self.assertTrue(app.error)
                self.assertEqual(len(calls), 1)
                self.assertNotIn("private-test-body", " ".join(e.value for e in app.error))
        st.cache_resource.clear()
        with patch.object(agent, "load_api_key", return_value=None), \
                patch.dict(os.environ, {"JOBGUTS_FAKE_LLM": "0"}):
            app = AppTest.from_file(APP, default_timeout=60).run()
            app.text_input[0].set_value("Java, Spring")
            app.run().button[0].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.dataframe)
            self.assertTrue(any("UPSTAGE_API_KEY" in e.value for e in app.error))

    def test_timeout_is_shown_without_breaking_ui(self):
        from openai import OpenAI

        with server([(200, reply(), .5)]) as (url, calls), \
                patch.object(agent, "UPSTAGE_BASE_URL", url), \
                patch.object(agent, "load_api_key", return_value="local-test-key"), \
                patch.dict(os.environ, {"JOBGUTS_FAKE_LLM": "0"}), \
                patch("openai.OpenAI", side_effect=lambda **kw: OpenAI(**{**kw, "timeout": .05})):
            app = AppTest.from_file(APP, default_timeout=60).run()
            app.text_input[0].set_value("Java, Spring")
            app.run().button[0].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.dataframe)
            self.assertTrue(any("시간" in e.value for e in app.error))


if __name__ == "__main__":
    unittest.main(verbosity=2)

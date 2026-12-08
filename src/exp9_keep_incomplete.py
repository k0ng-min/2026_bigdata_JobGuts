"""exp9 — 버린 것의 영향: 회사명·제목이 없는 공고까지 포함하면 결과가 어떻게 달라지는가.

본 분석은 회사명·제목이 없는 공고(대부분 saramin)와 경력 미확정 공고를 뺀다. 이 실험은
그 공고를 포함한 파이프라인(전처리 → 정규화 → Apriori)을 임시 폴더에서 따로 돌려, 본 분석
결과(data/results)와 분석 질문 1~4의 핵심 수치를 나란히 비교한다. 본 분석 파일은 바꾸지 않는다.

포함 규칙(preprocess.KEEP_INCOMPLETE): 출처·공고 ID·본문 30자 이상이면 보존하고, 새로 포함된
공고의 기술은 final_techs·hard_skills 후보 중 본문에서 확인된 것만 쓴다. 경력 미확정 공고는
전체·직무별 분석에만 들어간다.

    python src/exp9_keep_incomplete.py   ->  data/results/exp9_keep_incomplete.csv
"""
from __future__ import annotations

import csv
import json
import re
import sys
import tempfile
import time
from collections import defaultdict
from contextlib import ExitStack, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import apriori_analysis as aa  # noqa: E402
import experiments as ex  # noqa: E402
import normalize as norm  # noqa: E402
import preprocess as pp  # noqa: E402

RESULTS_DIR = aa.RESULTS_DIR
OUT_PATH = RESULTS_DIR / "exp9_keep_incomplete.csv"


def read_csv(path: Path) -> list[list[str]]:
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.reader(f))


def metric(rows: list[list[str]], name: str, col: int = 2) -> str:
    return next(r[col] for r in rows if r and r[0] == name)


def canon_dup_groups(dict_path: Path) -> tuple[int, int]:
    """기준명 수와, 대소문자·공백·기호만 다른 기준명 묶음 수(같은 기술이 따로 세어질 위험)."""
    with open(dict_path, encoding="utf-8-sig") as f:
        d = json.load(f)
    canon = set(d["resolved_mapping"].values()) | set(d["data_verified_canonicals"])
    groups = defaultdict(set)
    for c in canon:
        groups[re.sub(r"[\s\-_.]", "", c.lower())].add(c)
    return len(canon), sum(len(v) > 1 for v in groups.values())


def summarize(results: Path, dict_path: Path, cleaned_rows: int) -> dict:
    m = read_csv(results / "comparison1_normalization_metrics.csv")
    e1 = {r[0]: r for r in read_csv(results / "exp1_holdout.csv")[1:]}
    hdr = read_csv(results / "exp1_holdout.csv")[0]
    i5 = hdr.index("hit@5_평균")
    e2 = read_csv(results / "exp2_null_model.csv")[1:]
    real = next(r for r in e2 if r[0] == "실제 장바구니")
    nulls = [int(r[2]) for r in e2 if r[0].startswith("무작위")]
    e8 = next(r for r in read_csv(results / "exp8_bundles.csv")[1:] if r[0] == "0.3")
    n_canon, n_dup = canon_dup_groups(dict_path)
    keep20 = metric(m, "상위 20규칙 유지(Interest순)")
    return {
        "cleaned": cleaned_rows,
        "baskets": metric(m, "분석 공고 집합(장바구니 수)"),
        "canon": n_canon, "dup": n_dup,
        "rules": int(metric(m, "연관규칙 수(conf≥0.2)")),
        "q1": keep20, "q1_changed": int(keep20.split("/")[0]) < 10,
        "hit5": {k: float(e1[k][i5]) for k in ("interest", "confidence", "lift", "popularity")},
        "q3": (min(nulls) / int(real[2]), max(nulls) / int(real[2])),
        "q4": e8[4],
    }


def run_expanded(tmp: Path) -> tuple[Path, Path, int]:
    processed, results, dictionary = tmp / "processed", tmp / "results", tmp / "tech_dictionary.json"
    cleaned = processed / "cleaned_jobs.parquet"
    changes = [
        (pp, "KEEP_INCOMPLETE", True), (pp, "PROCESSED_DIR", processed),
        (pp, "CLEANED_PATH", cleaned), (pp, "REVIEW_PATH", processed / "review_needed.csv"),
        (norm, "CLEANED_PATH", cleaned), (norm, "DICT_PATH", dictionary),
        (norm, "PENDING_PATH", processed / "pending_techs.csv"),
        (aa, "CLEANED_PATH", cleaned), (aa, "DICT_PATH", dictionary), (aa, "RESULTS_DIR", results),
        (ex, "RESULTS_DIR", results),
    ]
    with ExitStack() as stack:
        for module, name, value in changes:
            stack.enter_context(patch.object(module, name, value))
        log = StringIO()
        with redirect_stdout(log):
            for step in (pp.main, norm.main, aa.main):
                if step() != 0:
                    print(log.getvalue()[-3000:])
                    raise SystemExit(f"[exp9] {step.__module__} 실패")
            df, mapping = aa.load_data()
            baskets = aa.baskets_from(aa.build_universe(df), mapping)
            real = aa.analyze(baskets, ex.BASE_MIN_SUPPORT)
            ex.exp1_holdout(baskets)
            ex.exp2_null_model(baskets, real["rules"])
            ex.exp8_bundles(baskets, real["rules"])
        import pandas as pd
        n_cleaned = len(pd.read_parquet(cleaned))
    return results, dictionary, n_cleaned


def main() -> int:
    t0 = time.perf_counter()
    print("=" * 74)
    print("exp9 버린 것의 영향: 회사명·제목 결측 공고 포함 비교 (임시 폴더에서 별도 실행)")
    print("=" * 74)
    import pandas as pd
    base = summarize(RESULTS_DIR, aa.DICT_PATH, len(pd.read_parquet(aa.CLEANED_PATH)))
    with tempfile.TemporaryDirectory() as directory:
        results, dictionary, n_cleaned = run_expanded(Path(directory))
        wide = summarize(results, dictionary, n_cleaned)

    def hit(s: dict) -> str:
        h = s["hit5"]
        return (f"Interest {h['interest']:.3f} / Confidence {h['confidence']:.3f} / "
                f"Lift {h['lift']:.3f} / 인기순 {h['popularity']:.3f}")

    def q3(s: dict) -> str:
        return f"{s['q3'][0]:.0%}~{s['q3'][1]:.0%}"

    def judge(s: dict) -> str:
        return "바뀐다" if s["q1_changed"] else "안 바뀐다"

    rows = [
        ["분석에 남은 공고", f"{base['cleaned']:,}", f"{wide['cleaned']:,}", "출처·ID·본문만 있으면 보존"],
        ["분석 장바구니", base["baskets"], wide["baskets"], ""],
        ["기술 사전 기준명 수", f"{base['canon']:,}", f"{wide['canon']:,}", ""],
        ["표기만 다른 기준명 묶음(예: WiFi/Wi-Fi)", base["dup"], wide["dup"],
         "늘수록 같은 기술이 따로 세어진다(정규화 품질 저하)"],
        ["연관규칙 수(conf≥0.2)", f"{base['rules']:,}", f"{wide['rules']:,}", ""],
        ["질문 1: Interest 상위 20 중 정규화 후 유지", f"{base['q1']} ({judge(base)})",
         f"{wide['q1']} ({judge(wide)})",
         "결론 같음" if base["q1_changed"] == wide["q1_changed"] else "결론이 달라짐 — 사전 품질 차이와 함께 해석"],
        ["질문 2: hit@5", hit(base), hit(wide),
         "결론 같음(Interest≈Confidence, Lift는 인기순 수준)"
         if abs(wide["hit5"]["interest"] - wide["hit5"]["confidence"]) < 0.02 else "결론 확인 필요"],
        ["질문 3: Interest≥0.1 규칙 중 무작위로도 나오는 비율", q3(base), q3(wide), ""],
        ["질문 4: Interest 상위 30 중 원래 함께 쓰는 묶음", base["q4"], wide["q4"], ""],
    ]
    with open(OUT_PATH, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows([["항목", "본 분석", "결측 공고 포함", "비고"], *rows])
    for r in rows:
        print(f"  {r[0]}: {r[1]}  →  {r[2]}  {r[3]}")
    print(f"완료 ({time.perf_counter() - t0:.1f}초). 결과: data/results/{OUT_PATH.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""
JOBGUTS 분석 보강 실험 (src/experiments.py)
===========================================
입력 : data/processed/cleaned_jobs.parquet, data/tech_dictionary.json (1·2단계 산출물),
       data/raw/master_merged_v5.json 의 preferences(우대사항 문장, exp7만 사용)
출력 : data/results/exp1~exp8_*.csv (요약 CSV는 커밋), data/results/experiments.md

실행 : python src/experiments.py          (전체 약 1~2분, 모든 무작위 과정은 시드 고정)

실험 목록과 루브릭 연결
  exp1  가린 기술 맞히기(hold-out)      : 어떤 지표로 추천해야 하는가 (질문·방법 정당화)
  exp2  무작위 기준선(null model)        : 우연만으로 생기는 규칙의 규모 (무엇을 버렸는가)
  exp3  최소 지지도 민감도               : 기준값을 바꿔도 결론이 유지되는가 (정당화·한계)
  exp4  Apriori 계산 비용                : PCY·SON·Toivonen이 필요 없는 근거 (버린 대안)
  exp5  기술 필드 재현율·정밀도          : hard_skills 선택이 누락까지 고려해도 맞는가 (10주차 약속)
  exp6  공고 적합도 지표 비교            : 자카드 vs 공고 요구 기술 중 보유 비율 (버린 대안)
  exp7  우대 기술 제외 영향              : 필수·우대 구분을 버려도 결과가 같은가 (무엇을 버렸는가)
  exp8  원래 함께 쓰는 묶음              : Interest 상위 규칙 중 묶음 관계 비율 (발견인가 숫자인가)

공통 장바구니 정의는 apriori_analysis.py 와 같다
  (직무 4그룹 × 기술 목록 1개 이상 = 2,499건, 정규화 후 기술 집합).
"""
from __future__ import annotations

import csv
import itertools
import random
import re
import statistics
import sys
import time
import tracemalloc
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import apriori_analysis as aa  # noqa: E402  장바구니·Apriori·규칙 생성 재사용
from bundles import mutual_pairs, rule_in_bundle  # noqa: E402
from normalize import _text_pattern  # noqa: E402  본문 등장 확인 규칙 재사용

RESULTS_DIR = aa.RESULTS_DIR
BASE_MIN_SUPPORT = aa.MIN_SUPPORT_COUNT          # 20공고
SEEDS = [0, 1, 2, 3, 4]                          # 반복 실험 시드(exp1·exp2)
METRICS = ["confidence", "interest", "lift"]


def write_csv(name: str, headers: list[str], rows: list[list]) -> Path:
    path = RESULTS_DIR / name
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)
    return path


def single_rules(rules: list[dict]) -> list[dict]:
    """결과 기술이 1개인 규칙만(추천 단위가 기술 하나이므로)."""
    return [r for r in rules if len(r["consequent"]) == 1]


# ================================================================ exp1 가린 기술 맞히기
def recommend(owned: set[str], rules: list[dict], metric: str, positive_only: bool) -> list[str]:
    """조건 기술이 모두 보유 기술인 규칙만 사용, 결과 기술별 최고 지표값으로 순위."""
    best: dict[str, float] = {}
    for r in rules:
        c = r["consequent"][0]
        if c in owned or not set(r["antecedent"]) <= owned:
            continue
        if positive_only and r["interest"] <= 0:
            continue
        v = r[metric] if r[metric] is not None else 0.0
        if v > best.get(c, float("-inf")):
            best[c] = v
    return sorted(best, key=lambda t: (-best[t], t))


def exp1_holdout(baskets: list[frozenset]) -> list[list]:
    """공고를 학습 80% / 평가 20%로 나누고, 학습 공고로만 규칙을 만든다.
    평가 공고(기술 3개 이상)에서 기술 하나를 가리고 나머지를 '보유 기술'로 넣어
    가린 기술이 추천 상위 k개 안에 들어오는 비율(hit@k)을 지표별로 비교한다.
    기준선: 학습 공고에서 많이 나온 기술 순(인기순)."""
    ks = [1, 3, 5, 10]
    methods = ["confidence", "interest", "lift", "interest(>0만)", "popularity"]
    per_seed: dict[str, list[list[float]]] = {m: [] for m in methods}
    n_eval_list = []
    for seed in SEEDS:
        rng = random.Random(seed)
        idx = list(range(len(baskets)))
        rng.shuffle(idx)
        cut = int(len(idx) * 0.8)
        train = [baskets[i] for i in idx[:cut]]
        test = [baskets[i] for i in idx[cut:] if len(baskets[i]) >= 3]
        min_count = round(BASE_MIN_SUPPORT * len(train) / len(baskets))  # 같은 비율 유지
        rules = single_rules(aa.generate_rules(aa.frequent_itemsets(train, min_count), len(train)))
        pop = [t for t, _ in Counter(i for b in train for i in b).most_common()]
        hits = {m: Counter() for m in methods}
        for b in test:
            hidden = rng.choice(sorted(b))
            owned = set(b) - {hidden}
            ranked = {
                "confidence": recommend(owned, rules, "confidence", False),
                "interest": recommend(owned, rules, "interest", False),
                "lift": recommend(owned, rules, "lift", False),
                "interest(>0만)": recommend(owned, rules, "interest", True),
                "popularity": [t for t in pop if t not in owned],
            }
            for m, lst in ranked.items():
                for k in ks:
                    hits[m][k] += hidden in lst[:k]
        n_eval_list.append(len(test))
        for m in methods:
            per_seed[m].append([hits[m][k] / len(test) for k in ks])

    rows = []
    for m in methods:
        cols = list(zip(*per_seed[m]))  # k별로 시드 값 모음
        row = [m]
        for vals in cols:
            row += [round(statistics.mean(vals), 4), round(min(vals), 4), round(max(vals), 4)]
        rows.append(row)
    headers = ["방법"] + [f"hit@{k}_{s}" for k in ks for s in ("평균", "최소", "최대")]
    write_csv("exp1_holdout.csv", headers, rows)
    print(f"[exp1] 가린 기술 맞히기: 시드 {len(SEEDS)}개, 평가 공고 {min(n_eval_list)}~{max(n_eval_list)}건")
    for r in rows:
        print(f"       {r[0]:<16} hit@5 평균 {r[7]:.3f} (최소 {r[8]:.3f} ~ 최대 {r[9]:.3f})")
    return rows


# ================================================================ exp2 무작위 기준선
def swap_randomize(baskets: list[frozenset], rng: random.Random, swaps_per_item: int = 10) -> list[frozenset]:
    """장바구니 크기와 기술별 등장 횟수는 그대로 두고, 공고 사이에서 기술을 맞바꿔
    '함께 나오는 관계'만 무작위로 만든다(같은 공고 안 중복은 생기지 않게)."""
    bs = [set(b) for b in baskets if b]
    n_items = sum(len(b) for b in bs)
    done, tries = 0, 0
    while done < swaps_per_item * n_items and tries < 50 * swaps_per_item * n_items:
        tries += 1
        i, j = rng.randrange(len(bs)), rng.randrange(len(bs))
        if i == j:
            continue
        x, y = rng.choice(sorted(bs[i])), rng.choice(sorted(bs[j]))  # 정렬: 시드가 같으면 같은 결과
        if x == y or x in bs[j] or y in bs[i]:
            continue
        bs[i].remove(x); bs[i].add(y)
        bs[j].remove(y); bs[j].add(x)
        done += 1
    return [frozenset(b) for b in bs]


def rule_summary(rules: list[dict]) -> dict:
    single = single_rules(rules)
    return {
        "rules": len(rules),
        "interest_ge_0.1": sum(r["interest"] >= 0.1 for r in rules),
        "interest_ge_0.3": sum(r["interest"] >= 0.3 for r in rules),
        "max_interest_single": max((r["interest"] for r in single), default=0.0),
    }


def exp2_null_model(baskets: list[frozenset], real_rules: list[dict]) -> list[list]:
    real = rule_summary(real_rules)
    null_runs = []
    for seed in SEEDS:
        rnd = swap_randomize(baskets, random.Random(seed))
        res = aa.analyze(rnd, BASE_MIN_SUPPORT)
        null_runs.append(rule_summary(res["rules"]))
    null_max = max(r["max_interest_single"] for r in null_runs)
    beyond = sum(1 for r in single_rules(real_rules) if r["interest"] > null_max)
    rows = [["실제 장바구니", real["rules"], real["interest_ge_0.1"], real["interest_ge_0.3"],
             round(real["max_interest_single"], 4), ""]]
    for seed, r in zip(SEEDS, null_runs):
        rows.append([f"무작위(seed {seed})", r["rules"], r["interest_ge_0.1"], r["interest_ge_0.3"],
                     round(r["max_interest_single"], 4), ""])
    rows.append(["실제 단일 결과 규칙 중 무작위 최대 Interest 초과", "", "", "", round(null_max, 4),
                 f"{beyond}/{len(single_rules(real_rules))}"])
    write_csv("exp2_null_model.csv",
              ["장바구니", "규칙 수", "Interest≥0.1", "Interest≥0.3", "단일 결과 최대 Interest", "비고"], rows)
    print(f"[exp2] 무작위 기준선: 규칙 {min(r['rules'] for r in null_runs)}~{max(r['rules'] for r in null_runs)}개 "
          f"(실제 {real['rules']}), Interest≥0.1 {min(r['interest_ge_0.1'] for r in null_runs)}~"
          f"{max(r['interest_ge_0.1'] for r in null_runs)}개 (실제 {real['interest_ge_0.1']}), "
          f"무작위 최대 Interest {null_max:.3f}를 넘는 실제 규칙 {beyond}개")
    return rows


# ================================================================ exp3 최소 지지도 민감도
def exp3_support_sensitivity(baskets: list[frozenset]) -> list[list]:
    def top_keys(rules, key, n=10):
        return {aa.rule_key(r) for r in sorted(rules, key=key)[:n]}

    by_int = lambda r: (-r["interest"], -r["confidence"])  # noqa: E731
    by_conf = lambda r: (-r["confidence"], -r["support_count"])  # noqa: E731
    base_rules = single_rules(aa.analyze(baskets, BASE_MIN_SUPPORT)["rules"])
    base_top = top_keys(base_rules, by_int)
    rows = []
    for s in [10, 15, 20, 30, 50]:
        res = aa.analyze(baskets, s)
        rules = single_rules(res["rules"])
        top_int = sorted(rules, key=by_int)[:10]
        rows.append([
            s, res["n_items_frequent"], len(res["rules"]), len(rules),
            f"{len(top_keys(rules, by_int) & base_top)}/10",
            f"{len(top_keys(rules, by_conf) & top_keys(rules, by_int))}/10",
            f"{min(r['support_count'] for r in top_int)}~{max(r['support_count'] for r in top_int)}",
            ", ".join(recommend({"Java"}, rules, "interest", True)[:5]),
            ", ".join(recommend({"React"}, rules, "interest", True)[:5]),
        ])
    write_csv("exp3_support_sensitivity.csv",
              ["최소 지지도(공고)", "빈발 기술", "규칙 수", "단일 결과 규칙", "Interest 상위10 중 기준(20) 유지",
               "Confidence∩Interest 상위10", "Interest 상위10의 지지도 범위",
               "Java 입력 추천 상위5", "React 입력 추천 상위5"], rows)
    print("[exp3] 최소 지지도 민감도: " + ", ".join(f"{r[0]}공고→규칙 {r[2]}개(상위10 유지 {r[4]})" for r in rows))
    return rows


# ================================================================ exp4 Apriori 계산 비용
def exp4_apriori_cost(baskets: list[frozenset]) -> list[list]:
    times = []
    for _ in range(5):
        t = time.perf_counter()
        aa.analyze(baskets, BASE_MIN_SUPPORT)
        times.append(time.perf_counter() - t)
    tracemalloc.start()
    freq = aa.frequent_itemsets(baskets, BASE_MIN_SUPPORT)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    n_items_all = len({i for b in baskets for i in b})
    n_f1 = len(freq[1])
    pair_slots = n_f1 * (n_f1 - 1) // 2
    counted_pairs = len({frozenset(c) for b in baskets
                         for c in itertools.combinations(sorted(x for x in b if frozenset([x]) in freq[1]), 2)})
    rows = [
        ["장바구니 수", len(baskets), ""],
        ["전체 기술 종류 / 빈발 기술(1단계 통과)", f"{n_items_all} / {n_f1}", "최소 지지도 20공고"],
        ["2개 조합 후보 칸 수(빈발 기술 기준 삼각 행렬)", pair_slots,
         f"정수 4바이트면 약 {pair_slots * 4 / 1024:.0f}KB"],
        ["실제로 1번 이상 함께 나온 2개 조합", counted_pairs, ""],
        ["빈발 2개 / 3개 조합", f"{len(freq.get(2, {}))} / {len(freq.get(3, {}))}", ""],
        ["Apriori+규칙 생성 시간(5회 중앙값)", f"{statistics.median(times):.3f}초",
         f"최소 {min(times):.3f} ~ 최대 {max(times):.3f}"],
        ["빈발 항목집합 계산 최대 메모리(tracemalloc)", f"{peak / 1024 / 1024:.1f}MB", ""],
    ]
    write_csv("exp4_apriori_cost.csv", ["항목", "값", "비고"], rows)
    print(f"[exp4] Apriori 비용: {statistics.median(times):.3f}초, 최대 메모리 {peak / 1024 / 1024:.1f}MB, "
          f"2개 조합 후보 칸 {pair_slots:,}개")
    return rows


# ================================================================ exp5 기술 필드 재현율·정밀도
AMBIGUOUS_CANON = {"Go", "AI", "R", "C", "REST API", "Machine Learning", "Deep Learning",
                   "DBMS", "RDBMS", "NoSQL", "ETL", "ECS", "Notion", "Slack", "Express"}
SAMPLE_N, SAMPLE_SEED = 200, 42


def _canon_of(item: str, aliases: dict, mapping: dict) -> str | None:
    s = str(item).strip()
    return mapping.get(s) or aliases.get(s.lower())


def exp5_field_recall(df: pd.DataFrame, dictionary: dict) -> list[list]:
    """기준(정답 근사): 기술 사전의 기준명이 공고 본문(raw_text)에 실제로 나오는지.
    표기가 흔한 단어와 겹치는 기준명(Go, AI, R, C 등)은 제외한다.
    재현율 = 본문에서 찾은 기술 중 필드에 들어 있는 비율(누락의 반대)
    정밀도 = 필드의 기술(사전 범위) 중 본문에서 찾은 비율(오추출의 반대)"""
    aliases, mapping = dictionary["aliases"], dictionary["resolved_mapping"]
    vocab = sorted({c for c in aliases.values() if c not in AMBIGUOUS_CANON})
    pats = {c: _text_pattern(c) for c in vocab}
    target = df[df["job_group"].isin(aa.JOB_GROUPS)]
    sample = target.sample(n=min(SAMPLE_N, len(target)), random_state=SAMPLE_SEED)
    agg = {f: Counter() for f in ("final_techs", "hard_skills")}
    for _, r in sample.iterrows():
        text = r["raw_text"] or ""
        truth = {c for c, p in pats.items() if p.search(text)}
        for f in agg:
            items = r[f] if r[f] is not None else []
            field = {c for c in (_canon_of(x, aliases, mapping) for x in items) if c in pats}
            agg[f]["tp"] += len(field & truth)
            agg[f]["truth"] += len(truth)
            agg[f]["field"] += len(field)
    rows = []
    for f, c in agg.items():
        rec = c["tp"] / c["truth"] if c["truth"] else 0.0
        prec = c["tp"] / c["field"] if c["field"] else 0.0
        rows.append([f, c["truth"], c["field"], c["tp"], round(rec, 4), round(prec, 4)])
    write_csv("exp5_field_recall.csv",
              ["필드", "본문에서 찾은 기술 수", "필드 기술 수(사전 범위)", "일치", "재현율", "정밀도"], rows)
    print(f"[exp5] 기술 필드(분석 대상 표본 {len(sample)}건, seed {SAMPLE_SEED}): "
          + ", ".join(f"{r[0]} 재현율 {r[4]:.3f}·정밀도 {r[5]:.3f}" for r in rows))
    return rows


# ================================================================ exp6 공고 적합도 지표 비교
PROFILES = [["Java", "Spring"], ["Java", "AWS"], ["React", "TypeScript"], ["JavaScript", "React"],
            ["Python", "PyTorch"], ["Python", "SQL"], ["Java", "Spring Boot", "MySQL"],
            ["Python", "Docker", "AWS"]]


def _spearman(x: list[float], y: list[float]) -> float:
    return float(pd.Series(x).rank().corr(pd.Series(y).rank()))


def exp6_match_score(baskets: list[frozenset]) -> list[list]:
    """보유 기술 A, 공고 요구 기술 B.
    자카드 = |A∩B| / |A∪B|, 요구 충족률 = |A∩B| / |B| (공고 요구 중 내가 가진 비율).
    두 점수가 공고 요구 기술 수 |B|와 얼마나 연동되는지, 상위 10개 공고가 어떤 공고인지 비교."""
    rows = []
    for prof in PROFILES:
        a = set(prof)
        matched = [b for b in baskets if a & b]
        jac = [len(a & b) / len(a | b) for b in matched]
        cov = [len(a & b) / len(b) for b in matched]
        size = [len(b) for b in matched]
        full = [a <= b for b in matched]

        def top10(score):
            order = sorted(range(len(matched)), key=lambda i: (-score[i], -len(a & matched[i]), i))[:10]
            return (statistics.mean(size[i] for i in order), sum(full[i] for i in order))

        jt, ct = top10(jac), top10(cov)
        rows.append(["+".join(prof), len(matched), sum(full),
                     round(_spearman(jac, size), 3), round(_spearman(cov, size), 3),
                     round(jt[0], 1), jt[1], round(ct[0], 1), ct[1]])
    write_csv("exp6_match_score.csv",
              ["보유 기술", "1개 이상 겹치는 공고", "보유 기술 모두 요구", "자카드-요구기술수 순위상관",
               "충족률-요구기술수 순위상관", "자카드 상위10 평균 요구기술수", "자카드 상위10 중 모두 요구",
               "충족률 상위10 평균 요구기술수", "충족률 상위10 중 모두 요구"], rows)
    print("[exp6] 적합도 지표: " + ", ".join(f"{r[0]}(자카드 상관 {r[3]:+.2f}, 충족률 상관 {r[4]:+.2f})"
                                          for r in rows[:3]) + " ...")
    return rows


# ================================================================ exp7 우대 기술 제외 영향
REC_PROBES = ["Java", "Spring Boot", "Kotlin", "React", "TypeScript", "Vue.js", "Node.js",
              "Python", "PyTorch", "AWS", "Docker", "SQL"]


def _flatten(x) -> list[str]:
    out = []
    if x is None:
        return out
    if isinstance(x, str):
        return [x]
    for e in list(x):
        out += _flatten(e)
    return out


def exp7_preferred(universe: pd.DataFrame, mapping: dict) -> list[list]:
    """원본의 preferences(우대사항 문장)에 이름이 나오는 기술을 '우대', 나머지를 '필수/일반'으로 보고,
    우대 기술을 장바구니에서 뺐을 때 규칙·추천이 얼마나 바뀌는지 본다.
    한계: 우대 판정은 우대 문장에 기술 이름이 있는지로 근사한 것이다."""
    from download_raw import DEST
    raw = pd.read_json(DEST)
    prefs = {(s, str(j)): " ".join(_flatten(p)) for s, j, p in
             zip(raw["source"], raw["job_id"], raw["preferences"])}
    all_b, req_b, n_pref, n_all, posts_pref = [], [], 0, 0, 0
    for _, r in universe.iterrows():
        text = prefs.get((r["source"], str(r["job_id"])), "")
        req, pref = set(), set()
        for t in (r["techs"] if r["techs"] is not None else []):
            c = mapping.get(str(t).strip())
            if not c:
                continue
            (pref if text and _text_pattern(str(t)).search(text) else req).add(c)
        req -= pref
        n_pref += len(pref)
        n_all += len(req) + len(pref)
        posts_pref += bool(pref)
        all_b.append(frozenset(req | pref))
        req_b.append(frozenset(req))
    by_int = lambda r: (-r["interest"], -r["confidence"])  # noqa: E731
    ra = single_rules(aa.analyze(all_b, BASE_MIN_SUPPORT)["rules"])
    rr = single_rules(aa.analyze(req_b, BASE_MIN_SUPPORT)["rules"])
    top = lambda rules, n: {aa.rule_key(r) for r in sorted(rules, key=by_int)[:n]}  # noqa: E731
    rows = [
        ["우대로 분류된 기술 언급", f"{n_pref}/{n_all}", f"{n_pref / n_all:.1%}"],
        ["우대 기술이 1개 이상인 공고", f"{posts_pref}/{len(universe)}", f"{posts_pref / len(universe):.1%}"],
        ["단일 결과 규칙 수(전체 / 우대 제외)", f"{len(ra)} / {len(rr)}", ""],
        ["Interest 상위 10 유지", f"{len(top(ra, 10) & top(rr, 10))}/10", ""],
        ["Interest 상위 20 유지", f"{len(top(ra, 20) & top(rr, 20))}/20", ""],
    ]
    same = 0
    for t in REC_PROBES:
        a = recommend({t}, ra, "interest", True)[:5]
        b = recommend({t}, rr, "interest", True)[:5]
        same += set(a) == set(b)
        rows.append([f"{t} 입력 추천 상위5 (전체 → 우대 제외)", ", ".join(a) + " → " + ", ".join(b),
                     f"겹침 {len(set(a) & set(b))}/5"])
    rows.append(["추천 상위5 구성이 같은 입력", f"{same}/{len(REC_PROBES)}", ""])
    write_csv("exp7_preferred.csv", ["항목", "값", "비고"], rows)
    print(f"[exp7] 우대 기술 제외: 우대 언급 {n_pref / n_all:.1%}, Interest 상위20 유지 "
          f"{len(top(ra, 20) & top(rr, 20))}/20, 추천 상위5 동일 {same}/{len(REC_PROBES)}")
    return rows


# ================================================================ exp8 원래 함께 쓰는 묶음
def exp8_bundles(baskets: list[frozenset], real_rules: list[dict]) -> list[list]:
    by_int = lambda r: (-r["interest"], -r["confidence"])  # noqa: E731
    single = single_rules(real_rules)
    ranked = sorted(single, key=by_int)
    rows = []
    for th in (0.3, 0.4, 0.5):
        pairs = mutual_pairs(real_rules, th)
        share = {n: sum(rule_in_bundle(r, pairs) for r in ranked[:n]) for n in (10, 30, 50)}
        rec_flag, rec_total = 0, 0
        for t in REC_PROBES:
            recs = recommend({t}, single, "interest", True)[:5]
            rec_total += len(recs)
            rec_flag += sum(frozenset((t, c)) in pairs for c in recs)
        rows.append([th, len(pairs), ", ".join("–".join(sorted(p)) for p in sorted(pairs, key=sorted)),
                     f"{share[10]}/10", f"{share[30]}/30", f"{share[50]}/50", f"{rec_flag}/{rec_total}"])
    write_csv("exp8_bundles.csv",
              ["양방향 Interest 기준", "묶음 수", "묶음 목록", "Interest 상위10 중 묶음",
               "상위30 중 묶음", "상위50 중 묶음", "추천 상위5 중 묶음(입력 12개)"], rows)
    print("[exp8] 묶음: " + ", ".join(f"기준 {r[0]} → {r[1]}쌍, 상위30 중 {r[4]}" for r in rows))
    return rows


# ================================================================ main
def main() -> int:
    t0 = time.perf_counter()
    print("=" * 74)
    print("JOBGUTS 분석 보강 실험 (exp1~exp8, 시드 고정)")
    print("=" * 74)
    df, mapping = aa.load_data()
    import json
    with open(aa.DICT_PATH, encoding="utf-8") as f:
        dictionary = json.load(f)
    universe = aa.build_universe(df)
    baskets = aa.baskets_from(universe, mapping)
    real = aa.analyze(baskets, BASE_MIN_SUPPORT)
    print(f"장바구니 {len(baskets):,}건, 규칙 {len(real['rules']):,}개 (최소 지지도 {BASE_MIN_SUPPORT}공고)")

    r1 = exp1_holdout(baskets)
    r2 = exp2_null_model(baskets, real["rules"])
    r3 = exp3_support_sensitivity(baskets)
    r4 = exp4_apriori_cost(baskets)
    r5 = exp5_field_recall(df, dictionary)
    r6 = exp6_match_score(baskets)
    r7 = exp7_preferred(universe, mapping)
    r8 = exp8_bundles(baskets, real["rules"])

    md = ["# 분석 보강 실험 결과 (python src/experiments.py)", "",
          f"- 장바구니 {len(baskets):,}건, 기준 최소 지지도 {BASE_MIN_SUPPORT}공고, 시드 {SEEDS}", ""]
    for title, name, rows in [
        ("exp1 가린 기술 맞히기", "exp1_holdout.csv", r1), ("exp2 무작위 기준선", "exp2_null_model.csv", r2),
        ("exp3 최소 지지도 민감도", "exp3_support_sensitivity.csv", r3),
        ("exp4 Apriori 계산 비용", "exp4_apriori_cost.csv", r4),
        ("exp5 기술 필드 재현율·정밀도", "exp5_field_recall.csv", r5),
        ("exp6 공고 적합도 지표 비교", "exp6_match_score.csv", r6),
        ("exp7 우대 기술 제외 영향", "exp7_preferred.csv", r7),
        ("exp8 원래 함께 쓰는 묶음", "exp8_bundles.csv", r8)]:
        with open(RESULTS_DIR / name, encoding="utf-8-sig") as f:
            table = list(csv.reader(f))
        md += [f"## {title}", "", aa.md_table(table[0], table[1:]), ""]
    (RESULTS_DIR / "experiments.md").write_text("\n".join(md), encoding="utf-8")
    print(f"완료 ({time.perf_counter() - t0:.1f}초). 결과: data/results/exp1~exp8_*.csv, experiments.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())

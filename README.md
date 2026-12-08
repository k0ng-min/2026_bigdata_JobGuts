# JOBGUTS

> **Technology-combination analysis for Korean IT job postings**
> Turning job-posting skill requirements into clear, evidence-based learning signals.

[![Course](https://img.shields.io/badge/Course-Introduction%20to%20Big%20Data-1f6feb?style=for-the-badge)](#) [![Progress](https://img.shields.io/badge/Progress-Week%2010%20complete-1a7f37?style=for-the-badge)](#weekly-progress) [![Status](https://img.shields.io/badge/Status-In%20development-f59e0b?style=for-the-badge)](#)

## At a glance

| Item | Details |
| --- | --- |
| **Project** | Analysis of technology combinations in Korean IT job postings |
| **Core method** | Technology-name normalization, Apriori frequent-itemset mining, and association rules |
| **Data source** | [young-cc/korean-it-recruit-dataset](https://huggingface.co/datasets/young-cc/korean-it-recruit-dataset) on Hugging Face |
| **Current milestone** | Week 10 - data collection and preprocessing complete |
| **Repository report** | [Week 10 interim report](reports/week-10-interim-report.pdf) |

## Project overview

JOBGUTS analyzes technologies that are mentioned together in Korean IT job postings. Each posting is modeled as a transaction and each required technology as an item. The project standardizes inconsistent technology labels (for example, `JS`, `JavaScript`, and the Korean spelling for JavaScript) before applying Apriori and association-rule mining.

The planned service will present role-specific technology combinations, personalized related-skill recommendations, a technology relationship graph, and supporting job-posting excerpts with confidence and interest values.

The analysis focuses on two questions:

1. **What changes after technology-name normalization?** We compare frequent technology combinations and top association-rule rankings before and after normalization under the same conditions.
2. **Which rules are genuinely informative?** We compare confidence with interest to reduce the misleading effect of broadly required technologies and surface more meaningful co-occurrence patterns.

> **Interpretation principle:** An association rule represents technologies mentioned together in a job posting. It does not establish a learning sequence, a causal relationship, or a guarantee of employment.

## Team

| Member | Student ID | Role |
| --- | --- | --- |
| 서동균 | 2021270664 | Team Lead |
| 김경선 | 2022270656 | Team Member |
| 정비호 | 2022270622 | Team Member |
| 설경민 | 2022270643 | Team Member |

## Weekly progress

<details open>
<summary><strong>Week 10 - Data collection and preprocessing</strong> ✅</summary>

<br>

**Outcome:** The reproducible data-collection and preprocessing pipeline is complete. The full report is available in [`reports/week-10-interim-report.pdf`](reports/week-10-interim-report.pdf).

| Area | Completed work |
| --- | --- |
| Source selection | Fixed a single JSON release, `master_merged_v5.json`, to prevent duplicate counting across dataset versions. |
| Schema validation | Defined the use of posting identifiers, company/title metadata, full text, technology fields, experience level, and location. |
| Data quality | Removed required-field missing values and very short texts; deduplicated by `source + job_id` and then by normalized company, title, and full text. |
| Technology evidence | Compared `final_techs` and `hard_skills` against samples of `raw_text` and selected the field with stronger text-level support. |
| Job groups | Classified postings into Backend, Frontend, Fullstack, Data/AI, and Other; Fullstack is retained separately to avoid blurring Backend/Frontend comparisons. |
| Experience groups | Kept entry-level / no-experience-required and 1-3-year experience postings as separate cohorts; ambiguous or conflicting cases are isolated for review. |
| Deliverables | `data/processed/cleaned_jobs.parquet` and `data/processed/review_needed.csv` are generated locally by the pipeline and intentionally excluded from Git. |

**Implemented pipeline**

```text
Selected raw JSON
  -> required-field and text-quality checks
  -> duplicate removal
  -> technology-field validation against raw text
  -> job-group and experience-group classification
  -> cleaned dataset + review queue
```

**Key implementation files**

| File | Purpose |
| --- | --- |
| [`src/download_raw.py`](src/download_raw.py) | Downloads the selected dataset release into `data/raw/`. |
| [`src/preprocess.py`](src/preprocess.py) | Runs validation, deduplication, technology-field selection, grouping, and output generation. |
| [`src/test_preprocess_smoke.py`](src/test_preprocess_smoke.py) | Covers the core job, experience, and technology-pattern rules. |
| [`src/verify_outputs.py`](src/verify_outputs.py) | Verifies generated output integrity and prints samples. |
</details>

<details>
<summary><strong>Week 11 - Technology normalization and Apriori analysis</strong> 🗓️</summary>

<br>

Planned work:

- Build `src/normalize.py` with a canonical technology dictionary.
- Normalize case variants, abbreviations, and Korean/English equivalents while keeping distinct ecosystems separate (for example, Java vs. JavaScript, React vs. React Native, and Spring vs. Spring Boot).
- Isolate unverified or ambiguous labels instead of forcing a mapping.
- Build `src/apriori_analysis.py`; model one posting as one basket, remove duplicate technologies within each basket, and explore itemsets up to three technologies.
- Report support, confidence, and interest, flagging rules with insufficient data.
- Run controlled comparisons for normalization before/after, confidence vs. interest, and job/experience cohorts.
</details>

<details>
<summary><strong>Week 12 - Results validation and insight design</strong> 🗓️</summary>

<br>

Planned work: validate rule stability and cohort differences, review representative job-posting evidence, and design clear result views for technology combinations and rule metrics.
</details>

<details>
<summary><strong>Week 13 - Service integration and refinement</strong> 🗓️</summary>

<br>

Planned work: integrate the analysis outputs into the service experience, refine relationship visualizations and recommendations, and test user-facing explanations for clarity and responsible interpretation.
</details>

<details>
<summary><strong>Week 14 - Final evaluation and presentation</strong> 🗓️</summary>

<br>

Planned work: finalize the end-to-end evaluation, document limitations and findings, prepare the final presentation, and package reproducible project materials.
</details>

## Analysis design

| Comparison | Validation goal | Controlled condition |
| --- | --- | --- |
| Before vs. after normalization | Measure the change in unique technology labels, frequent combinations, and rule rankings. | Same posting set, technology field, and minimum support. |
| Confidence vs. interest | Identify rules whose high confidence is mainly caused by a broadly occurring consequent. | Show the consequent's overall posting rate alongside both metrics. |
| Cohort comparisons | Compare Backend vs. Frontend and entry-level/no-experience-required vs. 1-3-year experience cohorts. | Calculate support, confidence, and interest within each cohort. |

## Getting started

### 1. Environment

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate      # macOS / Linux
pip install -r requirements.txt
```

Verified environment for the reported results: Python 3.13, pandas 3.0, pyarrow 26.0, streamlit 1.67, openai 3.61, networkx 3.7, plotly 7.2.

Local full-pipeline revalidation (2026-12-06): Python 3.13.2, pandas 3.1.2,
pyarrow 26.0.1, Streamlit 1.68.0, openai 3.65.0, requests 2.34.2,
networkx 3.7 and plotly 7.2.0. Use the project `.venv` interpreter after installation.

### 2. Reproduce every result file (one command)

```bash
python run_all.py              # data check -> stage 1 -> stage 2 -> experiments -> validation and tests
python run_all.py --no-tests   # rebuild the result files only
python run_all.py --skip-exp9  # skip the exp9 comparison (about 3–6 min); everything else runs
```

`run_all.py` stops at the first failing step. It does not call the Solar API.

### 3. Step by step (same as `run_all.py`)

| Step | Command | Output |
| --- | --- | --- |
| Data download and version check | `python src/download_raw.py` | `data/raw/master_merged_v5.json` (SHA-256 checked) |
| Stage 1 preprocessing | `python src/preprocess.py` | `data/processed/cleaned_jobs.parquet`, `review_needed.csv` |
| Stage 2 normalization | `python src/normalize.py` | `data/tech_dictionary.json`, `data/processed/pending_techs.csv` |
| Stage 2 association rules | `python src/apriori_analysis.py` | `data/results/rules.json`, `comparison1~3_*.csv` |
| Supporting experiments | `python src/experiments.py` | `data/results/exp1~exp8_*.csv`, `experiments.md` |
| Missing-metadata comparison (about 3 min) | `python src/exp9_keep_incomplete.py` | `data/results/exp9_keep_incomplete.csv` |
| Validation | `python src/test_preprocess_smoke.py`, `python src/verify_outputs.py`, `python src/verify_stage2.py` | console checks |
| Stage 3 tool and app tests | `python src/test_agent_tools.py`, `python src/test_app.py` | console checks (no API key needed) |
| Stage 3 agent tests (fake model) | `python src/test_agent_loop.py`, `python src/test_app_agent.py` | console checks (no API key needed) |
| Small regression fixtures | `python src/test_regressions.py` | input, matcher, evidence, concurrent/mock downloads (no dataset or API calls) |
| Solar HTTP contract | `python src/test_solar_http.py` | real SDK against loopback HTTP; no API key or external API calls |
| Fixture and UI integration | `python src/test_integration.py` | temporary fixture pipeline plus real-data UI fallback/error checks; generate real data first |

### 4. Web app and Solar agent

```bash
copy .env.example .env           # Windows (cp on macOS / Linux), then set UPSTAGE_API_KEY
streamlit run app.py
```

Separate technology names with commas (for example, `Spring Boot, React Native`).
Comma/newline items preserve unknown multi-word names for confirmation. Legacy
space-separated input is split only when every segment is a known dictionary name;
use commas to disambiguate. Matching now rejects partial compound-name evidence
and requires all requested names in each evidence excerpt. Regenerate analysis
outputs before comparing statistics. The updated exp5/exp7 CSVs reflect these matcher changes;
exp4 timings vary by machine and load. Fixture data is confined to temporary directories.

Recommendation verification (`verify_and_filter_results`) counts postings in the selected job and experience groups whose bodies mention every technology of the representative rule (antecedent + recommended technology). Ten matching postings count as sufficient evidence, and the same combination is checked when the search is broadened. A technology with no rule from the owned technologies is marked as having no recommendation rule.

Missing/invalid generated data shows `python run_all.py` instructions in the app.
Without `UPSTAGE_API_KEY`, local tables, evidence and graphs remain available.
The API client uses a 30-second request timeout with no automatic retries; authentication,
rate-limit and server failures show actionable messages without raw provider response bodies.

`data/results/rules.json` is not committed (it is large and regenerated by step 2), so run `run_all.py` once before starting the app. Without an API key or credit, the app still shows the recommendation table, posting matches, evidence and graph computed by the tools; only the Solar answer is unavailable.

### Solar agent: what it does and how it is checked

| Feature | Where | How to check without credit |
| --- | --- | --- |
| Tool calls: dictionary lookup → association rules → posting evidence → verify/filter | `src/agent.py` | `python src/test_agent_loop.py` |
| Number check: statistics in the answer must match tool outputs; otherwise the answer is held and a tool-value summary is shown | `check_grounding()` | same |
| Retry: when most recommendations lack evidence, the agent widens the job/career condition once and re-verifies | `suggested_retry` in the verify tool | same |
| Rule scope note: rules exist per job group or per career group (not per job × career, too few postings). When both are given, the rules come from the job group and the career condition is applied only to evidence and verification; the tool says so and the agent must state it | `rule_scope_note` in `search_association_rules` | `python src/test_agent_tools.py` |
| Bundle mark: a recommended technology that forms a used-together bundle with an owned one (e.g. HTML–CSS) is marked 🔗 and the agent says it is not a new finding | `bundle_with` in `search_association_rules`, `src/bundles.py` | `python src/test_agent_tools.py` |
| Session memory: the last 3 turns (recognized skills, recommendations, clarifying questions) are passed to the next turn; follow-up box in the app | `memory=` in `SolarAgent.run`, app "이어서 묻기" | `python src/test_app_agent.py` |

`src/fake_llm.py` is a rule-based stand-in used only by these tests (and by the app when `JOBGUTS_FAKE_LLM=1`, which shows a warning). It is not Solar and its answers must not be reported as Solar output.

With an API key and credit:

```bash
python src/run_agent.py --ping    # connection test: one plain reply + one tool call
python src/run_agent.py --demo    # the 7 demo questions in data/demo_questions.json
```

The model is `solar-pro4` by default (the model verified by real calls); set `UPSTAGE_MODEL` in `.env` or the shell to change it. The value is read when the agent is created, so `.env` works for both `run_agent.py` and the app.

Each run appends one JSON line to `data/results/agent_runs.jsonl` (committed as evidence: success, time, tool calls, number-check result, answer). `--fake` runs the same flow with the fake model and writes to `agent_runs_fake.jsonl` (not committed).

### Data version

The download URL follows the dataset's main branch. Every reported number was produced from the file below; `download_raw.py` stops if the downloaded file differs.

| Item | Value |
| --- | --- |
| File | `master_merged_v5.json` |
| Size | 177,980,800 bytes |
| SHA-256 | `dc7cc15b1ee80dbf5f959095ee78aad0e8dd39d5156cf694e60591aa1bd9a58f` |
| License | CC BY 4.0 |

### Analysis questions and supporting experiments

The analysis questions, their decision criteria, current answers, rejected alternatives and limitations are in [`docs/analysis_questions.md`](docs/analysis_questions.md). `src/experiments.py` (all random steps seeded) produces:

| File | What it answers |
| --- | --- |
| `exp1_holdout.csv` | Which metric ranks recommendations best: hide one technology per held-out posting and check hit@k for confidence, interest, lift and popularity |
| `exp2_null_model.csv` | How many rules appear by chance: the same mining on baskets whose co-occurrence is randomized (basket sizes and item counts kept) |
| `exp3_support_sensitivity.csv` | Whether results depend on the minimum support (10 / 15 / 20 / 30 / 50 postings) |
| `exp4_apriori_cost.csv` | Runtime and memory of Apriori, the reason PCY / SON / Toivonen are not needed |
| `exp5_field_recall.csv` | Recall and precision of `final_techs` vs `hard_skills` against technologies found in the posting text |
| `exp6_match_score.csv` | Jaccard vs share of required technologies covered, for ranking matched postings |
| `exp7_preferred.csv` | Whether dropping "preferred" technologies (named in the postings' preferred-qualification text) changes rules and recommendations |
| `exp8_bundles.csv` | How many top-interest rules are "used-together bundles" (interest ≥ threshold in both directions, thresholds 0.3 / 0.4 / 0.5) |
| `exp9_keep_incomplete.csv` | What changes when postings without company/title (mostly saramin) and with unresolved experience are kept: the pipeline reruns in a temporary folder with `preprocess.KEEP_INCOMPLETE = True` and questions 1–4 are compared side by side. The main analysis files are not changed |

## Repository layout

```text
.
├── app.py                         # Stage 3 Streamlit web app
├── run_all.py                     # one-command reproduction
├── data/
│   ├── tech_dictionary.json       # Stage 2 technology dictionary (regenerated)
│   ├── demo_questions.json        # fixed demo questions for the agent
│   └── results/                   # summary CSVs (committed); rules.json (regenerated)
├── docs/
│   └── analysis_questions.md      # questions, criteria, answers, limitations
├── reports/
│   └── week-10-interim-report.pdf
├── src/
│   ├── download_raw.py            # data download + SHA-256 check
│   ├── preprocess.py              # Stage 1
│   ├── normalize.py               # Stage 2 normalization
│   ├── apriori_analysis.py        # Stage 2 Apriori and comparisons
│   ├── experiments.py             # supporting experiments exp1~exp8
│   ├── exp9_keep_incomplete.py    # comparison: keep postings with missing company/title
│   ├── bundles.py                 # "used-together bundle" detection (both-direction interest)
│   ├── agent.py                   # Stage 3 tools + Solar agent (number check, memory, retry)
│   ├── run_agent.py               # Solar connection test and demo questions -> agent_runs.jsonl
│   ├── fake_llm.py                # test-only fake model (no API calls)
│   ├── test_*.py, verify_*.py     # tests and output checks
├── .env.example
├── requirements.txt
└── README.md
```

## Data and privacy

Raw data, generated datasets, and analysis outputs are excluded from version control because they are large and reproducible from the pipeline. Secrets, environment files, and Streamlit secrets are also excluded.

---

<sub>Original project proposal content has been retained and expanded in English. Last updated for the Week 10 interim milestone.</sub>

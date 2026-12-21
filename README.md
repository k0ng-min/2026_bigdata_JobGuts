# JOBGUTS

> **Technology-combination analysis for Korean IT job postings**
> Turning job-posting skill requirements into clear, evidence-based learning signals.

[![Course](https://img.shields.io/badge/Course-Introduction%20to%20Big%20Data-1f6feb?style=for-the-badge)](#) [![Progress](https://img.shields.io/badge/Progress-Week%2014%20complete-1a7f37?style=for-the-badge)](#weekly-progress) [![Status](https://img.shields.io/badge/Status-Final%20submission-1a7f37?style=for-the-badge)](#)

## At a glance

| Item | Details |
| --- | --- |
| **Project** | Analysis of technology combinations in Korean IT job postings |
| **Core method** | Technology-name normalization, Apriori frequent-itemset mining, and association rules |
| **Data source** | [young-cc/korean-it-recruit-dataset](https://huggingface.co/datasets/young-cc/korean-it-recruit-dataset) on Hugging Face |
| **Current milestone** | Final submission - analysis, application, Solar agent, weekly reports, presentation and demo video complete |
| **Analysis questions** | Four questions with decision criteria fixed before the runs - [`docs/analysis_questions.md`](docs/analysis_questions.md) |
| **Reproduce everything** | `python run_all.py` (16 steps), or `python run_all.py --skip-exp9` for the short run |
| **Weekly reports** | [Week 10](reports/week-10-interim-report.pdf) · [Week 11](reports/week-11-report.pdf) · [Week 12](reports/week-12-report.pdf) · [Week 13](reports/week-13-report.pdf) · [Week 14](reports/week-14-report.pdf) - each report records the figures at that stage; later reports update earlier ones, and the current values are the files in `data/results/`. The Week 14 report's Solar table counts the runs through Week 13 (28 runs, 692 numbers); with the Week 14 re-verification the total is 35 runs and 937 numbers, all matching |

## Project overview

JOBGUTS analyzes technologies that are mentioned together in Korean IT job postings. Each posting is modeled as a transaction and each required technology as an item. The project standardizes inconsistent technology labels (for example, `JS`, `JavaScript`, and the Korean spelling for JavaScript) before applying Apriori and association-rule mining.

The Streamlit application presents role-specific technology combinations, related-skill recommendations ranked by interest, a technology relationship graph, and supporting job-posting excerpts. A Solar agent answers questions over the same analysis through tool calls; every statistic in its answer is checked against the tool output, and an answer that does not match is held back and replaced with the tool values.

The analysis started from two questions - what changes after normalization, and which rules are genuinely informative. Both were turned into four questions with a decision criterion fixed before each run, so that an answer can fail. The questions, criteria, answers, rejected alternatives and limitations are in [`docs/analysis_questions.md`](docs/analysis_questions.md) and summarized under [Analysis design](#analysis-design).

> **Interpretation principle:** An association rule represents technologies mentioned together in a job posting. It does not establish a learning sequence, a causal relationship, or a guarantee of employment.

## Team

| Member | Role |
| --- | --- |
| 서동균 | Team Lead |
| 김경선 | Team Member |
| 정비호 | Team Member |
| 설경민 | Team Member |

## Weekly progress

<details>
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
<summary><strong>Week 11 - Technology normalization and Apriori analysis</strong> ✅</summary>

<br>

**Outcome:** `src/normalize.py` and `src/apriori_analysis.py` are in place, and the normalization
before/after comparison runs end to end. One posting is one basket, duplicate technologies inside a
basket are removed, itemsets are explored up to three technologies, and the minimum support is 20
postings.

| Area | Completed work | Evidence |
| --- | --- | --- |
| Canonical dictionary | Case variants, abbreviations and Korean/English spellings are merged, while separate ecosystems stay separate (Java vs. JavaScript, React vs. React Native, Spring vs. Spring Boot). Labels below the frequency floor are held in a pending list instead of being forced into a mapping. | 7,087 distinct labels to 785 canonical names, 6,049 held pending |
| Basket construction | Missing required fields, very short texts and duplicates are removed before baskets are built. | 40,348 postings to 11,024 cleaned, then 2,499 analysis baskets |
| Frequent itemsets and rules | Apriori over the normalized baskets, reporting support, confidence and interest. | 161 to 126 frequent technologies; 2,945 to 4,423 rules |
| Normalization comparison | The same posting set, technology field and minimum support before and after normalization. | 6 of the top-20 interest rules survive (1 of the top 10); support-ranked rules are more stable at 12 of 20 |

A measurement bug found in this stage is recorded in Week 12: the first comparison reported a
10-of-10 overlap that the rule files did not support.

**Key implementation files**

| File | Purpose |
| --- | --- |
| [`src/normalize.py`](src/normalize.py) | Builds the canonical technology dictionary and the pending list. |
| [`src/apriori_analysis.py`](src/apriori_analysis.py) | Frequent itemsets, association rules, and the before/after comparisons. |
| [`src/verify_stage2.py`](src/verify_stage2.py) | Checks the normalization and rule outputs. |
</details>

<details>
<summary><strong>Week 12 - Corrections, analysis questions, and the Solar agent</strong> ✅</summary>

<br>

**Outcome:** the results were corrected, the four analysis questions were given decision criteria
and answered with supporting experiments, and the Solar agent was run against the real API.

| Area | Completed work | Evidence |
| --- | --- | --- |
| Corrections | Fixed the normalization comparison metric, made recommendation candidates interest-based so that negatively associated technologies are no longer suggested, and removed a duplicate-recommendation bug. | Backend Java recommendations changed from AWS / Docker / Python (negative interest) to Spring, Spring Boot and Kotlin |
| Reproducibility | `run_all.py` reproduces every result file from a clean checkout; the dataset is pinned by size and SHA-256, and dictionary ordering is fixed. | Result files identical on re-run, apart from the exp4 timing column |
| Ranking metric | Held-out evaluation over five seeds, hiding one technology per evaluation posting. | hit@5: interest 0.421, confidence 0.416, lift 0.285, popularity 0.269 - interest and confidence are tied, lift is no better than popularity |
| Rules that could be chance | The same mining over baskets whose co-occurrence is randomized, keeping basket sizes and item counts. | About 17-25% of the rules with interest >= 0.1 also appear at random |
| Findings vs. paired tools | A pair counts as a bundle when interest is at least 0.3 in both directions, decided from the data without a hand-written list. | 28 of the top 30 interest rules are bundles; only 4 of 60 actual recommendations are |
| Agent | Tool calls for dictionary lookup, association rules, posting evidence and verification; a number check that holds back any answer whose statistics do not match the tool output; session memory; and one widened retry when most recommendations lack evidence. | Seven demo questions run against Solar Pro 4, all answers accepted, no mismatched statistic |

**Blocked and resolved:** the first real Solar call failed with a 403 for insufficient credit. The
failing run is kept in `data/results/agent_runs.jsonl` alongside the later successful runs rather
than deleted.

**Remaining limitation:** after a widened retry the agent may choose different candidates instead of
re-verifying the ones that lacked evidence. Prompting does not guarantee otherwise, so this is
documented rather than hidden.
</details>

<details open>
<summary><strong>Week 13 - Input handling, evidence matching, and re-verification</strong> ✅</summary>

<br>

**Outcome:** input parsing and technology matching were made safe against boundary false matches, the
download path was hardened, and the agent was re-verified against the real API after those changes.

| Area | Completed work | Evidence |
| --- | --- | --- |
| Input and matching | Comma and newline input preserves multi-word names for confirmation; matching uses literal patterns so that Java no longer matches JavaScript, React no longer matches React Native, and Spring no longer matches Spring Boot. Preprocessing, normalization and the agent share one matcher. | Validation steps grew from 12 to 15; result files unchanged on re-run |
| Evidence counting | A posting also counts as evidence when its text uses another dictionary spelling of the same technology (for example Nest.js for NestJS). Korean spellings are excluded when they overlap a longer different technology. | Node.js + NestJS evidence postings: 41 to 70 |
| Download safety | Streaming to a unique partial file, length and SHA-256 verification, atomic replacement, and safe behaviour when two runs start at once. | Covered by `src/test_regressions.py` |
| Agent error handling | A request timeout with no automatic retries, and actionable messages for authentication, rate-limit, server, empty-response and malformed-JSON cases without exposing raw provider bodies. | `src/test_solar_http.py` drives the real SDK against a local HTTP server |
| Re-verification | The demo questions were run again against Solar Pro 4 after the changes above. | All seven answers accepted, no mismatched statistic, slowest response 25.8 seconds |

**Note on evidence counts:** a posting whose text never names a technology is not counted as evidence
even when the technology appears in the posting's technology list. Evidence counts can therefore be
smaller than the rule's support, which is computed from the technology lists.
</details>

<details>
<summary><strong>Week 14 - Evidence criterion, missing-metadata comparison, and final checks</strong> ✅</summary>

<br>

**Completed:** the recommendation evidence criterion now requires the representative rule's whole
combination - the owned technology and the recommended technology together - to appear in at least
ten posting bodies, and a technology with no rule from the owned technologies is reported as having
no recommendation rule instead of being ranked. Keeping postings without a company name or title
(mostly from one source) was evaluated as a side-by-side comparison, `exp9`, rather than folded into
the main analysis.

| Area | Result | Evidence |
| --- | --- | --- |
| Comparison exp9 | Questions 2, 3 and 4 hold. Question 1 does not: 10 of the top-20 interest rules survive, which does not meet the criterion of fewer than 10. In the same run the dictionary grows from 785 to 3,991 canonical names and spelling-only duplicate groups from 23 to 347, so it cannot be separated whether normalization matters less or the dictionary is simply worse. | `data/results/exp9_keep_incomplete.csv` |
| Decision | The main analysis keeps the posting set whose spelling quality can be held, and the missing-metadata result is presented as a comparison. The largest acknowledged limitation is unchanged and stated. | [`docs/analysis_questions.md`](docs/analysis_questions.md) |
| Re-verification | The demo questions were run once more after the change. | All seven answers accepted, no mismatched statistic, slowest response 14.9 seconds |
| Solar runs in total | Every real Solar run from Week 12 to Week 14 is kept in `data/results/agent_runs.jsonl`, including the first run that failed for lack of credit. | Seven demo questions run five times: 35 answers accepted, 937 numbers checked against the tool outputs, 0 mismatches |
| Clean-clone check | The repository was cloned fresh and run as the README describes, without an API key. | All steps pass; 15 of the 16 generated files match the committed ones byte for byte, the remaining one differing only in a timing value ([`docs/FINAL_STATUS.md`](docs/FINAL_STATUS.md)) |

The dataset download is pinned to one revision of the dataset repository, so a later update of the
dataset cannot change the input. The final presentation deck and a recorded demo of the application
with the Solar agent were prepared from these results.
</details>

## Analysis design

Each question has a decision criterion that was fixed before the run, so that an answer can come
out negative. Every random step is seeded.

| # | Question | Decision criterion | Current answer | Evidence file |
| --- | --- | --- | --- | --- |
| 1 | Does normalizing technology names actually change the top rules? | Fewer than 10 of the pre-normalization top-20 interest rules remain in the post-normalization top 20. | Yes, it changes them - 6 of 20 remain, and 1 of the top 10. | `comparison1_normalization_metrics.csv` |
| 2 | Which metric should rank recommendations? | A mean hit@5 difference of 0.02 or more counts as better. | No difference between interest and confidence (0.421 vs. 0.416). Lift is no better than popularity (0.285 vs. 0.269), so it is unsuitable. | `exp1_holdout.csv` |
| 3 | How many of the rules found could also appear by chance? | Scale is measured; there is no pass or fail. | About 17-25% of the rules with interest >= 0.1. | `exp2_null_model.csv` |
| 4 | Are the top-interest rules findings, or tools that are already used together? | Half or more of the top 30 being bundles counts as "mostly bundles". | Mostly bundles - 28 of the top 30, against only 4 of 60 actual recommendations. | `exp8_bundles.csv` |

Interest is the default ranking in the application not because it predicts better, but because it
does not promote broadly required technologies and is therefore easier to justify to a reader.

Cohort comparisons for Backend vs. Frontend and for experience groups are in
`comparison3_groups_summary.csv` and `comparison3_groups_evidence.csv`. Rejected alternatives, what
each method discards, and the limitations are in
[`docs/analysis_questions.md`](docs/analysis_questions.md).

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

The download URL is pinned to one revision of the dataset repository, so it returns the same file even if the dataset is updated later. Every reported number was produced from the file below; `download_raw.py` stops if the downloaded file differs.

If you already have the file (it is included in the submission archive), place it at `data/raw/master_merged_v5.json` before running. `download_raw.py` checks its size and SHA-256 and skips the download when they match.

| Item | Value |
| --- | --- |
| File | `master_merged_v5.json` |
| Dataset revision | `50c31de3b8cd6c292d3007b56c510bee4cf5e459` |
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
│   ├── analysis_questions.md      # questions, criteria, answers, limitations
│   ├── FINAL_STATUS.md            # verification record, including the clean-clone reproduction
│   └── UNRESOLVED_HANDOFF.md      # what is not verified and why
├── reports/
│   ├── week-10-interim-report.pdf
│   ├── week-11-report.pdf
│   ├── week-12-report.pdf
│   ├── week-13-report.pdf
│   └── week-14-report.pdf
├── output/
│   └── pdf/                       # team notes exported as PDF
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

<sub>Original project proposal content has been retained and expanded in English. Last updated for the final submission.</sub>

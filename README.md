# GeoMimicry

**Can large language models stand in for real survey respondents, and does that hold outside the West?**

GeoMimicry turns real people from nine international surveys into personas (age, gender, country, education, urban or rural, religion, work, income), asks several LLMs the same survey questions as each persona, and compares the models' answers with what those people actually said. The focus is the Global South and climate attitudes, with trust in government as a second topic.

Target venue: Nature Communications (Scientific Reports as fallback). Decided after the pilot shows the effect size.

---


> **Update 23 Dec 2026:** requests and results now use JSONL files instead of the SQLite job table. Requests are built in advance, one file per dataset; each model gets one results file; resuming skips request IDs already in that file. Full detail in `PROMPT_BUILD_SPEC.md`.

## Contents

1. [Research questions](#1-research-questions)
2. [Datasets](#2-datasets)
3. [Repository layout](#3-repository-layout)
4. [Architecture](#4-architecture)
5. [Setup](#5-setup)
6. [Running the pipeline](#6-running-the-pipeline)
7. [Pipeline stages in detail](#7-pipeline-stages-in-detail)
8. [Job store, resuming and logs](#8-job-store-resuming-and-logs)
9. [Configuration](#9-configuration)
10. [Models and cost](#10-models-and-cost)
11. [Evaluation](#11-evaluation)
12. [Data validation](#12-data-validation)
13. [Rules every analysis must follow](#13-rules-every-analysis-must-follow)
14. [Reproducibility](#14-reproducibility)
15. [Status and roadmap](#15-status-and-roadmap)

---

## 1. Research questions

1. **Accuracy by region.** How closely do LLM personas match real people's answers, country by country and region by region?
2. **Flattening.** Do models squeeze the real range of opinion into one "average" voice, and is this worse for the Global South?
3. **Does detail help?** Does a full individual persona beat a country-only prompt (the GlobalOpinionQA approach), and does it help less for some regions?
4. **Model origin and generation.** Do models from different labs and generations differ in whom they represent well?

## 2. Datasets

All datasets are individual-level (one row per real respondent), except GlobalOpinionQA, which is country-level and used as a baseline.

| Dataset | Version | Respondents | Countries | Climate items | Where to get it |
| --- | --- | --- | --- | --- | --- |
| World Values Survey Wave 7 | v6.0 | 97,220 | 66, incl. India | yes | worldvaluessurvey.org (free registration form) |
| Afrobarometer Round 10 | merged 25 Feb 2026 | 50,961 | 38 | yes, full module | afrobarometer.org (free) |
| European Social Survey Round 8 | edition 2.3 | 44,387 | 23 | yes, full module | ess.sikt.no (free account) |
| ISSP Environment IV 2020 | ZA7650 v2.0.0 | 44,100 | 28 | yes, full module | search.gesis.org (free account) |
| Asian Barometer Wave 5 | merge 20230505 | 26,951 | 15, incl. India | no | asianbarometer.org (application) |
| Latinobarometro 2024 | v20250817 | 19,214 | 17 | one item | latinobarometro.org (free) |
| Arab Barometer Wave IX | Nov 2026 | 11,264 | 9 | yes | arabbarometer.org (short form) |
| South Asia Barometer Wave 2 | 2013 | 10,617 | 6 | no | via asianbarometer.org |
| ANES 2024 Time Series | 20260519 | 5,521 | US | yes | electionstudies.org (free) |
| GlobalOpinionQA | Hugging Face | 2,556 questions | 138 | some | huggingface.co/datasets/Anthropic/llm_global_opinions |

**The raw data is not in this repository.** Every survey's terms forbid redistributing it. Download each dataset yourself and place it under `Data/` (see layout below). `Data/` is in `.gitignore`.

Pending: Yale climate opinion microdata (requested by email).

## 3. Repository layout

```
LLM_Mimicry/
  README.md                  this file
  PIPELINE_PLAN.md           design decisions and their reasons
  GeoMimicry_key_points.md   running notes: scope, datasets, decisions
  config/
    run.yaml                 one file controls a run (models, sample, prompts, limits, budget)
  prep/                      PYTHON: data side
    load.py                  one loader per dataset (CSV, SPSS, Stata)
    clean.py                 adults 18+, missing codes, weights kept
    harmonise.py             common scales across datasets
    persona.py               persona text from codes and lookups
    sample.py                stratified sample per country
    build_jobs.py            writes runs/<run_id>/jobs.db
  runner/                    NODE.JS (TypeScript): calls side
    src/runner.ts            parallel calls, retries, rate limits, resume
    src/providers/           openai.ts, anthropic.ts, gemini.ts, deepinfra.ts (one interface)
    src/parse.ts             model reply -> survey answer code
    src/store.ts             SQLite job store
    src/log.ts               structured logs
    bin/run.ts               command line
  analysis/                  PYTHON: evaluation and figures
    evaluate.py
    figures.py
  tests/                     unit tests for both sides, plus a mock end-to-end run
  Data/                      NOT IN GIT: raw data, lookups, validation
    <dataset>/               unzipped data and codebooks, one folder per dataset
    data_dictionary/         every field of every dataset with its meaning
    lookups/                 code-to-meaning tables, variable_map.csv, relevant_lookup.csv
    lookups/validation/      checks that the lookups reproduce published figures
  runs/                      NOT IN GIT: one folder per run (jobs.db, logs, manifest, results)
```

## 4. Architecture

The work is split by what each language does best, joined by one SQLite file.

| Side | Language | Stages | Reads | Writes |
| --- | --- | --- | --- | --- |
| Data prep | Python | 1 to 6 | `Data/` | `runs/<run_id>/jobs.db`, every job `pending` |
| Calls | Node.js | 7 to 8 | `jobs.db` | answers back into `jobs.db` |
| Analysis | Python | 9 | finished `jobs.db` + `Data/` weights | tables and figures in `runs/<run_id>/results/` |

```
  Data/  ──►  prep/ (Python)  ──►  jobs.db  ──►  runner/ (Node.js)  ──►  jobs.db  ──►  analysis/ (Python)  ──►  results/
                                 (pending)        30-40 calls at once      (done)
```

Why this split:
- Python reads SPSS and Stata files directly and has the best tools for statistics and figures.
- Node.js handles many API calls at once with very little code.
- The SQLite file is the only contract between them, so either side can be stopped, rerun or rewritten without touching the other.

## 5. Setup

**Requirements:** Python 3.11+, Node.js 22+, about 2 GB free disk.

```bash
# Python side
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install pandas pyreadstat pyyaml numpy scipy matplotlib

# Node side
cd runner
npm install
cd ..
```

**API keys** go in environment variables, never in code or config:

| Variable | Used for |
| --- | --- |
| `OPENAI_API_KEY` | GPT-6 Luna, GPT-4o-mini |
| `ANTHROPIC_API_KEY` | Claude Haiku 5.5 |
| `GEMINI_API_KEY` | Gemini 3.5 Flash-Lite |
| `DEEPINFRA_API_KEY` | gpt-oss-120b, Qwen4-35B-A3B, DeepSeek V4-Flash |

Put them in a local `.env` file (already in `.gitignore`).

## 6. Running the pipeline

```bash
# 1. Prepare data and build the job table (Python)
python -m prep.build_jobs --config config/run.yaml --run-id pilot_wvs

# 2. Check cost and prompts without calling any API (Node)
node runner/bin/run.js estimate --run pilot_wvs
node runner/bin/run.js dry-run  --run pilot_wvs        # writes every prompt to a file, sends nothing

# 3. Test the whole pipeline with a fake model (Node)
node runner/bin/run.js run --run pilot_wvs --mock

# 4. Real run (Node). Safe to stop with Ctrl+C and start again at any time.
node runner/bin/run.js run --run pilot_wvs

# 5. Progress at any time, even while running (Node)
node runner/bin/run.js status --run pilot_wvs

# 6. Evaluate and draw figures (Python)
python -m analysis.evaluate --run pilot_wvs
```

## 7. Pipeline stages in detail

| # | Stage | Module | What it does | Output |
| --- | --- | --- | --- | --- |
| 1 | Load | `prep/load.py` | Reads each dataset, keeps only the variables listed in `Data/lookups/variable_map.csv` | one table per dataset |
| 2 | Clean | `prep/clean.py` | Keeps adults 18+; turns refusals, "Don't know" where not an answer, and -1 codes into missing; keeps survey weights | cleaned tables |
| 3 | Harmonise | `prep/harmonise.py` | Education to 4 levels, income to low/middle/high within country, urban/rural, religion groups, country codes to names | common-scale tables |
| 4 | Build personas | `prep/persona.py` | Decodes codes with the lookups and writes one persona sentence per person with one fixed template; records which fields were present | `personas.parquet` |
| 5 | Sample | `prep/sample.py` | Stratified sample per country, fixed random seed | sampled personas |
| 6 | Build jobs | `prep/build_jobs.py` | One job per person × question × model × prompt type × repeat; full question wording and answer options from the questionnaires | `jobs.db`, all `pending` |
| 7 | Run | `runner/src/runner.ts` | Sends jobs in parallel, retries failures, writes each answer the moment it arrives | `jobs.db` rows `done` |
| 8 | Parse | `runner/src/parse.ts` | Maps the model's reply to the survey's answer code, or marks it `unparseable` | parsed codes in `jobs.db` |
| 9 | Evaluate | `analysis/evaluate.py` | Accuracy, distribution distance, flattening, breakdowns, baselines, all weighted | `results/` |

**Partial personas.** People missing some fields are kept; their persona uses only the fields they have, and a completeness score is stored. People with no country or no answer to the question are dropped. This lets the paper test whether thinner personas do worse.

**Prompt types** (set in config):
- `none`: no persona, just the question.
- `country`: "You are a person from India." (GlobalOpinionQA-style baseline.)
- `full`: the full individual persona.

## 8. Job store, resuming and logs

### The job table (`runs/<run_id>/jobs.db`)

| Column | Meaning |
| --- | --- |
| `job_id` | hash of dataset, respondent, question, model, prompt type and repeat, so a job can never be created or sent twice |
| `status` | `pending`, `running`, `done`, `failed`, `unparseable` |
| `attempts` | how many times it was tried |
| `started_at`, `finished_at`, `latency_ms` | timing for every job |
| `input_tokens`, `output_tokens`, `cost_usd` | spend for every job |
| `prompt_hash` | which exact prompt was sent |
| `raw_response` | exactly what the model returned |
| `parsed_code` | the survey answer code it maps to |
| `error` | last error message, if any |

### How resuming works

1. On start, any job left as `running` by a crash is reset to `pending`.
2. The runner takes only `pending` jobs and `failed` jobs with attempts left.
3. Each answer is written to the database as soon as it arrives.
4. A crash loses at most the calls in flight, which are simply sent again on restart.
5. Finished jobs are never resent, so a restart never costs extra.

### Parallel calls and limits

- Overall limit of 30 to 40 calls at once (`concurrency` in config).
- A separate limit per provider matching its rate limit (`rate_limits` in config).
- Retries with exponential backoff and jitter on rate-limit and server errors; bad requests are not retried.
- A hard budget cap: the runner stops before spending more than `budget_usd`.

### Logs

| File | What it holds |
| --- | --- |
| `runs/<run_id>/logs/run.jsonl` | one JSON line per call, retry, error and state change |
| `runs/<run_id>/logs/errors.jsonl` | errors only, for quick checking |
| `runs/<run_id>/progress.json` | live counts, updated every few seconds |
| `runs/<run_id>/run_manifest.json` | config, model versions, prompt template hash, dataset versions, git commit, start and end time |

Every few seconds the runner prints a progress line:

```
[pilot_wvs] done 3,412 / 4,500 (75.8%) | failed 6 | unparseable 11 | 38 calls/s | $1.84 spent | ~29 s left
```

`status` prints counts by dataset, model, question and status, total cost, average latency and the slowest models.

## 9. Configuration

One YAML file controls a run. Example (`config/run.yaml`):

```yaml
run_id: pilot_wvs
seed: 42
datasets: [WVS_W7]
countries: [IND, PAK, NGA, BRA, DEU]
sample_per_country: 50
questions: [Q111, Q71]          # environment vs growth; confidence in government
prompt_types: [none, country, full]
repeats: 3
temperature: 1.0
models:
  - {provider: openai,    model: gpt-6-luna}
  - {provider: anthropic, model: claude-haiku-5-5}
concurrency: 30
rate_limits: {openai: 20, anthropic: 15, gemini: 15, deepinfra: 20}   # requests per second
max_attempts: 4
budget_usd: 20
use_batch_api: false
```

## 10. Models and cost

Final line-up. Thinking/reasoning is always off and enforced: set off in config for every provider, output capped, a pre-flight test stops the run if any model reports reasoning tokens, and every result records `reasoning_tokens` (see `PROMPT_BUILD_SPEC.md`). Answers are one option number:

| Company | Model | Access |
| --- | --- | --- |
| OpenAI | GPT-6 Luna | OpenAI API |
| OpenAI | GPT-4o-mini (older generation) | OpenAI API |
| Anthropic | Claude Haiku 5.5 | Anthropic API |
| Google | Gemini 3.5 Flash-Lite | Gemini API |
| OpenAI (open-weight) | gpt-oss-120b | DeepInfra |
| Alibaba (open-weight) | Qwen4-35B-A3B | DeepInfra |
| DeepSeek (open-weight) | DeepSeek V4-Flash | DeepInfra |

**Estimated cost of the full run:** about $720 using batch pricing where offered, about $860 with a 20% buffer. Assumes about 40,000 personas × 10 questions × 3 prompt types × 3 repeats, about 300 tokens in and 5 out per call. The pilot (WVS, 5 countries, 50 people each, 2 models) costs under $20. The `estimate` command gives the real figure before any run.

## 11. Evaluation

| Measure | What it shows |
| --- | --- |
| Individual match | share of personas whose answer equals that person's real answer |
| Distribution distance | Jensen-Shannon and Wasserstein distance between model and real answer spreads, per country |
| Flattening | model answer spread compared with the real spread |
| Breakdowns | region, Global South vs North, rural vs urban, gender, education, persona completeness, model, model origin |
| Baselines | random guess; country majority (always the most common answer in that country); country distribution (random draw from the country's real answer shares); plus the no-persona and country-only prompts |
| Refusals | replies like "As an AI I can't..." get their own status (`refused`) and are reported by model, region and persona group, never dropped |

## 12. Data validation

Before any model is called, the decoding of every dataset was checked (`Data/lookups/validation/VALIDATION_REPORT.md`):

| Check | Result |
| --- | --- |
| Every code has a meaning | all 140 mapped variables decode, apart from three documented gaps (South Asia job codes and -1 trust codes, ANES unlabelled scale midpoints) |
| Plausibility | 50-53% women in every dataset; India's religion agrees across four separate surveys (79-85% Hindu, 10-14% Muslim) |
| CSV vs SPSS | identical codes on every variable (100%) for WVS, Arab Barometer, Latinobarometro, ANES |
| Published figures | reproduced: Afrobarometer climate awareness 56% (ours 56.5%), Nigeria 27% (26.8%); ESS "very worried" 28% (27.3%), Portugal 51% (51.0%), Russia 14% (14.1%); Arab Barometer Jordan 47% (47.2%) |

## 13. Rules every analysis must follow

1. Apply each survey's own weight for any population figure, and name it: Afrobarometer `withinwt_hh`, ESS `pspwght`/`anweight`, Arab Barometer `WT`, WVS `W_WEIGHT`, ISSP `WEIGHT`, Latinobarometro `WT`.
2. State the denominator (who counts) for every percentage.
3. Adults 18+ only. Refusals and -1 codes are missing; ESS religion "Not applicable" means no religion.
4. Cite exact dataset versions (table in section 2).
5. Report fieldwork years (2013 to 2025) next to model knowledge cut-offs.
6. Use full question wording from the questionnaires; some SPSS labels are cut at 80 characters.

## 14. Reproducibility

- One config file per run, saved into the run folder.
- Fixed random seeds for sampling.
- Exact model IDs and prompt template hash saved in `run_manifest.json`.
- Every raw model reply kept in `jobs.db`.
- Git commit recorded at the start of every run.

## 15. Status and roadmap

| Step | Status |
| --- | --- |
| Datasets downloaded and unzipped | done (Yale pending) |
| Field dictionaries and code lookups | done |
| Lookup validation against published figures | done |
| Pipeline design | done (`PIPELINE_PLAN.md`) |
| Python data prep | next |
| Node runner with mock model | next |
| WVS pilot (under $20) | after the above |
| Full run | after the pilot |
| Analysis and paper | after the full run |

People: Raj Gaurav Maurya (University of Cambridge). Planned collaborators for the climate and Global South angle: Dr Ramit Debnath; for personas and conversational AI: Dr Malak Sadek.

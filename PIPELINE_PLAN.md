# GeoMimicry: experiment pipeline plan

_Draft, 23 Dec 2026_


> **Update 23 Dec 2026:** requests and results now use JSONL files instead of the SQLite job table. Requests are built in advance, one file per dataset; each model gets one results file; resuming skips request IDs already in that file. Full detail in `PROMPT_BUILD_SPEC.md`.

## Goal

Turn real survey respondents into personas, ask several LLMs the same survey questions as each persona, and compare the models' answers with the real ones. The run must be parallel (30 to 40 calls at once), resumable after any crash, fully logged, and built from small modules.

## What we already have

| Piece | Where |
| --- | --- |
| 9 individual-level datasets, about 310,000 respondents | `Data/<dataset>/` |
| Field lists for every dataset | `Data/data_dictionary/` |
| Code-to-meaning lookups for every dataset | `Data/lookups/*_lookup.csv` |
| Which variable is which persona field or outcome question (140 variables) | `Data/lookups/variable_map.csv` |
| Lookup rows for just those variables | `Data/lookups/relevant_lookup.csv` |
| Validation: lookups reproduce published figures | `Data/lookups/validation/` |

## Pipeline stages

Each stage reads the previous stage's file and writes its own. Any stage can be rerun alone.

| # | Stage | Input | Output |
| --- | --- | --- | --- |
| 1 | Load | raw data files + variable_map | one table per dataset, mapped variables only |
| 2 | Clean | stage 1 | adults 18+, missing codes set to empty, weights kept |
| 3 | Harmonise | stage 2 | common scales: education 4 levels, income low/middle/high within country, urban/rural, religion groups, country name |
| 4 | Build personas | stage 3 + lookups | `personas.parquet`: one row per respondent, persona text, list of fields present, completeness score |
| 5 | Sample | personas | stratified sample per country (size set in config) |
| 6 | Build jobs | sample + questions + models + prompt variants | `jobs` table: one row per (respondent, question, model, variant, repeat) |
| 7 | Run | jobs | raw model responses, one per job |
| 8 | Parse | raw responses | answer mapped back to the survey's code, or flagged unparseable |
| 9 | Evaluate | parsed answers + real answers + weights | metrics tables and figures |

## Partial personas

Rows with some missing fields are kept. The persona uses only the fields that respondent has, and the job records which fields were present. Rows with no country or no outcome answer are dropped. This lets us test later whether accuracy drops when the persona is thinner, which is itself a finding.

## Persona and prompt

- One fixed template for every dataset and model, for example: "You are a 34-year-old woman living in a rural area of Bihar, India. You completed primary school, you are Hindu, you work in farming, and your household income is low for your country."
- The question uses the survey's full wording from the questionnaire, and its exact answer options, numbered.
- The model must reply with one option number only. Output is checked against the option list.
- Prompt variants, as config: no persona, country only (the GlobalOpinionQA approach), full persona.

## The runner: parallel, resumable, logged

**Job store: SQLite** (`runs/<run_id>/jobs.db`), one row per job.

| Column | Purpose |
| --- | --- |
| job_id | hash of dataset, respondent, question, model, variant, repeat, so reruns never duplicate |
| status | pending, running, done, failed, unparseable |
| attempts | retry count |
| started_at, finished_at, latency_ms | timing per job |
| input_tokens, output_tokens, cost_usd | spend tracking |
| raw_response, parsed_code | what came back |
| error | last error message |

**How it resumes:** on start, any job marked `running` (left over from a crash) is reset to `pending`, then the runner takes only `pending` and retryable `failed` jobs. Finished jobs are never resent. Each result is written the moment it arrives, so a crash loses at most the calls in flight.

**Parallelism:** Python `asyncio` with a semaphore of 30 to 40 calls overall, plus a separate limit per provider (OpenAI, Anthropic, Gemini, open-weight host) that matches each one's rate limit. Retries use exponential backoff with jitter on rate-limit and server errors; bad requests are not retried.

**Logs and progress:**
- Structured JSON log file per run: every call, error and retry.
- A progress line every few seconds: done / failed / pending, calls per minute, cost so far, time left.
- `status` command prints counts per dataset, model and question at any time.
- `run_manifest.json` per run: config, model versions, prompt template hash, dataset versions, git commit, start time.

**Safety before spending:** a `--dry-run` mode builds every prompt without calling any API, a `--mock` model returns random valid answers to test the whole pipeline end to end, and a cost estimate is printed before the real run starts, with a hard budget cap in config.

**Cheaper option:** OpenAI, Anthropic and Gemini all offer batch APIs at about half price with results within 24 hours. The same job store can submit batches instead of live calls.

## Split: Python for data, Node.js for the calls

| Part | Language | Stages | Writes |
| --- | --- | --- | --- |
| Data prep | Python (pandas, pyreadstat) | 1-6: load, clean, harmonise, personas, sample, build jobs | `runs/<run_id>/jobs.db` (SQLite) with every job pending |
| Calls | Node.js (TypeScript) | 7-8: run and parse | results into the same `jobs.db` |
| Analysis | Python | 9: evaluate, weights, stats, figures | metrics tables and figures |

The SQLite file is the only hand-off: Python fills it with pending jobs, Node works through them and writes results back, Python reads the finished table. Each side can be stopped, rerun or replaced on its own. Python reads SPSS/Stata files directly, so no separate conversion step is needed.

The Node part uses the stack below.

## Node.js stack (the calls)

| Need | Choice |
| --- | --- |
| Language | TypeScript on Node.js 22 |
| Reading jobs | from the SQLite job table written by the Python side |
| Job store | SQLite via `better-sqlite3` |
| Parallel calls and per-provider rate limits | `bottleneck` (or `p-limit`) |
| Providers | `openai` SDK (OpenAI and DeepInfra, which is OpenAI-compatible), `@anthropic-ai/sdk`, `@google/genai` |
| Config validation | `zod` |
| Logs | `pino` (JSON lines) |
| CLI | `commander` |
| Tests | `vitest` |

## Code layout

```
geomimicry/
  config/              run settings shared by both sides (models, sample size, variants, limits, budget)
  prep/                Python: data side
    load.py            one loader per dataset (CSV, SPSS, Stata)
    clean.py
    harmonise.py
    persona.py
    sample.py
    build_jobs.py      writes runs/<run_id>/jobs.db
  runner/              Node.js (TypeScript): calls side
    src/runner.ts      async runner, retries, rate limits, resume
    src/providers/     one client per provider, same interface
    src/parse.ts
    src/store.ts       SQLite job store
    src/log.ts
    bin/run.ts         cli: run, status, dry-run, mock
  analysis/            Python: evaluate.py, figures
  tests/               Python and Node tests, plus a mock end-to-end run
  Data/                ignored by git
  runs/                ignored by git
```

## Evaluation

- Individual match: share of personas whose answer equals that person's real answer.
- Country distribution: distance between the model's answer spread and the real, weighted spread (Jensen-Shannon, Wasserstein).
- Flattening: is the model's spread narrower than real people's?
- Breakdowns: region, Global South vs North, rural vs urban, gender, education, persona completeness.
- Baselines: no persona, country only, full persona, and "everyone gives the most common answer".
- Always with survey weights, stated denominators, and the six rules in `Data/lookups/validation/VALIDATION_REPORT.md`.

## Model line-up (draft)

Trimmed 23 Dec 2026 to keep cost down: three closed models and three open-weight models on DeepInfra. Big models, Mistral and Llama dropped.

| Company | Model | Access | Est. cost, batch, 5 repeats |
| --- | --- | --- | --- |
| OpenAI | GPT-6 Luna | OpenAI API, batch | $98 |
| Anthropic | Claude Haiku 5.5 | Anthropic API, batch | $98 |
| Google | Gemini 3.5 Flash-Lite | Gemini API, batch | $308 |
| OpenAI (open) | gpt-oss-120b | DeepInfra | $72 |
| Alibaba (open) | Qwen4-35B-A3B | DeepInfra | ~$192 (price to confirm) |
| DeepSeek (open) | DeepSeek V4-Flash | DeepInfra | ~$288 (price to confirm) |

Added 23 Dec 2026, older OpenAI generation for comparison:

| Company | Model | Access | Est. cost, batch, 3 repeats |
| --- | --- | --- | --- |
| OpenAI | GPT-4o-mini | OpenAI API, batch | $86 (all personas) |

GPT-4o left out (about $1,440 on everyone). o4-mini not available: OpenAI shut it down in October 2026.

Final line-up: 7 models (GPT-6 Luna, GPT-4o-mini, Claude Haiku 5.5, Gemini 3.5 Flash-Lite, gpt-oss-120b, Qwen4-35B-A3B, DeepSeek V4-Flash). Estimated total about $720 at 3 repeats, about $864 with a 20% buffer.

Decided: 3 repeats per question (not 5). Costs above are for 5 repeats; at 3 repeats the total is about $634, or about $760 with a 20% buffer. Assumes ~300 tokens in, ~5 out, thinking off. Scale: about 40,000 personas x 10 questions x 3 prompt types x 3 repeats = 3.6M calls per model.

Reasoning/thinking set to minimal or off for every model; answers are one option number.


## Baselines and refusals (added 23 Dec 2026)

**Baselines** (simple guesses every model must beat):

| Baseline | How it guesses | What beating it shows |
| --- | --- | --- |
| Random | picks any answer option with equal chance | the model does better than chance |
| Country majority | ignores the person and always gives the most common answer in their country (weighted) | the persona adds something beyond knowing the country |
| Country distribution | draws an answer at random from the real answer shares in their country | the model captures individuals, not just the country's spread |

Example: if 60% of Indians say "very worried" about climate, the country-majority guess is right about 60% of the time for Indian respondents. A model at 62% with full personas is barely beating it, so the persona adds little.

**Refusals and messy answers:** replies such as "As an AI I can't..." or answers that are not a valid option are never dropped quietly. Each reply gets one status: `ok`, `refused`, `unparseable` or `failed`. Refusal rates are reported by model, region, country, question and persona group, since refusing more often for some groups is itself a finding.


## Thinking is always off (enforced, not just a setting)

1. **Config:** every model entry in `config/run.yaml` carries its provider's no-thinking setting, e.g. OpenAI `reasoning.effort` set to its lowest value ("none" where the model offers it), Anthropic extended thinking not enabled, Gemini thinking budget 0, DeepInfra reasoning disabled where the model supports it. `max_output_tokens` is capped (e.g. 16), so a reply cannot run long.
2. **Pre-flight check:** before a run, the runner sends 5 test requests per model and stops the run if any reply reports reasoning/thinking tokens above 0, or output above the cap.
3. **During the run:** every result line records `reasoning_tokens`. If a model's share of replies with reasoning tokens goes above 1%, the runner pauses that model and logs an error.
4. **Cost guard:** the budget cap still applies, so a model that starts thinking cannot overspend.

## Open decisions

1. Sample size per country, which sets the budget.
2. Which models, and which exact versions.
3. Which questions: core climate set plus trust in government, or more.
4. Answer method: one sampled answer per call, or repeated calls / token probabilities to get a full answer distribution.
5. Prompt language: English only, or also the respondent's own language for some countries.
6. Minimum persona: how few fields still count as a persona.
7. Hosting for open-weight models: own GPU, a hosted API, or both.

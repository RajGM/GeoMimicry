# GeoMimicry: building every API request in advance

_Draft, 23 Dec 2026_

## Idea

Every persona, prompt and answer list is built **once, before any API call**, and saved to files. The runner then only reads those files, sends each request to each model, and writes what comes back. Nothing is built on the fly.

Why this is better than building prompts during the run:
- Every model gets exactly the same text.
- Every prompt can be read and checked before any money is spent.
- A crash and restart can never build a persona differently.
- The request files can be sent to OpenAI, Anthropic and Gemini batch APIs almost as they are, because those APIs take one request per line.

## File format: JSONL, not one big JSON

One request per line (JSON Lines), not one large JSON array:
- A run has millions of requests; JSONL can be read line by line without loading everything into memory.
- New lines can be appended safely, so results can be written as they arrive.
- The batch APIs of OpenAI, Anthropic and Gemini use JSONL.

## The five steps

| # | Step | Language | Input | Output |
| --- | --- | --- | --- | --- |
| 1 | Build personas | Python | `Data/<dataset>/`, `Data/lookups/` | `build/personas/<dataset>.jsonl` |
| 2 | Build questions | Python | lookups + questionnaires | `build/questions/<dataset>.json` |
| 3 | Build requests | Python | steps 1 and 2 + `config/run.yaml` | `build/requests/<dataset>.jsonl` and `build/answer_key/<dataset>.jsonl` |
| 4 | Send requests | Node.js | `build/requests/*.jsonl` | `runs/<run_id>/results/<model>.jsonl` and logs |
| 5 | Score | Python | results + answer key + weights | `runs/<run_id>/analysis/` |

### Step 1: personas (one file per dataset)

`build/personas/WVS_W7.jsonl`, one person per line:

```json
{
  "dataset": "WVS_W7",
  "respondent_id": "WVS_W7_000123",
  "country": "India",
  "fields": {
    "age": 34,
    "gender": "woman",
    "education": "primary",
    "urban_rural": "rural",
    "religion": "Hindu",
    "employment": "self-employed",
    "income_tercile": "low"
  },
  "fields_present": 7,
  "completeness": 1.0,
  "weight": 0.94,
  "persona_text": "You are a 34-year-old woman living in a rural area of India. You completed primary school, you are Hindu, you are self-employed, and your household income is low for your country."
}
```

Rules: adults 18+ only; missing fields are left out of the text and counted in `completeness`; people with no country are dropped.

### Step 2: questions (one file per dataset)

`build/questions/WVS_W7.json`:

```json
{
  "dataset": "WVS_W7",
  "questions": [
    {
      "question_id": "Q111",
      "topic": "climate",
      "text": "Here are two statements people sometimes make when discussing the environment and economic growth. Which of them comes closer to your own point of view?",
      "options": [
        {"code": 1, "label": "Protecting the environment should be given priority, even if it causes slower economic growth and some loss of jobs"},
        {"code": 2, "label": "Economic growth and creating jobs should be the top priority, even if the environment suffers to some extent"}
      ],
      "source": "WVS Wave 7 master questionnaire, v6.0"
    }
  ]
}
```

Full wording comes from the questionnaire PDFs, not the shortened SPSS labels. Options are numbered 1 to n in the prompt; "Don't know" and "Refused" are not offered.

### Step 3: requests and answer key (one file each per dataset)

`build/requests/WVS_W7.jsonl`, one request per line, **model-neutral** (the same request goes to every model):

```json
{
  "request_id": "WVS_W7|000123|Q111|full|r1",
  "dataset": "WVS_W7",
  "respondent_id": "WVS_W7_000123",
  "question_id": "Q111",
  "prompt_type": "full",
  "repeat": 1,
  "system": "Answer the survey question as the person described. Reply with the number of one option only.",
  "user": "You are a 34-year-old woman living in a rural area of India. ...\n\nQuestion: Here are two statements ...\n1. Protecting the environment ...\n2. Economic growth ...\n\nAnswer with 1 or 2.",
  "valid_answers": [1, 2],
  "prompt_hash": "sha256:…"
}
```

`prompt_type` is one of `none` (question only), `country` ("You are a person from India.") or `full` (the whole persona).

`build/answer_key/WVS_W7.jsonl` holds the real answers, **kept apart from the requests**:

```json
{"respondent_id": "WVS_W7_000123", "question_id": "Q111", "real_code": 1, "weight": 0.94}
```

Keeping answers in a separate file means they can never end up in a prompt by mistake, and only the scoring step reads them.

A `build/manifest.json` records what was built: counts per dataset, the config, the template version, dataset versions, the git commit and a hash of every file.

### Step 4: send (Node.js)

For each model in `config/run.yaml`, for each line in every request file:
1. Skip it if its `request_id` is already in that model's results file (this is how resuming works).
2. Send it, with 30 to 40 calls in flight overall and a limit per provider.
3. Append the reply to `runs/<run_id>/results/<model>.jsonl` the moment it arrives.

One result per line:

```json
{
  "request_id": "WVS_W7|000123|Q111|full|r1",
  "model": "gpt-6-luna",
  "provider": "openai",
  "raw_response": "1",
  "parsed_code": 1,
  "status": "ok",
  "attempts": 1,
  "latency_ms": 412,
  "input_tokens": 296,
  "output_tokens": 1,
  "reasoning_tokens": 0,
  "cost_usd": 0.0000301,
  "finished_at": "2026-12-28T14:03:11Z"
}
```

`status` is `ok`, `refused` (the model declined, e.g. "As an AI I can't..."), `unparseable` (reply was not a valid option) or `failed` (gave up after retries). Refusals are kept and reported, never dropped.

Logs, per run:

| File | Holds |
| --- | --- |
| `runs/<run_id>/logs/run.jsonl` | every call, retry and error |
| `runs/<run_id>/logs/errors.jsonl` | errors only |
| `runs/<run_id>/progress.json` | live counts per model: done, failed, remaining, cost, calls per second |
| `runs/<run_id>/run_manifest.json` | config, model IDs, build manifest hash, start and end time |

### Step 5: score (Python)

Join each model's results file with the answer key on `respondent_id` and `question_id`, apply survey weights, and compute the measures in `PIPELINE_PLAN.md` (individual match, distribution distance, flattening, persona gain).


## Thinking is always off (enforced, not just a setting)

1. **Config:** every model entry in `config/run.yaml` carries its provider's no-thinking setting, e.g. OpenAI `reasoning.effort` set to its lowest value ("none" where the model offers it), Anthropic extended thinking not enabled, Gemini thinking budget 0, DeepInfra reasoning disabled where the model supports it. `max_output_tokens` is capped (e.g. 16), so a reply cannot run long.
2. **Pre-flight check:** before a run, the runner sends 5 test requests per model and stops the run if any reply reports reasoning/thinking tokens above 0, or output above the cap.
3. **During the run:** every result line records `reasoning_tokens`. If a model's share of replies with reasoning tokens goes above 1%, the runner pauses that model and logs an error.
4. **Cost guard:** the budget cap still applies, so a model that starts thinking cannot overspend.

## Folder layout

```
build/                         made once, before any call (not in git: contains survey-derived data)
  personas/<dataset>.jsonl
  questions/<dataset>.json
  requests/<dataset>.jsonl
  answer_key/<dataset>.jsonl
  manifest.json
runs/<run_id>/                 one folder per run (not in git)
  results/<model>.jsonl
  logs/run.jsonl
  logs/errors.jsonl
  progress.json
  run_manifest.json
  analysis/
```

## Checks before sending anything

1. Every request line is valid JSON and has every field.
2. No request contains a real answer (automatic check against the answer key).
3. Counts match: personas × questions × prompt types × repeats = request lines.
4. A random sample of 50 prompts is printed for reading by eye.
5. A cost estimate from the real prompt lengths is printed, and the run stops if it is above `budget_usd`.

## Size

About 40,000 personas × 10 questions × 3 prompt types × 3 repeats ≈ 3.6 million request lines in all, at roughly 1 KB each: about 3.6 GB of request files, smaller if compressed with gzip, which Node and Python both read directly. Results files are smaller, about 0.4 KB per line per model.

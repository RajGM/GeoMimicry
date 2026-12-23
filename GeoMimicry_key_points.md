# GeoMimicry key points

_Last updated: 21 Dec 2026_

## Project and target venue

GeoMimicry tests whether LLM personas reproduce real survey answers across regions. Target venue: NAACL 2027 Student Research Workshop (SRW).

## Focus: geography and the Global South

Most prior persona work tests US personas against American survey data. GeoMimicry targets the gap: do personas hold up for Global South respondents, for example rural Uttar Pradesh or Bihar?

Two measurements:

1. **Accuracy by region**: how far model answers sit from real answers, country by country and region by region.
2. **Flattening**: whether models collapse real diversity into one "average urban liberal" voice, losing the true spread of opinion.

## Sustainability tie-in and collaborators

Climate attitudes are the anchor topic. Research question: can LLM personas predict climate attitudes across regions, or do they push everyone toward a Western green consensus?

| Collaborator | Fit |
| --- | --- |
| Dr Ramit Debnath | Climate and Global South |
| Dr Malak Sadek | Personas and conversational AI |

## Experimental design: models and personas

- **Models:** OpenAI, Anthropic and Google Gemini models, plus several open-weight models.
- **Personas:** take each real respondent's demographics from the survey microdata and turn them into a persona prompt.
- **Comparison:** the persona answers the same survey questions; compare against that respondent's real answers.
- **Positioning:** GlobalOpinionQA compares at country level. GeoMimicry works at the individual-respondent level, which is the novelty.

## Candidate datasets

Core picks are the barometers, WVS, ESS and ISSP: free, with individual-level demographics. Access notes are approximate and need checking.

| Dataset | Coverage | Climate items | Access |
| --- | --- | --- | --- |
| World Values Survey (wave 7) | ~65 countries incl. India | Yes, environment vs growth | Free, register |
| Afrobarometer | ~35 African countries | Some, climate awareness | Free download |
| Latinobarómetro | 18 Latin American countries | Some | Free, register |
| Asian Barometer | ~14 Asian countries | Limited | Apply for access |
| Arab Barometer | ~12 MENA countries | Some, environment | Free download |
| European Social Survey | ~30 European countries | Yes, round 8 climate module | Free, register |
| ISSP Environment module | ~30 countries | Yes, whole module | Free via GESIS |
| ANES | US only (baseline) | Some | Free, register |
| Yale/Meta climate survey | 100+ countries | Yes, all climate | Mostly aggregated; ask for microdata |
| Climate Change in the Indian Mind (Yale) | India, state level | Yes, all climate | Microdata may not be public |
| GlobalOpinionQA (Anthropic) | Pew + WVS, country level | Mixed | Free on Hugging Face; key prior work |

## Download checklist

Download these yourself. Most need a free account and agreeing to their terms of use. Save each one in a `data/` subfolder here.

| Dataset | Where to get it | Account needed |
| --- | --- | --- |
| GlobalOpinionQA | huggingface.co/datasets/Anthropic/llm_global_opinions | No |
| World Values Survey wave 7 | worldvaluessurvey.org (Data & Documentation) | Yes |
| Afrobarometer | afrobarometer.org (Data) | No |
| Arab Barometer | arabbarometer.org (Data) | No |
| Latinobarómetro | latinobarometro.org | Yes |
| Asian Barometer | asianbarometer.org | Apply |
| European Social Survey | europeansocialsurvey.org (ESS Data Portal) | Yes |
| ISSP Environment module | gesis.org (ISSP data archive) | Yes |
| ANES | electionstudies.org | Yes |
| Yale/Meta climate survey | climatecommunication.yale.edu | Ask for microdata |
| Climate Change in the Indian Mind | climatecommunication.yale.edu | Ask for microdata |

## Dataset notes

**GlobalOpinionQA** (`global_opinions.csv`, in this folder): 2,556 questions, 4 columns.

| Column | What it holds |
| --- | --- |
| question | Survey question text |
| selections | Per-country answer shares, e.g. India: [0.21, 0.07, ...] |
| options | Answer choices, in the same order as the shares |
| source | GAS (Pew Global Attitudes, 2,203 rows) or WVS (353 rows) |

- 138 country entries; India appears in three samples (current national, old national, non-national).
- About 50 questions mention climate or the environment.
- Country-level only, with no individual respondents or demographics. Use it as a baseline and for positioning, not for building individual personas.

## Download status (23 Dec 2026)

| Dataset | File in folder | Status |
| --- | --- | --- |
| GlobalOpinionQA | global_opinions.csv | Done |
| Afrobarometer Round 10 | AB_R10...sav.zip | Done |
| Arab Barometer Wave 9 | ArabBarometer_WaveIX...zip | Done |
| WVS Wave 7 | WVS_Cross-National_Wave_7_csv...zip | Done |
| ISSP Environment 2020 | ZA7650_v2-0-0.dta.zip | Done |
| ESS Round 8 (climate) | ESS8e02_3.zip | Done |
| Latinobarómetro 2024 | latinobarometro-2024-csv...zip | Done |
| ANES 2024 | anes_timeseries_2024 csv | Done |
| Asian Barometer Wave 5 + South Asia Wave 2 | (saving) | Approved, downloading |
| Yale climate surveys | none yet | Email sent to climatechange@yale.edu |

Accounts created: GESIS, ESS (both rgm51@cam.ac.uk). Terms agreed: non-commercial use, cite, no redistribution.

## Persona fields by dataset

| Dataset | Age | Gender | Education | Urban/rural | Income or class | Religion | Work | Extra |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WVS W7 | Q262 | Q260 | Q275 | H_URBRURAL | Q288 income, Q287 class | Q289 | Q279 | Q290 ethnicity, Q273 marital, N_REGION_ISO |
| Afrobarometer R10 | Q1 | Q101 | Q96 | URBRUR | Q7E, Q90 assets (lived poverty) | Q97 | Q94A, Q94B | Q2 home language, Q83A ethnic group, REGION |
| Asian Barometer W5 | SE3_1 | SE2 | SE5 | Level | SE14 | SE6 | Se9c_2 | Se11 language, Se11a ethnicity, Region |
| South Asia W2 | z1 | z5 | z7a | z13 | z15 assets | z10 | z8 | ccode country |
| Arab Barometer W9 | Q1001 | Q1002 | Q1003 | Q13 | Q1016 (check) | Q1012 | Q1005 | Q1010 marital |
| ISSP Env 2020 | AGE | SEX | country ISCD vars | URBRURAL | country INC vars | check codebook | ISCO08 | country ETHN, REG |
| ESS8 | agea | gndr | eisced | domicil | hinctnta | rlgdnm | mnactic | maritalb, region, isco08 |
| Latinobarómetro 2024 | EDAD | SEXO | S11 | TAMCIUD (city size) | check codebook | S1 | S18/S19 | S7 ethnicity, REG |
| ANES 2024 | use codebook | | | | | | | US baseline only |

## Experiment pipeline (agreed plan, 23 Dec 2026)

Files: Data/lookups/variable_map.csv (which variable plays which role, per dataset) and Data/lookups/relevant_lookup.csv (code to meaning for those variables only).

1. Load: read each dataset, keep only the persona and outcome variables from variable_map.csv.
2. Clean: drop missing/refused codes (negative codes, "Don't know", "Refused"), keep adults 18+.
3. Harmonise persona fields to a common scale: education to 4 levels (none/primary/secondary/tertiary), income to within-country tercile (low/middle/high), urban/rural to 2 levels, religion to main groups.
4. Sample: stratified by country, e.g. 200 respondents per country, so small countries are not swamped.
5. Persona prompt: decode codes to words and write one standard template, e.g. "You are a 28-year-old Hindu man living in an urban area of India, upper secondary education, works full time, high income for your country." Same template for every dataset and every model.
6. Ask: give the real question and the exact answer options from the lookup; ask the model to reply with one option only. Temperature 0, plus a few repeat runs at temperature 1 to measure spread.
7. Parse: map the model's reply back to the survey code.
8. Compare: individual accuracy (does the persona match that person's real answer); distribution distance per country (Jensen-Shannon / Wasserstein, the GlobalOpinionQA metric); flattening (variance of model answers vs real variance); breakdown by region, Global South vs North, rural vs urban, gender, education.
9. Baselines: no-persona prompt, country-only persona (GlobalOpinionQA style), full persona; and a "majority answer" baseline.

Open items: confirm Arab Barometer income (Q1016) and ANES income variable; translate Latinobarómetro labels (Spanish in the file); decide sample size per country based on API budget.

## Decisions so far (23 Dec 2026)

- Models (7): GPT-6 Luna, GPT-4o-mini, Claude Haiku 5.5, Gemini 3.5 Flash-Lite, and on DeepInfra gpt-oss-120b, Qwen4-35B-A3B, DeepSeek V4-Flash. Thinking/reasoning off.
- Design: ~40,000 personas x 10 questions x 3 prompt types x 3 repeats.
- Budget: about $720 estimated, about $860 with a 20% buffer; batch APIs where offered.
- Pilot first: WVS only, small sample, under $20.
- Venue: write for Nature Communications; Scientific Reports as fallback. Decide after the pilot shows the effect size.
- Full pipeline design: see PIPELINE_PLAN.md in this folder.

## Open questions and next steps

- [ ] Confirm microdata access for the two Yale climate surveys
- [ ] Check exact climate question wording across datasets for comparability
- [ ] Pick the final model list (closed and open-weight)
- [ ] Pitch the climate angle to Dr Debnath and Dr Malak
- [ ] Draft the methodology section

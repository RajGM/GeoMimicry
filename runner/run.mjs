#!/usr/bin/env node
// GeoMimicry runner: reads a ready-made request JSONL, sends it to a model with N parallel calls,
// appends one result line per request, and can resume (skips request_ids already in the results file).
// No npm packages needed: Node 22+ only.
//
//   node runner/run.mjs --requests build/pilot_wvs/requests/WVS_W7.jsonl --model gpt-4o-mini --limit 200
//
// Key: OPENAI_API_KEY in the environment or in a .env file at the repo root (never in code).

import fs from "node:fs";
import path from "node:path";
import readline from "node:readline";
import { fileURLToPath } from "node:url";

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

// ---------- arguments ----------
const argv = process.argv.slice(2);
const opt = (name, def) => {
  const i = argv.indexOf(`--${name}`);
  if (i === -1) return def;
  const v = argv[i + 1];
  return v === undefined || v.startsWith("--") ? true : v;
};
const cfg = {
  requests: opt("requests", "build/pilot_wvs/requests/WVS_W7.jsonl"),
  answerKey: opt("answer-key", null), // default: sibling answer_key folder
  model: opt("model", "gpt-4o-mini"),
  concurrency: Number(opt("concurrency", 45)),
  limit: opt("limit", null) === null ? null : Number(opt("limit")),
  seed: Number(opt("seed", 42)),
  runId: opt("run-id", "pilot_wvs"),
  maxTokens: Number(opt("max-tokens", 16)),
  temperature: opt("temperature", null) === null ? null : Number(opt("temperature")),
  budgetUsd: Number(opt("budget", 5)),
  mock: opt("mock", false) === true,
  allowReasoning: opt("allow-reasoning", false) === true,
  retries: Number(opt("retries", 6)),
  timeoutMs: Number(opt("timeout", 60000)),
};

// USD per 1M tokens (input, output) — check the provider's price page before big runs.
const PRICES = {
  "gpt-4o-mini": [0.15, 0.6],
  "gpt-4.1-mini": [0.4, 1.6],
  "gpt-4.1-nano": [0.1, 0.4],
  "o4-mini": [1.1, 4.4],
};
const price = PRICES[cfg.model] ?? [1, 4];
// o-series and gpt-5-family models always reason; they need max_completion_tokens and a reasoning effort.
const isReasoningModel = /^(o\d|gpt-5)/.test(cfg.model);

// ---------- key ----------
try { process.loadEnvFile(path.join(REPO, ".env")); } catch {}
// tolerate common .env slips: quotes, spaces, or the name pasted twice (OPENAI_API_KEY=OPENAI_API_KEY=sk-...)
let KEY = (process.env.OPENAI_API_KEY ?? "").trim().replace(/^["']|["']$/g, "");
while (/^OPENAI_API_KEY\s*=/.test(KEY)) KEY = KEY.replace(/^OPENAI_API_KEY\s*=\s*/, "").replace(/^["']|["']$/g, "");
if (KEY && !KEY.startsWith("sk-")) console.warn("Warning: the OpenAI key does not start with 'sk-'. Check the .env file: it should be one line, OPENAI_API_KEY=sk-...");
if (!cfg.mock && !KEY) {
  console.error("No OPENAI_API_KEY. Put it in a .env file in the repo root (OPENAI_API_KEY=sk-...) or set it in the shell.");
  process.exit(1);
}

// ---------- paths ----------
const reqPath = path.resolve(REPO, cfg.requests);
const dataset = path.basename(reqPath, ".jsonl");
const outDir = path.join(REPO, "runs", cfg.runId, cfg.mock ? `${cfg.model}__mock` : cfg.model);
fs.mkdirSync(outDir, { recursive: true });
const resultsPath = path.join(outDir, `${dataset}.jsonl`);
const logPath = path.join(outDir, `${dataset}.log.jsonl`);
const keyPath = cfg.answerKey
  ? path.resolve(REPO, cfg.answerKey)
  : path.join(path.dirname(path.dirname(reqPath)), "answer_key", `${dataset}.jsonl`);

const log = (event, data = {}) =>
  fs.appendFileSync(logPath, JSON.stringify({ t: new Date().toISOString(), event, ...data }) + "\n");

// ---------- helpers ----------
async function readJsonl(p) {
  const out = [];
  if (!fs.existsSync(p)) return out;
  const rl = readline.createInterface({ input: fs.createReadStream(p, "utf8"), crlfDelay: Infinity });
  for await (const line of rl) if (line.trim()) out.push(JSON.parse(line));
  return out;
}

function shuffle(arr, seed) { // seeded Fisher–Yates (mulberry32), so --limit takes the same spread sample every time
  let s = seed >>> 0;
  const rnd = () => { s = (s + 0x6d2b79f5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

const REFUSAL = /\b(i can(?:no|')t|i am unable|i'm unable|as an ai|i do not have personal|i don't have personal|cannot answer|won't answer|not able to)\b/i;
function parse(text, valid) {
  const t = (text ?? "").trim();
  const m = t.match(/-?\d+/);
  if (m && valid.includes(Number(m[0]))) return { status: "ok", answer: Number(m[0]) };
  if (REFUSAL.test(t)) return { status: "refused", answer: null };
  return { status: "unparseable", answer: null };
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function callOpenAI(req) {
  if (cfg.mock) {
    await sleep(50 + Math.random() * 150);
    const n = req.valid_answers[Math.floor(Math.random() * req.valid_answers.length)];
    return { text: String(n), usage: { prompt_tokens: 150, completion_tokens: 1, completion_tokens_details: { reasoning_tokens: 0 } }, model: "mock", id: "mock" };
  }
  const body = {
    model: cfg.model,
    messages: [{ role: "system", content: req.system }, { role: "user", content: req.user }],
  };
  if (isReasoningModel) {
    body.max_completion_tokens = Math.max(cfg.maxTokens, 512); // reasoning tokens count against this
    body.reasoning_effort = "low";
  } else {
    body.max_tokens = cfg.maxTokens;
    if (cfg.temperature !== null) body.temperature = cfg.temperature;
  }
  for (let attempt = 0; ; attempt++) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), cfg.timeoutMs);
    try {
      const res = await fetch("https://api.openai.com/v1/chat/completions", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${KEY}` },
        body: JSON.stringify(body),
        signal: ctl.signal,
      });
      clearTimeout(timer);
      if (res.ok) {
        const j = await res.json();
        return { text: j.choices?.[0]?.message?.content ?? "", usage: j.usage ?? {}, model: j.model, id: j.id, finish: j.choices?.[0]?.finish_reason };
      }
      const errText = (await res.text()).slice(0, 300);
      const retryable = res.status === 429 || res.status >= 500;
      if (!retryable || attempt >= cfg.retries) throw new Error(`HTTP ${res.status}: ${errText}`);
      const ra = Number(res.headers.get("retry-after"));
      const wait = (ra > 0 ? ra * 1000 : 1000 * 2 ** attempt) + Math.random() * 500;
      stats.retries++;
      log("retry", { request_id: req.request_id, status: res.status, wait_ms: Math.round(wait) });
      await sleep(wait);
    } catch (e) {
      clearTimeout(timer);
      if (e.message?.startsWith("HTTP ")) throw e;
      if (attempt >= cfg.retries) throw e;
      stats.retries++;
      log("retry", { request_id: req.request_id, error: String(e.message ?? e) });
      await sleep(1000 * 2 ** attempt);
    }
  }
}

// ---------- run ----------
const stats = { ok: 0, refused: 0, unparseable: 0, failed: 0, retries: 0, inTok: 0, outTok: 0, reasoningTok: 0 };
const cost = () => (stats.inTok * price[0] + (stats.outTok) * price[1]) / 1e6;

async function main() {
  const all = await readJsonl(reqPath);
  const done = new Set((await readJsonl(resultsPath)).filter((r) => r.status !== "failed").map((r) => r.request_id));
  let todo = cfg.limit ? shuffle(all, cfg.seed).slice(0, cfg.limit) : all;
  const before = todo.length;
  todo = todo.filter((r) => !done.has(r.request_id));
  console.log(`${dataset}: ${all.length} requests in file; this run ${before}; already done ${before - todo.length}; to send ${todo.length}`);
  console.log(`model ${cfg.model}${cfg.mock ? " (MOCK, no API calls)" : ""}, ${cfg.concurrency} parallel, results -> ${path.relative(REPO, resultsPath)}`);
  log("start", { cfg: { ...cfg }, total: todo.length });
  if (isReasoningModel && !cfg.allowReasoning) {
    console.error(`\n${cfg.model} always thinks before answering, which breaks the "thinking off" rule in the plan.\nUse a non-reasoning model (e.g. gpt-4o-mini), or add --allow-reasoning to run it anyway.`);
    process.exit(2);
  }

  const t0 = Date.now();
  let next = 0, finished = 0, stop = false;

  async function one(req) {
    const started = Date.now();
    let row;
    try {
      const r = await callOpenAI(req);
      const p = parse(r.text, req.valid_answers);
      const u = r.usage;
      const rt = u.completion_tokens_details?.reasoning_tokens ?? 0;
      stats.inTok += u.prompt_tokens ?? 0; stats.outTok += u.completion_tokens ?? 0; stats.reasoningTok += rt;
      row = {
        request_id: req.request_id, dataset: req.dataset, respondent_id: req.respondent_id, question_id: req.question_id,
        prompt_type: req.prompt_type, repeat: req.repeat, model: cfg.model, model_version: r.model, provider: "openai",
        status: p.status, answer: p.answer, answer_code: p.answer ? req.option_codes[p.answer - 1] : null,
        raw_text: r.text, finish_reason: r.finish ?? null, input_tokens: u.prompt_tokens ?? null,
        output_tokens: u.completion_tokens ?? null, reasoning_tokens: rt, latency_ms: Date.now() - started,
        response_id: r.id, prompt_hash: req.prompt_hash, at: new Date().toISOString(),
      };
      if (rt > 0 && !cfg.allowReasoning) { stop = true; log("abort_reasoning", { request_id: req.request_id, reasoning_tokens: rt }); }
    } catch (e) {
      row = { request_id: req.request_id, dataset: req.dataset, respondent_id: req.respondent_id, question_id: req.question_id,
        prompt_type: req.prompt_type, repeat: req.repeat, model: cfg.model, provider: "openai", status: "failed",
        error: String(e.message ?? e).slice(0, 300), latency_ms: Date.now() - started, at: new Date().toISOString() };
      log("failed", { request_id: req.request_id, error: row.error });
      if (row.error.startsWith("HTTP 401")) { stop = true; console.error("\nOpenAI rejected the API key (401). Stopping. Check the .env file."); }
    }
    stats[row.status]++;
    fs.appendFileSync(resultsPath, JSON.stringify(row) + "\n");
    finished++;
    if (cost() > cfg.budgetUsd) { stop = true; log("abort_budget", { cost: cost() }); }
  }

  async function worker() {
    while (!stop && next < todo.length) await one(todo[next++]);
  }

  const timer = setInterval(() => {
    const s = (Date.now() - t0) / 1000;
    process.stdout.write(`\r${finished}/${todo.length}  ok ${stats.ok}  refused ${stats.refused}  unparseable ${stats.unparseable}  failed ${stats.failed}  retries ${stats.retries}  ${(finished / s).toFixed(1)}/s  $${cost().toFixed(4)}   `);
  }, 1000);
  await Promise.all(Array.from({ length: Math.min(cfg.concurrency, todo.length) }, worker));
  clearInterval(timer);

  const secs = ((Date.now() - t0) / 1000).toFixed(1);
  console.log(`\n\nDone in ${secs}s. ok ${stats.ok}, refused ${stats.refused}, unparseable ${stats.unparseable}, failed ${stats.failed}, retries ${stats.retries}`);
  console.log(`tokens in ${stats.inTok}, out ${stats.outTok}, reasoning ${stats.reasoningTok}; cost about $${cost().toFixed(4)}`);
  if (stop) console.log("STOPPED EARLY: see the log (reasoning tokens seen, or budget reached).");

  // quick look against the answer key (local only; the key is never sent anywhere)
  if (fs.existsSync(keyPath)) {
    const key = new Map((await readJsonl(keyPath)).map((k) => [`${k.respondent_id}|${k.question_id}`, k.real_option_number]));
    const res = (await readJsonl(resultsPath)).filter((r) => r.status === "ok");
    const by = {};
    for (const r of res) {
      const real = key.get(`${r.respondent_id}|${r.question_id}`);
      const k = `${r.question_id} ${r.prompt_type}`;
      by[k] ??= [0, 0];
      by[k][0]++; if (real === r.answer) by[k][1]++;
    }
    console.log("\nMatch with the real answer (all results so far, quick look only, not the analysis):");
    for (const k of Object.keys(by).sort()) console.log(`  ${k.padEnd(16)} ${by[k][1]}/${by[k][0]}  (${((100 * by[k][1]) / by[k][0]).toFixed(0)}%)`);
  }
  log("end", { ...stats, cost: cost(), secs: Number(secs), stopped: stop });
}

main().catch((e) => { console.error(e); log("crash", { error: String(e.stack ?? e) }); process.exit(1); });

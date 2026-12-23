"""The checks run before any API call. Exits non-zero if any check fails.

Usage:  python -m prep.check_build --config config/pilot_wvs.json
"""
from __future__ import annotations

import argparse
import json
import random
import sys

import pandas as pd

from prep.common import REPO, read_jsonl

REQ_FIELDS = ["request_id", "dataset", "respondent_id", "question_id", "prompt_type", "repeat",
              "system", "user", "valid_answers", "option_codes", "prompt_hash"]
# USD per 1M tokens (input, output); estimates, checked on provider pages before the real run
PRICES = {"gpt-6-luna": (0.10, 0.50), "gpt-4o-mini": (0.15, 0.60), "claude-haiku-5-5": (0.10, 0.50),
          "gemini-3.5-flash-lite": (0.30, 2.50), "gpt-oss-120b": (0.037, 0.17),
          "qwen4-35b-a3b": (0.10, 0.40), "deepseek-v4-flash": (0.15, 0.60)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--show", type=int, default=3)
    cfg = json.loads((REPO / ap.parse_args().config).read_text())
    out = REPO / cfg["build_dir"]
    man = json.loads((out / "manifest.json").read_text())
    ok = True
    for ds in cfg["datasets"]:
        reqs = list(read_jsonl(out / "requests" / f"{ds}.jsonl"))
        key = pd.DataFrame(read_jsonl(out / "answer_key" / f"{ds}.jsonl"))
        pers = pd.DataFrame(read_jsonl(out / "personas" / f"{ds}.jsonl"))
        print(f"== {ds}")
        # 1 fields present, ids unique
        bad = [r["request_id"] for r in reqs if any(k not in r for k in REQ_FIELDS)]
        dup = len(reqs) - len({r["request_id"] for r in reqs})
        print(f"[1] {len(reqs)} request lines; missing fields: {len(bad)}; duplicate ids: {dup}")
        ok &= not bad and dup == 0
        # 2 no answer leakage: no request carries a real answer field, and the key is a separate file
        leak = [r["request_id"] for r in reqs if {"real_code", "real_option_number"} & set(r)]
        print(f"[2] requests containing an answer field: {len(leak)}")
        ok &= not leak
        # 3 counts add up
        expect = len(key) * len(cfg["prompt_types"]) * cfg["repeats"]
        print(f"[3] answer-key rows {len(key)} x {len(cfg['prompt_types'])} prompt types x {cfg['repeats']} repeats "
              f"= {expect}; request lines {len(reqs)}; match: {expect == len(reqs)}")
        ok &= expect == len(reqs)
        # every request ties back to a persona and its CSV row
        rows = pers.set_index("respondent_id")["source"].map(lambda s: s["row"])
        untied = sum(1 for r in reqs if r["respondent_id"] not in rows.index)
        print(f"    requests not tied to a persona/CSV row: {untied}; personas per country: "
              f"{pers.country_code.value_counts().sort_index().to_dict()}")
        ok &= untied == 0
        # tie-back: re-read 25 answer-key rows straight from the original CSV and compare id + answer
        man_src = man["datasets"][ds]["source"]
        csv = REPO / man_src["file"]
        samp = key.sample(min(25, len(key)), random_state=cfg["seed"])
        idcol = pers.source.iloc[0]["id_column"]
        raw = pd.read_csv(csv, usecols=[idcol] + cfg["questions"], low_memory=False)
        pid = pers.set_index("respondent_id")["source"].map(lambda s: s["id"])
        mism = 0
        for k in samp.itertuples():
            row = raw.iloc[k.source_row - 1]
            mism += str(int(row[idcol])) != pid[k.respondent_id] or int(row[k.question_id]) != k.real_code
        print(f"    tie-back to {man_src['file']}: {len(samp)} rows re-read, mismatches: {mism}")
        ok &= mism == 0
        # 4 sample prompts for reading by eye
        random.seed(cfg["seed"])
        for r in random.sample([x for x in reqs if x["prompt_type"] == "full" and x["repeat"] == 1], 3):
            print(f"\n[4] {r['request_id']}  (CSV row {rows[r['respondent_id']]})\nSYSTEM: {r['system']}\nUSER:\n{r['user']}")
        # 5 cost estimate from real prompt lengths (about 4 characters per token, 2 output tokens)
        tin = sum(len(r["system"]) + len(r["user"]) for r in reqs) / 4
        print(f"\n[5] about {tin/len(reqs):.0f} input tokens per request; estimated cost per model:")
        for m, (pi, po) in PRICES.items():
            c = (tin * pi + len(reqs) * 2 * po) / 1e6
            print(f"    {m:24s} ${c:.3f}")
    print("\nALL CHECKS PASSED" if ok else "\nCHECKS FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

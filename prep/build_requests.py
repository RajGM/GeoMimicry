"""Build personas, questions, model-neutral requests and the separate answer key, all in advance.

Usage:  python -m prep.build_requests --config config/pilot_wvs.json
Writes: <build_dir>/personas/<ds>.jsonl, questions/<ds>.json, requests/<ds>.jsonl,
        answer_key/<ds>.jsonl, manifest.json
"""
from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timezone

import numpy as np

from prep.common import REPO, country_text, persona_text, sha256_file, sha256_text, user_prompt, write_jsonl
from prep.datasets import wvs

ADAPTERS = {"WVS_W7": wvs}
FIELDS = ["age", "gender", "education", "urban_rural", "religion", "employment", "income_tercile"]


def build_dataset(ad, cfg, out):
    qids = cfg["questions"]
    raw = ad.load(qids)
    people = ad.harmonise(raw, cfg["min_age"])
    people = people[people.country_code.isin(cfg["countries"])]
    core = [c for c in cfg["core_fields"]]
    people = people.dropna(subset=core)
    answers = ad.real_answers(raw, qids)
    people = people[people.source_row.isin(answers.source_row)]  # needs at least one valid answer

    # stratified sample per country, fixed seed
    rng = np.random.default_rng(cfg["seed"])
    picks = []
    for c, g in people.groupby("country_code"):
        k = min(cfg["sample_per_country"], len(g))
        picks.append(g.loc[rng.choice(g.index, size=k, replace=False)])
    sample = __import__("pandas").concat(picks).sort_values(["country_code", "source_row"])

    ds = ad.DATASET
    personas, requests, key = [], [], []
    for r in sample.itertuples():
        rid = f"{ds}_{r.source_id}"
        f = {k: (getattr(r, k) if k != "age" else int(r.age)) for k in FIELDS + ["country"]}
        f = {k: v for k, v in f.items() if v is not None and v == v}
        text = persona_text(f)
        present = sum(1 for k in FIELDS if k in f)
        personas.append({
            "dataset": ds, "respondent_id": rid, "country": r.country, "country_code": r.country_code,
            "fields": {k: f[k] for k in FIELDS if k in f}, "fields_present": present,
            "completeness": round(present / len(FIELDS), 3), "weight": float(r.weight),
            "fieldwork_year": int(r.fieldwork_year), "persona_text": text,
            "source": {"file": ad.SOURCE_FILE, "row": int(r.source_row), "id_column": ad.ID_COL, "id": r.source_id},
        })
        mine = answers[answers.source_row == r.source_row]
        for a in mine.itertuples():
            q = ad.QUESTIONS[a.question_id]
            key.append({"respondent_id": rid, "question_id": a.question_id, "real_code": int(a.real_code),
                        "real_option_number": [o["code"] for o in q["options"]].index(int(a.real_code)) + 1,
                        "weight": float(r.weight), "source_row": int(r.source_row)})
            for pt in cfg["prompt_types"]:
                persona = {"none": None, "country": country_text(r.country), "full": text}[pt]
                user = user_prompt(persona, q)
                for k in range(1, cfg["repeats"] + 1):
                    requests.append({
                        "request_id": f"{ds}|{r.source_id}|{a.question_id}|{pt}|r{k}",
                        "dataset": ds, "respondent_id": rid, "question_id": a.question_id,
                        "prompt_type": pt, "repeat": k,
                        "system": cfg["system_prompt"], "user": user,
                        "valid_answers": list(range(1, len(q["options"]) + 1)),
                        "option_codes": [o["code"] for o in q["options"]],
                        "prompt_hash": sha256_text(cfg["system_prompt"] + "\n" + user),
                    })

    qfile = {"dataset": ds, "version": ad.SOURCE_VERSION,
             "questions": [{"question_id": k, **ad.QUESTIONS[k]} for k in qids]}
    (out / "questions").mkdir(parents=True, exist_ok=True)
    (out / "questions" / f"{ds}.json").write_text(json.dumps(qfile, indent=2, ensure_ascii=False))
    counts = {
        "personas": write_jsonl(out / "personas" / f"{ds}.jsonl", personas),
        "requests": write_jsonl(out / "requests" / f"{ds}.jsonl", requests),
        "answer_key": write_jsonl(out / "answer_key" / f"{ds}.jsonl", key),
        "per_country": sample.country_code.value_counts().sort_index().to_dict(),
    }
    src = {"file": ad.SOURCE_FILE, "version": ad.SOURCE_VERSION, "sha256": sha256_file(REPO / ad.SOURCE_FILE)}
    return counts, src


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    cfg = json.loads((REPO / ap.parse_args().config).read_text())
    out = REPO / cfg["build_dir"]
    manifest = {"run_id": cfg["run_id"], "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "config": cfg, "datasets": {}}
    try:
        manifest["git_commit"] = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],
                                                capture_output=True, text=True).stdout.strip() or None
    except Exception:
        manifest["git_commit"] = None
    for ds in cfg["datasets"]:
        counts, src = build_dataset(ADAPTERS[ds], cfg, out)
        files = {p: sha256_file(out / p / f"{ds}.jsonl") for p in ["personas", "requests", "answer_key"]}
        manifest["datasets"][ds] = {"counts": counts, "source": src, "files": files}
        print(ds, json.dumps(counts))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()

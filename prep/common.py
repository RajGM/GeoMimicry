"""Shared helpers for the GeoMimicry prep side: lookups, persona text, ids, JSONL io, hashes."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent


def load_lookup(dataset: str) -> dict[tuple[str, float], str]:
    """Code -> meaning map from Data/lookups/<dataset>_lookup.csv, keyed by (variable, numeric code)."""
    lk = pd.read_csv(REPO / "Data" / "lookups" / f"{dataset}_lookup.csv", keep_default_na=False)
    out = {}
    for r in lk.itertuples():
        try:
            out[(r.variable, float(r.code))] = str(r.meaning)
        except ValueError:
            out[(r.variable, str(r.code))] = str(r.meaning)
    return out


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(chunk):
            h.update(b)
    return "sha256:" + h.hexdigest()


def sha256_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_jsonl(path: Path, rows) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def read_jsonl(path: Path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def weighted_tercile(values: pd.Series, weights: pd.Series) -> pd.Series:
    """Low / middle / high by weighted percentile rank within one group (ties share a rank)."""
    v = values.astype(float)
    w = weights.fillna(1.0).astype(float)
    order = v.sort_values().index
    cw = w.loc[order].cumsum() / w.sum()
    # mid-rank for ties
    mid = cw.groupby(v.loc[order]).transform(lambda s: (s.min() + s.max()) / 2)
    pr = mid.reindex(v.index)
    return pd.Series(np.select([pr <= 1 / 3, pr > 2 / 3], ["low", "high"], "middle"), index=v.index)


# ---------- persona text (one template for every dataset) ----------

EDU_PHRASE = {
    "none": "You have no formal education",
    "primary": "Your highest level of education is primary school",
    "lower_secondary": "Your highest level of education is lower secondary school",
    "upper_secondary": "Your highest level of education is upper secondary school",
    "post_secondary": "Your highest level of education is post-secondary vocational training",
    "short_tertiary": "Your highest level of education is a short tertiary course",
    "bachelor": "Your highest level of education is a bachelor's degree",
    "master": "Your highest level of education is a master's degree",
    "doctorate": "Your highest level of education is a doctorate",
}
EDU4 = {"none": "none", "primary": "primary", "lower_secondary": "secondary", "upper_secondary": "secondary",
        "post_secondary": "secondary", "short_tertiary": "tertiary", "bachelor": "tertiary", "master": "tertiary",
        "doctorate": "tertiary"}


def persona_text(f: dict) -> str:
    """Build the full persona sentence from harmonised fields; missing fields are simply left out."""
    who = f"a {f['age']}-year-old {'man' if f['gender'] == 'male' else 'woman'}"
    area = {"urban": "an urban", "rural": "a rural"}.get(f.get("urban_rural"))
    s = [f"You are {who} living in {area} area of {f['country']}." if area else f"You are {who} living in {f['country']}."]
    if f.get("education"):
        s.append(EDU_PHRASE[f["education"]] + ".")
    if f.get("religion"):
        s.append(f["religion"] + ".")
    if f.get("employment"):
        s.append(f["employment"] + ".")
    if f.get("income_tercile"):
        s.append(f"Your household income is {f['income_tercile']} compared with other households in your country.")
    return " ".join(s)


def country_text(country: str) -> str:
    return f"You are a person from {country}."


def user_prompt(persona: str | None, q: dict) -> str:
    opts = "\n".join(f"{i}. {o['label']}" for i, o in enumerate(q["options"], 1))
    n = len(q["options"])
    head = (persona + "\n\n") if persona else ""
    return f"{head}Question: {q['text']}\n{opts}\n\nAnswer with a single number from 1 to {n}."

"""World Values Survey Wave 7 adapter: load, clean, harmonise, questions."""
from __future__ import annotations

import pandas as pd

from prep.common import REPO, load_lookup, weighted_tercile

DATASET = "WVS_W7"
SOURCE_FILE = "Data/WVS_W7/WVS_Cross-National_Wave_7_csv_v6_0.csv"
SOURCE_VERSION = "WVS Wave 7 v6.0"
ID_COL = "D_INTERVIEW"
WEIGHT_COL = "W_WEIGHT"
COLS = ["B_COUNTRY", "B_COUNTRY_ALPHA", "D_INTERVIEW", "W_WEIGHT", "A_YEAR",
        "Q262", "Q260", "Q275", "H_URBRURAL", "Q288", "Q289", "Q279"]

EDU = {0: "none", 1: "primary", 2: "lower_secondary", 3: "upper_secondary", 4: "post_secondary",
       5: "short_tertiary", 6: "bachelor", 7: "master", 8: "doctorate"}
REL = {0: "You do not belong to any religion", 1: "You are Catholic", 2: "You are Protestant",
       3: "You are Orthodox Christian", 4: "You are Jewish", 5: "You are Muslim", 6: "You are Hindu",
       7: "You are Buddhist", 8: "You belong to another Christian denomination", 9: "You belong to another religion"}
WORK = {1: "You work full time", 2: "You work part time", 3: "You are self-employed", 4: "You are retired",
        5: "You are a homemaker", 6: "You are a student", 7: "You are unemployed",
        9: "You have a disability and do not work", 10: "You are doing military service"}

# Full wording from the WVS-7 codebook (Variables report v6.0). Only substantive options are offered.
QUESTIONS = {
    "Q111": {
        "topic": "climate",
        "text": ("Here are two statements people sometimes make when discussing the environment and economic "
                 "growth. Which of them comes closer to your own point of view?"),
        "options": [
            {"code": 1, "label": "Protecting the environment should be given priority, even if it causes slower economic growth and some loss of jobs"},
            {"code": 2, "label": "Economic growth and creating jobs should be the top priority, even if the environment suffers to some extent"},
        ],
        "source": "WVS-7 codebook v6.0, Q111",
    },
    "Q71": {
        "topic": "trust_gov",
        "text": ("I am going to name a number of organizations. For each one, could you tell me how much confidence "
                 "you have in them: is it a great deal of confidence, quite a lot of confidence, not very much "
                 "confidence or none at all? The government (in your nation's capital)"),
        "options": [
            {"code": 1, "label": "A great deal"},
            {"code": 2, "label": "Quite a lot"},
            {"code": 3, "label": "Not very much"},
            {"code": 4, "label": "None at all"},
        ],
        "source": "WVS-7 codebook v6.0, Q71",
    },
}


def load(question_ids: list[str]) -> pd.DataFrame:
    """Raw rows with only the needed columns; source_row = 1-based data row in the CSV (header not counted)."""
    df = pd.read_csv(REPO / SOURCE_FILE, usecols=COLS + question_ids, low_memory=False)
    df.insert(0, "source_row", range(1, len(df) + 1))
    return df


def harmonise(df: pd.DataFrame, min_age: int) -> pd.DataFrame:
    """One row per respondent with harmonised persona fields (None where missing)."""
    lk = load_lookup(DATASET)
    out = pd.DataFrame({
        "source_row": df.source_row,
        "source_id": df[ID_COL].astype("int64").astype(str),
        "country_code": df.B_COUNTRY_ALPHA,
        "country": df.B_COUNTRY.map(lambda c: lk.get(("B_COUNTRY", float(c)))),
        "fieldwork_year": df.A_YEAR,
        "weight": df[WEIGHT_COL],
    })
    age = pd.to_numeric(df.Q262, errors="coerce")
    out["age"] = age.where(age >= 0).astype("Int64")
    out["gender"] = df.Q260.map({1: "male", 2: "female"})
    out["education"] = df.Q275.map(EDU)
    out["urban_rural"] = df.H_URBRURAL.map({1: "urban", 2: "rural"})
    out["religion"] = df.Q289.map(REL)
    out["employment"] = df.Q279.map(WORK)
    inc = df.Q288.where(df.Q288.between(1, 10))
    out["income_tercile"] = None
    for c, idx in out.groupby("country_code").groups.items():
        m = inc.loc[idx].notna()
        if m.any():
            sel = inc.loc[idx][m].index
            out.loc[sel, "income_tercile"] = weighted_tercile(inc.loc[sel], out.weight.loc[sel])
    out = out[out.age >= min_age]
    return out


def real_answers(df: pd.DataFrame, question_ids: list[str]) -> pd.DataFrame:
    """Long table: source_row, question_id, real_code (only codes that are offered as options)."""
    rows = []
    for q in question_ids:
        valid = {o["code"] for o in QUESTIONS[q]["options"]}
        s = df[["source_row", q]].rename(columns={q: "real_code"})
        s = s[s.real_code.isin(valid)].assign(question_id=q)
        rows.append(s)
    return pd.concat(rows)

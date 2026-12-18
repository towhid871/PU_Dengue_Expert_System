"""Single source of truth for the dataset schema, cleaning and validation.
Used by training, dataset import and prediction so all three agree."""
import re
import numpy as np
import pandas as pd

NUM_COLS = ["Age", "Platelet Count", "WBC", "Duration_of_Fever"]
BOOL_COLS = ["Fever", "Headache", "Muscle_Pain", "Rash", "Vomiting"]
CAT_COLS = ["Gender"]
FEATURES = NUM_COLS + BOOL_COLS + CAT_COLS           # model input order
TARGET = "Outcome"
MASTER_COLS = ["Gender", "Age", "Platelet Count", "WBC", "Location", "Fever", "Duration_of_Fever",
               "Headache", "Muscle_Pain", "Rash", "Vomiting", "Outcome", "Source"]
REQUIRED = FEATURES + [TARGET]
LIMITS = {"Age": (0, 120), "Platelet Count": (1000, 1_000_000), "WBC": (500, 100_000), "Duration_of_Fever": (0, 30)}

_k = lambda s: re.sub(r"[^a-z0-9]", "", str(s).lower())
ALIASES = {
    "Gender": ["gender", "sex"], "Age": ["age", "ageyears"],
    "Platelet Count": ["plateletcount", "platelet", "platelets", "plt", "pltcount"],
    "WBC": ["wbc", "wbccount", "whitebloodcell", "whitebloodcells", "tlc"],
    "Duration_of_Fever": ["durationoffever", "feverduration", "feverdays", "durationfever"],
    "Fever": ["fever"], "Headache": ["headache"], "Muscle_Pain": ["musclepain", "myalgia"],
    "Rash": ["rash", "skinrash"], "Vomiting": ["vomiting", "vomit"],
    "Outcome": ["outcome", "result", "diagnosis", "label", "target", "dengue"],
    "Location": ["location", "area", "district", "upazila"], "Id": ["id", "patientid"],
}
_ALIAS_LOOKUP = {a: canon for canon, al in ALIASES.items() for a in al}
_TRUE = {"true", "1", "yes", "y", "t", "present"}
_FALSE = {"false", "0", "no", "n", "f", "absent", "none"}
_POS = {"positive", "pos", "1", "yes", "dengue", "true", "p"}
_NEG = {"negative", "neg", "0", "no", "nondengue", "notdengue", "false", "n"}


class SchemaError(ValueError):
    pass


def _token(v):
    if isinstance(v, (bool, np.bool_)): return "true" if v else "false"
    if isinstance(v, (int, float, np.integer, np.floating)) and not pd.isna(v) and float(v) == int(v):
        return str(int(v))
    return _k(v)


def map_columns(df):
    """Rename columns to canonical names; raise SchemaError listing anything required but missing."""
    ren = {}
    for c in df.columns:
        canon = _ALIAS_LOOKUP.get(_k(c))
        if canon and canon not in ren.values(): ren[c] = canon
    df = df.rename(columns=ren)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise SchemaError("Missing required column(s): " + ", ".join(missing))
    return df


def clean_frame(raw, source="upload"):
    """Validate + normalise. Returns (clean_df[MASTER_COLS], errors[(row_no, reason)]).
    Row numbers match the spreadsheet (header = row 1)."""
    df = map_columns(raw.copy())
    rows, errors = [], []
    for i, r in df.iterrows():
        n, bad = int(i) + 2, []
        rec = {}
        g = _token(r["Gender"])
        rec["Gender"] = "Male" if g in ("male", "m") else "Female" if g in ("female", "f") else None
        if rec["Gender"] is None: bad.append(f"Gender '{r['Gender']}' not Male/Female")
        for c in NUM_COLS:
            try:
                v = float(str(r[c]).replace(",", "").strip())
                lo, hi = LIMITS[c]
                if not (lo <= v <= hi): raise ValueError
                rec[c] = int(round(v))
            except ValueError:
                bad.append(f"{c} '{r[c]}' invalid (allowed {LIMITS[c][0]}-{LIMITS[c][1]})")
        for c in BOOL_COLS:
            t = _token(r[c])
            if t in _TRUE: rec[c] = 1
            elif t in _FALSE: rec[c] = 0
            else: bad.append(f"{c} '{r[c]}' not Yes/No")
        o = _token(r["Outcome"])
        rec["Outcome"] = "Positive" if o in _POS else "Negative" if o in _NEG else None
        if rec["Outcome"] is None: bad.append(f"Outcome '{r['Outcome']}' not Positive/Negative")
        if not bad:
            if rec["Fever"] == 0 and rec["Duration_of_Fever"] > 0: bad.append("Fever is No but fever duration > 0")
            if rec["Fever"] == 1 and rec["Duration_of_Fever"] == 0: bad.append("Fever is Yes but fever duration is 0")
        if bad:
            errors.append((n, "; ".join(bad)))
            continue
        loc = r["Location"] if "Location" in df.columns and not pd.isna(r.get("Location")) else "Unknown"
        rec["Location"], rec["Source"] = str(loc).strip() or "Unknown", source
        rows.append(rec)
    return pd.DataFrame(rows, columns=MASTER_COLS), errors


def feature_key(df):
    """Hashable per-row key of the clinical features (used for duplicate detection)."""
    return df[FEATURES].astype(str).agg("|".join, axis=1)


# ---------------------------------------------------------------- upload template / format guide (shown in the UI)
COLUMN_GUIDE = [
    dict(name="Gender", required=True, meaning="Patient sex", allowed="Male / Female", example="Male"),
    dict(name="Age", required=True, meaning="Age in years", allowed="0 - 120", example="28"),
    dict(name="Platelet Count", required=True, meaning="Platelets per µL (not in thousands)", allowed="1,000 - 1,000,000", example="85000"),
    dict(name="WBC", required=True, meaning="White blood cells per µL", allowed="500 - 100,000", example="4200"),
    dict(name="Fever", required=True, meaning="Fever present?", allowed="Yes / No (TRUE/FALSE, 1/0)", example="Yes"),
    dict(name="Duration_of_Fever", required=True, meaning="Days of fever (0 if no fever)", allowed="0 - 30", example="4"),
    dict(name="Headache", required=True, meaning="Headache present?", allowed="Yes / No", example="Yes"),
    dict(name="Muscle_Pain", required=True, meaning="Muscle pain present?", allowed="Yes / No", example="Yes"),
    dict(name="Rash", required=True, meaning="Skin rash present?", allowed="Yes / No", example="No"),
    dict(name="Vomiting", required=True, meaning="Vomiting present?", allowed="Yes / No", example="No"),
    dict(name="Outcome", required=True, meaning="Laboratory-CONFIRMED dengue result (NS1 / IgM / PCR), not a guess", allowed="Positive / Negative", example="Positive"),
    dict(name="Location", required=False, meaning="Area / district (optional, not used by the models)", allowed="Any text", example="Dhaka"),
]
TEMPLATE_COLUMNS = ["Gender", "Age", "Platelet Count", "WBC", "Fever", "Duration_of_Fever", "Headache",
                    "Muscle_Pain", "Rash", "Vomiting", "Location", "Outcome"]
TEMPLATE_ROWS = [
    ["Male", 28, 62000, 3200, "Yes", 5, "Yes", "Yes", "Yes", "Yes", "Dhaka", "Positive"],
    ["Female", 35, 95000, 4100, "Yes", 4, "Yes", "Yes", "No", "No", "Narayanganj", "Positive"],
    ["Male", 45, 285000, 10500, "No", 0, "No", "No", "No", "No", "Dhaka", "Negative"],
    ["Female", 22, 230000, 9200, "Yes", 3, "Yes", "No", "No", "No", "Gazipur", "Negative"],
]

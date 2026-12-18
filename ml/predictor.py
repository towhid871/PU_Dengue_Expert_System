"""Serves predictions from the ACTIVE models. Models are loaded once and re-loaded automatically
only when a new version is promoted (registry.json changes) - no retraining per request."""
import json, threading
import joblib, numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score
from . import paths
from .schema import FEATURES, NUM_COLS

_lock = threading.Lock()
_state = dict(mtime=None, registry=None, bundles={})


class ModelsNotReady(RuntimeError):
    pass


def _reload_if_needed():
    reg_path = paths.ACTIVE_DIR / "registry.json"
    try:
        mt = reg_path.stat().st_mtime_ns
    except FileNotFoundError:
        if _state["registry"] is None:
            raise ModelsNotReady("No trained models found. Run:  python ml/train.py")
        return                                           # swap in progress: keep serving the loaded models
    if mt == _state["mtime"]:
        return
    with _lock:
        try:
            reg = json.loads(reg_path.read_text())
            bundles = {n: joblib.load(paths.ACTIVE_DIR / m["file"]) for n, m in reg["models"].items()}
        except Exception:
            if _state["registry"] is None: raise
            return
        _state.update(mtime=mt, registry=reg, bundles=bundles)


def registry():
    _reload_if_needed()
    return _state["registry"]


def available_models():
    return list(registry()["models"].keys())


def risk_level(p, bands):
    return "Low" if p < bands["low_below"] else ("High" if p >= bands["high_from"] else "Moderate")


def clinical_warnings(d, label, p):
    w, plt_, wbc = [], d["Platelet Count"], d["WBC"]
    if plt_ < 50000: w.append("Platelet count below 50,000/µL: significant thrombocytopenia. Close monitoring / admission assessment advised.")
    elif plt_ < 100000: w.append("Platelet count below 100,000/µL: consistent with dengue-associated thrombocytopenia; repeat CBC and monitor.")
    if wbc < 4000: w.append("Leukopenia (WBC < 4,000/µL) is a common early dengue finding.")
    if d["Vomiting"] and plt_ < 100000: w.append("Vomiting with low platelets: possible warning sign. Assess hydration, abdominal pain, bleeding and haematocrit.")
    if d["Rash"] and d["Fever"]: w.append("Fever with rash: consider the critical phase (days 3-7) and monitor for plasma leakage.")
    if label == "Negative":
        w.append("A negative model result does NOT rule out dengue. Confirm with NS1 / IgM / PCR if clinical suspicion persists, especially in the first 5 days.")
    if label == "Positive":
        w.append("Confirm with NS1 antigen / dengue serology and follow national dengue management guidelines.")
    return w


def _frame(d):
    return pd.DataFrame([{k: d[k] for k in FEATURES}])[FEATURES]


LAB_SPLIT = dict(platelet=200000, wbc=8000)     # where the training data switches from mostly-negative to mostly-positive


def predict(d, model=None):
    """d: dict of FEATURES. Returns the chosen model's result, every model's probability and a confidence flag."""
    reg = registry()
    bundles = _state["bundles"]
    model = model if model in bundles else reg["recommended"]
    X = _frame(d)
    allm = {}
    for n, b in bundles.items():
        p = float(b["model"].predict_proba(X)[0, 1])
        allm[n] = dict(probability=p, label="Positive" if p >= b["threshold"] else "Negative",
                       risk=risk_level(p, b["risk_bands"]))
    main = allm[model]
    base = [v for n, v in allm.items() if n != "Ensemble"]              # judge agreement on the individual models
    disagree = len({v["label"] for v in base}) > 1 or (max(v["probability"] for v in base) - min(v["probability"] for v in base)) >= 0.30
    low_plt, low_wbc = d["Platelet Count"] < LAB_SPLIT["platelet"], d["WBC"] < LAB_SPLIT["wbc"]
    lab_conflict = low_plt != low_wbc
    uncertain = disagree or lab_conflict
    notes = []
    if disagree:
        notes.append("The models disagree on this patient. Treat the estimate as uncertain and rely on clinical judgement and laboratory confirmation.")
    if lab_conflict:
        notes.append("Platelet count and WBC point in opposite directions (one looks dengue-like, the other does not). "
                     "This combination is rare in the training data, so the estimate is less reliable.")
    if not d["Fever"]:
        notes.append("No fever entered. The models are built for patients with acute fever; dengue is unlikely without fever, so interpret the estimate with caution.")
    notes += clinical_warnings(d, main["label"], main["probability"])
    for c, (lo, hi) in reg["num_ranges"].items():
        if d[c] < lo or d[c] > hi:
            notes.append(f"{c} = {d[c]:g} is outside the training range ({lo:g}-{hi:g}); the estimate may be less reliable.")
    notes.append("Decision-support tool only: it does not replace clinical judgement or laboratory confirmation.")
    p = main["probability"]
    summary = (f"The {model} model estimates a {p:.1%} probability of dengue infection ({main['risk']} risk). "
               f"Key inputs: platelets {d['Platelet Count']:,.0f}/µL, WBC {d['WBC']:,.0f}/µL, "
               f"fever {'for %d day(s)' % d['Duration_of_Fever'] if d['Fever'] else 'absent'}.")
    if uncertain:
        summary += " Confidence is LOW (models disagree or lab values conflict): review this case manually."
    return dict(model_name=model, probability=p, label=main["label"], risk=main["risk"], summary=summary,
                warnings=notes, trained_at=reg["trained_at"], version=reg["version"], all_models=allm,
                consensus="disagree" if uncertain else "agree", uncertain=bool(uncertain))


_ref_cache = {}
ATTR = [("Age", ["Age"]), ("Platelet count", ["Platelet Count"]), ("WBC count", ["WBC"]), ("Fever", ["Fever", "Duration_of_Fever"]),
        ("Headache", ["Headache"]), ("Muscle pain", ["Muscle_Pain"]), ("Skin rash", ["Rash"]), ("Vomiting", ["Vomiting"])]


def reference_profile():
    """A typical NON-dengue profile (median age / platelet / WBC of negatives, no fever, no symptoms)."""
    ver = registry()["version"]
    if ver not in _ref_cache:
        from . import dataset
        m = dataset.load_master(); neg = m[m.Outcome == "Negative"]
        _ref_cache.clear()
        _ref_cache[ver] = {"Age": int(neg.Age.median()), "Platelet Count": float(neg["Platelet Count"].median()),
                           "WBC": float(neg.WBC.median()), "Fever": 0, "Duration_of_Fever": 0,
                           "Headache": 0, "Muscle_Pain": 0, "Rash": 0, "Vomiting": 0}
    return _ref_cache[ver]


def explain(d, model=None):
    """Exact Shapley attribution of this model's probability, relative to a typical non-dengue profile.
    Contributions (in probability points) add up to  p(patient) - p(reference).  Gender is held fixed."""
    from math import factorial
    registry(); bundles = _state["bundles"]
    model = model if model in bundles else registry()["recommended"]
    ref = dict(reference_profile(), Gender=d["Gender"]); n = len(ATTR)
    rows = []
    for mask in range(1 << n):
        r = dict(d)
        for i, (_, cols) in enumerate(ATTR):
            if not (mask >> i) & 1:
                for c in cols: r[c] = ref[c]
        rows.append(r)
    probs = bundles[model]["model"].predict_proba(pd.DataFrame(rows)[FEATURES])[:, 1]
    full = (1 << n) - 1
    phi = [0.0] * n
    for i in range(n):
        for mask in range(1 << n):
            if (mask >> i) & 1: continue
            k = bin(mask).count("1")
            w = factorial(k) * factorial(n - k - 1) / factorial(n)
            phi[i] += w * (probs[mask | (1 << i)] - probs[mask])
    def show(name):
        if name == "Age": return f"{d['Age']} years"
        if name == "Platelet count": return f"{d['Platelet Count']:,.0f}/µL"
        if name == "WBC count": return f"{d['WBC']:,.0f}/µL"
        if name == "Fever": return f"Yes, {d['Duration_of_Fever']} day(s)" if d["Fever"] else "No"
        key = {"Headache": "Headache", "Muscle pain": "Muscle_Pain", "Skin rash": "Rash", "Vomiting": "Vomiting"}[name]
        return "Yes" if d[key] else "No"
    items = sorted(({"feature": nm, "value": show(nm), "delta": float(phi[i])} for i, (nm, _) in enumerate(ATTR)),
                   key=lambda x: -abs(x["delta"]))
    return dict(model=model, prob=float(probs[full]), base=float(probs[0]), items=items,
                reference={k: ref[k] for k in ("Age", "Platelet Count", "WBC")})


def evaluate_frame(df):
    """External validation: score a labelled, cleaned dataframe with every active model."""
    registry(); out = {}
    y = (df["Outcome"] == "Positive").astype(int).values
    X = df[FEATURES]
    for n, b in _state["bundles"].items():
        p = b["model"].predict_proba(X)[:, 1]
        pred = (p >= b["threshold"]).astype(int)
        tp = int(((pred == 1) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
        fp = int(((pred == 1) & (y == 0)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
        out[n] = dict(sensitivity=tp / (tp + fn) if tp + fn else None, specificity=tn / (tn + fp) if tn + fp else None,
                      accuracy=(tp + tn) / len(y), false_negatives=fn,
                      auc=float(roc_auc_score(y, p)) if len(set(y)) == 2 else None)
    return out

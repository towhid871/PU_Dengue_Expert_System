"""Train ALL models, evaluate, calibrate, quality-gate and promote them atomically.

Run manually:   python ml/train.py
The web app runs the same script in the background when an admin clicks "Update Learning".
Models are written to a staging folder first and only swapped in if every check passes,
so a failed/aborted training never breaks the models currently used for predictions.
"""
import sys, json, shutil, datetime as dt, traceback, os, time, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np, pandas as pd, joblib
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
                             roc_auc_score, brier_score_loss, confusion_matrix)
from sklearn.model_selection import StratifiedKFold, StratifiedGroupKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml import paths, dataset
from ml.ensemble import SoftVoteEnsemble
from ml.schema import NUM_COLS, BOOL_COLS, CAT_COLS, FEATURES, LIMITS

try:
    from xgboost import XGBClassifier
except ImportError:
    XGBClassifier = None

SEED = 42
TARGET_SENSITIVITY = 0.95
MIN_ROWS, MIN_PER_CLASS = 100, 20
GATE_SENSITIVITY, GATE_AUC = 0.85, 0.80
RISK_BANDS = dict(low_below=0.30, high_from=0.70)
MODEL_INFO = {
    "RandomForest": "Ensemble of 400 decision trees - robust, handles non-linear patterns.",
    "LogisticRegression": "Linear model - simple, fast and easily explainable.",
    "XGBoost": "Gradient boosting - each tree corrects the previous one's errors.",
    "Ensemble": "Average of all models - most stable; flags cases where models disagree.",
}


# ---------------------------------------------------------------- status file (shared with the web app)
STALE_SECONDS = 90          # a running job that has not updated its heartbeat for this long is considered dead
_status_lock = threading.Lock()


def read_status():
    for _ in range(5):                                   # the file can be mid-replace on Windows: retry briefly
        try: return json.loads(paths.STATUS_FILE.read_text())
        except FileNotFoundError: break
        except Exception: time.sleep(0.05)
    return dict(state="idle", stage="", progress=0, message="")


def set_status(**kw):
    paths.MODELS_DIR.mkdir(exist_ok=True)
    with _status_lock:
        cur = read_status(); cur.update(kw); cur["updated_at"] = time.time()
        tmp = str(paths.STATUS_FILE) + ".tmp"
        Path(tmp).write_text(json.dumps(cur))
        for i in range(40):                              # Windows refuses os.replace while another process reads the file
            try: os.replace(tmp, paths.STATUS_FILE); return
            except PermissionError: time.sleep(0.05)
        os.replace(tmp, paths.STATUS_FILE)


def effective_status():
    """Status as the web app should show it: a 'running' job whose heartbeat stopped is reported as failed."""
    st = read_status()
    if st.get("state") == "running":
        ts = st.get("updated_at")
        if ts is None:
            try: ts = dt.datetime.fromisoformat(st["started_at"]).timestamp()
            except Exception: ts = 0
        if time.time() - ts > STALE_SECONDS:
            st.update(state="failed", stage="Stopped",
                      message="Training stopped unexpectedly (the process was closed or crashed). Previous models are still active. "
                              "Check models/train.log, or run  py ml/train.py  in a terminal to see the error.")
            set_status(state=st["state"], stage=st["stage"], message=st["message"])
    return st


# ---------------------------------------------------------------- modelling helpers
def make_models(trees=400):
    def pre():
        return ColumnTransformer([("num", StandardScaler(), NUM_COLS),
                                  ("cat", OneHotEncoder(handle_unknown="ignore"), CAT_COLS)],
                                 remainder="passthrough")
    base = {
        "RandomForest": RandomForestClassifier(n_estimators=trees, min_samples_leaf=3, class_weight="balanced",
                                               random_state=SEED, n_jobs=-1),
        "LogisticRegression": LogisticRegression(max_iter=5000, class_weight="balanced"),
    }
    if XGBClassifier is not None:
        base["XGBoost"] = XGBClassifier(n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.9,
                                        eval_metric="logloss", random_state=SEED)
    return {k: Pipeline([("pre", pre()), ("clf", m)]) for k, m in base.items()}


def calibrated(pipe, method):
    return CalibratedClassifierCV(clone(pipe), method=method, cv=5)


def metrics_at(y, p, thr):
    pred = (p >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return dict(accuracy=accuracy_score(y, pred), precision=precision_score(y, pred, zero_division=0),
                recall_sensitivity=recall_score(y, pred), specificity=tn / (tn + fp) if tn + fp else 0,
                f1=f1_score(y, pred), roc_auc=roc_auc_score(y, p), brier=brier_score_loss(y, p),
                false_negatives=int(fn), false_positives=int(fp), n=int(len(y)))


def pick_threshold(y, p, target=TARGET_SENSITIVITY):
    best = 0.05
    for t in np.arange(0.05, 0.95, 0.01):
        if recall_score(y, (p >= t).astype(int)) >= target: best = float(t)
    return round(min(best, 0.50), 2)


def load_training_frame(csv_path):
    df = pd.read_csv(csv_path)
    df = df.drop_duplicates(subset=FEATURES + ["Outcome"]).dropna(subset=FEATURES + ["Outcome"])
    y = (df["Outcome"] == "Positive").astype(int)
    return df[FEATURES].copy(), y, df["Location"].fillna("Unknown")


# ---------------------------------------------------------------- main training routine
def train_all(csv_path=None, promote=True):
    csv_path = csv_path or paths.MASTER_CSV
    dataset.ensure_master()
    version = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    staging = paths.MODELS_DIR / f"_staging_{version}"
    set_status(state="running", stage="Preparing data", progress=3, message="", version=version, pid=os.getpid(),
               started_at=dt.datetime.now().isoformat(timespec="seconds"), finished_at=None)
    stop_beat = threading.Event()
    def _beat():
        while not stop_beat.wait(5): set_status()      # heartbeat: proves the job is alive
    threading.Thread(target=_beat, daemon=True).start()
    try:
        X, y, loc = load_training_frame(csv_path)
        if len(X) < MIN_ROWS or y.sum() < MIN_PER_CLASS or (len(y) - y.sum()) < MIN_PER_CLASS:
            raise ValueError(f"Not enough data to train safely (need >= {MIN_ROWS} rows and >= {MIN_PER_CLASS} per class; "
                             f"got {len(X)} rows, {int(y.sum())} positive).")
        models = make_models()                      # final models (full size)
        eval_models = make_models(trees=150)        # lighter copies used for the many cross-validation fits
        n_steps = len(models) * 3 + 1
        done = 0
        def tick(stage):
            nonlocal done
            done += 1
            set_status(stage=stage, progress=int(5 + 85 * done / n_steps))

        Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, stratify=y, random_state=SEED)
        skf = StratifiedKFold(5, shuffle=True, random_state=SEED)
        n_groups = loc.nunique()
        report, test_probs, oofs, grps = {}, {}, {}, {}
        for name, pipe in eval_models.items():
            method = "sigmoid" if name == "LogisticRegression" else "isotonic"
            cal = calibrated(pipe, method)
            set_status(stage=f"{name}: cross-validation")
            oof = cross_val_predict(cal, Xtr, ytr, cv=skf, method="predict_proba")[:, 1]; tick(f"{name}: cross-validation")
            oofs[name] = oof
            thr = pick_threshold(ytr, oof)
            loc_metrics = None
            if n_groups >= 5:
                set_status(stage=f"{name}: location-held-out validation")
                grp = list(StratifiedGroupKFold(5, shuffle=True, random_state=SEED).split(X, y, groups=loc))
                grps[name] = cross_val_predict(cal, X, y, cv=grp, method="predict_proba")[:, 1]
                loc_metrics = metrics_at(y, grps[name], thr)
            tick(f"{name}: location-held-out validation")
            fitted = calibrated(pipe, method).fit(Xtr, ytr)
            pte = fitted.predict_proba(Xte)[:, 1]; test_probs[name] = pte; tick(f"{name}: hold-out test")
            report[name] = dict(threshold=thr, cross_validation=metrics_at(ytr, oof, thr),
                                location_held_out=loc_metrics, test_holdout=metrics_at(yte, pte, thr))

        # Ensemble = soft vote (average) of all base models, evaluated on the same folds
        names = list(report)
        e_oof = np.mean([oofs[n] for n in names], axis=0)
        e_thr = pick_threshold(ytr, e_oof)
        e_loc = metrics_at(y, np.mean([grps[n] for n in names], axis=0), e_thr) if len(grps) == len(names) else None
        test_probs["Ensemble"] = np.mean([test_probs[n] for n in names], axis=0)
        report["Ensemble"] = dict(threshold=e_thr, cross_validation=metrics_at(ytr, e_oof, e_thr), location_held_out=e_loc,
                                  test_holdout=metrics_at(yte, test_probs["Ensemble"], e_thr))

        # selection: must reach the sensitivity target, then lowest Brier (best calibration).
        # Within 5% of the best Brier we prefer the more stable model: Ensemble > Logistic Regression > Random Forest > XGBoost
        ok = {k: v for k, v in report.items() if v["cross_validation"]["recall_sensitivity"] >= TARGET_SENSITIVITY - 0.01}
        pool = ok or report
        top = min(v["cross_validation"]["brier"] for v in pool.values())
        best = next(n for n in ("Ensemble", "LogisticRegression", "RandomForest", "XGBoost")
                    if n in pool and pool[n]["cross_validation"]["brier"] <= 1.05 * top)
        b = report[best]
        if b["cross_validation"]["recall_sensitivity"] < GATE_SENSITIVITY or b["test_holdout"]["roc_auc"] < GATE_AUC:
            raise ValueError("Quality gate failed: the new models are not accurate enough "
                             f"(sensitivity {b['cross_validation']['recall_sensitivity']:.2f}, AUC {b['test_holdout']['roc_auc']:.2f}). "
                             "Previous models were kept.")

        set_status(stage="Fitting final models on all data", progress=92)
        staging.mkdir(parents=True)
        trained_at = dt.datetime.now().isoformat(timespec="seconds")
        finals = {}
        for name, pipe in models.items():
            method = "sigmoid" if name == "LogisticRegression" else "isotonic"
            final = finals[name] = calibrated(pipe, method).fit(X, y)
            joblib.dump(dict(model=final, model_name=name, features=FEATURES, threshold=report[name]["threshold"],
                             risk_bands=RISK_BANDS, trained_at=trained_at), staging / f"{name}.joblib")
        joblib.dump(dict(model=SoftVoteEnsemble(finals.values()), model_name="Ensemble", features=FEATURES,
                         threshold=report["Ensemble"]["threshold"], risk_bands=RISK_BANDS, trained_at=trained_at), staging / "Ensemble.joblib")
        registry = dict(version=version, trained_at=trained_at, recommended=best, risk_bands=RISK_BANDS,
                        dataset=dict(rows=int(len(X)), positives=int(y.sum()), hash=dataset.master_hash()),
                        num_ranges={c: [float(X[c].min()), float(X[c].max())] for c in NUM_COLS},
                        models={n: dict(file=f"{n}.joblib", info=MODEL_INFO[n], **report[n]) for n in report})
        (staging / "registry.json").write_text(json.dumps(registry, indent=2, default=float))
        _calibration_plot(staging / "calibration.png", yte, test_probs)

        if promote:
            set_status(stage="Activating new models", progress=97)
            _promote(staging, version)
        set_status(state="success", stage="Done", progress=100, finished_at=dt.datetime.now().isoformat(timespec="seconds"),
                   message=f"Trained {len(report)} models on {len(X)} records. Recommended: {best}.", version=version)
        return registry
    except Exception as e:
        shutil.rmtree(staging, ignore_errors=True)
        set_status(state="failed", stage="Failed", finished_at=dt.datetime.now().isoformat(timespec="seconds"),
                   message=str(e))
        paths.MODELS_DIR.mkdir(exist_ok=True)
        paths.LOG_FILE.write_text(traceback.format_exc())
        raise
    finally:
        stop_beat.set()


def _promote(staging, version):
    """Atomically replace models/active with the staging folder, archiving the previous version."""
    paths.ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    if paths.ACTIVE_DIR.exists():
        try: old = json.loads((paths.ACTIVE_DIR / "registry.json").read_text())["version"]
        except Exception: old = "unknown-" + dt.datetime.now().strftime("%H%M%S")
        shutil.move(str(paths.ACTIVE_DIR), str(paths.ARCHIVE_DIR / old))
    shutil.move(str(staging), str(paths.ACTIVE_DIR))
    for old in sorted(paths.ARCHIVE_DIR.iterdir())[:-10]:      # keep last 10 versions
        shutil.rmtree(old, ignore_errors=True)


def rollback():
    """Restore the most recent archived version as the active models."""
    versions = sorted(p for p in paths.ARCHIVE_DIR.iterdir() if p.is_dir()) if paths.ARCHIVE_DIR.exists() else []
    if not versions: raise ValueError("No previous version available to roll back to.")
    prev = versions[-1]
    cur = json.loads((paths.ACTIVE_DIR / "registry.json").read_text())["version"]
    tmp = paths.MODELS_DIR / f"_swap_{cur}"
    shutil.move(str(paths.ACTIVE_DIR), str(tmp))
    shutil.move(str(prev), str(paths.ACTIVE_DIR))
    shutil.move(str(tmp), str(paths.ARCHIVE_DIR / cur))
    return json.loads((paths.ACTIVE_DIR / "registry.json").read_text())["version"]


def _calibration_plot(path, yte, probs):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    plt.figure(figsize=(5, 4.5)); plt.plot([0, 1], [0, 1], "--", c="gray", label="Perfect")
    for n, p in probs.items():
        fr, mp = calibration_curve(yte, p, n_bins=6, strategy="quantile"); plt.plot(mp, fr, "o-", label=n)
    plt.xlabel("Predicted probability"); plt.ylabel("Observed fraction positive"); plt.legend(fontsize=8)
    plt.title("Calibration (hold-out)"); plt.tight_layout(); plt.savefig(path, dpi=110); plt.close()


if __name__ == "__main__":
    reg = train_all()
    print(f"Recommended: {reg['recommended']}")
    for n, m in reg["models"].items():
        t = m["test_holdout"]
        print(f"{n:20s} AUC={t['roc_auc']:.3f} sens={t['recall_sensitivity']:.3f} spec={t['specificity']:.3f} "
              f"brier={t['brier']:.4f} thr={m['threshold']}")

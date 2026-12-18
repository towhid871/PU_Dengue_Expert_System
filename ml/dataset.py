"""Dataset management: master dataset, validation of uploads, de-duplication, merge, reset."""
import hashlib, os, io
import pandas as pd
from . import paths
from .schema import clean_frame, feature_key, MASTER_COLS, SchemaError


def _atomic_csv(df, path):
    tmp = str(path) + ".tmp"
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)


def ensure_master(force=False):
    """Create master dataset from the original base dataset (normalised) if missing."""
    if paths.MASTER_CSV.exists() and not force:
        return
    raw = pd.read_csv(paths.BASE_CSV)
    clean, errs = clean_frame(raw, source="base")
    clean = clean.drop_duplicates(subset=[c for c in clean.columns if c not in ("Source", "Location")])
    _atomic_csv(clean, paths.MASTER_CSV)


def load_master():
    ensure_master()
    return pd.read_csv(paths.MASTER_CSV)


def master_hash():
    ensure_master()
    return hashlib.sha256(paths.MASTER_CSV.read_bytes()).hexdigest()[:16]


def master_stats():
    df = load_master()
    return dict(rows=len(df), positives=int((df.Outcome == "Positive").sum()),
                negatives=int((df.Outcome == "Negative").sum()),
                from_uploads=int((df.Source != "base").sum()), hash=master_hash())


def read_upload(file_bytes, filename):
    name = filename.lower()
    if name.endswith(".csv"):
        for enc in ("utf-8-sig", "latin-1"):
            try: return pd.read_csv(io.BytesIO(file_bytes), encoding=enc)
            except UnicodeDecodeError: continue
        raise SchemaError("Could not read the CSV file encoding.")
    if name.endswith(".xlsx"):
        try: return pd.read_excel(io.BytesIO(file_bytes), engine="openpyxl")
        except ImportError: raise SchemaError("Excel support needs 'openpyxl' (pip install openpyxl).")
    raise SchemaError("Unsupported file type. Upload a .csv or .xlsx file.")


def analyse_upload(raw):
    """Validate an uploaded frame against the current master dataset.
    Returns dict(new_df, errors, counts...) - nothing is written."""
    clean, errors = clean_frame(raw, source="upload")
    master = load_master()
    mkeys = dict(zip(feature_key(master), master.Outcome))
    seen, keep, dup_master, dup_internal, conflicts = {}, [], 0, 0, []
    for idx, (k, out) in enumerate(zip(feature_key(clean), clean.Outcome)):
        if k in mkeys:
            if mkeys[k] == out: dup_master += 1
            else: conflicts.append(f"row with same clinical values already in dataset with opposite outcome")
            continue
        if k in seen:
            if seen[k] == out: dup_internal += 1
            else: conflicts.append("conflicting outcomes for identical clinical values inside the upload")
            continue
        seen[k] = out; keep.append(idx)
    new_df = clean.iloc[keep].reset_index(drop=True)
    return dict(new_df=new_df, clean_df=clean, errors=errors, total=len(raw), valid=len(clean),
                invalid=len(errors), dup_master=dup_master, dup_internal=dup_internal,
                conflicts=len(conflicts), new=len(new_df),
                new_pos=int((new_df.Outcome == "Positive").sum()))


def merge_rows(new_df, source):
    """Append validated rows to the master dataset (re-checks duplicates against the CURRENT master)."""
    master = load_master()
    mkeys = set(feature_key(master))
    fresh = new_df[~feature_key(new_df).isin(mkeys)].copy()
    fresh["Source"] = source
    out = pd.concat([master, fresh[MASTER_COLS]], ignore_index=True)
    _atomic_csv(out, paths.MASTER_CSV)
    return len(fresh)


def reset_master():
    ensure_master(force=True)

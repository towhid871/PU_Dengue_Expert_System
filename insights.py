"""Pure-python analytics used by the web app (no database access, easy to test):
platelet trend alerts, live accuracy statistics, district surveillance aggregation, district list."""
import math
from collections import defaultdict
from datetime import timedelta

# ---------------------------------------------------------------- Bangladesh districts (64) by division
DIVISIONS = {
    "Dhaka": ["Dhaka", "Faridpur", "Gazipur", "Gopalganj", "Kishoreganj", "Madaripur", "Manikganj", "Munshiganj",
              "Narayanganj", "Narsingdi", "Rajbari", "Shariatpur", "Tangail"],
    "Chattogram": ["Bandarban", "Brahmanbaria", "Chandpur", "Chattogram", "Cumilla", "Cox's Bazar", "Feni", "Khagrachhari",
                   "Lakshmipur", "Noakhali", "Rangamati"],
    "Rajshahi": ["Bogura", "Chapainawabganj", "Joypurhat", "Naogaon", "Natore", "Pabna", "Rajshahi", "Sirajganj"],
    "Khulna": ["Bagerhat", "Chuadanga", "Jashore", "Jhenaidah", "Khulna", "Kushtia", "Magura", "Meherpur", "Narail", "Satkhira"],
    "Barishal": ["Barguna", "Barishal", "Bhola", "Jhalokati", "Patuakhali", "Pirojpur"],
    "Sylhet": ["Habiganj", "Moulvibazar", "Sunamganj", "Sylhet"],
    "Rangpur": ["Dinajpur", "Gaibandha", "Kurigram", "Lalmonirhat", "Nilphamari", "Panchagarh", "Rangpur", "Thakurgaon"],
    "Mymensingh": ["Jamalpur", "Mymensingh", "Netrokona", "Sherpur"],
}
DISTRICTS = sorted(d for ds in DIVISIONS.values() for d in ds)
DIVISION_OF = {d: div for div, ds in DIVISIONS.items() for d in ds}
assert len(DISTRICTS) == 64

# ---------------------------------------------------------------- platelet / WBC trend alerts (adjust with a clinical advisor)
ALERT_CFG = dict(low=100_000, critical=50_000, drop_pct=30, window_h=72, wbc_low=4_000)


def _span(hours):
    return f"{hours * 60:.0f} min" if hours < 1 else (f"{hours:.0f} h" if hours < 48 else f"{hours / 24:.1f} days")


def trend_alerts(visits, cfg=ALERT_CFG):
    """visits: list of dicts {t: datetime (UTC), plt: float, wbc: float} sorted oldest -> newest.
    Returns a list of {level: critical|warning|info, text} for the newest visit."""
    out = []
    if not visits: return out
    last = visits[-1]
    if last["plt"] < cfg["critical"]:
        out.append(dict(level="critical", text=f"Platelet count {last['plt']:,.0f}/µL is below {cfg['critical']:,}/µL: critical thrombocytopenia. Urgent clinical assessment advised."))
    elif last["plt"] < cfg["low"]:
        out.append(dict(level="warning", text=f"Platelet count {last['plt']:,.0f}/µL is below {cfg['low']:,}/µL: monitor closely and repeat CBC."))
    if len(visits) >= 2:
        prev = visits[-2]
        hrs = (last["t"] - prev["t"]).total_seconds() / 3600
        if prev["plt"] > 0 and 0 < hrs <= cfg["window_h"]:
            drop = (prev["plt"] - last["plt"]) / prev["plt"] * 100
            if drop >= cfg["drop_pct"]:
                out.append(dict(level="critical" if last["plt"] < cfg["low"] else "warning",
                                text=f"Rapid platelet fall: -{drop:.0f}% in {_span(hrs)} ({prev['plt']:,.0f} to {last['plt']:,.0f}/µL). Possible progression towards the critical phase."))
            elif last["plt"] >= prev["plt"] * 1.3 and last["plt"] >= cfg["low"]:
                out.append(dict(level="info", text=f"Platelet count is recovering (+{(last['plt'] / prev['plt'] - 1) * 100:.0f}% since the previous visit)."))
    if last["wbc"] < cfg["wbc_low"]:
        out.append(dict(level="info", text=f"WBC {last['wbc']:,.0f}/µL: leukopenia, a common dengue finding."))
    return out


# ---------------------------------------------------------------- live accuracy
def wilson(k, n, z=1.96):
    """95% Wilson confidence interval for a proportion k/n -> (low, high) in percent."""
    if n == 0: return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0, c - h) * 100, 1), round(min(1, c + h) * 100, 1))


def _confusion(pairs):
    tp = sum(1 for p, c in pairs if p == "Positive" and c == "Positive")
    tn = sum(1 for p, c in pairs if p == "Negative" and c == "Negative")
    fp = sum(1 for p, c in pairs if p == "Positive" and c == "Negative")
    fn = sum(1 for p, c in pairs if p == "Negative" and c == "Positive")
    n = tp + tn + fp + fn
    pc = lambda k, d: round(k / d * 100, 1) if d else None
    return dict(n=n, tp=tp, tn=tn, fp=fp, fn=fn, sensitivity=pc(tp, tp + fn), specificity=pc(tn, tn + fp),
                accuracy=pc(tp + tn, n), ppv=pc(tp, tp + fp), npv=pc(tn, tn + fn),
                sens_ci=wilson(tp, tp + fn), spec_ci=wilson(tn, tn + fp))


def accuracy_stats(rows):
    """rows: dicts {label, uncertain, confirmed, others(dict model->{label})} for predictions WITH a confirmed outcome."""
    rows = [r for r in rows if r.get("confirmed") in ("Positive", "Negative")]
    overall = _confusion([(r["label"], r["confirmed"]) for r in rows])
    per_model = {}
    names = sorted({m for r in rows for m in (r.get("others") or {})})
    for m in names:
        pairs = [(r["others"][m]["label"], r["confirmed"]) for r in rows if m in (r.get("others") or {})]
        per_model[m] = _confusion(pairs)
    unc = [r for r in rows if r.get("uncertain")]
    return dict(overall=overall, per_model=per_model,
                uncertain=dict(n=len(unc), correct=sum(1 for r in unc if r["label"] == r["confirmed"])))


# ---------------------------------------------------------------- district surveillance
def district_summary(rows, now, days=30):
    """rows: dicts {district, label, risk, confirmed, t} (anonymous aggregates, no patient data)."""
    since = now - timedelta(days=days)
    rows = [r for r in rows if r["t"] >= since]
    by_d = defaultdict(lambda: dict(total=0, pos=0, high=0, conf_pos=0, recent=0, prev=0))
    unknown = 0
    for r in rows:
        d = r.get("district")
        if not d or d not in DIVISION_OF:
            unknown += 1; continue
        x = by_d[d]
        x["total"] += 1; x["pos"] += r["label"] == "Positive"; x["high"] += r["risk"] == "High"
        x["conf_pos"] += r.get("confirmed") == "Positive"
        age = (now - r["t"]).days
        if age < 7: x["recent"] += 1
        elif age < 14: x["prev"] += 1
    districts = []
    for d, x in by_d.items():
        share = x["pos"] / x["total"] * 100
        hotspot = x["total"] >= 5 and share >= 60 and x["recent"] >= x["prev"]
        districts.append(dict(district=d, division=DIVISION_OF[d], pos_pct=round(share, 1), hotspot=hotspot, **x))
    districts.sort(key=lambda z: (-z["pos"], -z["total"], z["district"]))
    divs = defaultdict(lambda: dict(total=0, pos=0, districts=0))
    for z in districts:
        v = divs[z["division"]]; v["total"] += z["total"]; v["pos"] += z["pos"]; v["districts"] += 1
    divisions = [dict(division=k, pos_pct=round(v["pos"] / v["total"] * 100, 1), **v) for k, v in divs.items()]
    divisions.sort(key=lambda z: -z["pos"])
    return dict(total=len(rows), pos=sum(r["label"] == "Positive" for r in rows), unknown=unknown,
                districts=districts, divisions=divisions, n_districts=len(districts))


def weekly_trend(rows, now, weeks=12):
    """-> [(label, positives, negatives)] oldest first, last `weeks` weeks (all districts)."""
    out = []
    for i in range(weeks - 1, -1, -1):
        end = now - timedelta(days=7 * i); start = end - timedelta(days=7)
        w = [r for r in rows if start < r["t"] <= end]
        out.append((f"{start.day} {start:%b}", sum(r["label"] == "Positive" for r in w), sum(r["label"] == "Negative" for r in w)))
    return out

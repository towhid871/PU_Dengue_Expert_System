"""Helpers: local time, patient IDs, server-side SVG charts, filter/sort/pagination utilities."""
import math
from datetime import datetime, timezone, timedelta, date
from markupsafe import Markup

BDT = timezone(timedelta(hours=6))                                    # Bangladesh Standard Time (no DST)
# one distinct letter per month (J = January as requested)
MONTH_LETTERS = {1: "J", 2: "F", 3: "M", 4: "A", 5: "Y", 6: "U", 7: "L", 8: "G", 9: "S", 10: "O", 11: "N", 12: "D"}


def strip_dr(name):
    """Display name without a leading 'Dr.' so templates can add exactly one."""
    import re
    return re.sub(r"^\s*dr\.?\s+", "", name or "", flags=re.I).strip()


def now_local():
    return datetime.now(BDT)


def to_local(dtm):
    if dtm is None: return None
    return dtm.replace(tzinfo=timezone.utc).astimezone(BDT)


def fmt_dt(dtm, fmt="%d %b %Y, %I:%M %p"):
    return to_local(dtm).strftime(fmt) if dtm else "-"


def format_patient_code(serial, when):
    """letter + monthly serial (min 2 digits) + YY + MM + DD  ->  J20260101 = Jan, serial 20, 2026-01-01"""
    return f"{MONTH_LETTERS[when.month]}{serial:02d}{when:%y%m%d}"


def next_patient_code(db, PatientCounter, when=None):
    from sqlalchemy.exc import IntegrityError
    when = when or now_local()
    ym = when.strftime("%y%m")
    for _ in range(5):
        row = db.session.get(PatientCounter, ym, with_for_update=True)
        if row is None:
            try:
                row = PatientCounter(ym=ym, last_serial=0)
                db.session.add(row); db.session.flush()
            except IntegrityError:
                db.session.rollback(); continue
        row.last_serial += 1
        db.session.flush()
        return format_patient_code(row.last_serial, when)
    raise RuntimeError("Could not allocate a patient ID, please retry.")


# ---------------------------------------------------------------- filter helpers
def parse_date(s):
    try: return datetime.strptime(s, "%Y-%m-%d").date()
    except (TypeError, ValueError): return None


def parse_num(s, cast=float):
    try: return cast(s)
    except (TypeError, ValueError): return None


def local_day_to_utc(d, end=False):
    """Local (BDT) calendar day -> naive UTC datetime bounds."""
    base = datetime(d.year, d.month, d.day, tzinfo=BDT) + (timedelta(days=1) if end else timedelta())
    return base.astimezone(timezone.utc).replace(tzinfo=None)


def sort_clause(columns, key, direction, default):
    col = columns.get(key) or columns[default]
    return col.asc() if direction == "asc" else col.desc()


# ---------------------------------------------------------------- SVG charts (no JS library needed)
RISK_COLOR = {"Low": "#10b981", "Moderate": "#f59e0b", "High": "#ef4444"}


def gauge_svg(pct, color):
    pct = max(0.0, min(100.0, pct)); r, cx, cy = 90, 110, 110
    ang = math.pi * max(pct, 0.4) / 100
    x, y = cx - r * math.cos(ang), cy - r * math.sin(ang)
    ticks = ""
    for t in (30, 70):
        a = math.pi * t / 100
        ticks += (f'<line x1="{cx - 78 * math.cos(a):.1f}" y1="{cy - 78 * math.sin(a):.1f}" '
                  f'x2="{cx - 102 * math.cos(a):.1f}" y2="{cy - 102 * math.sin(a):.1f}" stroke="var(--muted)" stroke-width="2" opacity=".6"/>')
    return Markup(
        f'<svg viewBox="0 0 220 135" class="gauge" role="img" aria-label="Probability {pct:.1f}%">'
        f'<path d="M 20 110 A 90 90 0 0 1 200 110" fill="none" stroke="var(--track)" stroke-width="18" stroke-linecap="round"/>'
        f'<path d="M 20 110 A 90 90 0 0 1 {x:.1f} {y:.1f}" fill="none" stroke="{color}" stroke-width="18" stroke-linecap="round"/>'
        f'{ticks}<text x="110" y="100" text-anchor="middle" class="gauge-num">{pct:.1f}%</text>'
        f'<text x="20" y="130" text-anchor="middle" class="gauge-lbl">0</text><text x="200" y="130" text-anchor="middle" class="gauge-lbl">100</text></svg>')


def donut_svg(items, center_text="", size=160):
    """items: [(label, value, color)]"""
    total = sum(v for _, v, _ in items)
    segs, cum = "", 0.0
    for _, v, c in items:
        if total and v:
            p = v / total * 100
            segs += (f'<circle cx="21" cy="21" r="15.9155" fill="none" stroke="{c}" stroke-width="5" '
                     f'stroke-dasharray="{p:.3f} {100 - p:.3f}" stroke-dashoffset="{25 - cum:.3f}"/>')
            cum += p
    return Markup(f'<svg viewBox="0 0 42 42" width="{size}" height="{size}" class="donut">'
                  f'<circle cx="21" cy="21" r="15.9155" fill="none" stroke="var(--track)" stroke-width="5"/>{segs}'
                  f'<text x="21" y="22.5" text-anchor="middle" class="donut-num">{center_text}</text></svg>')


def bars_svg(days, w=640, h=190):
    """days: [(label, positives, negatives)] -> stacked bar chart"""
    pad_l, pad_b, pad_t = 28, 24, 10
    top = max([p + n for _, p, n in days] + [4])
    top = int(math.ceil(top / 4) * 4)
    bw = (w - pad_l) / max(len(days), 1)
    out = ""
    for i in range(5):
        v = top * i / 4; y = h - pad_b - (h - pad_b - pad_t) * i / 4
        out += (f'<line x1="{pad_l}" x2="{w}" y1="{y:.1f}" y2="{y:.1f}" stroke="var(--border)"/>'
                f'<text x="{pad_l - 6}" y="{y + 4:.1f}" text-anchor="end" class="ax">{v:g}</text>')
    for i, (lbl, p, n) in enumerate(days):
        x = pad_l + i * bw + bw * 0.2; bwid = bw * 0.6
        hp = (h - pad_b - pad_t) * p / top; hn = (h - pad_b - pad_t) * n / top
        yb = h - pad_b
        if n: out += f'<rect x="{x:.1f}" y="{yb - hn:.1f}" width="{bwid:.1f}" height="{hn:.1f}" rx="3" fill="#10b981"><title>{lbl}: {n} negative</title></rect>'
        if p: out += f'<rect x="{x:.1f}" y="{yb - hn - hp:.1f}" width="{bwid:.1f}" height="{hp:.1f}" rx="3" fill="#ef4444"><title>{lbl}: {p} positive</title></rect>'
        if i % 2 == 0 or len(days) <= 8:
            out += f'<text x="{x + bwid / 2:.1f}" y="{h - 7}" text-anchor="middle" class="ax">{lbl}</text>'
    return Markup(f'<svg viewBox="0 0 {w} {h}" class="chart" preserveAspectRatio="xMidYMid meet">{out}</svg>')


def line_svg(points, w=640, h=200):
    """points: [(label, value 0-100)]"""
    pad_l, pad_b, pad_t, pad_r = 34, 28, 12, 14
    n = len(points)
    def X(i): return pad_l + (w - pad_l - pad_r) * (i / (n - 1) if n > 1 else 0.5)
    def Y(v): return h - pad_b - (h - pad_b - pad_t) * v / 100
    out = ""
    for v in (0, 25, 50, 75, 100):
        out += (f'<line x1="{pad_l}" x2="{w - pad_r}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--border)"/>'
                f'<text x="{pad_l - 6}" y="{Y(v) + 4:.1f}" text-anchor="end" class="ax">{v}</text>')
    for lo, hi, c in ((0, 30, "#10b981"), (30, 70, "#f59e0b"), (70, 100, "#ef4444")):
        out += f'<rect x="{pad_l}" y="{Y(hi):.1f}" width="{w - pad_l - pad_r}" height="{Y(lo) - Y(hi):.1f}" fill="{c}" opacity=".06"/>'
    pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, (_, v) in enumerate(points))
    if n > 1:
        out += (f'<polygon points="{X(0):.1f},{Y(0):.1f} {pts} {X(n - 1):.1f},{Y(0):.1f}" fill="#6366f1" opacity=".10"/>'
                f'<polyline points="{pts}" fill="none" stroke="#6366f1" stroke-width="2.5" stroke-linejoin="round"/>')
    for i, (lbl, v) in enumerate(points):
        out += f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="4.5" fill="#6366f1" stroke="var(--card)" stroke-width="2"><title>{lbl}: {v}%</title></circle>'
        if n <= 8 or i % math.ceil(n / 8) == 0:
            out += f'<text x="{X(i):.1f}" y="{h - 8}" text-anchor="middle" class="ax">{lbl}</text>'
    return Markup(f'<svg viewBox="0 0 {w} {h}" class="chart" preserveAspectRatio="xMidYMid meet">{out}</svg>')


def series_svg(points, refs=(), w=640, h=200, unit_k=True):
    """Generic value-over-time chart. points: [(label, value)]; refs: [(value, label, color)] dashed reference lines."""
    pad_l, pad_b, pad_t, pad_r = 44, 28, 12, 14
    n = len(points)
    top = max([v for _, v in points] + [r[0] for r in refs] + [1]) * 1.12
    def X(i): return pad_l + (w - pad_l - pad_r) * (i / (n - 1) if n > 1 else 0.5)
    def Y(v): return h - pad_b - (h - pad_b - pad_t) * v / top
    fmt = (lambda v: f"{v / 1000:g}k") if unit_k else (lambda v: f"{v:g}")
    out = ""
    for i in range(5):
        v = top * i / 4
        out += (f'<line x1="{pad_l}" x2="{w - pad_r}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--border)"/>'
                f'<text x="{pad_l - 6}" y="{Y(v) + 4:.1f}" text-anchor="end" class="ax">{fmt(v)}</text>')
    for val, lbl, col in refs:
        out += (f'<line x1="{pad_l}" x2="{w - pad_r}" y1="{Y(val):.1f}" y2="{Y(val):.1f}" stroke="{col}" stroke-width="1.5" stroke-dasharray="5 4"/>'
                f'<text x="{w - pad_r}" y="{Y(val) - 4:.1f}" text-anchor="end" class="ax" fill="{col}">{lbl}</text>')
    pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, (_, v) in enumerate(points))
    if n > 1: out += f'<polyline points="{pts}" fill="none" stroke="#6366f1" stroke-width="2.5" stroke-linejoin="round"/>'
    for i, (lbl, v) in enumerate(points):
        out += f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="4.5" fill="#6366f1" stroke="var(--card)" stroke-width="2"><title>{lbl}: {v:,.0f}</title></circle>'
        if n <= 8 or i % math.ceil(n / 8) == 0:
            out += f'<text x="{X(i):.1f}" y="{h - 8}" text-anchor="middle" class="ax">{lbl}</text>'
    return Markup(f'<svg viewBox="0 0 {w} {h}" class="chart" preserveAspectRatio="xMidYMid meet">{out}</svg>')

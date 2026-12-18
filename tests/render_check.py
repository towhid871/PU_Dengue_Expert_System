"""Renders every template with fake data (no database needed) to catch template errors."""
import sys, json
from pathlib import Path
from types import SimpleNamespace as NS
from datetime import datetime
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flask import Flask, render_template
import utils
from ml import predictor, dataset, paths
import insights
from ml.schema import COLUMN_GUIDE, TEMPLATE_COLUMNS, TEMPLATE_ROWS

app = Flask(__name__, template_folder=str(paths.ROOT / "templates"), static_folder=str(paths.ROOT / "static"))
app.config["SECRET_KEY"] = "x"
import os
LANG = os.environ.get("TEST_LANG", "en")
for ep, rule in [("dashboard", "/"), ("predict", "/predict"), ("result", "/result/<int:pid>"), ("history", "/history"),
                 ("history_export", "/history/export"), ("patients", "/patients"), ("patient", "/patients/<int:pid>"),
                 ("datasets", "/datasets"), ("dataset_template", "/datasets/template.<ext>"), ("dataset_upload", "/datasets/upload"), ("dataset_preview", "/datasets/<int:uid>"),
                 ("dataset_merge", "/datasets/<int:uid>/merge"), ("dataset_discard", "/datasets/<int:uid>/discard"),
                 ("login", "/login"), ("accuracy", "/accuracy"), ("accuracy_export", "/accuracy/export.csv"), ("accuracy_stage", "/accuracy/stage"), ("surveillance", "/surveillance"), ("report", "/result/<int:pid>/report"), ("confirm_outcome", "/result/<int:pid>/confirm"), ("set_lang", "/lang/<code>"), ("api_explain", "/api/explain/<int:pid>"), ("api_whatif", "/api/whatif/<int:pid>"), ("register", "/register"), ("logout", "/logout")]:
    app.add_url_rule(rule, ep, lambda **k: "", methods=["GET", "POST"])
app.jinja_env.filters["dt"] = utils.fmt_dt
app.jinja_env.filters["strip_dr"] = utils.strip_dr
SYMPTOMS = [("fever", "Fever"), ("headache", "Headache"), ("muscle_pain", "Muscle pain"), ("rash", "Skin rash"), ("vomiting", "Vomiting")]
app.jinja_env.globals.update(gauge_svg=utils.gauge_svg, donut_svg=utils.donut_svg, bars_svg=utils.bars_svg, line_svg=utils.line_svg,
                             RISK_COLOR=utils.RISK_COLOR, SYMPTOMS=SYMPTOMS, csrf_token=lambda: "tok", series_svg=utils.series_svg, DIVISIONS=insights.DIVISIONS, lang=LANG,
                             ALL_MODELS=["Ensemble", "RandomForest", "LogisticRegression", "XGBoost"], APP_NAME="PU Dengue Expert System", UNIVERSITY="Presidency University")
user = NS(full_name="Dr. Test", is_admin=1, is_authenticated=True)
app.jinja_env.globals["current_user"] = user

class Pg:
    def __init__(s, items, page=5, per_page=10, total=95):
        s.items, s.page, s.per_page, s.total = items, page, per_page, total
        s.pages = (total + per_page - 1) // per_page; s.has_prev, s.has_next = page > 1, page < s.pages
        s.prev_num, s.next_num = page - 1, page + 1
    def iter_pages(s, **k): return [1, None, 4, 5, 6, None, 10]

pat = NS(id=1, code="J20260101", name="Rahim Uddin", gender="Male", created_at=datetime.utcnow(), prediction_count=2,
         last_age=30, last_probability=.93, last_risk="High", last_label="Positive", last_visit_at=datetime.utcnow())
d = dict(Gender="Male", Age=30, **{"Platelet Count": 62000}, WBC=3200, Fever=1, Duration_of_Fever=5, Headache=1, Muscle_Pain=1, Rash=1, Vomiting=1)
res = predictor.predict(d, "RandomForest")
pred = NS(id=5, patient=pat, patient_id=1, age=30, platelet=62000., wbc=3200., duration_fever=5, fever=1, headache=1, muscle_pain=1, rash=1, vomiting=1,
          probability=res["probability"], label=res["label"], risk=res["risk"], summary=res["summary"], warnings_l=res["warnings"],
          others_d=res["all_models"], uncertain=1, district="Dhaka", confirmed_outcome="Positive", confirmed_method="NS1", confirmed_at=datetime.utcnow(), model_name="RandomForest", model_version="v1", created_at=datetime.utcnow())
reg = predictor.registry(); stats = dataset.master_stats()
learn = dict(reg=reg, stats=stats, status=dict(state="idle"), pending=True, delta=40, archives=[dict(version="v0", rows=1018, recommended="RandomForest")])
cards = []
for n in ["Ensemble", "RandomForest", "LogisticRegression", "XGBoost"]:
    m = reg["models"].get(n)
    cards.append(dict(name=n, available=bool(m), info=(m or {}).get("info", "n/a"), test=(m or {}).get("test_holdout"), cv=None, threshold=(m or {}).get("threshold"), recommended=reg["recommended"] == n))
days = [(f"{i} Nov", i % 3, i % 2) for i in range(1, 15)]
up = NS(id=3, filename="x.csv", rows_total=50, rows_valid=45, rows_invalid=5, rows_duplicate=3, rows_new=42, rows_added=0, status="staged",
        errors=[dict(row=4, reason="Age invalid")], validation=predictor.evaluate_frame(dataset.load_master().head(40)), uploaded_at=datetime.utcnow(),
        doctor=NS(full_name="X"))
chips = [dict(label="Risk", value="High", rest={})]
cases = {
 "dashboard.html": dict(plt_alerts=[dict(patient=pat, alerts=[dict(level="critical", text="Platelet count 45,000/µL is below 50,000/µL: critical thrombocytopenia. Urgent clinical assessment advised.")])], acc=dict(n=12, accuracy=91.7, sensitivity=90.0, fn=1, pending=3), total=10, pos=6, neg=4, risk=dict(Low=2, Moderate=2, High=6), days=days, pos_pct=60.0, neg_pct=40.0, patients=7, recent=[pred], alerts=[pred], cards=cards, active="RandomForest", learn=learn),
 "predict.html": dict(f={}, models=["RandomForest", "LogisticRegression"], active="RandomForest", picker=[dict(code="J20260101", name="Rahim", gender="Male", age=30)]),
 "result.html": dict(p=pred, alerts=[dict(level="warning", text="Rapid platelet fall: -33% in 24 h (180,000 to 120,000/µL). Possible progression towards the critical phase.")]),
 "history.html": dict(pg=Pg([pred] * 10), sort="date", dir="desc", chips=chips, models=["RandomForest"], adv_active=True),
 "patients.html": dict(pg=Pg([pat] * 10), sort="last", dir="desc", chips=chips, adv_active=False),
 "patient.html": dict(alerts=[dict(level="info", text="WBC 3,200/µL: leukopenia, a common dengue finding.")], plt_points=[("1 Dec",150000),("2 Dec",90000)], pat=pat, trend=[("1 Nov", 20.0), ("5 Nov", 80.0), ("9 Nov", 93.0)], pg=Pg([pred] * 3, page=1, total=3)),
 "datasets.html": dict(pg=Pg([up], page=1, total=1), learn=learn, guide=COLUMN_GUIDE, example_cols=TEMPLATE_COLUMNS, example_rows=TEMPLATE_ROWS),
 "dataset_preview.html": dict(up=up, sample=[dict(Gender="Male", Age=30)], learn=learn),
 "accuracy.html": dict(stats=insights.accuracy_stats([dict(label="Positive", uncertain=0, confirmed="Positive", others={"RandomForest": {"label": "Positive"}}), dict(label="Negative", uncertain=1, confirmed="Positive", others={"RandomForest": {"label": "Negative"}})]), total=10, confirmed=2, pending=8, missed=[pred], pg=Pg([pred], page=1, total=1)),
 "surveillance.html": dict(s=insights.district_summary([dict(district="Dhaka", label="Positive", risk="High", confirmed="Positive", t=datetime.utcnow()) for _ in range(6)], datetime.utcnow(), 30), weekly=insights.weekly_trend([], datetime.utcnow(), 12), days=30),
 "report.html": dict(p=pred, alerts=[dict(level="critical", text="Platelet 45,000")]),
 "login.html": {}, "register.html": {}, "error.html": dict(code=404, title="Not found", message=""),
}
with app.test_request_context("/history?q=rahim&risk=High&page=2&sort=prob&dir=asc"):
    for t, ctx in cases.items():
        html = render_template(t, **ctx)
        assert "Traceback" not in html and "UndefinedError" not in html
        print("OK", t, len(html))
    h = render_template("history.html", **cases["history.html"])
    for needle in ("Showing 41–50 of 95 records", "pg-btn active", "J20260101", "Patient ID", "Export CSV"):
        assert needle in h, needle
    dsh = render_template("dashboard.html", **cases["dashboard.html"])
    for needle in ("Dr. Dashboard", "Total patients", "Positive predictions", "60.0%", "Negative predictions", "Model selection", "Update Learning (+40)", "Not installed"):
        assert needle in dsh, needle
assert "Hello, Dr. Test" in dsh and "Dr. Dr." not in dsh
with app.test_request_context("/"):
    r = render_template("result.html", **cases["result.html"])
    assert "Uncertain" in r and "Low confidence" in r and "Ensemble" in r
print("all templates OK")

import csv, io, json, subprocess, sys
from datetime import datetime, timedelta
from urllib.parse import urlparse
from functools import wraps
import pandas as pd
from flask import (session, Flask, render_template, request, redirect, url_for, flash, abort, jsonify,
                   send_from_directory, Response)
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import or_, func
from werkzeug.security import generate_password_hash, check_password_hash

import insights, i18n, utils
from config import Config
from models import db, Doctor, Patient, PatientCounter, Prediction, DatasetUpload, migrate
from ml import predictor, dataset, paths
from ml import train as trainer
from ml.schema import SchemaError, COLUMN_GUIDE, TEMPLATE_COLUMNS, TEMPLATE_ROWS, clean_frame, feature_key

login_manager, csrf = LoginManager(), CSRFProtect()
login_manager.login_view = "login"
ALL_MODELS = ["Ensemble", "RandomForest", "LogisticRegression", "XGBoost"]
SYMPTOMS = [("fever", "Fever"), ("headache", "Headache"), ("muscle_pain", "Muscle pain"), ("rash", "Skin rash"), ("vomiting", "Vomiting")]


@login_manager.user_loader
def load_user(uid): return db.session.get(Doctor, int(uid))


def admin_required(f):
    @wraps(f)
    def w(*a, **k):
        if not current_user.is_authenticated: return login_manager.unauthorized()
        if not current_user.is_admin: abort(403)
        return f(*a, **k)
    return w


# ---------------------------------------------------------------- form parsing
def parse_form(f):
    errors, d = [], {}
    def num(key, lo, hi, cast, label):
        try:
            v = cast(f.get(key, "").strip())
            if not lo <= v <= hi: raise ValueError
            d[key] = v
        except ValueError:
            errors.append(f"{label} must be a number between {lo:g} and {hi:g}.")
    num("Age", 0, 120, int, "Age")
    num("Platelet Count", 1000, 1_000_000, float, "Platelet count (/µL)")
    num("WBC", 500, 100_000, float, "WBC count (/µL)")
    d["Gender"] = f.get("Gender") if f.get("Gender") in ("Male", "Female") else None
    if not d["Gender"]: errors.append("Select gender.")
    for k in ("Fever", "Headache", "Muscle_Pain", "Rash", "Vomiting"):
        d[k] = 1 if f.get(k) == "on" else 0
    num("Duration_of_Fever", 0, 30, int, "Fever duration (days)")
    if d["Fever"] == 0 and d.get("Duration_of_Fever", 0) != 0: errors.append("Fever is unchecked but fever duration is not 0.")
    if d["Fever"] == 1 and d.get("Duration_of_Fever", 1) == 0: errors.append("Fever is checked, so duration must be at least 1 day.")
    return d, errors


# ---------------------------------------------------------------- list helpers (filters / sort / pagination)
def per_page_arg():
    return request.args.get("per_page", 10, type=int) if request.args.get("per_page", type=int) in (10, 25, 50) else 10


def make_chips(labels):
    out = []
    for k, label in labels.items():
        v = request.args.get(k)
        if v:
            rest = {a: b for a, b in request.args.items() if a not in (k, "page")}
            out.append(dict(label=label, value=v, rest=rest))
    return out


HIST_SORT = {"date": Prediction.created_at, "patient": Patient.name, "pid": Patient.code, "age": Prediction.age,
             "gender": Patient.gender, "platelet": Prediction.platelet, "wbc": Prediction.wbc,
             "prob": Prediction.probability, "risk": Prediction.risk, "confirmed": Prediction.confirmed_outcome, "district": Prediction.district, "result": Prediction.label, "model": Prediction.model_name}
HIST_LABELS = {"q": "Search", "result": "Result", "risk": "Risk", "model": "Model", "gender": "Gender",
               "uncertain": "Confidence", "confirmed": "Confirmed", "district": "District", "date_from": "From", "date_to": "To", "age_min": "Age ≥", "age_max": "Age ≤", "prob_min": "Probability ≥ %",
               "prob_max": "Probability ≤ %", "plt_min": "Platelet ≥", "plt_max": "Platelet ≤", "wbc_min": "WBC ≥", "wbc_max": "WBC ≤",
               **{k: v for k, v in SYMPTOMS}}
PAT_SORT = {"pid": Patient.code, "name": Patient.name, "gender": Patient.gender, "age": Patient.last_age,
            "visits": Patient.prediction_count, "prob": Patient.last_probability, "risk": Patient.last_risk,
            "last": Patient.last_visit_at, "registered": Patient.created_at}
PAT_LABELS = {"q": "Search", "gender": "Gender", "risk": "Latest risk", "result": "Latest result", "date_from": "Registered from",
              "date_to": "Registered to", "visits_min": "Visits ≥", "age_min": "Age ≥", "age_max": "Age ≤",
              "prob_min": "Probability ≥ %", "prob_max": "Probability ≤ %"}


def apply_ranges(q, a, spec):
    for key, col, cast, scale in spec:
        lo, hi = utils.parse_num(a.get(key + "_min"), cast), utils.parse_num(a.get(key + "_max"), cast)
        if lo is not None: q = q.filter(col >= lo * scale)
        if hi is not None: q = q.filter(col <= hi * scale)
    return q


def history_query(a):
    q = (Prediction.query.filter(Prediction.doctor_id == current_user.id)
         .join(Patient, Prediction.patient_id == Patient.id))
    kw = a.get("q", "").strip()
    if kw:
        like = f"%{kw}%"
        q = q.filter(or_(Patient.name.ilike(like), Patient.code.ilike(like)))
    for field, col in (("result", Prediction.label), ("risk", Prediction.risk), ("model", Prediction.model_name), ("gender", Patient.gender)):
        if a.get(field): q = q.filter(col == a[field])
    if a.get("uncertain") == "1": q = q.filter(Prediction.uncertain == 1)
    c = a.get("confirmed")
    if c == "pending": q = q.filter(Prediction.confirmed_outcome.is_(None))
    elif c in ("Positive", "Negative"): q = q.filter(Prediction.confirmed_outcome == c)
    if a.get("district"): q = q.filter(Prediction.district == a["district"])
    d1, d2 = utils.parse_date(a.get("date_from")), utils.parse_date(a.get("date_to"))
    if d1: q = q.filter(Prediction.created_at >= utils.local_day_to_utc(d1))
    if d2: q = q.filter(Prediction.created_at < utils.local_day_to_utc(d2, end=True))
    q = apply_ranges(q, a, [("age", Prediction.age, int, 1), ("prob", Prediction.probability, float, 0.01),
                            ("plt", Prediction.platelet, float, 1), ("wbc", Prediction.wbc, float, 1)])
    for key, _ in SYMPTOMS:
        if a.get(key) in ("0", "1"): q = q.filter(getattr(Prediction, key) == int(a[key]))
    return q


def patients_query(a):
    q = Patient.query.filter(Patient.doctor_id == current_user.id)
    kw = a.get("q", "").strip()
    if kw:
        like = f"%{kw}%"
        q = q.filter(or_(Patient.name.ilike(like), Patient.code.ilike(like)))
    for field, col in (("gender", Patient.gender), ("risk", Patient.last_risk), ("result", Patient.last_label)):
        if a.get(field): q = q.filter(col == a[field])
    d1, d2 = utils.parse_date(a.get("date_from")), utils.parse_date(a.get("date_to"))
    if d1: q = q.filter(Patient.created_at >= utils.local_day_to_utc(d1))
    if d2: q = q.filter(Patient.created_at < utils.local_day_to_utc(d2, end=True))
    v = utils.parse_num(a.get("visits_min"), int)
    if v is not None: q = q.filter(Patient.prediction_count >= v)
    return apply_ranges(q, a, [("age", Patient.last_age, int, 1), ("prob", Patient.last_probability, float, 0.01)])


# ---------------------------------------------------------------- learning / training helpers
def current_status():
    return trainer.effective_status()


def launch_training():
    if current_status().get("state") == "running": return False
    trainer.set_status(state="running", stage="Starting", progress=1, message="",
                       started_at=datetime.now().isoformat(timespec="seconds"), finished_at=None)
    paths.MODELS_DIR.mkdir(exist_ok=True)
    log = open(paths.LOG_FILE, "ab")
    subprocess.Popen([sys.executable, str(paths.ROOT / "ml" / "train.py")], cwd=str(paths.ROOT), stdout=log, stderr=log)
    return True


def learning_info():
    reg, stats = predictor.registry(), dataset.master_stats()
    return dict(reg=reg, stats=stats, status=current_status(),
                pending=stats["hash"] != reg["dataset"]["hash"], delta=stats["rows"] - reg["dataset"]["rows"],
                archives=_archive_versions())


def _archive_versions():
    out = []
    if paths.ARCHIVE_DIR.exists():
        for p in sorted(paths.ARCHIVE_DIR.iterdir(), reverse=True)[:5]:
            try:
                r = json.loads((p / "registry.json").read_text())
                out.append(dict(version=r["version"], trained_at=r["trained_at"], rows=r["dataset"]["rows"], recommended=r["recommended"]))
            except Exception: continue
    return out


def active_model():
    avail, reg = predictor.available_models(), predictor.registry()
    return current_user.preferred_model if current_user.preferred_model in avail else reg["recommended"]


def patient_visits(patient_id, upto=None):
    """Platelet / WBC history of one patient, oldest first."""
    q = Prediction.query.filter(Prediction.patient_id == patient_id)
    if upto is not None: q = q.filter(Prediction.created_at <= upto)
    rows = q.order_by(Prediction.created_at.asc()).with_entities(Prediction.created_at, Prediction.platelet, Prediction.wbc).all()
    return [dict(t=t, plt=p, wbc=w) for t, p, w in rows if p is not None and w is not None]


def confirmed_frame(doctor_id):
    """Laboratory-confirmed cases in the Dataset-Manager upload format (Outcome = the confirmed result, not the prediction)."""
    yn = lambda v: "Yes" if v else "No"
    rows = Prediction.query.filter(Prediction.doctor_id == doctor_id, Prediction.confirmed_outcome.is_not(None)).all()
    data = [[r.patient.gender, r.age, int(r.platelet), int(r.wbc), yn(r.fever), r.duration_fever, yn(r.headache), yn(r.muscle_pain),
             yn(r.rash), yn(r.vomiting), r.district or "Unknown", r.confirmed_outcome]
            for r in rows if r.platelet is not None and r.wbc is not None and r.age is not None]
    return pd.DataFrame(data, columns=TEMPLATE_COLUMNS)


def stage_dataframe(raw, filename, check_sample=True):
    """Validate a dataframe exactly like an uploaded file and stage it for review. Returns the DatasetUpload id."""
    if raw.empty: raise SchemaError("The file has no rows.")
    a = dataset.analyse_upload(raw)
    if check_sample:
        sample_keys = set(feature_key(clean_frame(pd.DataFrame(TEMPLATE_ROWS, columns=TEMPLATE_COLUMNS))[0]))
        if a["valid"] and set(feature_key(a["clean_df"])) <= sample_keys:
            raise SchemaError("This file only contains the sample rows of the template. Replace them with real patient data first.")
    validation = {}
    if a["new"] >= 10:
        try: validation = predictor.evaluate_frame(a["new_df"])
        except Exception: validation = {}
    up = DatasetUpload(doctor_id=current_user.id, filename=filename[:200], rows_total=a["total"], rows_valid=a["valid"],
                       rows_invalid=a["invalid"], rows_duplicate=a["dup_master"] + a["dup_internal"] + a["conflicts"],
                       rows_new=a["new"], errors_json=json.dumps([dict(row=r, reason=m) for r, m in a["errors"][:50]]),
                       validation_json=json.dumps(validation))
    db.session.add(up); db.session.flush()
    a["new_df"].to_csv(paths.UPLOAD_DIR / f"{up.id}.csv", index=False)
    db.session.commit()
    return up.id


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app); login_manager.init_app(app); csrf.init_app(app)
    with app.app_context(): migrate()
    paths.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dataset.ensure_master()

    app.jinja_env.filters["dt"] = utils.fmt_dt
    app.jinja_env.filters["strip_dr"] = utils.strip_dr
    app.jinja_env.globals.update(gauge_svg=utils.gauge_svg, donut_svg=utils.donut_svg, bars_svg=utils.bars_svg,
                                 line_svg=utils.line_svg, series_svg=utils.series_svg, DIVISIONS=insights.DIVISIONS, RISK_COLOR=utils.RISK_COLOR, SYMPTOMS=SYMPTOMS, ALL_MODELS=ALL_MODELS)

    @app.context_processor
    def inject(): return dict(APP_NAME=Config.APP_NAME, UNIVERSITY=Config.UNIVERSITY, lang=session.get("lang", "en"))

    @app.after_request
    def translate(resp): return i18n.translate_response(resp, session.get("lang", "en"))

    @app.route("/lang/<code>")
    def set_lang(code):
        if code in ("en", "bn"): session["lang"] = code
        ref, target = request.referrer, url_for("dashboard")
        if ref and urlparse(ref).netloc == request.host: target = ref
        return redirect(target)

    for code, title in ((403, "Access denied"), (404, "Page not found"), (413, "File too large (max 10 MB)")):
        app.register_error_handler(code, lambda e, c=code, t=title: (render_template("error.html", code=c, title=t, message=""), c))
    @app.errorhandler(predictor.ModelsNotReady)
    def not_ready(e): return render_template("error.html", code=503, title="Models not trained yet", message=str(e)), 503

    # ------------------------------------------------ auth
    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            name, email, pw = request.form["full_name"].strip(), request.form["email"].strip().lower(), request.form["password"]
            if not name or "@" not in email: flash("Enter a valid name and email.", "danger")
            elif len(pw) < 8: flash("Password must be at least 8 characters.", "danger")
            elif pw != request.form["confirm"]: flash("Passwords do not match.", "danger")
            elif Doctor.query.filter_by(email=email).first(): flash("Email already registered.", "danger")
            else:
                db.session.add(Doctor(full_name=name, email=email, bmdc_no=request.form.get("bmdc_no", "").strip(),
                                      password_hash=generate_password_hash(pw), is_admin=1 if Doctor.query.count() == 0 else 0))
                db.session.commit(); flash("Registration successful. Please log in.", "success")
                return redirect(url_for("login"))
        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            u = Doctor.query.filter_by(email=request.form["email"].strip().lower()).first()
            if u and check_password_hash(u.password_hash, request.form["password"]):
                login_user(u); return redirect(url_for("dashboard"))
            flash("Invalid email or password.", "danger")
        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        logout_user(); return redirect(url_for("login"))

    # ------------------------------------------------ Dr. Dashboard
    @app.route("/")
    @login_required
    def dashboard():
        base = Prediction.query.filter_by(doctor_id=current_user.id)
        total = base.count()
        pos = base.filter_by(label="Positive").count(); neg = total - pos
        risk = {r: base.filter_by(risk=r).count() for r in ("Low", "Moderate", "High")}
        today = utils.now_local().date()
        since = utils.local_day_to_utc(today - timedelta(days=13))
        by_day = {today - timedelta(days=i): [0, 0] for i in range(13, -1, -1)}
        for created, label in base.filter(Prediction.created_at >= since).with_entities(Prediction.created_at, Prediction.label).all():
            day = utils.to_local(created).date()
            if day in by_day: by_day[day][0 if label == "Positive" else 1] += 1
        days = [(f"{d.day} {d:%b}", v[0], v[1]) for d, v in by_day.items()]
        info = learning_info()
        reg = info["reg"]
        cards = []
        for n in ALL_MODELS:
            m = reg["models"].get(n)
            cards.append(dict(name=n, available=bool(m), info=(m or {}).get("info", "Install the 'xgboost' package and retrain to enable this model."),
                              test=(m or {}).get("test_holdout"), cv=(m or {}).get("cross_validation"), threshold=(m or {}).get("threshold"),
                              recommended=reg["recommended"] == n))
        since14 = datetime.utcnow() - timedelta(days=14)
        groups = {}
        for pid_, t_, pl_, wb_ in (base.filter(Prediction.created_at >= since14).order_by(Prediction.created_at.asc())
                                   .with_entities(Prediction.patient_id, Prediction.created_at, Prediction.platelet, Prediction.wbc).all()):
            if pl_ is not None and wb_ is not None: groups.setdefault(pid_, []).append(dict(t=t_, plt=pl_, wbc=wb_))
        flagged = []
        for pid_, vis in groups.items():
            sev = [x for x in insights.trend_alerts(vis) if x["level"] in ("critical", "warning")]
            if sev: flagged.append((pid_, sev, vis[-1]["t"]))
        flagged.sort(key=lambda x: (x[1][0]["level"] != "critical", -x[2].timestamp()))
        pmap = {p.id: p for p in Patient.query.filter(Patient.id.in_([x[0] for x in flagged[:5]])).all()} if flagged else {}
        plt_alerts = [dict(patient=pmap[x[0]], alerts=x[1]) for x in flagged[:5] if x[0] in pmap]
        conf_rows = base.filter(Prediction.confirmed_outcome.is_not(None)).with_entities(Prediction.label, Prediction.confirmed_outcome).all()
        acc = insights.accuracy_stats([dict(label=l, confirmed=c, uncertain=0, others=None) for l, c in conf_rows])["overall"]
        acc["pending"] = total - len(conf_rows)
        return render_template("dashboard.html", plt_alerts=plt_alerts, acc=acc, total=total, pos=pos, neg=neg, risk=risk, days=days,
                               pos_pct=round(pos / total * 100, 1) if total else 0, neg_pct=round(neg / total * 100, 1) if total else 0,
                               patients=Patient.query.filter_by(doctor_id=current_user.id).count(),
                               recent=base.order_by(Prediction.created_at.desc()).limit(6).all(),
                               alerts=base.filter_by(risk="High").order_by(Prediction.created_at.desc()).limit(4).all(),
                               cards=cards, active=active_model(), learn=info)

    @app.route("/api/select-model", methods=["POST"])
    @login_required
    def select_model():
        m = (request.get_json(silent=True) or {}).get("model")
        if m not in predictor.available_models(): return jsonify(ok=False, error="Model not available"), 400
        current_user.preferred_model = m; db.session.commit()
        return jsonify(ok=True, model=m)

    # ------------------------------------------------ prediction
    @app.route("/predict", methods=["GET", "POST"])
    @login_required
    def predict():
        avail = predictor.available_models()
        pats = (Patient.query.filter_by(doctor_id=current_user.id).order_by(Patient.created_at.desc()).limit(1000).all())
        picker = [dict(code=p.code, name=p.name, gender=p.gender, age=p.last_age) for p in pats]
        ctx = dict(models=avail, active=active_model(), picker=picker)
        if request.method == "POST":
            d, errors = parse_form(request.form)
            district = request.form.get("district", "").strip()
            if district and district not in insights.DISTRICTS:
                errors.append("Select a valid district or leave it blank."); district = ""
            mode, code = request.form.get("patient_mode", "new"), request.form.get("patient_code", "").strip()
            pname = request.form.get("patient_name", "").strip()
            pat = None
            if mode == "existing":
                pat = Patient.query.filter(Patient.doctor_id == current_user.id, func.upper(Patient.code) == code.upper()).first()
                if not pat: errors.append("Existing patient ID not found. Pick one from the list or register a new patient.")
                else: d["Gender"] = pat.gender
            elif not pname: errors.append("Patient name is required.")
            model = request.form.get("model") if request.form.get("model") in avail else active_model()
            if errors:
                for e in errors: flash(e, "danger")
                return render_template("predict.html", f=request.form, **ctx)
            now = datetime.utcnow()
            if pat is None:
                pat = Patient(doctor_id=current_user.id, code=utils.next_patient_code(db, PatientCounter), name=pname, gender=d["Gender"])
                db.session.add(pat); db.session.flush()
            res = predictor.predict(d, model)             # trained model called directly; no retraining
            p = Prediction(doctor_id=current_user.id, patient_id=pat.id, inputs=json.dumps(d), age=d["Age"],
                           platelet=d["Platelet Count"], wbc=d["WBC"], duration_fever=d["Duration_of_Fever"], fever=d["Fever"],
                           headache=d["Headache"], muscle_pain=d["Muscle_Pain"], rash=d["Rash"], vomiting=d["Vomiting"],
                           probability=res["probability"], label=res["label"], risk=res["risk"], summary=res["summary"],
                           uncertain=1 if res["uncertain"] else 0, district=district or None, warnings=json.dumps(res["warnings"]), others=json.dumps(res["all_models"]),
                           model_name=res["model_name"], model_version=res["version"], model_trained_at=res["trained_at"], created_at=now)
            pat.prediction_count = (pat.prediction_count or 0) + 1
            pat.last_age, pat.last_probability, pat.last_risk, pat.last_label, pat.last_visit_at = d["Age"], res["probability"], res["risk"], res["label"], now
            db.session.add(p); db.session.commit()
            return redirect(url_for("result", pid=p.id))
        return render_template("predict.html", f={}, **ctx)

    def own_prediction(pid):
        p = db.session.get(Prediction, pid)
        if not p or p.doctor_id != current_user.id: abort(404)
        return p

    @app.route("/result/<int:pid>")
    @login_required
    def result(pid):
        p = own_prediction(pid)
        return render_template("result.html", p=p, alerts=insights.trend_alerts(patient_visits(p.patient_id, p.created_at)))

    # ------------------------------------------------ history & patients (filter / sort / paginate)
    def listing(query, sort_map, default_sort):
        key = request.args.get("sort", default_sort); direction = "asc" if request.args.get("dir") == "asc" else "desc"
        query = query.order_by(utils.sort_clause(sort_map, key, direction, default_sort))
        return query.paginate(page=request.args.get("page", 1, type=int), per_page=per_page_arg(), error_out=False), key, direction

    @app.route("/history")
    @login_required
    def history():
        pg, key, direction = listing(history_query(request.args), HIST_SORT, "date")
        models = [m for (m,) in db.session.query(Prediction.model_name).filter(Prediction.doctor_id == current_user.id).distinct() if m]
        return render_template("history.html", pg=pg, sort=key, dir=direction, chips=make_chips(HIST_LABELS), models=models,
                               adv_active=any(request.args.get(k) for k in HIST_LABELS if k not in ("q", "result", "risk")))

    @app.route("/history/export")
    @login_required
    def history_export():
        rows = history_query(request.args).order_by(Prediction.created_at.desc()).all()
        out = io.StringIO(); w = csv.writer(out)
        w.writerow(["Patient ID", "Patient", "Gender", "Age", "Platelet", "WBC", "Fever days", "Fever", "Headache", "Muscle pain",
                    "Rash", "Vomiting", "Probability %", "Result", "Risk", "Confirmed", "District", "Model", "Date (BST)"])
        for r in rows:
            w.writerow([r.patient.code, r.patient.name, r.patient.gender, r.age, r.platelet, r.wbc, r.duration_fever, r.fever, r.headache,
                        r.muscle_pain, r.rash, r.vomiting, round(r.probability * 100, 1), r.label, r.risk, r.confirmed_outcome or "", r.district or "", r.model_name, utils.fmt_dt(r.created_at)])
        return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=prediction_history.csv"})

    @app.route("/patients")
    @login_required
    def patients():
        pg, key, direction = listing(patients_query(request.args), PAT_SORT, "last")
        return render_template("patients.html", pg=pg, sort=key, dir=direction, chips=make_chips(PAT_LABELS),
                               adv_active=any(request.args.get(k) for k in PAT_LABELS if k not in ("q", "risk", "result")))

    @app.route("/patients/<int:pid>")
    @login_required
    def patient(pid):
        pat = db.session.get(Patient, pid)
        if not pat or pat.doctor_id != current_user.id: abort(404)
        q = Prediction.query.filter_by(patient_id=pat.id)
        recent = list(reversed(q.order_by(Prediction.created_at.desc()).limit(20).all()))
        trend = [(utils.to_local(x.created_at).strftime("%d %b"), round(x.probability * 100, 1)) for x in recent]
        pg = q.order_by(Prediction.created_at.desc()).paginate(page=request.args.get("page", 1, type=int), per_page=10, error_out=False)
        visits = patient_visits(pat.id)
        plt_points = [(utils.to_local(v["t"]).strftime("%d %b"), v["plt"]) for v in visits[-20:]]
        return render_template("patient.html", pat=pat, trend=trend, pg=pg, alerts=insights.trend_alerts(visits), plt_points=plt_points)

    # ------------------------------------------------ dataset manager
    @app.route("/datasets")
    @login_required
    def datasets():
        pg = DatasetUpload.query.order_by(DatasetUpload.uploaded_at.desc()).paginate(
            page=request.args.get("page", 1, type=int), per_page=10, error_out=False)
        return render_template("datasets.html", pg=pg, learn=learning_info(), guide=COLUMN_GUIDE,
                               example_cols=TEMPLATE_COLUMNS, example_rows=TEMPLATE_ROWS)

    @app.route("/datasets/template.<ext>")
    @login_required
    def dataset_template(ext):
        df = pd.DataFrame(TEMPLATE_ROWS, columns=TEMPLATE_COLUMNS)
        if ext == "csv":
            return Response(df.to_csv(index=False), mimetype="text/csv",
                            headers={"Content-Disposition": "attachment; filename=dengue_dataset_template.csv"})
        if ext == "xlsx":
            buf = io.BytesIO(); df.to_excel(buf, index=False, sheet_name="Dengue data", engine="openpyxl")
            return Response(buf.getvalue(), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            headers={"Content-Disposition": "attachment; filename=dengue_dataset_template.xlsx"})
        abort(404)

    @app.route("/datasets/upload", methods=["POST"])
    @login_required
    def dataset_upload():
        f = request.files.get("file")
        if not f or not f.filename: flash("Choose a CSV or Excel file first.", "danger"); return redirect(url_for("datasets"))
        try:
            uid = stage_dataframe(dataset.read_upload(f.read(), f.filename), f.filename)
        except SchemaError as e:
            flash(str(e), "danger"); return redirect(url_for("datasets"))
        except Exception as e:
            flash(f"Could not read the file: {e}", "danger"); return redirect(url_for("datasets"))
        return redirect(url_for("dataset_preview", uid=uid))

    @app.route("/datasets/<int:uid>")
    @login_required
    def dataset_preview(uid):
        up = db.session.get(DatasetUpload, uid) or abort(404)
        f, sample = paths.UPLOAD_DIR / f"{uid}.csv", []
        if f.exists(): sample = pd.read_csv(f).head(10).to_dict("records")
        return render_template("dataset_preview.html", up=up, sample=sample, learn=learning_info())

    @app.route("/datasets/<int:uid>/merge", methods=["POST"])
    @admin_required
    def dataset_merge(uid):
        up = db.session.get(DatasetUpload, uid) or abort(404)
        f = paths.UPLOAD_DIR / f"{uid}.csv"
        if up.status != "staged" or not f.exists(): flash("This upload can no longer be merged.", "danger"); return redirect(url_for("datasets"))
        added = dataset.merge_rows(pd.read_csv(f), f"upload:{uid}")
        up.status, up.rows_added, up.merged_at = "merged", added, datetime.utcnow()
        db.session.commit()
        flash(f"{added} new record(s) added to the training dataset. Click “Update Learning” to retrain the models.", "success")
        return redirect(url_for("datasets"))

    @app.route("/datasets/<int:uid>/discard", methods=["POST"])
    @login_required
    def dataset_discard(uid):
        up = db.session.get(DatasetUpload, uid) or abort(404)
        if up.status == "staged" and (up.doctor_id == current_user.id or current_user.is_admin):
            up.status = "discarded"; db.session.commit()
            (paths.UPLOAD_DIR / f"{uid}.csv").unlink(missing_ok=True)
            flash("Upload discarded.", "success")
        return redirect(url_for("datasets"))

    # ------------------------------------------------ learning API (admin)
    @app.route("/api/learning/status")
    @login_required
    def learning_status():
        st = current_status(); st["version"] = predictor.registry()["version"]
        return jsonify(st)

    @app.route("/api/learning/retrain", methods=["POST"])
    @admin_required
    def learning_retrain():
        ok = launch_training()
        return jsonify(ok=ok, message="" if ok else "Training is already in progress.")

    @app.route("/api/learning/reset", methods=["POST"])
    @admin_required
    def learning_reset():
        if current_status().get("state") == "running": return jsonify(ok=False, message="Training is running. Wait until it finishes."), 409
        dataset.reset_master()
        DatasetUpload.query.filter_by(status="merged").update({"status": "reverted"})
        db.session.commit()
        return jsonify(ok=launch_training())

    @app.route("/api/learning/rollback", methods=["POST"])
    @admin_required
    def learning_rollback():
        if current_status().get("state") == "running": return jsonify(ok=False, message="Training is running."), 409
        try: v = trainer.rollback()
        except ValueError as e: return jsonify(ok=False, message=str(e)), 400
        return jsonify(ok=True, version=v)

    @app.route("/model/calibration.png")
    @login_required
    def calibration_png(): return send_from_directory(paths.ACTIVE_DIR, "calibration.png")

    # ------------------------------------------------ confirmed outcome, live accuracy
    @app.route("/result/<int:pid>/confirm", methods=["POST"])
    @login_required
    def confirm_outcome(pid):
        p = own_prediction(pid)
        out = request.form.get("outcome", "")
        if out == "clear":
            p.confirmed_outcome, p.confirmed_method, p.confirmed_at = None, None, None
        elif out in ("Positive", "Negative"):
            m = request.form.get("method", "")
            p.confirmed_outcome, p.confirmed_at = out, datetime.utcnow()
            p.confirmed_method = m if m in ("NS1", "IgM", "PCR", "Other") else "Other"
        else:
            flash("Choose the confirmed result.", "danger"); return redirect(url_for("result", pid=pid))
        db.session.commit()
        flash("Confirmed result saved." if out != "clear" else "Confirmation removed.", "success")
        return redirect(url_for("patient", pid=p.patient_id) if request.form.get("next") == "patient" else url_for("result", pid=pid))

    @app.route("/accuracy")
    @login_required
    def accuracy():
        base = Prediction.query.filter(Prediction.doctor_id == current_user.id)
        conf = base.filter(Prediction.confirmed_outcome.is_not(None))
        allrows = conf.all()
        stats = insights.accuracy_stats([dict(label=r.label, uncertain=r.uncertain, confirmed=r.confirmed_outcome, others=r.others_d) for r in allrows])
        total = base.count()
        missed = [r for r in allrows if r.label == "Negative" and r.confirmed_outcome == "Positive"]
        pg = conf.order_by(Prediction.confirmed_at.desc()).paginate(page=request.args.get("page", 1, type=int), per_page=per_page_arg(), error_out=False)
        return render_template("accuracy.html", stats=stats, total=total, confirmed=len(allrows), pending=total - len(allrows), missed=missed[:10], pg=pg)

    @app.route("/accuracy/export.csv")
    @login_required
    def accuracy_export():
        return Response(confirmed_frame(current_user.id).to_csv(index=False), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=confirmed_cases.csv"})

    @app.route("/accuracy/stage", methods=["POST"])
    @login_required
    def accuracy_stage():
        df = confirmed_frame(current_user.id)
        if df.empty:
            flash("No confirmed cases yet.", "danger"); return redirect(url_for("accuracy"))
        try: uid = stage_dataframe(df, f"confirmed_cases_{utils.now_local():%Y%m%d}.csv", check_sample=False)
        except SchemaError as e:
            flash(str(e), "danger"); return redirect(url_for("accuracy"))
        flash("Confirmed cases sent to Dataset Manager for review.", "success")
        return redirect(url_for("dataset_preview", uid=uid))

    # ------------------------------------------------ district surveillance (anonymous aggregates)
    @app.route("/surveillance")
    @login_required
    def surveillance():
        days = request.args.get("days", 30, type=int)
        days = days if days in (7, 30, 90, 365) else 30
        now = datetime.utcnow()
        raw = (Prediction.query.filter(Prediction.created_at >= now - timedelta(days=max(days, 84)))
               .with_entities(Prediction.district, Prediction.label, Prediction.risk, Prediction.confirmed_outcome, Prediction.created_at).all())
        rows = [dict(district=d, label=l, risk=r, confirmed=c, t=t) for d, l, r, c, t in raw]
        return render_template("surveillance.html", s=insights.district_summary(rows, now, days), weekly=insights.weekly_trend(rows, now, 12), days=days)

    # ------------------------------------------------ printable report, explanation, what-if
    @app.route("/result/<int:pid>/report")
    @login_required
    def report(pid):
        p = own_prediction(pid)
        return render_template("report.html", p=p, alerts=insights.trend_alerts(patient_visits(p.patient_id, p.created_at)))

    @app.route("/api/explain/<int:pid>")
    @login_required
    def api_explain(pid):
        p = own_prediction(pid)
        e = predictor.explain(p.inputs_d, p.model_name)
        return jsonify(model=e["model"], prob=e["prob"], base=e["base"], stale=p.model_version != predictor.registry()["version"],
                       reference=e["reference"], items=[dict(feature=i["feature"], value=i["value"], delta=round(i["delta"] * 100, 1)) for i in e["items"]])

    @app.route("/api/whatif/<int:pid>", methods=["POST"])
    @login_required
    def api_whatif(pid):
        p = own_prediction(pid); b = request.get_json(silent=True) or {}
        d = dict(p.inputs_d)
        try:
            d["Platelet Count"] = float(b.get("platelet", d["Platelet Count"])); d["WBC"] = float(b.get("wbc", d["WBC"]))
            fd = int(b.get("fever_days", d["Duration_of_Fever"]))
        except (TypeError, ValueError):
            return jsonify(ok=False), 400
        if not (1000 <= d["Platelet Count"] <= 1_000_000 and 500 <= d["WBC"] <= 100_000 and 0 <= fd <= 30): return jsonify(ok=False), 400
        d["Duration_of_Fever"], d["Fever"] = fd, 1 if fd > 0 else 0
        r = predictor.predict(d, p.model_name)
        return jsonify(ok=True, probability=r["probability"], label=r["label"], risk=r["risk"], uncertain=r["uncertain"],
                       models={k: v["probability"] for k, v in r["all_models"].items()})

    return app


if __name__ == "__main__":
    create_app().run(debug=False)

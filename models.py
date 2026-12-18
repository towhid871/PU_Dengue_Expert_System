import json
from datetime import datetime
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text

db = SQLAlchemy()


class Doctor(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    bmdc_no = db.Column(db.String(40))
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Integer, default=0, nullable=False)       # 1 = may merge data / retrain / reset
    preferred_model = db.Column(db.String(40))                         # model used for this doctor's predictions
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class PatientCounter(db.Model):
    """Monthly serial counter used to build patient IDs (e.g. J20260101)."""
    ym = db.Column(db.String(4), primary_key=True)                     # 'YYMM'
    last_serial = db.Column(db.Integer, default=0, nullable=False)


class Patient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctor.id"), nullable=False, index=True)
    code = db.Column(db.String(40), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False, index=True)
    gender = db.Column(db.String(10), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    # denormalised "latest status" so lists can be filtered / sorted in SQL
    prediction_count = db.Column(db.Integer, default=0, nullable=False)
    last_age = db.Column(db.Integer)
    last_probability = db.Column(db.Float)
    last_risk = db.Column(db.String(10))
    last_label = db.Column(db.String(10))
    last_visit_at = db.Column(db.DateTime)
    predictions = db.relationship("Prediction", backref="patient", order_by="Prediction.created_at.desc()")
    __table_args__ = (db.UniqueConstraint("doctor_id", "code"),)


class Prediction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctor.id"), nullable=False, index=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patient.id"), nullable=False, index=True)
    inputs = db.Column(db.Text, nullable=False)
    # inputs as real columns so every one can be filtered in SQL
    age = db.Column(db.Integer, index=True)
    platelet = db.Column(db.Float)
    wbc = db.Column(db.Float)
    duration_fever = db.Column(db.Integer)
    fever = db.Column(db.Integer)
    headache = db.Column(db.Integer)
    muscle_pain = db.Column(db.Integer)
    rash = db.Column(db.Integer)
    vomiting = db.Column(db.Integer)
    probability = db.Column(db.Float, nullable=False, index=True)
    label = db.Column(db.String(10), nullable=False, index=True)
    risk = db.Column(db.String(10), nullable=False, index=True)
    summary = db.Column(db.Text)
    warnings = db.Column(db.Text)
    uncertain = db.Column(db.Integer, default=0, nullable=False, index=True)   # 1 = low confidence (models disagree / labs conflict)
    district = db.Column(db.String(40), index=True)                       # optional: where the patient was seen / lives
    confirmed_outcome = db.Column(db.String(10), index=True)              # laboratory-confirmed result (Positive / Negative)
    confirmed_method = db.Column(db.String(20))                           # NS1 / IgM / PCR / Other
    confirmed_at = db.Column(db.DateTime)
    others = db.Column(db.Text)                                        # JSON: every model's result
    model_name = db.Column(db.String(40), index=True)
    model_version = db.Column(db.String(30))
    model_trained_at = db.Column(db.String(30))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    @property
    def inputs_d(self): return json.loads(self.inputs)
    @property
    def warnings_l(self): return json.loads(self.warnings or "[]")
    @property
    def others_d(self): return json.loads(self.others or "{}")


class DatasetUpload(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctor.id"), nullable=False)
    filename = db.Column(db.String(200), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    status = db.Column(db.String(12), default="staged", index=True)    # staged | merged | discarded | reverted
    rows_total = db.Column(db.Integer, default=0)
    rows_valid = db.Column(db.Integer, default=0)
    rows_invalid = db.Column(db.Integer, default=0)
    rows_duplicate = db.Column(db.Integer, default=0)
    rows_new = db.Column(db.Integer, default=0)
    rows_added = db.Column(db.Integer, default=0)
    merged_at = db.Column(db.DateTime)
    errors_json = db.Column(db.Text)                                   # first validation errors
    validation_json = db.Column(db.Text)                               # external validation metrics
    doctor = db.relationship("Doctor")

    @property
    def errors(self): return json.loads(self.errors_json or "[]")
    @property
    def validation(self): return json.loads(self.validation_json or "{}")


# ---------------------------------------------------------------- lightweight schema migration
_NEW_COLUMNS = {
    "doctor": [("is_admin", db.Integer, "DEFAULT 0 NOT NULL"), ("preferred_model", db.String(40), "")],
    "patient": [("prediction_count", db.Integer, "DEFAULT 0 NOT NULL"), ("last_age", db.Integer, ""),
                ("last_probability", db.Float, ""), ("last_risk", db.String(10), ""),
                ("last_label", db.String(10), ""), ("last_visit_at", db.DateTime, "")],
    "prediction": [("age", db.Integer, ""), ("platelet", db.Float, ""), ("wbc", db.Float, ""),
                   ("duration_fever", db.Integer, ""), ("fever", db.Integer, ""), ("headache", db.Integer, ""),
                   ("muscle_pain", db.Integer, ""), ("rash", db.Integer, ""), ("vomiting", db.Integer, ""),
                   ("others", db.Text, ""), ("model_version", db.String(30), ""),
                   ("uncertain", db.Integer, "DEFAULT 0 NOT NULL"), ("district", db.String(40), ""),
                   ("confirmed_outcome", db.String(10), ""), ("confirmed_method", db.String(20), ""), ("confirmed_at", db.DateTime, "")],
}


def migrate():
    """Add columns introduced by this version to an existing database (no data loss), backfill them,
    and make sure at least one admin exists."""
    db.create_all()
    insp, eng = inspect(db.engine), db.engine
    q = eng.dialect.identifier_preparer.quote
    for table, cols in _NEW_COLUMNS.items():
        have = {c["name"] for c in insp.get_columns(table)}
        for name, typ, extra in cols:
            if name not in have:
                t = typ if not isinstance(typ, type) else typ()
                ddl = f"ALTER TABLE {q(table)} ADD COLUMN {q(name)} {t.compile(dialect=eng.dialect)} {extra}"
                with eng.begin() as conn: conn.execute(text(ddl))
    # backfill prediction columns from the stored JSON snapshot
    for p in Prediction.query.filter(Prediction.age.is_(None)).all():
        try: d = json.loads(p.inputs)
        except ValueError: continue
        p.age, p.platelet, p.wbc = d.get("Age"), d.get("Platelet Count"), d.get("WBC")
        p.duration_fever = d.get("Duration_of_Fever")
        p.fever, p.headache, p.muscle_pain = d.get("Fever"), d.get("Headache"), d.get("Muscle_Pain")
        p.rash, p.vomiting = d.get("Rash"), d.get("Vomiting")
    db.session.commit()
    # backfill patient "latest" fields
    for pat in Patient.query.filter(Patient.last_visit_at.is_(None)).all():
        last = pat.predictions[0] if pat.predictions else None
        pat.prediction_count = len(pat.predictions)
        if last:
            pat.last_age, pat.last_probability, pat.last_risk = last.age, last.probability, last.risk
            pat.last_label, pat.last_visit_at = last.label, last.created_at
    db.session.commit()
    if not Doctor.query.filter_by(is_admin=1).first():
        first = Doctor.query.order_by(Doctor.id).first()
        if first: first.is_admin = 1; db.session.commit()

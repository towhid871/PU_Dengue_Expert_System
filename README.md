# PU Dengue Expert System (Presidency University)

Flask + scikit-learn (Random Forest / Logistic Regression / XGBoost) + Bootstrap. Decision-support only;
not a replacement for clinical diagnosis or laboratory confirmation.

Prepared by: Behalf of Presidency University, Dhaka, Bangladesh
1. Md Towhidul Islam. (ID: 222 188 038)
Email: mdtowhidulislam871@gmail.com
2. Azizul Islam (ID: 222 148 038)
Email: azizulislamch@gmail.com

## Setup
```bash
pip install -r requirements.txt
python ml/train.py          # FIRST: trains all 3 models -> models/active/
set SECRET_KEY=long-random-string        # Windows (use export on Linux/Mac)
python app.py               # http://127.0.0.1:5000
```
The first registered doctor becomes the **administrator** (can merge data, retrain, reset, rollback).
An existing `dengue.db` is upgraded automatically (new columns are added, old records kept).

PostgreSQL / MySQL: set `DATABASE_URL` (see config.py) and install the driver (psycopg2-binary / PyMySQL).

## Patient ID format
`letter + monthly serial + YY + MM + DD` e.g. **J20260101** = January, 20th patient of the month, 2026-01-01.
Month letters: J F M A Y U L G S O N D. The serial restarts every month. Dates use Bangladesh time (UTC+6).

## Learning cycle (Dataset Manager + Dr. Dashboard)
1. Upload CSV/XLSX -> validated, de-duplicated, and the CURRENT models are tested on it (external validation).
2. Administrator reviews and clicks "Add to training dataset" (merged with all previous data in data/master_dataset.csv).
3. Click **Update Learning** on the dashboard -> all models retrain on the combined data in the background.
   New models go live only if quality checks pass; otherwise the old ones keep working.
4. Previous versions are archived (models/archive) -> **Rollback** button.
5. **Reset to Original Dataset** restores data/base_dataset.csv and retrains.

## Reliability features
- **Ensemble** (average of all models) is the recommended default: most stable.
- A result is marked **Uncertain** when the models disagree or Platelet/WBC point in opposite directions; the result page shows a low-confidence banner and History can filter uncertain cases.
- Extra warnings when no fever is entered (models are built for febrile patients).

## Insight features (v4)
- **Confirmed outcome + Live Accuracy:** record the NS1 / IgM / PCR result on a prediction; the Live Accuracy page shows real sensitivity, specificity (95% CI), missed cases and per-model accuracy. Confirmed cases can be sent to the Dataset Manager (admin approves before learning).
- **Platelet / WBC trend alerts:** per patient (result page, patient page, dashboard). Thresholds are in `insights.py` (ALERT_CFG): <100,000 warning, <50,000 critical, fall >= 30% within 72 h. Have a clinical advisor review them.
- **District surveillance:** optional district on the prediction form (64 districts); Surveillance page shows anonymous aggregates, weekly trend, division/district tables and indicative hotspots.
- **Print report:** result page -> Print report -> Print / Save as PDF (browser).
- **Why this estimate? + What-if:** exact Shapley attribution versus a typical non-dengue profile, and sliders for platelet / WBC / fever days.
- **Bangla interface:** English / বাংলা toggle (top bar). Translation lives in `i18n.py`; add or fix wording in the `BN` dictionary.
- The database upgrades itself on start (new columns are added, old records kept).

## Model selection
Dashboard -> Model selection cards. Each doctor's choice is saved and used for their predictions.
The result page also shows what the other models predicted, and warns when they disagree.

## Checks
`python tests/render_check.py` renders all pages with sample data (no database needed).

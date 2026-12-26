"""Score tomorrow's appointments with the saved model and save the scores.

A small version of the 6 pm run: read tomorrow's appointments and past visits
from the database, build the same 11 features as in training
(notebooks/02_train_model.ipynb), and write one risk score per appointment.

    uv run python scripts/score_tomorrow.py
"""

import sys
from datetime import date, timedelta
from pathlib import Path

import joblib
import pandas as pd
from sqlalchemy import text

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT))  # so "app" can be imported

from app.db import SessionLocal, engine
from app.models import RiskScore

MODEL_PATH = ROOT / "models" / "noshow_model.joblib"
MODEL_VERSION = "boosting-history-v1"  # saved with every score, so each one can be traced

tomorrow = date.today() + timedelta(days=1)

# Tomorrow's appointments that are still on, with the patient's details
appts = pd.read_sql(
    text("""
        SELECT a.id AS appointment_id, a.patient_id, a.booked_at, a.sms_received,
               s.start_time, p.date_of_birth, p.gender, p.scholarship,
               p.hypertension, p.diabetes, p.alcoholism, p.handicap
        FROM appointments a
        JOIN slots s ON s.id = a.slot_id
        JOIN patients p ON p.id = a.patient_id
        WHERE DATE(s.start_time) = :tomorrow
          AND a.status IN ('scheduled', 'confirmed')
    """),
    engine,
    params={"tomorrow": tomorrow},
)

# Past visits with a known result (came or missed). Only before tomorrow: no leakage
history = pd.read_sql(
    text("""
        SELECT a.patient_id, a.status
        FROM appointments a
        JOIN slots s ON s.id = a.slot_id
        WHERE s.start_time < :tomorrow
          AND a.status IN ('attended', 'no_show')
    """),
    engine,
    params={"tomorrow": tomorrow},
)

print(f"Tomorrow ({tomorrow}): {len(appts)} appointments, {len(history)} past visits")

# Features, with the same names and meaning as in training
appts["WaitingDays"] = (appts["start_time"].dt.normalize() - appts["booked_at"].dt.normalize()).dt.days
appts["Age"] = ((pd.Timestamp(tomorrow) - pd.to_datetime(appts["date_of_birth"])).dt.days // 365.25).astype(int)
appts["Gender"] = (appts["gender"] == "F").astype(int)

for col in ["SMS_received", "Scholarship", "Hypertension", "Diabetes", "Alcoholism", "Handicap"]:
    appts[col] = appts[col.lower()].astype(int)

history["missed"] = (history["status"] == "no_show").astype(int)
past = history.groupby("patient_id").agg(
    PrevAppointments=("missed", "size"),
    PrevNoShows=("missed", "sum"),
).reset_index()
appts = appts.merge(past, on="patient_id", how="left")
# patients with no past visits
appts[["PrevAppointments", "PrevNoShows"]] = appts[["PrevAppointments", "PrevNoShows"]].fillna(0).astype(int)

# Score, picking columns in the order the model learned them
saved = joblib.load(MODEL_PATH)
appts["risk"] = saved["model"].predict_proba(appts[saved["features"]])[:, 1]

# risk_scores is a log: each run adds new rows, the latest score per appointment counts
with SessionLocal() as session:
    session.add_all(
        RiskScore(appointment_id=int(row.appointment_id), risk=float(row.risk), model_version=MODEL_VERSION)
        for row in appts.itertuples()
    )
    session.commit()

print(f"Saved {len(appts)} risk scores ({MODEL_VERSION})")
print(appts.sort_values("risk", ascending=False)[["appointment_id", "WaitingDays", "Age", "PrevNoShows", "risk"]].head(10))

# Clinic No-Show Agent

> 🚧 Work in progress. Follow along in [ROADMAP.md](ROADMAP.md).

When a patient misses a doctor's appointment without cancelling, the doctor's time is wasted and another patient loses a slot they needed. Missed appointments cost US healthcare an estimated $150 billion a year. Reminders sent to everyone help only a little; reaching the right patients helps more.

This project:

1. **Predicts** which appointments are likely to be missed, using a machine-learning model trained on 110,527 real appointments.
2. **Acts automatically every evening**: an AI agent messages the high-risk patients, understands their replies, reschedules them, and offers freed slots to patients on a waitlist.
3. **Answers patient questions** from the clinic's own documents (RAG), and shows the source.
4. **Keeps a person in charge**: anything medical or urgent goes straight to clinic staff.

## Tech

Python · pandas · scikit-learn · PostgreSQL · SQLAlchemy · LangGraph · Groq · Qdrant · FastAPI · React

## Data

[Medical Appointment No Shows](https://www.openml.org/d/43439) by Joni Hoppen and Aquarela Advanced Analytics, licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The data is not stored in this repo. To download it:

```bash
uv run python scripts/download_data.py
```

The clinic, patients and messages in the demo are fictional.

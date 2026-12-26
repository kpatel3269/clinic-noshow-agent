"""Fill the database with a pretend clinic: providers, patients, past visits,
tomorrow's schedule, free slots and a waitlist.

Everything is fictional. Phone numbers use 555-01xx, which is reserved for fiction.
Dates are relative to today, so "tomorrow" in the demo is always really tomorrow.
The clinic is open every day so the demo works whatever day it runs.
Running it again deletes all the clinic's data and rebuilds it from scratch.

    uv run python scripts/seed_clinic.py
"""

import random
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

from faker import Faker

sys.path.append(str(Path(__file__).resolve().parent.parent))  # so "app" can be imported

from app.db import Base, SessionLocal, engine
from app.models import (
    Appointment,
    AppointmentStatus,
    Patient,
    Provider,
    Slot,
    WaitlistEntry,
)

SEED = 42  # same seed = same clinic every run
N_PATIENTS = 200
PAST_DAYS = 90   # history, so PrevAppointments / PrevNoShows have something to count
FUTURE_DAYS = 14  # free slots to reschedule into
OPEN, CLOSE, SLOT_MINUTES = 8, 17, 30

# Share of patients with each condition, roughly as in the training data
CONDITION_RATES = {"scholarship": 0.10, "hypertension": 0.20, "diabetes": 0.07, "alcoholism": 0.03}

rng = random.Random(SEED)
fake = Faker("en_US")
Faker.seed(SEED)


def random_age() -> int:
    # Age groups in the same proportions as the training data
    low, high = rng.choices(
        [(0, 12), (13, 18), (19, 35), (36, 60), (61, 95)], weights=[19, 7, 22, 34, 18]
    )[0]
    return rng.randint(low, high)


def random_wait_days() -> int:
    # How far ahead tomorrow's appointments were booked (never same-day: it's for tomorrow)
    low, high = rng.choices([(1, 2), (3, 7), (8, 30), (31, 60)], weights=[25, 30, 35, 10])[0]
    return rng.randint(low, high)


def make_patients(today: date) -> list[Patient]:
    patients, phones = [], set()
    for _ in range(N_PATIENTS):
        phone = f"({rng.randint(201, 989)}) 555-01{rng.randint(0, 99):02d}"
        if phone in phones:
            continue
        phones.add(phone)
        gender = rng.choices(["F", "M"], weights=[65, 35])[0]
        age = random_age()
        patients.append(
            Patient(
                first_name=fake.first_name_female() if gender == "F" else fake.first_name_male(),
                last_name=fake.last_name(),
                phone=phone,
                date_of_birth=today - timedelta(days=age * 365 + rng.randint(0, 364)),
                gender=gender,
                handicap=rng.choices([0, 1, 2], weights=[98, 1.8, 0.2])[0],
                **{name: rng.random() < rate for name, rate in CONDITION_RATES.items()},
            )
        )
    return patients


def make_slots(providers: list[Provider], first_day: date, last_day: date) -> list[Slot]:
    slots = []
    day = first_day
    while day <= last_day:
        start = datetime.combine(day, time(OPEN))
        while start.hour < CLOSE:
            end = start + timedelta(minutes=SLOT_MINUTES)
            slots += [Slot(provider=p, start_time=start, end_time=end) for p in providers]
            start = end
        day += timedelta(days=1)
    return slots


def provider_for(patient: Patient, providers: list[Provider], today: date) -> Provider:
    # Children see the paediatrician, adults one of the other two
    age = (today - patient.date_of_birth).days // 365
    return providers[2] if age < 18 else rng.choice(providers[:2])


def book(patient, slot, wait_days, status, sms) -> Appointment:
    booked_at = slot.start_time - timedelta(days=wait_days, hours=rng.randint(0, 8))
    booked_at = min(booked_at, datetime.now() - timedelta(minutes=5))  # never booked in the future
    return Appointment(patient=patient, slot=slot, booked_at=booked_at, status=status, sms_received=sms)


def main() -> None:
    today = date.today()
    tomorrow = today + timedelta(days=1)

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    providers = [
        Provider(name="Dr. Maya Chen", specialty="Family medicine"),
        Provider(name="Dr. Daniel Okafor", specialty="Internal medicine"),
        Provider(name="Dr. Sofia Ramirez", specialty="Paediatrics"),
    ]
    patients = make_patients(today)
    home = {id(p): provider_for(p, providers, today) for p in patients}
    slots = make_slots(providers, today - timedelta(days=PAST_DAYS), tomorrow + timedelta(days=FUTURE_DAYS))
    free = {(s.provider.name, s.start_time): s for s in slots}

    def take_slot(provider, day):
        options = [s for (name, start), s in free.items() if name == provider.name and start.date() == day]
        if not options:
            return None
        slot = rng.choice(options)
        del free[(provider.name, slot.start_time)]
        return slot

    appointments = []

    # Past visits. Each patient has their own habit: most rarely miss, a few often do.
    for patient in patients:
        miss_chance = rng.betavariate(1, 4)  # averages 20%, like the real data
        for _ in range(rng.choices([0, 1, 2, 3, 4], weights=[40, 25, 15, 12, 8])[0]):
            slot = take_slot(home[id(patient)], today - timedelta(days=rng.randint(1, PAST_DAYS)))
            if slot:
                status = AppointmentStatus.NO_SHOW if rng.random() < miss_chance else AppointmentStatus.ATTENDED
                wait = rng.randint(0, 30)
                appointments.append(book(patient, slot, wait, status, sms=wait >= 3 and rng.random() < 0.5))

    # Tomorrow: about 3 in 4 slots booked, one appointment per patient
    booked_tomorrow = set()
    for slot in [s for s in slots if s.start_time.date() == tomorrow]:
        if rng.random() > 0.75:
            continue
        patient = rng.choice(
            [p for p in patients if home[id(p)] is slot.provider and id(p) not in booked_tomorrow]
        )
        booked_tomorrow.add(id(patient))
        del free[(slot.provider.name, slot.start_time)]
        wait = random_wait_days()
        appointments.append(
            book(patient, slot, wait, AppointmentStatus.SCHEDULED, sms=wait >= 3 and rng.random() < 0.5)
        )

    # The next two weeks: about half booked, so there are free slots to move people into
    others = [p for p in patients if id(p) not in booked_tomorrow]
    for slot in [s for s in slots if s.start_time.date() > tomorrow]:
        if rng.random() < 0.5:
            patient = rng.choice([p for p in others if home[id(p)] is slot.provider])
            del free[(slot.provider.name, slot.start_time)]
            appointments.append(book(patient, slot, rng.randint(1, 30), AppointmentStatus.SCHEDULED, sms=False))

    # Waitlist: patients without an appointment tomorrow who want to be seen sooner
    waitlist = [
        WaitlistEntry(
            patient=p,
            provider=home[id(p)],
            wanted_by=tomorrow + timedelta(days=rng.randint(0, 7)),
            created_at=datetime.combine(today - timedelta(days=rng.randint(1, 20)), time(10)),
        )
        for p in rng.sample(others, 12)
    ]

    n_tomorrow = sum(a.slot.start_time.date() == tomorrow for a in appointments)
    n_past = sum(a.slot.start_time.date() < today for a in appointments)

    with SessionLocal() as session:
        session.add_all(providers + patients + slots + appointments + waitlist)
        session.commit()

    print(f"Clinic ready: {len(providers)} providers, {len(patients)} patients, {len(slots)} slots")
    print(f"Appointments: {n_past} past visits, {n_tomorrow} tomorrow ({tomorrow}), "
          f"{len(appointments) - n_past - n_tomorrow} in the next {FUTURE_DAYS} days")
    print(f"Free slots in the next {FUTURE_DAYS} days: "
          f"{sum(start.date() > tomorrow for _, start in free)}, waitlist: {len(waitlist)}")


if __name__ == "__main__":
    main()

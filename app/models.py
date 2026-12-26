"""The clinic's tables.

    providers ──< slots ──< appointments >── patients
        │                       │               │
        └──────< waitlist >─────┼───────────────┘
                                └──< risk_scores

A slot is a bookable time with one provider (Dr. Chen, Tuesday 9:00). An
appointment puts a patient in a slot. A slot with no active appointment is free,
so cancelling or rescheduling frees it automatically and the agent can offer it
to the waitlist. All times are the clinic's local time.
"""

import enum
from datetime import date, datetime

from sqlalchemy import Enum, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class AppointmentStatus(str, enum.Enum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"      # the patient replied "yes, I'll come"
    CANCELLED = "cancelled"
    RESCHEDULED = "rescheduled"  # moved: a new appointment holds the new time
    ATTENDED = "attended"
    NO_SHOW = "no_show"


# Appointments that still hold their slot
ACTIVE_STATUSES = (AppointmentStatus.SCHEDULED, AppointmentStatus.CONFIRMED)


class WaitlistStatus(str, enum.Enum):
    WAITING = "waiting"
    OFFERED = "offered"  # a freed slot was offered, waiting for an answer
    BOOKED = "booked"
    REMOVED = "removed"


def status_column(enum_class):
    # Stored as text with a CHECK rule, so only the listed values are allowed
    return Enum(
        enum_class,
        native_enum=False,
        create_constraint=True,
        values_callable=lambda e: [m.value for m in e],
    )


class Provider(Base):
    __tablename__ = "providers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    specialty: Mapped[str] = mapped_column(String(100))

    slots: Mapped[list["Slot"]] = relationship(back_populates="provider")


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(50))
    last_name: Mapped[str] = mapped_column(String(50))
    phone: Mapped[str] = mapped_column(String(20), unique=True)
    date_of_birth: Mapped[date]
    gender: Mapped[str] = mapped_column(String(1))  # "F" or "M", as in the training data
    # Same health columns the model was trained on
    scholarship: Mapped[bool] = mapped_column(default=False)  # on a welfare programme
    hypertension: Mapped[bool] = mapped_column(default=False)
    diabetes: Mapped[bool] = mapped_column(default=False)
    alcoholism: Mapped[bool] = mapped_column(default=False)
    handicap: Mapped[int] = mapped_column(default=0)  # number of disabilities, 0-4
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    appointments: Mapped[list["Appointment"]] = relationship(back_populates="patient")


class Slot(Base):
    __tablename__ = "slots"
    __table_args__ = (Index("ix_slots_provider_start", "provider_id", "start_time", unique=True),)

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id"))
    start_time: Mapped[datetime]
    end_time: Mapped[datetime]

    provider: Mapped[Provider] = relationship(back_populates="slots")
    appointments: Mapped[list["Appointment"]] = relationship(back_populates="slot")


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        # No double booking: at most one active appointment per slot,
        # enforced by the database itself, not just by our code
        Index(
            "uq_appointments_active_slot",
            "slot_id",
            unique=True,
            postgresql_where="status IN ('scheduled', 'confirmed')",
            sqlite_where="status IN ('scheduled', 'confirmed')",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("slots.id"), index=True)
    booked_at: Mapped[datetime]  # when the appointment was made; gives WaitingDays
    status: Mapped[AppointmentStatus] = mapped_column(
        status_column(AppointmentStatus), default=AppointmentStatus.SCHEDULED
    )
    sms_received: Mapped[bool] = mapped_column(default=False)  # the clinic's standard reminder

    patient: Mapped[Patient] = relationship(back_populates="appointments")
    slot: Mapped[Slot] = relationship(back_populates="appointments")
    risk_scores: Mapped[list["RiskScore"]] = relationship(back_populates="appointment")


class WaitlistEntry(Base):
    __tablename__ = "waitlist"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id"))
    wanted_by: Mapped[date]  # wants a slot on or before this date
    status: Mapped[WaitlistStatus] = mapped_column(
        status_column(WaitlistStatus), default=WaitlistStatus.WAITING
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    patient: Mapped[Patient] = relationship()
    provider: Mapped[Provider] = relationship()


class RiskScore(Base):
    """One row each time the model scores an appointment, so every decision
    the agent makes can be traced back to a score and a model version."""

    __tablename__ = "risk_scores"

    id: Mapped[int] = mapped_column(primary_key=True)
    appointment_id: Mapped[int] = mapped_column(ForeignKey("appointments.id"), index=True)
    risk: Mapped[float]  # 0 to 1, chance of a no-show
    model_version: Mapped[str] = mapped_column(String(50))
    scored_at: Mapped[datetime] = mapped_column(server_default=func.now())

    appointment: Mapped[Appointment] = relationship(back_populates="risk_scores")

"""Database connection.

The database address comes from the DATABASE_URL setting (in .env), so the same
code runs on a local PostgreSQL now and on a hosted one when the app goes live.
"""

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://localhost/clinic_noshow")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    """Parent class of every table in app/models.py."""

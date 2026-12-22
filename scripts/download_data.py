"""Download the "Medical Appointment No Shows" dataset and save it as a CSV file.

Source: OpenML dataset 43439, a copy of the Kaggle dataset by Joni Hoppen and
Aquarela Advanced Analytics. License: CC BY-NC-SA 4.0 (free for non-commercial use).

Run it from the project folder:
    uv run python scripts/download_data.py
"""

import io
import os
import urllib.request
from pathlib import Path

import certifi
import pandas as pd

# Python checks a website's certificate (its "ID card") before downloading.
# Some Mac Python installs can't find the list of trusted certificates;
# certifi provides that list, so the download works on any computer.
os.environ.setdefault("SSL_CERT_FILE", certifi.where())

# OpenML's copy of the dataset in Parquet format (a compact file format for tables)
DATA_URL = "https://data.openml.org/datasets/0004/43439/dataset_43439.pq"
PROJECT_DIR = Path(__file__).resolve().parent.parent
OUT_FILE = PROJECT_DIR / "data" / "raw" / "appointments.csv"


def main() -> None:
    print("Downloading the dataset (about 3 MB, this can take a minute) ...")
    # timeout=120: give up after 2 minutes of silence instead of waiting forever
    with urllib.request.urlopen(DATA_URL, timeout=120) as response:
        file_bytes = response.read()

    table = pd.read_parquet(io.BytesIO(file_bytes))

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUT_FILE, index=False)

    print(f"Saved {len(table):,} appointments with {table.shape[1]} columns to {OUT_FILE}")


if __name__ == "__main__":
    main()

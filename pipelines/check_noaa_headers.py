import csv
import gzip
from pathlib import Path

folder = Path(__file__).resolve().parents[1] / "data" / "raw" / "noaa"
files = sorted(folder.glob("StormEvents_details*.csv.gz"))

if not files:
    raise SystemExit(f"No NOAA files found in {folder}")

reference_columns = None

for file in files:
    with gzip.open(file, "rt", encoding="utf-8-sig", newline="") as stream:
        columns = next(csv.reader(stream))

    matches = reference_columns is None or columns == reference_columns
    print(f"{file.name}: {len(columns)} columns; matches first: {matches}")

    if reference_columns is None:
        reference_columns = columns
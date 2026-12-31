import csv
import gzip
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NOAA_FOLDER = ROOT / "data" / "raw" / "noaa"


def inspect_headers(folder=NOAA_FOLDER):
    folder = Path(folder)
    files = sorted(folder.glob("StormEvents_details*.csv.gz"))

    if not files:
        raise SystemExit(f"No NOAA files found in {folder}")

    reference_columns = None
    results = []

    for file in files:
        with gzip.open(file, "rt", encoding="utf-8-sig", newline="") as stream:
            columns = next(csv.reader(stream))

        matches = reference_columns is None or columns == reference_columns
        results.append(
            {
                "filename": file.name,
                "column_count": len(columns),
                "matches_first": matches,
                "columns": columns,
            }
        )

        if reference_columns is None:
            reference_columns = columns

    return results


def main():
    for result in inspect_headers():
        print(
            f"{result['filename']}: {result['column_count']} columns; "
            f"matches first: {result['matches_first']}"
        )


if __name__ == "__main__":
    main()
from pathlib import Path
import re

import pandas as pd


# ============================================================
# Directories
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = PROJECT_ROOT / "data" / "COL" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "COL" / "processed"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

INPUT_FILE = RAW_DIR / "COL.xlsx"
OUTPUT_FILE = PROCESSED_DIR / "forecasts.csv"


# ============================================================
# Quarter utilities
# ============================================================

def quarter_index(q):
    """
    Convert YYYYQ# to a sequential quarter number.
    """
    m = re.fullmatch(r"(\d{4})Q([1-4])", str(q).strip())

    if not m:
        raise ValueError(f"Invalid quarter: {q}")

    year = int(m.group(1))
    quarter = int(m.group(2))

    return 4 * year + quarter


def quarter_string(q):
    """
    Convert sequential quarter number back to YYYYQ#.
    """
    year = (q - 1) // 4
    quarter = q - 4 * year

    return f"{year}Q{quarter}"


# ============================================================
# Read Colombia workbook
# ============================================================

df = pd.read_excel(INPUT_FILE)

print(f"Reading: {INPUT_FILE}")
print(f"Rows in source workbook: {len(df)}")


# ============================================================
# Identify quarterly forecast columns
# ============================================================

quarter_columns = [
    c for c in df.columns
    if re.fullmatch(r"\d{4}Q[1-4]", str(c))
]

print(f"Quarterly columns found: {len(quarter_columns)}")


# ============================================================
# Convert wide-format workbook to long-format forecasts
# ============================================================

records = []

for _, row in df.iterrows():

    report = str(row["report_date"]).strip()
    variable = str(row["variable"]).strip().upper()

    forecast_start = str(row["forecast_start_date"]).strip()
    forecast_end = str(row["forecast_end_date"]).strip()

    q_report = quarter_index(report)
    q_start = quarter_index(forecast_start)
    q_end = quarter_index(forecast_end)

    for q in range(q_start, q_end + 1):

        target = quarter_string(q)

        if target not in quarter_columns:
            continue

        value = row[target]

        if pd.isna(value):
            continue

        records.append(
            {
                "country": "COL",
                "report": report,
                "target": target,
                "variable": variable,
                "forecast": float(value),
                "h": q - q_report,
            }
        )


# ============================================================
# Create standardized forecast table
# ============================================================

FORECASTS = pd.DataFrame(records)

FORECASTS = FORECASTS.sort_values(
    ["variable", "report", "target"]
).reset_index(drop=True)


# ============================================================
# Save
# ============================================================

FORECASTS.to_csv(OUTPUT_FILE, index=False)

print()
print("=" * 70)
print("Finished")
print("=" * 70)

print(f"Forecast observations: {len(FORECASTS)}")
print()
print(FORECASTS.groupby(["variable", "h"]).size())
print()
print(f"Saved: {OUTPUT_FILE}")
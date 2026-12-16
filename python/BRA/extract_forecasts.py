from pathlib import Path
import re

import pandas as pd


# ============================================================
# Directories
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = PROJECT_ROOT / "data" / "BRA" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "BRA" / "processed"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = PROCESSED_DIR / "forecasts.csv"


# ============================================================
# Quarter utilities
# ============================================================

ROMAN_TO_Q = {
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
}


def quarter_index(q):
    """
    Convert YYYYQ# to sequential quarter number.
    """
    m = re.fullmatch(r"(\d{4})Q([1-4])", str(q).strip())

    if not m:
        raise ValueError(f"Invalid quarter: {q}")

    year = int(m.group(1))
    quarter = int(m.group(2))

    return 4 * year + quarter


# ============================================================
# Determine report vintage from filename
# ============================================================

def report_vintage_from_filename(filename):

    name = Path(filename).stem.lower()

    # YYYYQ#
    m = re.search(r"(20\d{2})[_ -]?q([1-4])", name)

    if m:
        return f"{m.group(1)}Q{m.group(2)}"

    # YYYYMM pattern, e.g. ri202109ani
    m = re.search(r"(20\d{2})(03|06|09|12)", name)

    if m:
        year = int(m.group(1))
        month = int(m.group(2))
        quarter = month // 3

        return f"{year}Q{quarter}"

    raise ValueError(
        f"Could not determine report vintage from filename: {filename}"
    )


# ============================================================
# Helpers
# ============================================================

def clean_string(x):
    if pd.isna(x):
        return ""
    return str(x).strip()


def is_year(x):
    try:
        y = int(float(x))
        return 2000 <= y <= 2100
    except Exception:
        return False


# ============================================================
# Layout A:
# 2021-style row-oriented table
# ============================================================

def parse_row_layout(df, report):

    records = []

    # Find the header row containing Year and Qtr
    header_row = None

    for r in range(df.shape[0]):

        row = [
            clean_string(x)
            for x in df.iloc[r].tolist()
        ]

        row_lower = [x.lower() for x in row]

        if "year" in row_lower and "qtr" in row_lower:
            header_row = r
            break

    if header_row is None:
        return None

    header = [
        clean_string(x)
        for x in df.iloc[header_row].tolist()
    ]

    header_lower = [x.lower() for x in header]

    # Identify Year and Qtr columns
    year_col = header_lower.index("year")
    qtr_col = header_lower.index("qtr")

    # --------------------------------------------------------
    # Identify the current-report projection column.
    #
    # It should be one of the columns after Qtr that contains
    # "IR" or "MPR", but not "Difference".
    #
    # We choose the rightmost such column.
    # --------------------------------------------------------

    candidate_cols = []

    for c, name in enumerate(header):

        lname = name.lower()

        if (
            (" ir" in f" {lname}" or "mpr" in lname)
            and "difference" not in lname
        ):
            candidate_cols.append(c)

    if not candidate_cols:
        return None

    current_col = max(candidate_cols)

    # --------------------------------------------------------
    # Parse rows
    # --------------------------------------------------------

    for r in range(header_row + 1, df.shape[0]):

        year_val = df.iat[r, year_col]
        qtr_val = df.iat[r, qtr_col]

        if not is_year(year_val):
            continue

        year = int(float(year_val))
        qtr_text = clean_string(qtr_val)

        if qtr_text not in ROMAN_TO_Q:
            continue

        quarter = ROMAN_TO_Q[qtr_text]

        forecast_val = df.iat[r, current_col]

        if pd.isna(forecast_val):
            continue

        try:
            forecast = float(forecast_val)
        except Exception:
            continue

        target = f"{year}Q{quarter}"
        h = quarter_index(target) - quarter_index(report)

        records.append(
            {
                "country": "BRA",
                "report": report,
                "target": target,
                "variable": "CPI",
                "forecast": forecast,
                "h": h,
            }
        )

    return records


# ============================================================
# Layout B:
# 2026-style wide table
# ============================================================

def parse_wide_layout(df, report):

    records = []

    # Find IPCA row
    ipca_row = None

    for r in range(df.shape[0]):

        first_cell = clean_string(df.iat[r, 0])

        if first_cell.upper() == "IPCA":
            ipca_row = r
            break

    if ipca_row is None:
        return None

    # Search above IPCA row for year row and quarter row
    year_row = None
    quarter_row = None

    for r in range(ipca_row - 1, -1, -1):

        vals = [
            clean_string(x)
            for x in df.iloc[r].tolist()
        ]

        if quarter_row is None:
            if any(v in ROMAN_TO_Q for v in vals):
                quarter_row = r
                continue

        if year_row is None:
            if any(is_year(v) for v in vals):
                year_row = r
                break

    if year_row is None or quarter_row is None:
        return None

    # Fill years across columns
    years = []
    current_year = None

    for c in range(df.shape[1]):

        value = df.iat[year_row, c]

        if is_year(value):
            current_year = int(float(value))

        years.append(current_year)

    # Parse IPCA projections
    for c in range(1, df.shape[1]):

        qtr_text = clean_string(df.iat[quarter_row, c])

        if qtr_text not in ROMAN_TO_Q:
            continue

        year = years[c]

        if year is None:
            continue

        value = df.iat[ipca_row, c]

        if pd.isna(value):
            continue

        try:
            forecast = float(value)
        except Exception:
            continue

        quarter = ROMAN_TO_Q[qtr_text]

        target = f"{year}Q{quarter}"
        h = quarter_index(target) - quarter_index(report)

        records.append(
            {
                "country": "BRA",
                "report": report,
                "target": target,
                "variable": "CPI",
                "forecast": forecast,
                "h": h,
            }
        )

    return records


# ============================================================
# Process one workbook
# ============================================================

def extract_workbook(xlsx_file):

    report = report_vintage_from_filename(
        xlsx_file.name
    )

    workbook = pd.ExcelFile(xlsx_file)

    if "Tab 2.2.1" not in workbook.sheet_names:
        raise ValueError(
            f"{xlsx_file.name}: Tab 2.2.1 not found"
        )

    df = pd.read_excel(
        xlsx_file,
        sheet_name="Tab 2.2.1",
        header=None
    )

    # Try older row layout first
    records = parse_row_layout(df, report)

    if records:
        layout = "row"
        return records, layout

    # Try newer wide layout
    records = parse_wide_layout(df, report)

    if records:
        layout = "wide"
        return records, layout

    raise ValueError(
        f"{xlsx_file.name}: unrecognized Tab 2.2.1 layout"
    )


# ============================================================
# Main
# ============================================================

def main():

    files = sorted(RAW_DIR.glob("*.xlsx"))

    print(f"Found {len(files)} XLSX files.")
    print()

    all_records = []

    for xlsx_file in files:

        try:

            records, layout = extract_workbook(xlsx_file)

            report = report_vintage_from_filename(
                xlsx_file.name
            )

            print(
                f"{xlsx_file.name}: "
                f"{report}, layout={layout}, "
                f"{len(records)} forecasts"
            )

            all_records.extend(records)

        except Exception as e:

            print(
                f"{xlsx_file.name}: ERROR: {e}"
            )

    # --------------------------------------------------------
    # Create standardized table
    # --------------------------------------------------------

    FORECASTS = pd.DataFrame(all_records)

    if FORECASTS.empty:
        print("No forecasts extracted.")
        return

    FORECASTS = FORECASTS.sort_values(
        ["variable", "report", "target"]
    ).reset_index(drop=True)

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    FORECASTS.to_csv(
        OUTPUT_FILE,
        index=False
    )

    print()
    print("=" * 70)
    print("Finished")
    print("=" * 70)

    print(f"Forecast observations: {len(FORECASTS)}")

    print()
    print("Counts by horizon:")
    print(
        FORECASTS
        .groupby(["variable", "h"])
        .size()
    )

    print()
    print(f"Saved: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
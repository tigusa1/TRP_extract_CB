from pathlib import Path
import re

import pandas as pd
import pdfplumber

# ============================================================
# Directories
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = PROJECT_ROOT / "data" / "THA" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "THA" / "processed"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# Utility functions
# ============================================================

def split_cell(cell):
    """Split a pdfplumber cell containing newline-separated values."""
    if cell is None:
        return []

    return [
        x.strip()
        for x in str(cell).split("\n")
        if x.strip()
    ]

def report_vintage(filename):
    """
    Extract report vintage from names such as:
        MPR_2013_Q1.pdf
        IR_2012_Q4.pdf
    """
    m = re.search(r"(?:MPR|IR)_(\d{4})_Q([1-4])", filename)

    if not m:
        return None

    return f"{m.group(1)}Q{m.group(2)}"

def table_title(table):
    """Return text from the first row of an extracted table."""
    if not table or not table[0]:
        return ""

    return " ".join(
        str(x) for x in table[0]
        if x is not None
    )

# ============================================================
# Parse one BOT probability table
# ============================================================

def parse_probability_table(table, report, variable):
    """
    Convert a BOT probability table returned by pdfplumber
    into long format.

    Handles two BOT layouts:

    1. Row-wise format:
       one row per probability bin

    2. Packed format:
       all bins stored as newline-separated values in one cell,
       with one packed probability cell per target quarter
    """

    if len(table) < 4:
        raise ValueError("Probability table has fewer than four rows.")

    year_row = table[1]
    quarter_row = table[2]

    # --------------------------------------------------------
    # Determine year for each column
    # --------------------------------------------------------

    years = []
    current_year = None

    for cell in year_row:

        if cell is not None:
            s = str(cell).strip()

            if re.fullmatch(r"\d{4}", s):
                current_year = int(s)

        years.append(current_year)

    # --------------------------------------------------------
    # Determine target quarter for each data column
    # --------------------------------------------------------

    targets = {}

    for col in range(1, len(quarter_row)):

        quarter = quarter_row[col]

        if quarter is None:
            continue

        quarter = str(quarter).strip()

        if not re.fullmatch(r"Q[1-4]", quarter):
            continue

        year = years[col]

        if year is None:
            raise ValueError(
                f"{report} {variable}: "
                f"could not determine year for column {col}"
            )

        targets[col] = f"{year}{quarter}"

    if not targets:
        raise ValueError(
            f"{report} {variable}: no target quarters found."
        )

    # --------------------------------------------------------
    # Detect table layout
    # --------------------------------------------------------

    first_data_row = table[3]

    packed_layout = (
        first_data_row[0] is not None
        and "\n" in str(first_data_row[0])
    )

    records = []

    # ========================================================
    # Layout 1: packed format
    #
    # Example:
    #
    # ['> 24\n21-24\n...',
    #  '0\n0\n16\n...',
    #  '0\n0\n0\n...',
    #  ...]
    # ========================================================

    if packed_layout:

        bins = split_cell(first_data_row[0])

        if not bins:
            raise ValueError(
                f"{report} {variable}: no probability bins found."
            )

        for col, target in targets.items():

            probabilities = split_cell(first_data_row[col])

            if len(probabilities) != len(bins):
                raise ValueError(
                    f"{report} {variable} {target}: "
                    f"{len(bins)} bins but "
                    f"{len(probabilities)} probabilities."
                )

            for bin_label, probability in zip(
                bins, probabilities
            ):

                records.append(
                    {
                        "country": "THA",
                        "report": report,
                        "variable": variable,
                        "target": target,
                        "bin": bin_label,
                        "probability": float(probability),
                    }
                )

    # ========================================================
    # Layout 2: row-wise format
    #
    # Example:
    #
    # ['> 24',   '0','0','0',...]
    # ['21-24',  '0','0','0',...]
    # ['18-21',  '0','11','0',...]
    # ...
    # ========================================================

    else:

        for row in table[3:]:

            if not row:
                continue

            bin_cell = row[0]

            if bin_cell is None:
                continue

            bin_label = str(bin_cell).strip()

            if not bin_label:
                continue

            for col, target in targets.items():

                if col >= len(row):
                    continue

                probability = row[col]

                if probability is None:
                    continue

                probability = str(probability).strip()

                if probability == "":
                    continue

                records.append(
                    {
                        "country": "THA",
                        "report": report,
                        "variable": variable,
                        "target": target,
                        "bin": bin_label,
                        "probability": float(probability),
                    }
                )

    return records

# ============================================================
# Extract one PDF
# ============================================================

def extract_pdf(pdf_file):

    report = report_vintage(pdf_file.name)

    if report is None:
        print(f"Skipping unrecognized filename: {pdf_file.name}")
        return [], []

    print(f"Reading {pdf_file.name}")

    gdp_records = []
    cpi_records = []

    with pdfplumber.open(pdf_file) as pdf:

        for page_number, page in enumerate(pdf.pages, start=1):

            tables = page.extract_tables()

            for table in tables:

                title = table_title(table).lower()

                # TEMP: PRINT RAW TABLE
                # if (
                #         "probability distribution" in title
                #         and (
                #         "gdp growth forecast" in title
                #         or "headline inflation forecast" in title
                # )
                # ):
                #     print()
                #     print(f"--- RAW TABLE, page {page_number} ---")
                #     for row in table:
                #         print(row)
                #     print()

                # --------------------------------------------
                # GDP
                # --------------------------------------------

                if (
                        "probability distribution" in title
                        and "gdp growth forecast" in title
                ):

                    print(f"  GDP probability table: page {page_number}")

                    try:
                        records = parse_probability_table(
                            table,
                            report,
                            "GDP"
                        )
                        gdp_records.extend(records)

                    except Exception as e:
                        print(f"    GDP ERROR: {e}")

                # --------------------------------------------
                # Headline inflation
                # --------------------------------------------

                elif (
                        "probability distribution" in title
                        and "headline inflation forecast" in title
                ):

                    print(f"  Headline CPI probability table: page {page_number}")

                    try:
                        records = parse_probability_table(
                            table,
                            report,
                            "CPI"
                        )
                        cpi_records.extend(records)

                    except Exception as e:
                        print(f"    CPI ERROR: {e}")

    return gdp_records, cpi_records

def normalize_bin_label(bin_label):

    s = str(bin_label).strip()

    # Remove percent signs
    s = s.replace("%", "")

    # Normalize whitespace
    s = re.sub(r"\s+", " ", s).strip()

    # Repair malformed open-ended labels caused by PDF extraction
    # Examples:
    #   "> 7 0 1"    -> "> 7"
    #   "> 24 0 0 0" -> "> 24"
    m = re.match(r"^\s*([<>])\s*(-?\d+(?:\.\d+)?)", s)

    if m:
        return f"{m.group(1)} {m.group(2)}"

    # Remove spaces immediately inside parentheses
    s = re.sub(r"\(\s*", "(", s)
    s = re.sub(r"\s*\)", ")", s)

    # Parentheses denote negative values
    s = re.sub(
        r"\((-?\d+(?:\.\d+)?)\)",
        r"\1",
        s
    )

    return s

def bin_midpoint(bin_label):

    s = normalize_bin_label(bin_label)

    # Closed interval, including negative endpoints.
    #
    # Examples:
    #   3-6
    #   -3-0
    #   -4--3

    m = re.fullmatch(
        r"(-?\d+(?:\.\d+)?)\s*-\s*(-?\d+(?:\.\d+)?)",
        s
    )

    if m:
        lo = float(m.group(1))
        hi = float(m.group(2))
        return (lo + hi) / 2

    # Open upper interval

    m = re.fullmatch(
        r">\s*(-?\d+(?:\.\d+)?)",
        s
    )

    if m:
        return ("upper", float(m.group(1)))

    # Open lower interval

    m = re.fullmatch(
        r"<\s*(-?\d+(?:\.\d+)?)",
        s
    )

    if m:
        return ("lower", float(m.group(1)))

    raise ValueError(f"Cannot interpret bin: {bin_label}")

def distribution_midpoints(bin_labels):

    values = [
        bin_midpoint(x)
        for x in bin_labels
    ]

    widths = []

    for label in bin_labels:

        s = normalize_bin_label(label)

        m = re.fullmatch(
            r"(-?\d+(?:\.\d+)?)\s*-\s*(-?\d+(?:\.\d+)?)",
            s
        )

        if m:
            lo = float(m.group(1))
            hi = float(m.group(2))

            width = abs(hi - lo)

            if width > 0:
                widths.append(width)

    if not widths:
        raise ValueError(
            f"Could not determine bin width from: {bin_labels}"
        )

    # BOT normally uses equal-width bins.
    # Median protects us against an odd malformed label.
    width = float(pd.Series(widths).median())

    midpoints = []

    for value in values:

        if isinstance(value, tuple):

            direction, boundary = value

            if direction == "upper":
                midpoint = boundary + width / 2
            else:
                midpoint = boundary - width / 2

        else:
            midpoint = value

        midpoints.append(midpoint)

    return midpoints

def make_point_forecasts(df):

    records = []

    for (country, report, variable, target), g in df.groupby(
        ["country", "report", "variable", "target"]
    ):

        total_probability = g["probability"].sum()

        # Accept small discrepancies caused by rounding
        if not (97 <= total_probability <= 103):
            continue

        try:
            midpoints = distribution_midpoints(g["bin"].tolist())
        except ValueError as e:
            print(
                f"  POINT FORECAST ERROR: "
                f"{report} {variable} {target}: {e}"
            )
            continue

        probabilities = g["probability"].to_numpy()

        forecast = (
            probabilities
            @ pd.Series(midpoints).to_numpy()
            / total_probability
        )

        records.append(
            {
                "country": country,
                "report": report,
                "target": target,
                "variable": variable,
                "forecast": forecast,
                "probability_sum": total_probability,
            }
        )

    return pd.DataFrame(records)

# ============================================================
# Process all BOT PDFs
# ============================================================

def main():

    flag_test = False
    
    if flag_test:        
        test_files = {
            "IR_2012_Q4.pdf",
            "MPR_2013_Q1.pdf",
            "MPR_2026_Q1.pdf",
        }
        pdf_files = sorted(
            p for p in RAW_DIR.glob("*.pdf")
            if p.name in test_files
        )
    else:
        pdf_files = sorted(
            list(RAW_DIR.glob("MPR_*.pdf"))
            + list(RAW_DIR.glob("IR_*.pdf"))
        )

    print(f"Found {len(pdf_files)} PDF files.")
    print()

    all_gdp = []
    all_cpi = []

    for pdf_file in pdf_files:
        try:
            gdp, cpi = extract_pdf(pdf_file)
            all_gdp.extend(gdp)
            all_cpi.extend(cpi)

        except Exception as e:
            print(f"  ERROR: {e}")

        print()

    # --------------------------------------------------------
    # Convert to DataFrames
    # --------------------------------------------------------

    GDP = pd.DataFrame(all_gdp)
    CPI = pd.DataFrame(all_cpi)

    def check_probability_sums(df, name):

        if df.empty:
            return

        check = (
            df.groupby(["report", "target"])["probability"]
            .agg(["count", "sum"])
            .reset_index()
        )

        bad = check[
            (check["sum"] < 97)
            | (check["sum"] > 103)
            ]

        print()
        print(f"{name}: distributions not summing to about 100")

        if bad.empty:
            print("  None")
        else:
            print(bad.to_string(index=False))

    check_probability_sums(GDP, "GDP")
    check_probability_sums(CPI, "CPI")

    def report_summary(df, variable):

        if df.empty:
            return pd.DataFrame()

        x = (
            df.groupby("report")
            .agg(
                n_targets=("target", "nunique"),
                n_rows=("probability", "size")
            )
            .reset_index()
        )

        x["variable"] = variable

        return x

    summary = pd.concat(
        [
            report_summary(GDP, "GDP"),
            report_summary(CPI, "CPI")
        ],
        ignore_index=True
    )

    summary_file = PROCESSED_DIR / "extraction_summary.csv"
    summary.to_csv(summary_file, index=False)

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------
    print("\nGDP counts by report:")
    if not GDP.empty:
        print(GDP.groupby(["report", "target"]).size())

    print("\nCPI counts by report:")
    if not CPI.empty:
        print(CPI.groupby(["report", "target"]).size())

    gdp_file = PROCESSED_DIR / "GDP_probability.csv"
    cpi_file = PROCESSED_DIR / "CPI_probability.csv"

    GDP.to_csv(gdp_file, index=False)
    CPI.to_csv(cpi_file, index=False)

    print("=" * 70)
    print("Finished")
    print("=" * 70)

    print(f"GDP observations: {len(GDP)}")
    print(f"CPI observations: {len(CPI)}")

    print()
    print(f"Saved: {gdp_file}")
    print(f"Saved: {cpi_file}")

    # FORECASTS
    ALL = pd.concat([GDP, CPI], ignore_index=True)

    FORECASTS = make_point_forecasts(ALL)

    def quarter_index(q):
        m = re.fullmatch(r"(\d{4})Q([1-4])", q)

        if not m:
            raise ValueError(f"Invalid quarter: {q}")

        year = int(m.group(1))
        quarter = int(m.group(2))

        return 4 * year + quarter

    FORECASTS["h"] = (
            FORECASTS["target"].map(quarter_index)
            - FORECASTS["report"].map(quarter_index)
    )

    forecast_file = PROCESSED_DIR / "forecasts.csv"
    FORECASTS.to_csv(forecast_file, index=False)

    print()
    print(f"Point forecasts: {len(FORECASTS)}")
    print(f"Saved: {forecast_file}")

if __name__ == "__main__":
    main()
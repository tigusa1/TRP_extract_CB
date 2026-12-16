from pathlib import Path
import re
import numpy as np
import pandas as pd


# ============================================================
# SETTINGS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "ZAF"
    / "raw"
    / "MPR CPI forecasts.xlsx"
)

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "ZAF"
    / "processed"
    / "forecasts_new.csv"
)


# ============================================================
# QUARTER UTILITIES
# ============================================================

def quarter_number(q):
    """
    YYYYQ# -> sequential quarter number
    """

    m = re.fullmatch(
        r"(\d{4})Q([1-4])",
        str(q).strip()
    )

    if m is None:
        raise ValueError(
            f"Cannot parse quarter: {q!r}"
        )

    year = int(m.group(1))
    quarter = int(m.group(2))

    return 4 * year + quarter


def quarter_string(q):
    """
    Sequential quarter number -> YYYYQ#
    """

    year = (q - 1) // 4
    quarter = q - 4 * year

    return f"{year}Q{quarter}"


def month_year_to_quarter(month, year):
    """
    Convert month/year to YYYYQ#.
    """

    quarter = (
        (month - 1) // 3
        + 1
    )

    return f"{year}Q{quarter}"


# ============================================================
# PARSE WORKSHEET NAME
# ============================================================

def parse_sheet_report(sheet_name):
    """
    Examples:

        '2018 Apr' -> report_label='Apr 2018',
                      report='2018Q2'

        '2025 Apr' -> report_label='Apr 2025',
                      report='2025Q2'
    """

    m = re.search(
        r"(20\d{2})\s+"
        r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)",
        str(sheet_name),
        flags=re.IGNORECASE
    )

    if m is None:
        raise ValueError(
            f"Cannot parse sheet name: {sheet_name!r}"
        )

    year = int(m.group(1))

    month_text = (
        m.group(2)
        .title()
    )

    month = pd.to_datetime(
        month_text,
        format="%b"
    ).month

    report = month_year_to_quarter(
        month,
        year
    )

    report_label = (
        f"{month_text} {year}"
    )

    return (
        report_label,
        report
    )


# ============================================================
# CONVERT DATE / QUARTER VALUE TO YYYYQ#
# ============================================================

def value_to_quarter(value):
    """
    Convert various Excel representations to YYYYQ#.

    Handles:
        datetime
        Timestamp
        YYYYQ#
        strings resembling dates
    """

    if pd.isna(value):
        return None


    # Already YYYYQ#
    s = str(value).strip()

    if re.fullmatch(
        r"20\d{2}Q[1-4]",
        s
    ):
        return s


    # Excel/Pandas datetime
    if isinstance(
        value,
        (
            pd.Timestamp,
            np.datetime64
        )
    ):

        dt = pd.Timestamp(value)

        return month_year_to_quarter(
            dt.month,
            dt.year
        )


    # Try date conversion
    dt = pd.to_datetime(
        value,
        errors="coerce"
    )

    if not pd.isna(dt):

        return month_year_to_quarter(
            dt.month,
            dt.year
        )


    return None


# ============================================================
# READ SHEET WITHOUT ASSUMING HEADER ROW
# ============================================================

def read_raw_sheet(
    excel_file,
    sheet_name
):

    return pd.read_excel(
        excel_file,
        sheet_name=sheet_name,
        header=None
    )


# ============================================================
# FIND TEXT IN SHEET
# ============================================================

def contains_text(
    raw,
    text
):
    """
    Return True if text appears anywhere in worksheet.
    """

    target = text.casefold()

    for value in raw.to_numpy().ravel():

        if pd.isna(value):
            continue

        if target in str(value).casefold():
            return True

    return False


# ============================================================
# FIND ROW CONTAINING A TERM
# ============================================================

def find_row_with_text(
    raw,
    terms
):
    """
    Find first row containing all requested terms.
    """

    terms = [
        t.casefold()
        for t in terms
    ]

    for i in range(len(raw)):

        row_text = " ".join(
            str(x)
            for x in raw.iloc[i].tolist()
            if not pd.isna(x)
        ).casefold()

        if all(
            term in row_text
            for term in terms
        ):
            return i

    return None


# ============================================================
# NORMALIZE HEADER TEXT
# ============================================================

def clean_header(x):

    if pd.isna(x):
        return ""

    return (
        str(x)
        .strip()
        .replace("\n", " ")
    )


# ============================================================
# FORMAT 1:
# EXPLICIT FORECAST / CENTRAL PROJECTION COLUMN
# ============================================================

def extract_central_projection(
    raw,
    sheet_name,
    report,
    report_label
):
    """
    Generic extractor for sheets containing columns such as:

        Date / Quarter
        Actual
        Forecast

    or

        Actual / Central projection

    or a forecast Headline column.

    Returns list of records.
    """

    records = []


    # --------------------------------------------------------
    # Search candidate header rows
    # --------------------------------------------------------

    candidate_rows = []

    for i in range(
        min(len(raw), 30)
    ):

        row = [
            clean_header(x)
            for x in raw.iloc[i]
        ]

        joined = (
            " | ".join(row)
            .casefold()
        )

        if (
            "forecast" in joined
            or
            "central projection" in joined
            or
            "headline" in joined
        ):

            candidate_rows.append(i)


    # --------------------------------------------------------
    # Try each candidate
    # --------------------------------------------------------

    for header_row in candidate_rows:

        headers = [
            clean_header(x)
            for x in raw.iloc[
                header_row
            ]
        ]


        # Find date/quarter column
        date_col = None

        for j, h in enumerate(headers):

            hl = h.casefold()

            if (
                "quarter" in hl
                or
                "date" in hl
                or
                "period" in hl
            ):
                date_col = j
                break


        # If no explicit date heading,
        # often first column is the period.
        if date_col is None:
            date_col = 0


        # Find likely central CPI forecast column
        forecast_col = None


        # Highest priority:
        # explicit central projection
        for j, h in enumerate(headers):

            hl = h.casefold()

            if (
                "central projection"
                in hl
            ):
                forecast_col = j
                break


        # Next: headline + forecast
        if forecast_col is None:

            for j, h in enumerate(headers):

                hl = h.casefold()

                if (
                    "headline" in hl
                    and
                    "forecast" in hl
                ):
                    forecast_col = j
                    break


        # Next: plain Forecast
        if forecast_col is None:

            for j, h in enumerate(headers):

                hl = h.casefold()

                if hl == "forecast":
                    forecast_col = j
                    break


        if forecast_col is None:
            continue


        # ----------------------------------------------------
        # Read data below header
        # ----------------------------------------------------

        temp = []

        for i in range(
            header_row + 1,
            len(raw)
        ):

            period_value = (
                raw.iloc[
                    i,
                    date_col
                ]
            )

            forecast_value = (
                raw.iloc[
                    i,
                    forecast_col
                ]
            )


            target = value_to_quarter(
                period_value
            )


            if target is None:
                continue


            value = pd.to_numeric(
                forecast_value,
                errors="coerce"
            )


            if pd.isna(value):
                continue


            temp.append({
                "country":
                    "ZAF",

                "report_label":
                    report_label,

                "report":
                    report,

                "target":
                    target,

                "variable":
                    "CPI",

                "forecast":
                    float(value),

                "source_sheet":
                    sheet_name,
            })


        if temp:
            return temp


    return records


# ============================================================
# FORMAT 2:
# NAMED FORECAST VINTAGE COLUMNS
#
# e.g.
#
# Forecast quarter | Actual | Mar 2019 | Sep 2019
# ============================================================

def extract_named_vintages(
    raw,
    sheet_name
):
    """
    Extract columns whose headers are report vintages such as
    Mar 2019, Sep 2019, Mar 2020.

    This is particularly useful for sheets containing multiple
    historical forecast vintages.
    """

    records = []


    # --------------------------------------------------------
    # Locate a row containing "Actual" and at least one
    # month-year label.
    # --------------------------------------------------------

    for header_row in range(
        min(len(raw), 30)
    ):

        headers = [
            clean_header(x)
            for x in raw.iloc[
                header_row
            ]
        ]


        has_actual = any(
            h.casefold() == "actual"
            for h in headers
        )


        vintage_cols = []


        for j, h in enumerate(headers):

            m = re.fullmatch(
                r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
                r"\s+(20\d{2})",
                h,
                flags=re.IGNORECASE
            )

            if m:

                month_text = (
                    m.group(1)
                    .title()
                )

                year = int(
                    m.group(2)
                )

                month = pd.to_datetime(
                    month_text,
                    format="%b"
                ).month

                report = (
                    month_year_to_quarter(
                        month,
                        year
                    )
                )

                vintage_cols.append(
                    (
                        j,
                        h,
                        report
                    )
                )


        if not has_actual:
            continue


        if not vintage_cols:
            continue


        # ----------------------------------------------------
        # Identify target-quarter column
        # ----------------------------------------------------

        target_col = None

        for j, h in enumerate(headers):

            hl = h.casefold()

            if (
                "forecast quarter"
                in hl
                or
                hl == "quarter"
                or
                "period" in hl
            ):
                target_col = j
                break


        if target_col is None:
            target_col = 0


        # ----------------------------------------------------
        # Extract every vintage column
        # ----------------------------------------------------

        for i in range(
            header_row + 1,
            len(raw)
        ):

            target = value_to_quarter(
                raw.iloc[
                    i,
                    target_col
                ]
            )

            if target is None:
                continue


            for (
                j,
                report_label,
                report
            ) in vintage_cols:

                value = pd.to_numeric(
                    raw.iloc[i, j],
                    errors="coerce"
                )

                if pd.isna(value):
                    continue


                records.append({
                    "country":
                        "ZAF",

                    "report_label":
                        report_label,

                    "report":
                        report,

                    "target":
                        target,

                    "variable":
                        "CPI",

                    "forecast":
                        float(value),

                    "source_sheet":
                        sheet_name,
                })


        if records:
            return records


    return []


# ============================================================
# FORMAT 3:
# NEWER SHEETS WITH HISTORICAL HEADLINE + FORECAST HEADLINE
# ============================================================

def extract_newer_headline_forecast(
    raw,
    sheet_name,
    report,
    report_label
):
    """
    Attempt to identify a newer SARB layout containing
    separate historical and forecast Headline columns.

    The function searches the first ~30 rows for multiple
    occurrences of 'Headline'. The rightmost Headline column
    is treated as the forecast series.
    """

    for header_row in range(
        min(len(raw), 30)
    ):

        headers = [
            clean_header(x)
            for x in raw.iloc[
                header_row
            ]
        ]


        headline_cols = [
            j
            for j, h
            in enumerate(headers)
            if "headline" in h.casefold()
        ]


        if len(headline_cols) < 2:
            continue


        # Historical headline is usually left;
        # forecast headline is usually right.
        forecast_col = (
            headline_cols[-1]
        )


        # Target/date column is normally first column.
        target_col = 0


        records = []


        for i in range(
            header_row + 1,
            len(raw)
        ):

            target = value_to_quarter(
                raw.iloc[
                    i,
                    target_col
                ]
            )


            if target is None:
                continue


            value = pd.to_numeric(
                raw.iloc[
                    i,
                    forecast_col
                ],
                errors="coerce"
            )


            if pd.isna(value):
                continue


            records.append({
                "country":
                    "ZAF",

                "report_label":
                    report_label,

                "report":
                    report,

                "target":
                    target,

                "variable":
                    "CPI",

                "forecast":
                    float(value),

                "source_sheet":
                    sheet_name,
            })


        if records:
            return records


    return []


# ============================================================
# PROCESS ONE SHEET
# ============================================================

def process_sheet(
    excel_file,
    sheet_name
):

    print()
    print("=" * 70)
    print(sheet_name)
    print("=" * 70)


    # --------------------------------------------------------
    # Skip known non-CPI-forecast material
    # --------------------------------------------------------

    if (
        str(sheet_name)
        .strip()
        .casefold()
        == "2023 oct"
    ):

        print(
            "SKIP: inflation expectations sheet"
        )

        return []


    raw = read_raw_sheet(
        excel_file,
        sheet_name
    )


    # --------------------------------------------------------
    # Parse sheet report date
    # --------------------------------------------------------

    try:

        (
            report_label,
            report
        ) = parse_sheet_report(
            sheet_name
        )

    except Exception as e:

        print(
            f"SKIP: cannot parse report date: {e}"
        )

        return []


    # --------------------------------------------------------
    # Strategy 1:
    # named vintage columns
    # --------------------------------------------------------

    records = extract_named_vintages(
        raw,
        sheet_name
    )

    if records:

        print(
            f"Named-vintage format: "
            f"{len(records)} observations"
        )

        return records


    # --------------------------------------------------------
    # Strategy 2:
    # newer historical/forecast headline columns
    # --------------------------------------------------------

    records = (
        extract_newer_headline_forecast(
            raw,
            sheet_name,
            report,
            report_label
        )
    )

    if records:

        print(
            f"Headline forecast format: "
            f"{len(records)} observations"
        )

        return records


    # --------------------------------------------------------
    # Strategy 3:
    # explicit forecast / central projection
    # --------------------------------------------------------

    records = extract_central_projection(
        raw,
        sheet_name,
        report,
        report_label
    )

    if records:

        print(
            f"Central-projection format: "
            f"{len(records)} observations"
        )

        return records


    print(
        "SKIP: no recognized CPI forecast format"
    )

    return []


# ============================================================
# MAIN
# ============================================================

xls = pd.ExcelFile(
    INPUT_FILE
)


print()
print(
    f"Workbook: {INPUT_FILE.name}"
)

print(
    f"Worksheets: {len(xls.sheet_names)}"
)


all_records = []


for sheet_name in xls.sheet_names:

    records = process_sheet(
        INPUT_FILE,
        sheet_name
    )

    all_records.extend(
        records
    )


# ============================================================
# CREATE DATAFRAME
# ============================================================

if not all_records:

    raise RuntimeError(
        "No CPI forecasts were extracted."
    )


F = pd.DataFrame(
    all_records
)


# ============================================================
# FORECAST HORIZON
# ============================================================

F["h"] = [
    quarter_number(target)
    - quarter_number(report)

    for report, target
    in zip(
        F["report"],
        F["target"]
    )
]


# ============================================================
# FORECAST TYPE
# ============================================================

F["forecast_type"] = "forecast"

F.loc[
    F["h"] == 0,
    "forecast_type"
] = "current_quarter"

F.loc[
    F["h"] < 0,
    "forecast_type"
] = "prior_quarter_estimate"


# ============================================================
# REMOVE EXACT DUPLICATES
# ============================================================

before = len(F)


F = F.drop_duplicates(
    subset=[
        "country",
        "report_label",
        "target",
        "variable",
        "forecast",
    ]
).copy()


print()
print(
    f"Exact duplicates removed: "
    f"{before - len(F)}"
)


# ============================================================
# CHECK FOR MULTIPLE VALUES FOR SAME VINTAGE/TARGET
# ============================================================

key = [
    "country",
    "report_label",
    "target",
    "variable",
]


duplicate_key = (
    F.duplicated(
        subset=key,
        keep=False
    )
)


if duplicate_key.any():

    print()
    print("=" * 70)
    print(
        "WARNING: MULTIPLE VALUES FOR SAME "
        "REPORT VINTAGE / TARGET"
    )
    print("=" * 70)

    print(
        F.loc[
            duplicate_key
        ].sort_values(
            key
        )
    )


# ============================================================
# CHECK FOR MULTIPLE MONTHLY VINTAGES MAPPING TO SAME QUARTER
# ============================================================

quarter_key = [
    "country",
    "report",
    "target",
    "variable",
]


# same_quarter = (
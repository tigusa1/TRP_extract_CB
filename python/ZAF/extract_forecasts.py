from pathlib import Path
import re

import pandas as pd


# ============================================================
# Files
# ============================================================

INPUT_FILE = Path(
    "../../data/ZAF/raw/MPR CPI forecasts abbr.xlsx"
)

OUTPUT_FILE = Path(
    "../../data/ZAF/processed/forecasts.csv"
)


# ============================================================
# Quarter utilities
# ============================================================

def quarter_number(q):
    """
    Convert YYYYQ# to a sequential quarter number.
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


def sheet_name_to_report(sheet_name):
    """
    Convert worksheet name to YYYYQ#.

    Handles, for example:

        2026 Apr  -> 2026Q2
        2025 Oct  -> 2025Q4

    Also accepts:
        Apr 2026
        Oct 2025
    """

    s = str(sheet_name).strip()

    # --------------------------------------------
    # YYYY Mon
    # --------------------------------------------

    m = re.fullmatch(
        r"(\d{4})\s+([A-Za-z]+)",
        s
    )

    if m:

        year = int(m.group(1))
        month_text = m.group(2)

    else:

        # ----------------------------------------
        # Mon YYYY
        # ----------------------------------------

        m = re.fullmatch(
            r"([A-Za-z]+)\s+(\d{4})",
            s
        )

        if m is None:
            raise ValueError(
                f"Cannot parse worksheet name: {sheet_name!r}"
            )

        month_text = m.group(1)
        year = int(m.group(2))


    # Convert month name to month number
    dt = pd.to_datetime(
        month_text,
        format="%b",
        errors="coerce"
    )

    if pd.isna(dt):

        dt = pd.to_datetime(
            month_text,
            format="%B",
            errors="coerce"
        )

    if pd.isna(dt):
        raise ValueError(
            f"Cannot parse month in sheet name: {sheet_name!r}"
        )


    month = dt.month

    quarter = (
        (month - 1) // 3
        + 1
    )

    return f"{year}Q{quarter}"


# ============================================================
# Read workbook
# ============================================================

xls = pd.ExcelFile(
    INPUT_FILE
)

print()
print(
    f"Found {len(xls.sheet_names)} worksheets."
)

print()


all_forecasts = []
skipped = []


# ============================================================
# Process each report
# ============================================================

for sheet_name in xls.sheet_names:

    try:

        # --------------------------------------------
        # Report vintage
        # --------------------------------------------

        report = sheet_name_to_report(
            sheet_name
        )


        # --------------------------------------------
        # Read worksheet
        # --------------------------------------------

        T = pd.read_excel(
            INPUT_FILE,
            sheet_name=sheet_name
        )

        # Clean column names
        T.columns = [
            str(c).strip()
            for c in T.columns
        ]


        # --------------------------------------------
        # Required columns
        #
        # Column 2 sometimes says Actual and sometimes
        # Headline, but we do not need it.
        # --------------------------------------------

        if "Date" not in T.columns:
            raise ValueError(
                "No Date column"
            )

        if "Forecast" not in T.columns:
            raise ValueError(
                "No Forecast column"
            )


        # --------------------------------------------
        # Keep forecast observations only
        # --------------------------------------------

        F = T.loc[
            T["Forecast"].notna(),
            [
                "Date",
                "Forecast",
            ]
        ].copy()


        if F.empty:
            raise ValueError(
                "No forecast observations"
            )


        # --------------------------------------------
        # Target quarter
        # --------------------------------------------

        F["target"] = (
            F["Date"]
            .astype(str)
            .str.strip()
        )


        # Validate target-quarter syntax
        valid_target = (
            F["target"]
            .str.fullmatch(
                r"\d{4}Q[1-4]"
            )
        )


        if not valid_target.all():

            bad = F.loc[
                ~valid_target,
                "target"
            ].tolist()

            raise ValueError(
                f"Invalid target quarters: {bad}"
            )


        # --------------------------------------------
        # Forecast value
        # --------------------------------------------

        F["forecast"] = pd.to_numeric(
            F["Forecast"],
            errors="coerce"
        )


        if F["forecast"].isna().any():
            raise ValueError(
                "Non-numeric forecast value"
            )


        # --------------------------------------------
        # Metadata
        # --------------------------------------------

        F["country"] = "ZAF"
        F["report"] = report
        F["variable"] = "CPI"


        # --------------------------------------------
        # Forecast horizon
        # --------------------------------------------

        F["h"] = [
            quarter_number(target)
            - quarter_number(report)

            for target in F["target"]
        ]


        # --------------------------------------------
        # Forecast type
        # --------------------------------------------

        F["forecast_type"] = "forecast"

        F.loc[
            F["h"] == 0,
            "forecast_type"
        ] = "current_quarter"

        F.loc[
            F["h"] < 0,
            "forecast_type"
        ] = "prior_quarter_estimate"


        # --------------------------------------------
        # Final columns
        # --------------------------------------------

        F = F[
            [
                "country",
                "report",
                "target",
                "variable",
                "forecast",
                "h",
                "forecast_type",
            ]
        ]


        all_forecasts.append(
            F
        )


        print(
            f"OK    {sheet_name:12s} "
            f"report={report}  "
            f"{len(F):2d} forecasts  "
            f"h={F['h'].min():2d} to {F['h'].max():2d}"
        )


    except Exception as e:

        skipped.append(
            (
                sheet_name,
                str(e)
            )
        )

        print(
            f"SKIP  {sheet_name:12s} "
            f"{e}"
        )


# ============================================================
# Combine
# ============================================================

if not all_forecasts:

    raise RuntimeError(
        "No forecast data were extracted."
    )


FALL = pd.concat(
    all_forecasts,
    ignore_index=True
)


# ============================================================
# Check duplicates
# ============================================================

key = [
    "country",
    "report",
    "target",
    "variable",
]


duplicates = FALL[
    FALL.duplicated(
        subset=key,
        keep=False
    )
]


if not duplicates.empty:

    print()
    print("=" * 70)
    print("WARNING: DUPLICATE FORECASTS")
    print("=" * 70)

    print(
        duplicates.sort_values(
            [
                "report",
                "target",
            ]
        )
    )

    # For this workbook there should normally be no duplicates.
    # Keep the last one if any occur.
    FALL = FALL.drop_duplicates(
        subset=key,
        keep="last"
    )


# ============================================================
# Sort
# ============================================================

FALL = (
    FALL.sort_values(
        [
            "report",
            "target",
        ]
    )
    .reset_index(
        drop=True
    )
)


# ============================================================
# Diagnostics
# ============================================================

print()
print("=" * 70)
print("FORECAST COUNTS BY REPORT")
print("=" * 70)

print(
    FALL.groupby(
        "report"
    ).size()
)


print()
print("=" * 70)
print("FORECAST HORIZONS")
print("=" * 70)

print(
    FALL.groupby(
        "report"
    )["h"].agg(
        [
            "min",
            "max",
            "count",
        ]
    )
)


print()
print("=" * 70)
print("PRIOR-QUARTER ESTIMATES")
print("=" * 70)

print(
    FALL.loc[
        FALL["h"] < 0
    ]
)


# ============================================================
# Save
# ============================================================

OUTPUT_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)


FALL.to_csv(
    OUTPUT_FILE,
    index=False
)


print()
print("=" * 70)
print("FINISHED")
print("=" * 70)

print(
    f"Forecast rows: {len(FALL)}"
)

print(
    f"Skipped sheets: {len(skipped)}"
)

print()
print(
    f"Written to:\n{OUTPUT_FILE}"
)


if skipped:

    print()
    print("Skipped worksheets:")

    for sheet, error in skipped:

        print(
            f"  {sheet}: {error}"
        )
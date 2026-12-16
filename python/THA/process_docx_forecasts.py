from pathlib import Path
import re

import pandas as pd
from docx import Document


# ============================================================
# Paths
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

EXTRACTED_DIR = (
    PROJECT_ROOT / "data" / "THA" / "raw"
)

OUTPUT_FILE = (
    PROJECT_ROOT / "data" / "THA" / "processed"
    / "forecasts_new.csv"
)


# ============================================================
# Quarter utilities
# ============================================================

def quarter_number(q):
    """
    Convert YYYYQ# to sequential quarter number.
    """
    m = re.fullmatch(
        r"(20\d{2})Q([1-4])",
        q
    )

    if m is None:
        raise ValueError(q)

    year = int(m.group(1))
    quarter = int(m.group(2))

    return 4 * year + quarter


def quarter_string(q):
    """
    Convert sequential quarter number to YYYYQ#.
    """
    year = (q - 1) // 4
    quarter = q - 4 * year

    return f"{year}Q{quarter}"


# ============================================================
# Report vintage from filename
# ============================================================

def parse_report_from_filename(file):

    name = Path(file).name

    # Ignores things such as "_page55"
    m = re.search(
        r"MPR_(20\d{2})_Q([1-4])",
        name,
        flags=re.IGNORECASE
    )

    if m is None:
        raise ValueError(
            f"Cannot determine report vintage: {name}"
        )

    return (
        f"{m.group(1)}Q{m.group(2)}"
    )


# ============================================================
# Bin parser
# ============================================================

def parse_bin(bin_label):

    s = bin_label.strip()

    if s.startswith(">"):

        x = float(
            s[1:].strip()
        )

        return "upper", x, None

    if s.startswith("<"):

        x = float(
            s[1:].strip()
        )

        return "lower", None, x

    s2 = (
        s.replace("(", "")
         .replace(")", "")
    )

    m = re.fullmatch(
        r"\s*"
        r"(-?\d+(?:\.\d+)?)"
        r"\s*-\s*"
        r"(-?\d+(?:\.\d+)?)"
        r"\s*",
        s2
    )

    if m is None:
        raise ValueError(
            f"Cannot parse bin {bin_label!r}"
        )

    return (
        "closed",
        float(m.group(1)),
        float(m.group(2))
    )


# ============================================================
# Add bin midpoints
# ============================================================

def add_bin_midpoints(T):

    T = T.copy()

    width = None

    for s in T["bin"].drop_duplicates():

        kind, lo, hi = parse_bin(s)

        if kind == "closed":

            width = abs(hi - lo)
            break

    if width is None:
        raise ValueError(
            "Cannot determine bin width."
        )

    def midpoint(s):

        kind, lo, hi = parse_bin(s)

        if kind == "upper":
            return lo + width / 2

        if kind == "lower":
            return hi - width / 2

        return (lo + hi) / 2

    T["midpoint"] = (
        T["bin"].apply(midpoint)
    )

    return T


# ============================================================
# Convert probability distribution to point forecasts
# ============================================================

def probability_point_forecasts(T):

    T = add_bin_midpoints(T)

    result = []

    for target, G in T.groupby(
        "target",
        sort=False
    ):

        probability_sum = (
            G["probability"].sum()
        )

        forecast = (
            (
                G["probability"]
                * G["midpoint"]
            ).sum()
            / probability_sum
        )

        result.append({
            "target": target,
            "forecast": forecast,
            "probability_sum": probability_sum,
        })

    return pd.DataFrame(result)


# ============================================================
# Parse clean CPI Word-table format
# ============================================================

def parse_CPI_docx(file):

    doc = Document(file)

    # --------------------------------------------------------
    # Find probability table.
    #
    # We require at least:
    #
    # 2 header rows
    # 14 probability rows
    # headline + core sections
    # --------------------------------------------------------

    candidates = []

    for table in doc.tables:

        if (
            len(table.rows) >= 16
            and len(table.columns) >= 18
        ):
            candidates.append(table)

    if not candidates:
        raise ValueError(
            "No suitable CPI probability table."
        )

    # For now, use first plausible table.
    # If it doesn't work, the file will simply be skipped.
    table = candidates[0]


    # --------------------------------------------------------
    # Header rows
    # --------------------------------------------------------

    year_row = [
        c.text.strip()
        for c in table.rows[0].cells
    ]

    quarter_row = [
        c.text.strip()
        for c in table.rows[1].cells
    ]


    # --------------------------------------------------------
    # Locate headline CPI section.
    #
    # Column 0 should be "%"
    # followed by quarter columns.
    # --------------------------------------------------------

    if year_row[0] != "%":
        raise ValueError(
            "Unexpected CPI table layout."
        )


    # Count consecutive quarter headings after column 0
    quarter_columns = []

    for j in range(
        1,
        len(quarter_row)
    ):

        q = quarter_row[j]

        if re.fullmatch(
            r"Q[1-4]",
            q
        ):

            quarter_columns.append(j)

        elif quarter_columns:

            # End of headline section
            break


    if len(quarter_columns) < 4:
        raise ValueError(
            "Could not identify headline CPI quarter columns."
        )


    n_targets = len(
        quarter_columns
    )


    # --------------------------------------------------------
    # Construct target quarters.
    #
    # Use report quarter as first target.
    # This has matched the recent BOT tables.
    # --------------------------------------------------------

    report = parse_report_from_filename(
        file
    )

    q0 = quarter_number(
        report
    )

    targets = [
        quarter_string(q0 + j)
        for j in range(n_targets)
    ]


    # --------------------------------------------------------
    # Verify displayed quarter labels
    # --------------------------------------------------------

    expected_q = [
        f"Q{quarter_number(t) - 4 * ((quarter_number(t)-1)//4)}"
        for t in targets
    ]

    actual_q = [
        quarter_row[j]
        for j in quarter_columns
    ]

    # Remove an accidental duplicate of the first quarter
    # introduced by some Word conversions.
    if (
            len(actual_q) >= 2
            and actual_q[0] == actual_q[1]
    ):
        actual_q = actual_q[1:]
        quarter_columns = quarter_columns[1:]
        n_targets = len(quarter_columns)

        targets = [
            quarter_string(q0 + j)
            for j in range(n_targets)
        ]

        expected_q = [
            f"Q{quarter_number(t) - 4 * ((quarter_number(t) - 1) // 4)}"
            for t in targets
        ]

    if actual_q != expected_q:

        raise ValueError(
            f"Quarter headings do not match report: "
            f"{actual_q}"
        )


    # --------------------------------------------------------
    # Extract probability rows
    # --------------------------------------------------------

    records = []

    for row in table.rows[2:]:

        cells = [
            c.text.strip()
            for c in row.cells
        ]

        bin_label = cells[0]

        if not (
            bin_label.startswith(">")
            or bin_label.startswith("<")
            or "-" in bin_label
        ):
            continue

        # Verify that bin itself can be parsed
        parse_bin(bin_label)

        probabilities = []

        for j in quarter_columns:

            probabilities.append(
                float(cells[j])
            )


        if len(probabilities) != n_targets:
            raise ValueError(
                f"Wrong number of probabilities "
                f"for {bin_label}"
            )


        for target, p in zip(
            targets,
            probabilities
        ):

            records.append({
                "target": target,
                "bin": bin_label,
                "probability": p,
            })


    T = pd.DataFrame(records)

    if T.empty:
        raise ValueError(
            "No CPI probability data extracted."
        )


    # --------------------------------------------------------
    # Validation
    # --------------------------------------------------------

    check = (
        T.groupby("target")[
            "probability"
        ]
        .agg(["count", "sum"])
    )


    # Require same number of bins in every target
    if check["count"].nunique() != 1:

        raise ValueError(
            f"Inconsistent bin counts:\n{check}"
        )


    # Require approximately 100%
    if (
        (check["sum"] < 97)
        |
        (check["sum"] > 103)
    ).any():

        raise ValueError(
            f"Probability sums outside tolerance:\n{check}"
        )


    return T


# ============================================================
# Process one file
# ============================================================

def process_file(file):

    report = parse_report_from_filename(
        file
    )

    # For today's quick run, these Word files are CPI pages.
    T = parse_CPI_docx(
        file
    )

    F = probability_point_forecasts(
        T
    )


    # --------------------------------------------------------
    # Metadata
    # --------------------------------------------------------

    F["country"] = "THA"
    F["report"] = report
    F["variable"] = "CPI"

    F["forecast_horizon"] = [
        quarter_number(target)
        - quarter_number(report)
        for target in F["target"]
    ]

    F["source_file"] = (
        Path(file).name
    )


    # Rearrange columns
    F = F[
        [
            "country",
            "report",
            "variable",
            "target",
            "forecast_horizon",
            "forecast",
            "probability_sum",
            "source_file",
        ]
    ]

    return F


# ============================================================
# Main batch processing
# ============================================================

files = sorted(
    EXTRACTED_DIR.glob(
        "MPR_*.docx"
    )
)


print()
print(
    f"Found {len(files)} Word files."
)

print()


all_forecasts = []

successful = []
skipped = []


for file in files:

    try:

        F = process_file(
            file
        )

        all_forecasts.append(
            F
        )

        successful.append(
            file.name
        )

        print(
            f"OK    {file.name:40s} "
            f"{len(F):2d} forecasts"
        )


    except Exception as e:

        skipped.append(
            (
                file.name,
                str(e)
            )
        )

        print(
            f"SKIP  {file.name:40s} "
            f"{e}"
        )


# ============================================================
# Combine and save
# ============================================================

if not all_forecasts:

    raise RuntimeError(
        "No files were successfully processed."
    )


FALL = pd.concat(
    all_forecasts,
    ignore_index=True
)


FALL = FALL.sort_values(
    [
        "report",
        "variable",
        "target",
    ]
).reset_index(
    drop=True
)


OUTPUT_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)


FALL.to_csv(
    OUTPUT_FILE,
    index=False
)


# ============================================================
# Summary
# ============================================================

print()
print("=" * 70)
print("FINISHED")
print("=" * 70)

print(
    f"Successful files: {len(successful)}"
)

print(
    f"Skipped files:    {len(skipped)}"
)

print(
    f"Forecast rows:    {len(FALL)}"
)

print()
print(
    f"Written to:\n{OUTPUT_FILE}"
)


print()
print("Forecast counts:")

print(
    FALL.groupby(
        [
            "report",
            "variable",
        ]
    ).size()
)


if skipped:

    print()
    print("Skipped files:")

    for name, error in skipped:

        print(
            f"  {name}"
        )

        print(
            f"      {error}"
        )
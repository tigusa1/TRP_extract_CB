from pathlib import Path
from docx import Document
import re
import pandas as pd

def parse_CPI_probability_docx_v2(file):
    """
    Parse headline CPI probability distribution from the
    Word format where the probability table is stored as:

        16 rows x 18 columns

    Columns:
        0       headline CPI bin
        1:9     headline CPI probabilities
        9       core CPI bin
        10:18   core CPI probabilities

    Returns:
        target, bin, probability
    """

    doc = Document(file)

    # ========================================================
    # Find the 18-column probability table
    # ========================================================

    table = None

    for candidate in doc.tables:

        if (
            len(candidate.rows) >= 3
            and len(candidate.columns) >= 18
        ):
            table = candidate
            break

    if table is None:
        raise ValueError(
            "Could not find CPI probability table."
        )

    print(
        f"Word table: "
        f"{len(table.rows)} rows x "
        f"{len(table.columns)} columns"
    )


    # ========================================================
    # Read first two header rows
    # ========================================================

    year_row = [
        c.text.strip()
        for c in table.rows[0].cells
    ]

    quarter_row = [
        c.text.strip()
        for c in table.rows[1].cells
    ]


    # Headline CPI occupies columns 0:9
    headline_years = year_row[:9]
    headline_quarters = quarter_row[:9]


    # ========================================================
    # Determine targets
    # ========================================================

    current_year = None
    targets = []

    for j in range(1, 9):

        if headline_years[j]:

            current_year = int(
                headline_years[j]
            )

        q = headline_quarters[j]

        if not q:
            raise ValueError(
                f"Missing quarter in column {j}"
            )

        targets.append(
            f"{current_year}{q}"
        )


    print(
        "Targets:",
        targets
    )


    # ========================================================
    # Extract headline CPI
    # ========================================================

    records = []


    # Rows 0 and 1 are headers.
    # Remaining 14 rows are probability bins.
    for row in table.rows[2:]:

        cells = [
            c.text.strip()
            for c in row.cells
        ]

        bin_label = cells[0]

        if not bin_label:
            continue

        probabilities = cells[1:9]


        if len(probabilities) != 8:
            raise ValueError(
                f"Expected 8 probabilities "
                f"for {bin_label}"
            )


        for target, value in zip(
            targets,
            probabilities
        ):

            records.append({
                "target": target,
                "bin": bin_label,
                "probability": float(value),
            })


    T = pd.DataFrame(records)


    # ========================================================
    # Validation
    # ========================================================

    print()
    print(
        f"Extracted observations: {len(T)}"
    )

    print()
    print("Bins:")

    print(
        T["bin"]
        .drop_duplicates()
        .tolist()
    )


    check = (
        T.groupby("target")[
            "probability"
        ]
        .agg(["count", "sum"])
    )


    print()
    print("Probability counts and sums:")
    print(check)


    bad = check[
        (check["sum"] < 97)
        |
        (check["sum"] > 103)
    ]


    if bad.empty:

        print()
        print(
            "All probability sums are "
            "between 97 and 103."
        )

    else:

        print()
        print(
            "WARNING: suspicious probability sums:"
        )

        print(bad)


    return T

def parse_CPI_probability_docx(file):
    """
    Parse the headline CPI probability distribution from a
    BOT Word page containing side-by-side headline and core
    inflation probability tables.

    Returns long-format DataFrame:

        target
        bin
        probability
    """

    doc = Document(file)

    # ========================================================
    # Find quarter headings for headline inflation
    # ========================================================

    paragraphs = [
        p.text.strip()
        for p in doc.paragraphs
    ]

    quarter_index = None

    for i, text in enumerate(paragraphs):

        q = re.findall(
            r"\bQ[1-4]\b",
            text
        )

        if len(q) >= 4:

            quarter_index = i
            quarters = q
            break

    if quarter_index is None:
        raise ValueError(
            "Could not find quarter headings."
        )

    n_columns = len(quarters)

    print(
        f"Forecast columns: {n_columns}"
    )

    print(
        "Quarter headings:",
        quarters
    )


    # ========================================================
    # Find years immediately above quarter headings
    # ========================================================

    years = []

    for i in range(
        max(0, quarter_index - 3),
        quarter_index
    ):

        years.extend(
            re.findall(
                r"\b20\d{2}\b",
                paragraphs[i]
            )
        )

    if not years:
        raise ValueError(
            "Could not identify years."
        )

    years = [
        int(y)
        for y in years
    ]

    print(
        "Years:",
        years
    )


    # ========================================================
    # Construct target quarters sequentially
    # ========================================================

    first_year = years[0]

    first_q = int(
        quarters[0][1]
    )

    q0 = (
        4 * first_year
        + first_q
    )

    targets = []

    for j in range(n_columns):

        q = q0 + j

        year = (q - 1) // 4
        quarter = q - 4 * year

        targets.append(
            f"{year}Q{quarter}"
        )

    print(
        "Targets:",
        targets
    )


    # ========================================================
    # Find Word table containing headline CPI
    # ========================================================

    if not doc.tables:
        raise ValueError(
            "No Word tables found."
        )

    # Search rather than simply assuming table 0
    table = None

    for candidate in doc.tables:

        if len(candidate.rows) == 0:
            continue

        first_cell = (
            candidate.rows[0]
            .cells[0]
            .text
            .strip()
        )

        if first_cell.startswith(">"):
            table = candidate
            break

    if table is None:
        raise ValueError(
            "Could not find probability table."
        )


    # ========================================================
    # Inspect table dimensions
    # ========================================================

    n_rows = len(table.rows)
    n_word_columns = len(table.columns)

    print(
        f"Word table: "
        f"{n_rows} rows x "
        f"{n_word_columns} columns"
    )


    # ========================================================
    # Extract headline inflation
    #
    # Layout in this document:
    #
    #   col 0      = headline CPI bin
    #   cols 1:N   = headline probabilities
    #   next col   = blank separator
    #   remaining = core CPI table
    #
    # ========================================================

    records = []

    for row in table.rows:

        cells = [
            cell.text.strip()
            for cell in row.cells
        ]

        bin_label = cells[0]

        if not bin_label:
            continue

        # Headline probabilities are immediately after bin
        prob_cells = cells[
            1:
            1 + n_columns
        ]

        if len(prob_cells) != n_columns:
            raise ValueError(
                f"Expected {n_columns} probabilities "
                f"for bin {bin_label}"
            )

        for j, text in enumerate(prob_cells):

            try:
                probability = float(text)

            except ValueError:

                raise ValueError(
                    f"Could not parse probability "
                    f"{text!r} for bin {bin_label}"
                )

            records.append({
                "target": targets[j],
                "bin": bin_label,
                "probability": probability,
            })


    T = pd.DataFrame(records)


    # ========================================================
    # Validation
    # ========================================================

    print()
    print(
        f"Extracted observations: {len(T)}"
    )

    print()
    print("Bins:")
    print(
        T["bin"]
        .drop_duplicates()
        .tolist()
    )

    print()
    print("Probability counts and sums:")

    check = (
        T.groupby("target")[
            "probability"
        ]
        .agg(["count", "sum"])
    )

    print(check)


    # Flag questionable columns
    bad = check[
        (check["sum"] < 97)
        |
        (check["sum"] > 103)
    ]

    if len(bad) == 0:

        print()
        print(
            "All probability sums are "
            "between 97 and 103."
        )

    else:

        print()
        print(
            "WARNING: suspicious columns:"
        )

        print(bad)


    return T

def add_bin_midpoints(T):

    T = T.copy()

    bins = (
        T["bin"]
        .drop_duplicates()
        .tolist()
    )

    # Infer width from first closed interval
    width = None

    for s in bins:

        if s.startswith(">") or s.startswith("<"):
            continue

        nums = re.findall(
            r"-?\d+(?:\.\d+)?",
            s
        )

        if len(nums) == 2:

            lo = float(nums[0])
            hi = float(nums[1])

            width = abs(hi - lo)
            break

    if width is None:
        raise ValueError(
            "Could not infer bin width."
        )

    print(f"Bin width: {width}")


    def midpoint(s):

        nums = re.findall(
            r"-?\d+(?:\.\d+)?",
            s
        )

        if s.startswith(">"):

            x = float(nums[0])
            return x + width / 2

        if s.startswith("<"):

            x = float(nums[0])
            return x - width / 2

        if len(nums) != 2:
            raise ValueError(
                f"Cannot parse bin {s}"
            )

        lo = float(nums[0])
        hi = float(nums[1])

        return (lo + hi) / 2


    T["midpoint"] = (
        T["bin"].apply(midpoint)
    )

    return T

def parse_bin(bin_label):
    """
    Parse BOT probability bin.

    Returns:
        kind, lo, hi

    Examples:
        > 10              -> ("upper", 10, None)
        9.0-10.0          -> ("closed", 9, 10)
        (-1.0)-0.0        -> ("closed", -1, 0)
        (-2.0)-(-1.0)     -> ("closed", -2, -1)
        < -2              -> ("lower", None, -2)
    """

    s = bin_label.strip()


    # ========================================================
    # Open upper bin
    # ========================================================

    if s.startswith(">"):

        x = float(
            s[1:].strip()
        )

        return (
            "upper",
            x,
            None
        )


    # ========================================================
    # Open lower bin
    # ========================================================

    if s.startswith("<"):

        x = float(
            s[1:].strip()
        )

        return (
            "lower",
            None,
            x
        )


    # ========================================================
    # Closed interval
    #
    # Remove parentheses first:
    #
    # (-2.0)-(-1.0)
    #
    # becomes
    #
    # -2.0--1.0
    #
    # Then use a regex explicitly expecting two numbers.
    # ========================================================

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
            f"Could not parse bin: {bin_label!r}"
        )


    lo = float(
        m.group(1)
    )

    hi = float(
        m.group(2)
    )


    return (
        "closed",
        lo,
        hi
    )

def add_bin_midpoints(T):

    T = T.copy()

    bins = (
        T["bin"]
        .drop_duplicates()
        .tolist()
    )


    # ========================================================
    # Infer width from first closed interval
    # ========================================================

    width = None


    for s in bins:

        kind, lo, hi = parse_bin(s)

        if kind == "closed":

            width = abs(
                hi - lo
            )

            break


    if width is None:

        raise ValueError(
            "Could not infer bin width."
        )


    print(
        f"Bin width: {width}"
    )


    # ========================================================
    # Midpoint
    # ========================================================

    def midpoint(s):

        kind, lo, hi = parse_bin(s)


        if kind == "upper":

            return (
                lo + width / 2
            )


        if kind == "lower":

            return (
                hi - width / 2
            )


        return (
            lo + hi
        ) / 2


    T["midpoint"] = (
        T["bin"]
        .apply(midpoint)
    )


    return T

def probability_point_forecasts(T):

    T = add_bin_midpoints(T)

    results = []


    for target, G in T.groupby(
        "target",
        sort=False
    ):

        probability_sum = (
            G["probability"]
            .sum()
        )


        forecast = (
            (
                G["probability"]
                * G["midpoint"]
            ).sum()
            / probability_sum
        )


        results.append({
            "target":
                target,

            "forecast":
                forecast,

            "probability_sum":
                probability_sum,
        })


    return pd.DataFrame(
        results
    )

file = Path(
    # "../../data/THA/raw/MPR_2026_Q1 CPI.docx"
    "../../data/THA/raw/MPR_2026_Q1_page55.docx"
)

TCPI = parse_CPI_probability_docx_v2(
    file
)

FCPI = probability_point_forecasts(
    TCPI
)

# print()
# print(TCPI)

print()
print(FCPI)

# DIAGNOSTIC
TCPI2 = add_bin_midpoints(TCPI)

print(
    TCPI2[
        ["bin", "midpoint"]
    ]
    .drop_duplicates()
)
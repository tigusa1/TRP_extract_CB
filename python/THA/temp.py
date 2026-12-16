from pathlib import Path
from docx import Document
import re
import pandas as pd


def parse_probability_docx(file):
    """
    Parse a Word file containing one BOT probability distribution table.

    Assumes:
      - one paragraph contains Q1/Q2/Q3/Q4 headings
      - bin labels begin with > and end with <
      - probability data follow the bin labels
      - Word may split forecast columns into several horizontal blocks
      - each block contains exactly one paragraph per probability bin
    """

    doc = Document(file)

    paragraphs = [
        p.text.strip()
        for p in doc.paragraphs
    ]


    # ========================================================
    # Find quarter-heading paragraph
    # ========================================================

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
    # Find years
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
    # Construct target quarters
    #
    # First quarter is associated with first year.
    # Remaining targets advance sequentially.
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

        quarter = (
            q - 4 * year
        )

        targets.append(
            f"{year}Q{quarter}"
        )


    print(
        "Targets:",
        targets
    )


    # ========================================================
    # Find probability-bin labels
    # ========================================================

    first_bin = None
    last_bin = None


    for i, text in enumerate(paragraphs):

        if text.startswith(">"):
            first_bin = i
            break


    if first_bin is None:
        raise ValueError(
            "Could not find first > bin."
        )


    for i in range(
        first_bin,
        len(paragraphs)
    ):

        if paragraphs[i].startswith("<"):
            last_bin = i
            break


    if last_bin is None:
        raise ValueError(
            "Could not find last < bin."
        )


    bins = [
        paragraphs[i]
        for i in range(
            first_bin,
            last_bin + 1
        )
    ]


    n_bins = len(bins)

    print(
        f"Probability bins: {n_bins}"
    )

    print(
        bins
    )


    # ========================================================
    # Read numerical paragraphs after bins
    # ========================================================

    numeric_rows = []


    for i in range(
        last_bin + 1,
        len(paragraphs)
    ):

        text = paragraphs[i]

        if not text:
            continue


        parts = text.split("\t")


        try:

            values = [
                float(x)
                for x in parts
            ]

        except ValueError:

            # Once numerical table data have started,
            # stop at footer/non-table material.
            if numeric_rows:
                break

            continue


        numeric_rows.append(
            values
        )


    # ========================================================
    # Word stores the matrix in horizontal blocks.
    #
    # Each block has n_bins paragraphs.
    # Example for this report:
    #
    #   14 rows x 2 columns
    #   14 rows x 2 columns
    #   14 rows x 4 columns
    #
    # ========================================================

    if (
        len(numeric_rows)
        % n_bins
        != 0
    ):

        raise ValueError(
            f"Found {len(numeric_rows)} numerical rows "
            f"for {n_bins} bins."
        )


    n_blocks = (
        len(numeric_rows)
        // n_bins
    )


    print(
        f"Data blocks: {n_blocks}"
    )


    blocks = []

    for b in range(n_blocks):

        block = numeric_rows[
            b * n_bins:
            (b + 1) * n_bins
        ]

        # Number of columns in this block
        widths = [
            len(row)
            for row in block
        ]


        if len(set(widths)) != 1:

            raise ValueError(
                f"Inconsistent row widths "
                f"in block {b + 1}: {widths}"
            )


        print(
            f"Block {b + 1}: "
            f"{n_bins} rows x "
            f"{widths[0]} columns"
        )


        blocks.append(
            block
        )


    # ========================================================
    # Reconstruct complete rows
    # ========================================================

    matrix = []


    for i in range(n_bins):

        row = []

        for block in blocks:

            row.extend(
                block[i]
            )


        if len(row) != n_columns:

            raise ValueError(
                f"Bin {bins[i]} has "
                f"{len(row)} probabilities; "
                f"expected {n_columns}."
            )


        matrix.append(
            row
        )


    # ========================================================
    # Long-format output
    # ========================================================

    records = []


    for i, bin_label in enumerate(bins):

        for j, target in enumerate(targets):

            records.append({
                "target":
                    target,

                "bin":
                    bin_label,

                "probability":
                    matrix[i][j],
            })


    T = pd.DataFrame(
        records
    )


    # ========================================================
    # Validation
    # ========================================================

    print()
    print("Probability sums:")
    print(
        T.groupby("target")[
            "probability"
        ].sum()
    )


    return T

file = Path(
    "../../data/THA/raw/MPR_2024_Q4.docx"
)

T = parse_probability_docx(file)

print()
print(T)
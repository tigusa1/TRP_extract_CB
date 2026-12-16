from pathlib import Path
import re

import numpy as np
import pandas as pd
import pdfplumber


# ============================================================
# Directories
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = PROJECT_ROOT / "data" / "PER" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "PER" / "processed"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = PROCESSED_DIR / "forecasts.csv"
LOG_FILE = PROCESSED_DIR / "extraction_log.csv"


# ============================================================
# Settings
# ============================================================

# We are interested in forecasts beginning with the report
# quarter. The MATLAB analysis can subsequently use h >= 1.
MIN_HORIZON = 0

# Maximum horizon worth retaining.
MAX_HORIZON = 12


# ============================================================
# Month / quarter utilities
# ============================================================

MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}


def quarter_index(q):
    """
    Convert YYYYQ# to sequential quarter number.
    """

    m = re.fullmatch(
        r"(\d{4})Q([1-4])",
        str(q).strip()
    )

    if not m:
        raise ValueError(
            f"Invalid quarter: {q}"
        )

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


def report_quarter_from_filename(filename):
    """
    Convert report filename to report quarter.

    Examples:

        inflation-report-march-2013.pdf
            -> 2013Q1

        inflation-report-may-2015.pdf
            -> 2015Q2

        inflation-report-october-2014.pdf
            -> 2014Q4
    """

    name = Path(filename).stem.lower()

    year_match = re.search(
        r"(20\d{2})",
        name
    )

    if not year_match:
        raise ValueError(
            f"Cannot determine year from {filename}"
        )

    year = int(year_match.group(1))

    month = None

    for month_name, month_number in MONTHS.items():

        if month_name in name:
            month = month_number
            break

    if month is None:
        raise ValueError(
            f"Cannot determine month from {filename}"
        )

    quarter = (month - 1) // 3 + 1

    return f"{year}Q{quarter}"


# ============================================================
# Forecast-page search
# ============================================================

def find_forecast_pages(pdf, variable):
    """
    Find pages likely to contain the desired BCRP fan chart.

    Returns zero-based page indices.
    """

    candidates = []

    for i, page in enumerate(pdf.pages):

        text = (
            page.extract_text() or ""
        ).upper()

        if variable == "CPI":

            # Examples:
            #
            # INFLATION FORECAST: 2026-2027
            # INFLATION FORECAST 2013-2014

            title_match = re.search(
                r"\bINFLATION FORECAST\s*(?::|\d)",
                text
            )

        elif variable == "GDP":

            # BCRP has used both word orders.

            title_match = (
                "GDP GROWTH FORECAST" in text
                or
                "FORECAST OF GDP GROWTH" in text
            )

        else:
            raise ValueError(variable)

        if (
            title_match
            and len(page.curves) > 50
        ):
            candidates.append(i)

    return candidates


# ============================================================
# Initial curve candidates
# ============================================================

def find_curve_candidates(page):
    """
    Return plausible long central/fan curves.
    """

    candidates = []

    for i, curve in enumerate(page.curves):

        x0 = curve.get("x0")
        x1 = curve.get("x1")

        if x0 is None or x1 is None:
            continue

        width = x1 - x0

        pts = curve.get("pts", [])

        if (
            curve.get("stroke") is True
            and curve.get("fill") is False
            and width > 100
            and len(pts) > 20
        ):

            candidates.append(
                (i, curve)
            )

    return candidates


# ============================================================
# Axis detection
# ============================================================

def find_year_axis(page, curve):
    """
    Find x-axis year labels relative to the selected curve.

    Returns:
        alpha_x, beta_x

    where

        PDF_x = alpha_x + beta_x * calendar_year
    """

    words = page.extract_words()

    curve_x0 = curve["x0"]
    curve_x1 = curve["x1"]
    curve_bottom = curve["bottom"]

    year_x = {}

    for w in words:

        text = w["text"].strip()

        if not re.fullmatch(
            r"20\d{2}",
            text
        ):
            continue

        year = int(text)

        xc = (
            w["x0"] + w["x1"]
        ) / 2

        yc = (
            w["top"] + w["bottom"]
        ) / 2

        # Year label should be horizontally aligned
        # with this graph.
        if not (
            curve_x0 - 20
            < xc
            < curve_x1 + 20
        ):
            continue

        # Year label should lie below central curve.
        if not (
            curve_bottom
            < yc
            < curve_bottom + 110
        ):
            continue

        year_x[year] = xc

    if len(year_x) < 2:
        raise ValueError(
            f"Only {len(year_x)} x-axis "
            f"year labels found"
        )

    years = np.array(
        sorted(year_x.keys()),
        dtype=float
    )

    x_values = np.array(
        [
            year_x[int(year)]
            for year in years
        ],
        dtype=float
    )

    beta_x, alpha_x = np.polyfit(
        years,
        x_values,
        1
    )

    return alpha_x, beta_x


def find_y_axis(page, curve):
    """
    Find numerical y-axis labels immediately to the
    left of the selected graph.

    Returns:
        alpha_y, beta_y

    where

        value = alpha_y + beta_y * PDF_y
    """

    words = page.extract_words()

    curve_x0 = curve["x0"]
    curve_top = curve["top"]
    curve_bottom = curve["bottom"]

    y_coord = []
    y_value = []

    for w in words:

        try:
            value = float(
                w["text"].strip()
            )

        except ValueError:
            continue

        # Restrict to plausible macro percentages.
        if not (-30 <= value <= 30):
            continue

        # Numeric labels immediately left of graph.
        if not (
            curve_x0 - 40
            < w["x1"]
            < curve_x0 - 1
        ):
            continue

        yc = (
            w["top"] + w["bottom"]
        ) / 2

        # Central curve may not span entire plotting
        # region, so allow some vertical margin.
        if not (
            curve_top - 40
            < yc
            < curve_bottom + 40
        ):
            continue

        y_coord.append(yc)
        y_value.append(value)

    if len(y_coord) < 2:
        raise ValueError(
            f"Only {len(y_coord)} y-axis "
            f"labels found"
        )

    y_coord = np.array(
        y_coord,
        dtype=float
    )

    y_value = np.array(
        y_value,
        dtype=float
    )

    beta_y, alpha_y = np.polyfit(
        y_coord,
        y_value,
        1
    )

    # --------------------------------------------------------
    # Basic sanity check
    #
    # PDF coordinates increase downward, so macro value
    # should normally decrease as PDF_y increases.
    # --------------------------------------------------------

    if beta_y >= 0:
        raise ValueError(
            "Implausible y-axis orientation"
        )

    return alpha_y, beta_y


# ============================================================
# Test whether a curve behaves like the chart's central curve
# ============================================================

def score_curve(page, curve):
    """
    Determine whether a candidate curve has usable axes.

    Lower score is better.

    This deliberately favors:
      - linewidth near 1
      - moderate number of points
      - successful x/y axis calibration
    """

    # Must have usable axes.
    alpha_x, beta_x = find_year_axis(
        page,
        curve
    )

    alpha_y, beta_y = find_y_axis(
        page,
        curve
    )

    linewidth = curve.get(
        "linewidth",
        1.0
    )

    if linewidth is None:
        linewidth = 1.0

    npts = len(
        curve.get("pts", [])
    )

    # Prefer linewidth around 1.
    score = abs(
        float(linewidth) - 1.0
    )

    # Central lines tend to have fewer points than
    # the densely encoded probability bands.
    if npts > 150:
        score += 0.5

    return score


def select_central_curve(page):
    """
    Conservatively select the central baseline curve.

    Returns:
        curve_index, curve

    Raises ValueError if selection is not sufficiently
    clear.
    """

    candidates = find_curve_candidates(
        page
    )

    if not candidates:
        raise ValueError(
            "No plausible central curves"
        )

    usable = []

    for index, curve in candidates:

        try:

            score = score_curve(
                page,
                curve
            )

            usable.append(
                (
                    score,
                    index,
                    curve
                )
            )

        except Exception:
            continue

    if not usable:
        raise ValueError(
            "Candidate curves found, but none "
            "had usable axes"
        )

    usable.sort(
        key=lambda x: x[0]
    )

    # --------------------------------------------------------
    # If only one works, use it.
    # --------------------------------------------------------

    if len(usable) == 1:

        _, index, curve = usable[0]

        return index, curve

    # --------------------------------------------------------
    # Multiple curves:
    #
    # Accept the best only if clearly preferable.
    # --------------------------------------------------------

    best = usable[0]
    second = usable[1]

    if (
        second[0] - best[0]
        < 0.15
    ):
        raise ValueError(
            f"Ambiguous central curve: "
            f"{len(usable)} usable candidates"
        )

    _, index, curve = best

    return index, curve


# ============================================================
# Extract quarterly forecasts from one chart
# ============================================================

def extract_chart(
    page,
    curve,
    report,
    variable
):
    """
    Transform vector curve to quarterly forecast values.
    """

    alpha_x, beta_x = find_year_axis(
        page,
        curve
    )

    alpha_y, beta_y = find_y_axis(
        page,
        curve
    )

    pts = curve["pts"]

    x = np.array(
        [p[0] for p in pts],
        dtype=float
    )

    y = np.array(
        [p[1] for p in pts],
        dtype=float
    )

    # np.interp requires increasing x.
    order = np.argsort(x)

    x = x[order]
    y = y[order]

    q_report = quarter_index(
        report
    )

    records = []

    for h in range(
        MIN_HORIZON,
        MAX_HORIZON + 1
    ):

        q_target = q_report + h

        target = quarter_string(
            q_target
        )

        year = int(
            target[:4]
        )

        quarter = int(
            target[-1]
        )

        # ----------------------------------------------------
        # Sample at END of target quarter:
        #
        # Q1 -> year + .25
        # Q2 -> year + .50
        # Q3 -> year + .75
        # Q4 -> year + 1.00
        # ----------------------------------------------------

        decimal_year = (
            year
            + quarter / 4
        )

        xt = (
            alpha_x
            + beta_x * decimal_year
        )

        # Stop once beyond curve.
        if xt > x.max():
            break

        if xt < x.min():
            continue

        yt = np.interp(
            xt,
            x,
            y
        )

        forecast = (
            alpha_y
            + beta_y * yt
        )

        records.append(
            {
                "country": "PER",
                "report": report,
                "target": target,
                "variable": variable,
                "forecast": float(forecast),
                "h": h,
            }
        )

    return records


# ============================================================
# Process one variable in one PDF
# ============================================================

def process_variable(
    pdf,
    filename,
    report,
    variable
):

    pages = find_forecast_pages(
        pdf,
        variable
    )

    if not pages:

        return [], {
            "file": filename,
            "report": report,
            "variable": variable,
            "page": np.nan,
            "curve": np.nan,
            "n_forecasts": 0,
            "status": "skipped",
            "reason": "forecast page not found",
        }

    # Prefer the last matching page.
    # This avoids summary duplicates.
    page_index = pages[-1]

    page = pdf.pages[
        page_index
    ]

    try:

        curve_index, curve = \
            select_central_curve(
                page
            )

        records = extract_chart(
            page,
            curve,
            report,
            variable
        )

        if not records:
            raise ValueError(
                "No quarterly forecasts extracted"
            )

        log = {
            "file": filename,
            "report": report,
            "variable": variable,
            "page": page_index + 1,
            "curve": curve_index,
            "n_forecasts": len(records),
            "status": "ok",
            "reason": "",
        }

        return records, log

    except Exception as e:

        log = {
            "file": filename,
            "report": report,
            "variable": variable,
            "page": page_index + 1,
            "curve": np.nan,
            "n_forecasts": 0,
            "status": "skipped",
            "reason": str(e),
        }

        return [], log


# ============================================================
# Main
# ============================================================

def main():

    files = sorted(
        RAW_DIR.glob("*.pdf")
    )

    print(
        f"Found {len(files)} PDF files."
    )

    print()

    all_records = []
    logs = []

    for pdf_file in files:

        filename = pdf_file.name

        try:

            report = \
                report_quarter_from_filename(
                    filename
                )

        except Exception as e:

            print(
                f"{filename}: "
                f"ERROR determining report quarter: "
                f"{e}"
            )

            continue

        print(
            f"{filename}  ->  {report}"
        )

        try:

            with pdfplumber.open(
                pdf_file
            ) as pdf:

                for variable in [
                    "CPI",
                    "GDP"
                ]:

                    records, log = \
                        process_variable(
                            pdf,
                            filename,
                            report,
                            variable
                        )

                    logs.append(log)

                    all_records.extend(
                        records
                    )

                    if log["status"] == "ok":

                        print(
                            f"  {variable}: "
                            f"page {int(log['page'])}, "
                            f"curve {int(log['curve'])}, "
                            f"{log['n_forecasts']} "
                            f"forecasts"
                        )

                    else:

                        print(
                            f"  {variable}: "
                            f"SKIPPED - "
                            f"{log['reason']}"
                        )

        except Exception as e:

            print(
                f"  ERROR reading PDF: {e}"
            )

        print()


    # ========================================================
    # Save extraction log
    # ========================================================

    LOG = pd.DataFrame(
        logs
    )

    LOG.to_csv(
        LOG_FILE,
        index=False
    )


    # ========================================================
    # Save forecasts
    # ========================================================

    FORECASTS = pd.DataFrame(
        all_records
    )

    if FORECASTS.empty:

        print(
            "No forecasts extracted."
        )

        return

    FORECASTS = (
        FORECASTS
        .drop_duplicates(
            subset=[
                "country",
                "report",
                "target",
                "variable"
            ]
        )
        .sort_values(
            [
                "variable",
                "report",
                "target"
            ]
        )
        .reset_index(
            drop=True
        )
    )

    FORECASTS.to_csv(
        OUTPUT_FILE,
        index=False
    )

    # ========================================================
    # Summary
    # ========================================================

    print()
    print("=" * 70)
    print("Finished")
    print("=" * 70)

    print(
        f"Forecast observations: "
        f"{len(FORECASTS)}"
    )

    print()

    print(
        "Counts by variable and horizon:"
    )

    print(
        FORECASTS
        .groupby(
            [
                "variable",
                "h"
            ]
        )
        .size()
    )

    print()

    # --------------------------------------------------------
    # Successful extractions
    # --------------------------------------------------------

    successful = LOG[
        LOG["status"] == "ok"
        ]

    print(
        "Successful report-variable extractions:"
    )

    if len(successful) > 0:

        print(
            successful
            .groupby("variable")
            .size()
        )

    else:

        print("None")

    print()

    # --------------------------------------------------------
    # Skipped extractions
    # --------------------------------------------------------

    skipped = LOG[
        LOG["status"] != "ok"
        ]

    print(
        "Skipped report-variable extractions:"
    )

    if len(skipped) > 0:

        print(
            skipped
            .groupby(
                [
                    "variable",
                    "reason"
                ]
            )
            .size()
        )

    else:

        print("None")

    print()

    # --------------------------------------------------------
    # Report coverage
    # --------------------------------------------------------

    print(
        "Forecast counts by report and variable:"
    )

    print(
        FORECASTS
        .groupby(
            [
                "report",
                "variable"
            ]
        )
        .size()
    )

    print()

    print(
        f"Saved forecasts:\n"
        f"{OUTPUT_FILE}"
    )

    print()

    print(
        f"Saved extraction log:\n"
        f"{LOG_FILE}"
    )

    print()
    print("PER forecasts, h = 1 to 5")
    print()

    print(
        FORECASTS[
            FORECASTS["h"].between(1, 5)
        ]
        .groupby(["variable", "h"])
        .agg(
            N=("forecast", "size"),
            minimum=("forecast", "min"),
            maximum=("forecast", "max"),
            mean=("forecast", "mean"),
        )
    )


# ============================================================
# Run
# ============================================================

if __name__ == "__main__":
    main()
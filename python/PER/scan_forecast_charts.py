from pathlib import Path
import re

import pdfplumber

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "PER" / "raw"


def find_forecast_pages(pdf, variable):

    candidates = []

    for i, page in enumerate(pdf.pages):

        text = (page.extract_text() or "").upper()

        if variable == "CPI":

            title_match = re.search(
                r"\bINFLATION FORECAST\s*(?::|\d)",
                text
            )

        elif variable == "GDP":

            title_match = (
                "GDP GROWTH FORECAST" in text
                or "FORECAST OF GDP GROWTH" in text
            )

        else:
            raise ValueError(variable)

        if (
            title_match
            and len(page.curves) > 50
        ):
            candidates.append(i)

    return candidates


def find_curve_candidates(page):

    candidates = []

    for i, curve in enumerate(page.curves):

        width = (
            curve.get("x1", 0)
            - curve.get("x0", 0)
        )

        pts = curve.get("pts", [])

        if (
            curve.get("stroke") is True
            and curve.get("fill") is False
            and width > 100
            and len(pts) > 20
        ):

            candidates.append(
                {
                    "index": i,
                    "width": width,
                    "points": len(pts),
                    "linewidth": curve.get("linewidth"),
                    "x0": curve.get("x0"),
                    "x1": curve.get("x1"),
                    "top": curve.get("top"),
                    "bottom": curve.get("bottom"),
                }
            )

    return candidates


def main():

    files = sorted(RAW_DIR.glob("*.pdf"))

    print(f"Found {len(files)} PDF files.")
    print()

    for pdf_file in files:

        print("=" * 70)
        print(pdf_file.name)

        try:

            with pdfplumber.open(pdf_file) as pdf:

                for variable in ["CPI", "GDP"]:

                    pages = find_forecast_pages(
                        pdf,
                        variable
                    )

                    if not pages:

                        print(
                            f"  {variable}: "
                            f"NO FORECAST PAGE"
                        )

                        continue

                    # Prefer last match.
                    # This avoids summary duplicates such
                    # as the 2013 CPI chart.
                    p = pages[-1]

                    page = pdf.pages[p]

                    curves = find_curve_candidates(
                        page
                    )

                    print(
                        f"  {variable}: "
                        f"page {p + 1}, "
                        f"{len(curves)} curve candidates"
                    )

                    for c in curves:

                        print(
                            f"       curve {c['index']:3d}: "
                            f"width={c['width']:6.1f}, "
                            f"points={c['points']:3d}, "
                            f"lw={c['linewidth']}, "
                            f"x=({c['x0']:.1f},{c['x1']:.1f}), "
                            f"y=({c['top']:.1f},{c['bottom']:.1f})"
                        )

        except Exception as e:

            print(
                f"  ERROR reading PDF: {e}"
            )


if __name__ == "__main__":
    main()
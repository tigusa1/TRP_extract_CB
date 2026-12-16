from pathlib import Path
import pdfplumber
import re

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "PER" / "raw"

GDP_TITLES = [
    "GDP GROWTH FORECAST",
    "FORECAST OF GDP GROWTH",
]

def find_forecast_pages(pdf, variable):

    candidates = []

    for i, page in enumerate(pdf.pages):

        text = (page.extract_text() or "").upper()

        if variable == "CPI":

            # Match headline inflation chart:
            #
            #   INFLATION FORECAST: 2026–2027
            #   INFLATION FORECAST: 2013–2014
            #   INFLATION FORECAST 2002–2003
            #
            # But do NOT match:
            #
            #   INFLATION FORECASTS EXCLUDING FOOD AND ENERGY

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

def find_central_curve_candidates(page):

    candidates = []

    for i, curve in enumerate(page.curves):

        width = curve.get("x1", 0) - curve.get("x0", 0)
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
                    "color": curve.get("stroking_color"),
                }
            )

    return candidates


files = sorted(RAW_DIR.glob("*.pdf"))

for pdf_file in files:

    print()
    print("=" * 70)
    print(pdf_file.name)

    with pdfplumber.open(pdf_file) as pdf:

        for variable in ["CPI", "GDP"]:

            pages = find_forecast_pages(pdf, variable)

            print()
            print(f"{variable} candidate pages: {[p+1 for p in pages]}")

            for p in pages:

                page = pdf.pages[p]

                candidates = find_central_curve_candidates(page)

                print(
                    f"  PDF page {p+1}: "
                    f"{len(candidates)} candidate curves"
                )

                for c in candidates:

                    print(
                        f"    curve {c['index']:3d}: "
                        f"width={c['width']:7.1f}, "
                        f"points={c['points']:3d}, "
                        f"linewidth={c['linewidth']}, "
                        f"x=({c['x0']:.1f},{c['x1']:.1f}), "
                        f"y=({c['top']:.1f},{c['bottom']:.1f})"
                    )
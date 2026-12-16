from pathlib import Path
import pdfplumber


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "PER" / "raw"


SEARCHES = {
    "CPI": [
        "INFLATION FORECAST",
        "INFLATION FORECASTS",
    ],
    "GDP": [
        "GDP GROWTH FORECAST",
        "GDP GROWTH FORECASTS",
    ],
}


def find_chart_pages(pdf_file):

    print()
    print("=" * 70)
    print(pdf_file.name)

    with pdfplumber.open(pdf_file) as pdf:

        for page_number, page in enumerate(pdf.pages, start=1):

            text = page.extract_text() or ""
            text_upper = text.upper()

            for variable, phrases in SEARCHES.items():

                if any(p in text_upper for p in phrases):

                    print()
                    print(
                        f"{variable} candidate: "
                        f"page {page_number}"
                    )

                    # Show lines containing forecast terminology
                    for line in text.splitlines():

                        if "FORECAST" in line.upper():
                            print(f"  {line}")

                    # PDF graphical objects
                    print(
                        f"  lines:  {len(page.lines)}"
                    )
                    print(
                        f"  curves: {len(page.curves)}"
                    )
                    print(
                        f"  rects:  {len(page.rects)}"
                    )


def main():

    files = sorted(RAW_DIR.glob("*.pdf"))

    print(f"Found {len(files)} PDF files.")

    for pdf_file in files:
        find_chart_pages(pdf_file)


if __name__ == "__main__":
    main()
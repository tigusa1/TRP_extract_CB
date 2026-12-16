from pathlib import Path
import pdfplumber

# ------------------------------------------------------------
# Locate project directories
# ------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "THA" / "raw"

pdf_file = RAW_DIR / "MPR_2013_Q1.pdf"

print(f"Reading: {pdf_file}")
print()


# ------------------------------------------------------------
# Examine pages containing the probability tables
#
# PDF page numbers:
#   page 23: GDP probability distribution
#   page 24: headline inflation probability distribution
#
# Python uses zero-based page indexing.
# ------------------------------------------------------------

with pdfplumber.open(pdf_file) as pdf:

    for page_number in [23, 24]:

        page = pdf.pages[page_number - 1]

        print("=" * 70)
        print(f"PDF PAGE {page_number}")
        print("=" * 70)

        tables = page.extract_tables()

        print(f"Number of tables found: {len(tables)}")
        print()

        for table_number, table in enumerate(tables, start=1):

            print(f"--- TABLE {table_number} ---")

            for row in table:
                print(row)

            print()
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "BRA" / "raw"

test_files = [
    "ri202109ani.xlsx",
    "ri202303ani.xlsx",
    "rpm202603ani.xlsx",
]

for filename in test_files:

    xlsx_file = RAW_DIR / filename

    print()
    print("=" * 70)
    print(filename)

    workbook = pd.ExcelFile(xlsx_file)

    print("Sheets containing 2.2.1:")

    matches = [
        s for s in workbook.sheet_names
        if "2.2.1" in s
    ]

    print(matches)

    for sheet_name in matches:

        df = pd.read_excel(
            xlsx_file,
            sheet_name=sheet_name,
            header=None
        )

        print()
        print(f"--- {sheet_name} ---")
        print(
            df.iloc[:30]
            .dropna(axis=1, how="all")
            .to_string(index=True, header=False)
        )
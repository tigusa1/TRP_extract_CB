from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pdfplumber
import re

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "PER" / "raw"

pdf_file = RAW_DIR / "inflation-report-march-2013.pdf"

PAGE_INDEX = 105
CURVE_INDEX = 53


with pdfplumber.open(pdf_file) as pdf:

    page = pdf.pages[PAGE_INDEX]
    words = page.extract_words()

    curve = page.curves[CURVE_INDEX]
    pts = curve["pts"]


# ============================================================
# Curve coordinates
# ============================================================

x = np.array([p[0] for p in pts], dtype=float)
y = np.array([p[1] for p in pts], dtype=float)

order = np.argsort(x)
x = x[order]
y = y[order]


# ============================================================
# X-axis calibration from year labels
#
# Find plausible year labels below the central curve rather
# than using fixed page coordinates.
# ============================================================

year_x = {}

curve_x0 = curve["x0"]
curve_x1 = curve["x1"]
curve_bottom = curve["bottom"]

for w in words:

    text = w["text"].strip()

    if not re.fullmatch(r"20\d{2}", text):
        continue

    year = int(text)

    # Center of text label
    xc = (w["x0"] + w["x1"]) / 2
    yc = (w["top"] + w["bottom"]) / 2

    # Year should lie horizontally within/near chart
    if not (curve_x0 - 20 < xc < curve_x1 + 20):
        continue

    # Year labels should be below the central curve.
    # Allow a fairly generous distance because the curve
    # itself may not reach the bottom of the plotting area.
    if not (curve_bottom < yc < curve_bottom + 100):
        continue

    year_x[year] = xc


print()
print("Year positions")
print("--------------")

for year in sorted(year_x):
    print(f"{year}: {year_x[year]:7.2f}")


# Safety check
if len(year_x) < 2:
    raise ValueError(
        f"Could not identify enough x-axis year labels. "
        f"Found: {year_x}"
    )


# Fit:
#
#     PDF_x = alpha_x + beta_x * calendar_year
#
years = np.array(
    sorted(year_x.keys()),
    dtype=float
)

x_years = np.array(
    [year_x[int(year)] for year in years],
    dtype=float
)

beta_x, alpha_x = np.polyfit(
    years,
    x_years,
    1
)


print()
print("X-axis calibration")
print("------------------")

print(
    f"PDF_x = {alpha_x:.6f} "
    f"+ ({beta_x:.6f}) * calendar_year"
)

print(f"PDF units/year    = {beta_x:.4f}")
print(f"PDF units/quarter = {beta_x / 4:.4f}")

# ============================================================
# Y calibration from GDP-axis labels
#
# Use the position of the central curve to identify the
# numerical labels immediately to the left of the chart.
# ============================================================

curve_x0 = curve["x0"]
curve_top = curve["top"]
curve_bottom = curve["bottom"]

y_coord = []
y_value = []

for w in words:

    try:
        value = float(w["text"])
    except ValueError:
        continue

    # Numerical labels immediately to the left of chart
    if not (curve_x0 - 35 < w["x1"] < curve_x0 - 2):
        continue

    # Restrict vertically to the chart region
    yc = (w["top"] + w["bottom"]) / 2

    if not (curve_top - 10 < yc < curve_bottom + 10):
        continue

    # Plausible GDP scale
    if not (-20 <= value <= 20):
        continue

    y_coord.append(yc)
    y_value.append(value)


y_coord = np.array(y_coord, dtype=float)
y_value = np.array(y_value, dtype=float)


print()
print("GDP y-axis labels used")
print("----------------------")

for yc, value in zip(y_coord, y_value):
    print(
        f"value={value:6.1f}   "
        f"y={yc:7.2f}"
    )


# Fit GDP = alpha_y + beta_y * PDF_y

beta_y, alpha_y = np.polyfit(
    y_coord,
    y_value,
    1
)

print()
print("GDP y calibration")
print("-----------------")

print(
    f"GDP = {alpha_y:.6f} "
    f"+ ({beta_y:.6f}) * PDF_y"
)

# ============================================================
# Transform entire central curve
# ============================================================

calendar_year = (
    x - alpha_x
) / beta_x

gdp = (
    alpha_y
    + beta_y * y
)


# ============================================================
# Plot in real units
# ============================================================

plt.figure(figsize=(10, 5))

plt.plot(
    calendar_year,
    gdp
)

plt.xlabel("Year")
plt.ylabel("GDP growth (%)")

plt.title(
    "PER June 2026 GDP baseline forecast curve"
)

plt.grid(True, alpha=0.3)

plt.show()
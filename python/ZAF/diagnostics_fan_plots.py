from pathlib import Path
import matplotlib
matplotlib.use("MacOSX")

import numpy as np
import matplotlib.pyplot as plt
from PIL import Image

# ============================================================
# Extract center of fan
# ============================================================

def extract_fan_center(
        image_file,
        plot_box,
        min_saturation=25,
        min_fan_thickness=8,
        darkness_power=4,
        smooth_window=9,
        output_file=None,
        show=True):
    """
    Extract the central/darkest path of a central-bank fan chart.

    Parameters
    ----------
    image_file : str or Path
        PNG image.

    plot_box : tuple
        (x_left, y_top, x_right, y_bottom)
        Pixel coordinates of the INSIDE of the plotting region.

    min_saturation : float
        Minimum RGB color spread required for a pixel to be
        considered colored rather than gray/black/white.

    min_fan_thickness : int
        Minimum vertical thickness in pixels required before a
        colored column is treated as part of the fan rather than
        the historical line.

    darkness_power : float
        Larger values give more weight to the darkest fan colors.

    smooth_window : int
        Moving-median smoothing window.

    output_file : str or Path or None
        If supplied, save diagnostic overlay.

    Returns
    -------
    result : dict

        result["x"]
        result["y"]

        Pixel coordinates of extracted fan center.

        result["fan_start_x"]
        result["fan_end_x"]

        Horizontal extent of detected fan.
    """

    # ========================================================
    # Read image
    # ========================================================

    image_file = Path("../../data/ZAF/raw/" + image_file)

    img = np.asarray(
        Image.open(image_file)
        .convert("RGB"),
        dtype=float
    )

    height, width, _ = img.shape

    x_left, y_top, x_right, y_bottom = plot_box

    # ========================================================
    # Crop to plotting region
    # ========================================================

    crop = img[
        y_top:y_bottom + 1,
        x_left:x_right + 1,
        :
    ]

    # ========================================================
    # Identify colored pixels
    #
    # Fan colors have R,G,B values that differ substantially.
    # Gray grid/target lines and black axes have low saturation.
    # ========================================================
    # ============================================================
    # Identify colored pixels
    #
    # Fan colors have R,G,B values that differ substantially.
    # Gray grid/target lines and black axes have low saturation.
    # ============================================================

    rgb_max = crop.max(axis=2)
    rgb_min = crop.min(axis=2)

    saturation = (
            rgb_max - rgb_min
    )

    color_mask = (
            saturation >= min_saturation
    )

    # Ignore almost-white pixels
    color_mask &= (
            rgb_min < 245
    )

    # ========================================================
    # Determine vertical colored extent for each x column
    # ========================================================

    nx = crop.shape[1]

    thickness = np.zeros(
        nx,
        dtype=float
    )

    color_count = np.zeros(
        nx,
        dtype=int
    )

    for x in range(nx):

        ys = np.where(
            color_mask[:, x]
        )[0]

        color_count[x] = len(ys)

        if len(ys) > 1:

            thickness[x] = (
                ys.max()
                - ys.min()
            )


    # ========================================================
    # Identify fan columns
    #
    # Historical line is thin.
    # Fan has appreciable vertical thickness.
    # ========================================================

    fan_column = (
        thickness >= min_fan_thickness
    )


    # ========================================================
    # Find longest contiguous fan region
    #
    # This prevents isolated colored labels or artifacts from
    # being interpreted as the fan.
    # ========================================================

    runs = []

    start = None

    for i, value in enumerate(fan_column):

        if value and start is None:

            start = i

        elif not value and start is not None:

            runs.append(
                (start, i - 1)
            )

            start = None

    if start is not None:

        runs.append(
            (start, nx - 1)
        )


    if not runs:

        raise ValueError(
            "No fan region detected."
        )


    # Prefer long region toward right-hand side of graph.
    #
    # Score combines length and horizontal location.

    # ========================================================
    # Select the forecast fan
    #
    # The historical series may itself be blue and thick enough
    # to produce a long colored run. The forecast fan is the
    # rightmost substantial thick-colored region.
    # ========================================================

    min_run_length = max(
        20,
        int(0.03 * nx)
    )

    substantial_runs = [
        (a, b)
        for a, b in runs
        if (b - a + 1) >= min_run_length
    ]

    if not substantial_runs:
        raise ValueError(
            "No substantial fan region detected."
        )

    fan_start, fan_end = max(
        substantial_runs,
        key=lambda run: run[1]
    )

    # ========================================================
    # Extract center of darkest fan region
    # ========================================================

    x_values = []
    y_values = []


    for x in range(
        fan_start,
        fan_end + 1
    ):

        ys = np.where(
            color_mask[:, x]
        )[0]

        if len(ys) == 0:
            continue


        pixels = crop[
            ys,
            x,
            :
        ]


        # ----------------------------------------------------
        # Darkness
        #
        # 0 = white
        # larger = darker
        # ----------------------------------------------------

        brightness = (
            pixels.mean(axis=1)
        )

        darkness = (
            255 - brightness
        )


        # ----------------------------------------------------
        # Saturation
        #
        # This emphasizes colored fan pixels and de-emphasizes
        # gray target/grid lines.
        # ----------------------------------------------------

        pixel_saturation = (
            pixels.max(axis=1)
            - pixels.min(axis=1)
        )


        # ----------------------------------------------------
        # Strongly emphasize darkest colored portion
        # ----------------------------------------------------

        d = (
            darkness
            / max(
                darkness.max(),
                1
            )
        )

        s = (
            pixel_saturation
            / max(
                pixel_saturation.max(),
                1
            )
        )


        weights = (
            d ** darkness_power
        ) * s


        if weights.sum() == 0:
            continue


        # Weighted vertical center
        y_center = (
            np.sum(
                ys * weights
            )
            / np.sum(weights)
        )


        x_values.append(
            x
        )

        y_values.append(
            y_center
        )


    x_values = np.asarray(
        x_values,
        dtype=float
    )

    y_values = np.asarray(
        y_values,
        dtype=float
    )


    # ========================================================
    # Smooth centerline
    #
    # Median filtering is useful because occasional individual
    # pixels can be darker than the central band.
    # ========================================================

    if (
        smooth_window is not None
        and smooth_window > 1
    ):

        if smooth_window % 2 == 0:
            smooth_window += 1


        y_smooth = (
            pd_series_median(
                y_values,
                smooth_window
            )
        )

    else:

        y_smooth = y_values.copy()


    # ========================================================
    # Convert crop coordinates back to image coordinates
    # ========================================================

    x_image = (
        x_values + x_left
    )

    y_image = (
        y_smooth + y_top
    )


    # ========================================================
    # Diagnostic plot
    # ========================================================

    fig, ax = plt.subplots(
        figsize=(14, 8)
    )

    ax.imshow(
        img.astype(np.uint8)
    )


    # Extracted centerline
    ax.plot(
        x_image,
        y_image,
        color="red",
        linewidth=2.5,
        label="Extracted fan center"
    )


    # Detected fan start
    ax.axvline(
        x_image[0],
        color="red",
        linestyle="--",
        linewidth=1
    )


    ax.set_title(
        f"Fan-center extraction: {image_file.name}"
    )

    ax.legend()

    ax.set_xlim(
        0,
        width
    )

    ax.set_ylim(
        height,
        0
    )

    ax.axis("off")


    if output_file is not None:

        output_file = Path(
            output_file
        )

        output_file.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        fig.savefig(
            output_file,
            dpi=200,
            bbox_inches="tight"
        )


    if show:

        plt.show()

    else:

        plt.close(fig)


    return {
        "x": x_image,
        "y": y_image,
        "fan_start_x": x_image[0],
        "fan_end_x": x_image[-1],
        "thickness": thickness,
    }


# ============================================================
# Simple moving median without scipy dependency
# ============================================================

def pd_series_median(x, window):

    import pandas as pd

    return (
        pd.Series(x)
        .rolling(
            window,
            center=True,
            min_periods=1
        )
        .median()
        .to_numpy()
    )

# ============================================================
# Axis calibration and quarterly sampling
# ============================================================

def quarter_number(q):
    """Convert YYYYQ# to a sequential quarter number."""
    year = int(q[:4])
    quarter = int(q[-1])
    return 4 * year + quarter


def quarter_string(q):
    """Convert sequential quarter number to YYYYQ#."""
    year = (q - 1) // 4
    quarter = q - 4 * year
    return f"{year}Q{quarter}"


def calibrate_fan_forecasts(
        result,
        x_tick1,
        quarter1,
        x_tick2,
        quarter2,
        y_tick1,
        value1,
        y_tick2,
        value2,
        report=None):

    import pandas as pd

    q1 = quarter_number(quarter1)
    q2 = quarter_number(quarter2)

    pixels_per_quarter = (
        (x_tick2 - x_tick1)
        / (q2 - q1)
    )

    # value = alpha_y + beta_y * pixel_y
    beta_y = (
        (value2 - value1)
        / (y_tick2 - y_tick1)
    )

    alpha_y = (
        value1
        - beta_y * y_tick1
    )

    fan_x_min = float(np.min(result["x"]))
    fan_x_max = float(np.max(result["x"]))

    q_at_left = (
        q1
        + (fan_x_min - x_tick1)
        / pixels_per_quarter
    )

    q_at_right = (
        q1
        + (fan_x_max - x_tick1)
        / pixels_per_quarter
    )

    q_min = int(
        np.ceil(min(q_at_left, q_at_right))
    )

    q_max = int(
        np.floor(max(q_at_left, q_at_right))
    )

    records = []

    for q in range(q_min, q_max + 1):

        xq = (
            x_tick1
            + (q - q1) * pixels_per_quarter
        )

        yq = np.interp(
            xq,
            result["x"],
            result["y"]
        )

        forecast = (
            alpha_y
            + beta_y * yq
        )

        target = quarter_string(q)

        row = {
            "target": target,
            "forecast": forecast,
            "x_pixel": xq,
            "y_pixel": yq,
        }

        if report is not None:
            row["h"] = (
                q - quarter_number(report)
            )

        records.append(row)

    return pd.DataFrame(records)


def plot_calibrated_quarters(
        image_file,
        result,
        forecasts,
        output_file=None):

    image_file = Path(
        "../../data/ZAF/raw/" + image_file
    )

    img = np.asarray(
        Image.open(image_file).convert("RGB")
    )

    fig, ax = plt.subplots(
        figsize=(14, 8)
    )

    ax.imshow(img)

    ax.plot(
        result["x"],
        result["y"],
        color="red",
        linewidth=2,
        label="Extracted fan center"
    )

    # Quarterly sampling points
    ax.scatter(
        forecasts["x_pixel"],
        forecasts["y_pixel"],
        marker="o",
        s=45,
        facecolors="none",
        edgecolors="green",
        linewidths=2,
        label="Quarterly samples"
    )

    for _, row in forecasts.iterrows():

        ax.text(
            row["x_pixel"],
            row["y_pixel"] - 8,
            row["target"],
            fontsize=8,
            ha="center",
            va="bottom"
        )

    ax.set_xlim(
        0,
        img.shape[1]
    )

    ax.set_ylim(
        img.shape[0],
        0
    )

    ax.axis("off")
    ax.legend()

    if output_file is not None:

        fig.savefig(
            output_file,
            dpi=200,
            bbox_inches="tight"
        )

    plt.show()

# ============================================================
# Interactive pixel-coordinate utility
# ============================================================

def click_image_coordinates(image_file, n_clicks=4):
    """
    Display an image and print the ORIGINAL IMAGE pixel
    coordinates of mouse clicks.

    Click in this order:
        1. first known x-axis tick
        2. second known x-axis tick
        3. first known y-axis tick
        4. second known y-axis tick
    """

    image_file = Path(
        "../../data/ZAF/raw/" + image_file
    )

    img = np.asarray(
        Image.open(image_file).convert("RGB")
    )

    fig, ax = plt.subplots(figsize=(14, 8))
    ax.imshow(img)

    ax.set_title(
        f"Click {n_clicks} calibration points: "
        "x1, x2, y1, y2"
    )

    ax.set_xlim(0, img.shape[1])
    ax.set_ylim(img.shape[0], 0)

    points = plt.ginput(
        n_clicks,
        timeout=0
    )

    plt.close(fig)

    print()
    print("Calibration clicks")
    print("------------------")

    labels = [
        "x_tick1",
        "x_tick2",
        "y_tick1",
        "y_tick2",
    ]

    for i, (x, y) in enumerate(points):

        label = (
            labels[i]
            if i < len(labels)
            else f"point_{i + 1}"
        )

        print(
            f"{label:8s}: "
            f"x={x:8.2f}, y={y:8.2f}"
        )

    if len(points) >= 4:

        print()
        print(
            "Values to copy into "
            "calibrate_fan_forecasts():"
        )

        print(
            f"x_tick1={points[0][0]:.2f},"
        )

        print(
            f"x_tick2={points[1][0]:.2f},"
        )

        print(
            f"y_tick1={points[2][1]:.2f},"
        )

        print(
            f"y_tick2={points[3][1]:.2f},"
        )

    return points


def validate_fan_extraction(
        result,
        x_2018,
        x_2020,
        y_3,
        y_6,
        quarter_offset=0.5):

    import pandas as pd

    # --------------------------------------------
    # Known SARB values from the table
    # --------------------------------------------

    known = pd.DataFrame({
        "target": [
            "2018Q1",
            "2018Q2",
            "2018Q3",
            "2018Q4",
            "2019Q1",
            "2019Q2",
            "2019Q3",
            "2019Q4",
            "2020Q1",
            "2020Q2",
            "2020Q3",
            "2020Q4",
        ],

        "known": [
            4.1,
            4.5,
            5.2,
            5.4,
            5.9,
            5.9,
            5.7,
            5.5,
            5.5,
            5.4,
            5.4,
            5.4,
        ]
    })


    # --------------------------------------------
    # X calibration
    #
    # 2018Q1 -> 2020Q1 = 8 quarters
    # --------------------------------------------

    pixels_per_quarter = (
        x_2020 - x_2018
    ) / 8.0

    # --------------------------------------------
    # Y calibration
    #
    # value = alpha + beta*y_pixel
    # --------------------------------------------

    beta_y = (
        6.0 - 3.0
    ) / (
        y_6 - y_3
    )

    alpha_y = (
        3.0
        - beta_y * y_3
    )


    # --------------------------------------------
    # Extract each quarter
    # --------------------------------------------

    extracted = []

    for j in range(12):

        xq = (
                x_2018
                + (j + quarter_offset) * pixels_per_quarter
        )
        yq = np.interp(
            xq,
            result["x"],
            result["y"]
        )

        value = (
            alpha_y
            + beta_y * yq
        )

        extracted.append(value)


    known["extracted"] = extracted

    known["error"] = (
        known["extracted"]
        - known["known"]
    )

    known["abs_error"] = (
        known["error"].abs()
    )


    # --------------------------------------------
    # Diagnostics
    # --------------------------------------------

    print()
    print("=" * 70)
    print("FAN-PLOT EXTRACTION VALIDATION")
    print("=" * 70)

    print(
        known.to_string(
            index=False,
            float_format=lambda x: f"{x:.3f}"
        )
    )

    print()
    print(
        "Mean absolute error:",
        f"{known['abs_error'].mean():.3f}"
    )

    print(
        "Maximum absolute error:",
        f"{known['abs_error'].max():.3f}"
    )

    print(
        "RMSE:",
        f"{np.sqrt(np.mean(known['error']**2)):.3f}"
    )

    return known

def find_best_x_offset(
        result,
        x_2018,
        x_2020,
        y_3,
        y_6,
        known_values):

    pixels_per_quarter = (
        x_2020 - x_2018
    ) / 8.0

    beta_y = (
        6.0 - 3.0
    ) / (
        y_6 - y_3
    )

    alpha_y = (
        3.0
        - beta_y * y_3
    )

    best = None

    # Search +/- one quarter
    offsets = np.linspace(
        -pixels_per_quarter,
        pixels_per_quarter,
        401
    )

    for offset in offsets:

        extracted = []

        for j in range(len(known_values)):

            xq = (
                x_2018
                + j * pixels_per_quarter
                + offset
            )

            yq = np.interp(
                xq,
                result["x"],
                result["y"]
            )

            value = (
                alpha_y
                + beta_y * yq
            )

            extracted.append(value)

        extracted = np.asarray(extracted)

        error = (
            extracted
            - np.asarray(known_values)
        )

        rmse = np.sqrt(
            np.mean(error ** 2)
        )

        if (
            best is None
            or rmse < best["rmse"]
        ):

            best = {
                "offset_pixels": offset,
                "offset_quarters":
                    offset / pixels_per_quarter,
                "rmse": rmse,
                "extracted": extracted,
            }

    return best

# -----------------------------------------------
# calibration_clicks = click_image_coordinates(
#     "CPI 2016 Oct.png"
# )
# calibration_clicks = click_image_coordinates(
#     "CPI 2018 Oct.png"
# )

result_2018 = extract_fan_center(
    "CPI 2018 Oct.png",

    plot_box=(
        42,     # left
        67,     # top
        534,    # right
        402     # bottom
    ),

    min_saturation=25,
    min_fan_thickness=8,

    output_file=
        "CPI Oct 2018 diagnostic.png"
)

V = validate_fan_extraction(
    result_2018,

    x_2018=217.53,
    x_2020=306.71,

    y_3=237.71,
    y_6=141.97
)

known_values = [
    4.1,
    4.5,
    5.2,
    5.4,
    5.9,
    5.9,
    5.7,
    5.5,
    5.5,
    5.4,
    5.4,
    5.4,
]

best = find_best_x_offset(
    result_2018,

    x_2018=217.53,
    x_2020=306.71,

    y_3=237.71,
    y_6=141.97,

    known_values=known_values
)

print()
print("Best x calibration adjustment")
print("--------------------------------")
print(
    "pixels:",
    best["offset_pixels"]
)
print(
    "quarters:",
    best["offset_quarters"]
)
print(
    "RMSE:",
    best["rmse"]
)

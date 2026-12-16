from pathlib import Path
import matplotlib
matplotlib.use("MacOSX")
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from PIL import Image
import re

RAW_DIR = Path("../../data/ZAF/raw")
DIAGNOSTIC_DIR = Path("../../outputs/ZAF/fan_diagnostics")


def quarter_number(q):
    year, quarter = int(q[:4]), int(q[-1])
    return 4 * year + quarter


def quarter_string(q):
    year = (q - 1) // 4
    quarter = q - 4 * year
    return f"{year}Q{quarter}"


def decimal_year_to_quarter(t):
    iq = int(round(t * 4))
    year = iq // 4
    quarter = iq % 4 + 1
    return f"{year}Q{quarter}"


def _image_path(image_file):
    p = Path(image_file)
    return p if p.exists() else RAW_DIR / p


def _group_adjacent(values):
    values = np.asarray(values, dtype=int)
    if len(values) == 0:
        return []
    groups, start, previous = [], int(values[0]), int(values[0])
    for v in values[1:]:
        v = int(v)
        if v > previous + 1:
            groups.append((start, previous))
            start = v
        previous = v
    groups.append((start, previous))
    return groups


def pd_series_median(x, window):
    return pd.Series(x).rolling(window, center=True, min_periods=1).median().to_numpy()


def detect_plot_box(image_file, dark_threshold=100, search_margin_fraction=0.03,
                    min_span_fraction=0.35, debug=False):
    """Automatically detect the rectangular plotting area from dark frame lines."""
    image_path = _image_path(image_file)
    img = np.asarray(Image.open(image_path).convert("RGB"), dtype=float)
    height, width, _ = img.shape
    dark = img.mean(axis=2) < dark_threshold
    mx = max(1, int(search_margin_fraction * width))
    my = max(1, int(search_margin_fraction * height))

    h_scores = np.zeros(height)
    for y in range(my, height - my):
        h_scores[y] = dark[y, mx:width-mx].mean()
    h_cut = max(np.quantile(h_scores[my:height-my], 0.97), 0.10)
    horizontal_lines = [int(round((a+b)/2)) for a,b in _group_adjacent(np.where(h_scores >= h_cut)[0])]

    v_scores = np.zeros(width)
    for x in range(mx, width - mx):
        v_scores[x] = dark[my:height-my, x].mean()
    v_cut = max(np.quantile(v_scores[mx:width-mx], 0.97), 0.10)
    vertical_lines = [int(round((a+b)/2)) for a,b in _group_adjacent(np.where(v_scores >= v_cut)[0])]

    best = None
    min_width, min_height = min_span_fraction * width, min_span_fraction * height
    for yt in horizontal_lines:
        for yb in horizontal_lines:
            if yb <= yt or yb-yt < min_height: continue
            for xl in vertical_lines:
                for xr in vertical_lines:
                    if xr <= xl or xr-xl < min_width: continue
                    scores = [dark[yt, xl:xr+1].mean(), dark[yb, xl:xr+1].mean(),
                              dark[yt:yb+1, xl].mean(), dark[yt:yb+1, xr].mean()]
                    edge_score = np.mean(scores)
                    area_fraction = (xr-xl)*(yb-yt)/(width*height)
                    score = edge_score * np.sqrt(max(area_fraction,0))
                    if best is None or score > best[0]:
                        best = (score, (xl,yt,xr,yb), edge_score, area_fraction)
    if best is None:
        raise ValueError("Could not automatically detect plot box; specify plot_box manually.")
    if debug:
        print("  horizontal lines:", horizontal_lines)
        print("  vertical lines:  ", vertical_lines)
        print(f"  detected plot_box={best[1]}, edge_score={best[2]:.3f}, area_fraction={best[3]:.3f}")
    return best[1]


def extract_fan_center(image_file, plot_box=None, min_saturation=25,
                       min_fan_thickness=8, darkness_power=4, smooth_window=9,
                       output_file=None, show=False):
    """Extract the central/darkest path of a central-bank fan chart."""
    image_path = _image_path(image_file)
    img = np.asarray(Image.open(image_path).convert("RGB"), dtype=float)
    height, width, _ = img.shape
    if plot_box is None:
        plot_box = detect_plot_box(image_file)
    xl, yt, xr, yb = plot_box
    if not (0 <= xl < xr < width and 0 <= yt < yb < height):
        raise ValueError(f"Invalid plot_box {plot_box} for image {width}x{height}")
    crop = img[yt:yb+1, xl:xr+1, :]
    rgb_max, rgb_min = crop.max(axis=2), crop.min(axis=2)
    saturation = rgb_max-rgb_min
    color_mask = (saturation >= min_saturation) & (rgb_min < 245)
    nx = crop.shape[1]
    thickness = np.zeros(nx)
    for x in range(nx):
        ys = np.where(color_mask[:,x])[0]
        if len(ys)>1: thickness[x] = ys.max()-ys.min()
    fan_column = thickness >= min_fan_thickness
    runs, start = [], None
    for i,val in enumerate(fan_column):
        if val and start is None: start=i
        elif not val and start is not None:
            runs.append((start,i-1)); start=None
    if start is not None: runs.append((start,nx-1))
    if not runs: raise ValueError("No fan region detected.")
    min_run_length=max(20,int(0.03*nx))
    substantial=[r for r in runs if r[1]-r[0]+1 >= min_run_length]
    if not substantial: raise ValueError("No substantial fan region detected.")
    fan_start, fan_end=max(substantial,key=lambda r:r[1])
    xs, ysout=[],[]
    for x in range(fan_start,fan_end+1):
        ys=np.where(color_mask[:,x])[0]
        if len(ys)==0: continue
        pixels=crop[ys,x,:]
        brightness=pixels.mean(axis=1); darkness=255-brightness
        psat=pixels.max(axis=1)-pixels.min(axis=1)
        d=darkness/max(darkness.max(),1); s=psat/max(psat.max(),1)
        weights=(d**darkness_power)*s
        if weights.sum()==0: continue
        xs.append(x); ysout.append(np.sum(ys*weights)/np.sum(weights))
    if len(xs)<2: raise ValueError("Too few fan-center pixels extracted.")
    xs=np.asarray(xs,float); ysout=np.asarray(ysout,float)
    if smooth_window and smooth_window>1:
        if smooth_window%2==0: smooth_window+=1
        ysout=pd_series_median(ysout,smooth_window)
    ximg=xs+xl; yimg=ysout+yt
    if output_file is not None or show:
        fig,ax=plt.subplots(figsize=(14,8)); ax.imshow(img.astype(np.uint8))
        ax.plot([xl,xr,xr,xl,xl],[yt,yt,yb,yb,yt],color="green",lw=1.5,ls="--",label="Detected plot box")
        ax.plot(ximg,yimg,color="red",lw=2.5,label="Extracted fan center")
        ax.axvline(ximg[0],color="red",ls=":",lw=1)
        ax.set_title(f"Fan-center extraction: {image_path.name}"); ax.legend(); ax.axis("off")
        if output_file is not None:
            output_file=Path(output_file); output_file.parent.mkdir(parents=True,exist_ok=True)
            fig.savefig(output_file,dpi=200,bbox_inches="tight")
        if show: plt.show()
        else: plt.close(fig)
    return {"x":ximg,"y":yimg,"fan_start_x":ximg[0],"fan_end_x":ximg[-1],"thickness":thickness,"plot_box":plot_box}


def calibrate_fan_from_box(result, plot_box, axis_box, report, quarter_offset=0.5):
    """Convert fan-center pixels to quarterly forecasts using plot/axis boxes."""
    xl,yt,xr,yb=plot_box
    year_left,year_right,value_bottom,value_top=axis_box
    year_decimal=year_left+(result["x"]-xl)/(xr-xl)*(year_right-year_left)
    values=value_top-(result["y"]-yt)/(yb-yt)*(value_top-value_bottom)
    fan_min,fan_max=float(year_decimal.min()),float(year_decimal.max())
    offset_years=quarter_offset/4.0
    first_iq=int(np.ceil((fan_min-offset_years)*4-1e-9))
    last_iq=int(np.floor((fan_max-offset_years)*4+1e-9))
    rows=[]
    for iq in range(first_iq,last_iq+1):
        quarter_start=iq/4.0; sample_time=quarter_start+offset_years
        forecast=float(np.interp(sample_time,year_decimal,values))
        x_pixel=xl+(sample_time-year_left)/(year_right-year_left)*(xr-xl)
        y_pixel=yt+(value_top-forecast)/(value_top-value_bottom)*(yb-yt)
        target=decimal_year_to_quarter(quarter_start)
        rows.append({"target":target,"forecast":forecast,"h":quarter_number(target)-quarter_number(report),
                     "sample_time":sample_time,"x_pixel":x_pixel,"y_pixel":y_pixel})
    return pd.DataFrame(rows)


def process_all_fan_plots(fan_files, country="ZAF", variable="CPI", output_file=None,
                          make_diagnostics=True, quarter_offset=0.5, debug_plot_box=False):
    """Batch-process fan-plot PNGs. plot_box may be omitted and is then detected automatically."""
    all_forecasts=[]; skipped=[]
    print(f"\nProcessing {len(fan_files)} fan plots.\n")
    for spec in fan_files:
        image_file=spec["file"]; report=spec["report"]
        try:
            plot_box=spec.get("plot_box")
            if plot_box is None:
                plot_box=detect_plot_box(image_file,debug=debug_plot_box)
            axis_box=spec["axis_box"]
            diagnostic_file=(DIAGNOSTIC_DIR/(Path(image_file).stem+"_diagnostic.png")) if make_diagnostics else None
            result=extract_fan_center(image_file,plot_box=plot_box,
                                      min_saturation=spec.get("min_saturation",25),
                                      min_fan_thickness=spec.get("min_fan_thickness",8),
                                      darkness_power=spec.get("darkness_power",4),
                                      smooth_window=spec.get("smooth_window",9),
                                      output_file=diagnostic_file,show=False)
            F=calibrate_fan_from_box(result,plot_box,axis_box,report,quarter_offset)
            F["country"]=country; F["report"]=report; F["variable"]=variable
            F["forecast_type"]="fan_plot"; F["source_file"]=Path(image_file).name
            F=F[["country","report","target","variable","forecast","h","forecast_type","source_file","sample_time"]]
            all_forecasts.append(F)
            print(f"OK    {image_file:30s} plot_box={plot_box}  {len(F):2d} forecasts  h={F['h'].min():2d} to {F['h'].max():2d}")
        except Exception as e:
            skipped.append((image_file,str(e))); print(f"SKIP  {image_file:30s} {e}")
    if not all_forecasts: raise RuntimeError("No fan plots successfully processed.")
    FALL=pd.concat(all_forecasts,ignore_index=True).sort_values(["report","target"]).reset_index(drop=True)
    key=["country","report","target","variable"]
    dup=FALL[FALL.duplicated(subset=key,keep=False)]
    if not dup.empty:
        print("\nWARNING: duplicate forecasts\n",dup[key+["forecast","source_file"]])
    if output_file is not None:
        output_file=Path(output_file); output_file.parent.mkdir(parents=True,exist_ok=True); FALL.to_csv(output_file,index=False)
    print("\n"+"="*70+"\nFINISHED\n"+"="*70)
    print(f"Successful plots: {len(all_forecasts)}\nSkipped plots:    {len(skipped)}\nForecast rows:    {len(FALL)}")
    if output_file is not None: print(f"\nWritten to:\n{output_file}")
    if skipped:
        print("\nSkipped plots:")
        for name,error in skipped: print(f"  {name}\n      {error}")
    return FALL

def read_fan_files_from_excel(
        excel_file,
        sheet_name=0):
    """
    Read fan-plot specifications from CPI axes.xlsx.

    Expected columns
    ----------------
    png_file
    report
    year_lower
    year_upper
    pct_lower
    pct_higher

    Returns
    -------
    list of dict

    Each dictionary has:
        file
        report
        axis_box
    """

    excel_file = Path(excel_file)

    T = pd.read_excel(
        excel_file,
        sheet_name=sheet_name
    )

    # Clean column names
    T.columns = [
        str(c).strip()
        for c in T.columns
    ]

    required = {
        "png_file",
        "report",
        "year_lower",
        "year_upper",
        "pct_lower",
        "pct_higher",
    }

    missing = (
        required
        - set(T.columns)
    )

    if missing:

        raise ValueError(
            "Missing required columns in "
            f"{excel_file.name}: "
            f"{sorted(missing)}"
        )


    # Remove completely blank rows
    T = T.dropna(
        how="all"
    ).copy()


    # Require the essential fields
    T = T.dropna(
        subset=[
            "png_file",
            "report",
            "year_lower",
            "year_upper",
            "pct_lower",
            "pct_higher",
        ]
    ).copy()


    fan_files = []


    for _, row in T.iterrows():

        # ----------------------------------------------------
        # PNG filename
        # ----------------------------------------------------

        filename = str(
            row["png_file"]
        ).strip()

        # Spreadsheet currently omits ".png".
        # Add it only if no PNG extension is present.
        if not filename.lower().endswith(
            ".png"
        ):

            filename += ".png"


        # ----------------------------------------------------
        # Report quarter
        # ----------------------------------------------------

        report = str(
            row["report"]
        ).strip()

        # Excel sometimes converts strings/numbers in ways
        # that leave a trailing ".0". This does not normally
        # affect YYYYQ# values, but validate explicitly.
        if not re.fullmatch(
            r"\d{4}Q[1-4]",
            report
        ):

            raise ValueError(
                f"Invalid report quarter "
                f"{report!r} for {filename}"
            )


        # ----------------------------------------------------
        # Axis calibration
        #
        # axis_box:
        #
        #   year_left
        #   year_right
        #   value_bottom
        #   value_top
        # ----------------------------------------------------

        axis_box = (
            float(row["year_lower"]),
            float(row["year_upper"]),
            float(row["pct_lower"]),
            float(row["pct_higher"]),
        )


        fan_files.append({

            "file":
                filename,

            "report":
                report,

            "axis_box":
                axis_box,
        })


    print()
    print(
        f"Read {len(fan_files)} fan plots "
        f"from {excel_file.name}"
    )


    return fan_files

# ============================================================
# USER CONFIGURATION
# ============================================================
# axis_box = (year_left, year_right, value_bottom, value_top)
# These are the DATA coordinates corresponding to the four edges
# of the plot rectangle. plot_box is normally detected automatically.
# If automatic detection fails for one image, add e.g.
#     "plot_box": (44, 61, 873, 683),
# to that image's dictionary.

# fan_files = [
#     {
#         "file": "CPI 2009 May.png",
#         "report": "2009Q2",
#         "axis_box": (2004.0, 2011.0, 0.0, 14.0),
#     },
#     {
#         "file": "CPI 2016 Oct.png",
#         "report": "2016Q4",
#         "axis_box": (2007.0, 2018.0, 0.0, 14.0),
#     },
#     # Validation figure; adjust axis_box if the visible frame differs.
#     # {
#     #     "file": "CPI 2018 Oct.png",
#     #     "report": "2018Q4",
#     #     "axis_box": (..., ..., ..., ...),
#     # },
# ]


if __name__ == "__main__":
    AXES_FILE = Path(
        "../../data/ZAF/raw/CPI axes.xlsx"
    )

    fan_files = read_fan_files_from_excel(
        AXES_FILE
    )

    Ffan = process_all_fan_plots(
        fan_files,
        country="ZAF",
        variable="CPI",
        output_file="../../data/ZAF/processed/forecasts_fan.csv",
        make_diagnostics=True,
        quarter_offset=0.5,
        debug_plot_box=False,
    )

    print("\nFirst extracted forecasts:")
    print(Ffan.head(20).to_string(index=False))

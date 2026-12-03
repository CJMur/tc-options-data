import io
import os
import sys
import time

import pandas as pd
import requests

OPTIONS_SHEET_URL = os.environ.get(
    "OPTIONS_SHEET_URL",
    "https://docs.google.com/spreadsheets/d/1d9FQ5mn--MSNJ_WJkU--IvoSRU0gQBqE0f9s9zEb0Q4/export?format=csv&gid=0")
FWD_CURVE_URL = os.environ.get(
    "FWD_CURVE_URL",
    "https://docs.google.com/spreadsheets/d/1d9FQ5mn--MSNJ_WJkU--IvoSRU0gQBqE0f9s9zEb0Q4/export?format=csv&gid=861426630")

MIN_OPTION_ROWS = 1000   # the real file has ~100,000 rows; anything tiny is an error page or a half-loaded sheet


def fetch_csv(url, attempts=3):
    """Download a sheet as CSV text, retrying on network errors / bad replies."""
    last = None
    for i in range(attempts):
        try:
            r = requests.get(url, timeout=120)
            r.raise_for_status()
            if "text/html" in r.headers.get("Content-Type", "").lower():
                raise RuntimeError("Google returned a web page instead of CSV (sign-in or error page)")
            return pd.read_csv(io.StringIO(r.text), dtype=str, on_bad_lines="skip")
        except Exception as e:  # noqa: BLE001
            last = e
            print(f"  attempt {i + 1}/{attempts} failed: {e}")
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"Could not fetch {url[:60]}...: {last}")


print("Fetching Options Data from Google...")
df_opts = fetch_csv(OPTIONS_SHEET_URL)
print("Fetching Forward Curve from Google...")
df_fwd = fetch_csv(FWD_CURVE_URL)

# Safety check: never overwrite the good files with an empty or broken download.
problems = []
if len(df_opts) < MIN_OPTION_ROWS:
    problems.append(f"options data has only {len(df_opts)} rows (expected at least {MIN_OPTION_ROWS})")
for col in ("BusDate", "ASXCode", "Settlement"):
    if col not in df_opts.columns:
        problems.append(f"options data is missing the '{col}' column")
if len(df_fwd) < 1 or len(df_fwd.columns) < 3:
    problems.append("forward curve data is empty or has too few columns")
if problems:
    print("NOT updating - the download looks wrong: " + "; ".join(problems))
    sys.exit(1)

df_opts.to_parquet("options_data.parquet", engine="pyarrow", index=False)
df_fwd.to_parquet("fwd_curve.parquet", engine="pyarrow", index=False)
print(f"Successfully generated Parquet files! ({len(df_opts)} option rows, {len(df_fwd)} forward-curve rows)")

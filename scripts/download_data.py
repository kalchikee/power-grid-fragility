"""
Power Grid Fragility - Data Download Script
Downloads all source data for the Blackout Vulnerability Index (BVI)
"""

import os
import requests
import zipfile
import io
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(BASE, "data", "raw")
os.makedirs(RAW, exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0 (academic research)"}

def download_file(url, dest, label=""):
    print(f"Downloading {label or url} ...")
    r = requests.get(url, headers=HEADERS, timeout=120, stream=True)
    r.raise_for_status()
    with open(dest, "wb") as f:
        for chunk in r.iter_content(65536):
            f.write(chunk)
    print(f"  → saved to {dest}")
    return dest

def download_zip_extract(url, extract_to, label=""):
    print(f"Downloading {label or url} ...")
    r = requests.get(url, headers=HEADERS, timeout=180, stream=True)
    r.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        z.extractall(extract_to)
    print(f"  → extracted to {extract_to}")

# ── 1. EIA-861 Reliability Data (SAIDI/SAIFI) ────────────────────────────────
def download_eia861():
    dest = os.path.join(RAW, "eia861")
    os.makedirs(dest, exist_ok=True)
    # Most recent 3 years available
    years = [2022, 2021, 2020]
    for yr in years:
        if yr == 2024:
            url = f"https://www.eia.gov/electricity/data/eia861/zip/f861{yr}.zip"
        else:
            url = f"https://www.eia.gov/electricity/data/eia861/archive/zip/f861{yr}.zip"
        out = os.path.join(dest, str(yr))
        os.makedirs(out, exist_ok=True)
        try:
            download_zip_extract(url, out, f"EIA-861 {yr}")
        except Exception as e:
            print(f"  FAIL EIA-861 {yr}: {e}")

# ── 2. FEMA National Risk Index (county-level CSV) ───────────────────────────
def download_fema_nri():
    dest = os.path.join(RAW, "fema_nri")
    os.makedirs(dest, exist_ok=True)
    url = "https://www.fema.gov/about/reports-and-data/openfema/nri/v120/NRI_Table_Counties.zip"
    try:
        download_zip_extract(url, dest, "FEMA NRI Counties")
    except Exception as e:
        print(f"  FAIL FEMA NRI: {e}")

# ── 3. EIA-860 Power Plant Locations ─────────────────────────────────────────
def download_eia860():
    dest = os.path.join(RAW, "eia860")
    os.makedirs(dest, exist_ok=True)
    url = "https://www.eia.gov/electricity/data/eia860/archive/xls/eia8602022.zip"
    try:
        download_zip_extract(url, dest, "EIA-860 2022")
    except Exception as e:
        print(f"  FAIL EIA-860: {e}")

# ── 4. US County GeoJSON (Census TIGER simplified) ───────────────────────────
def download_county_geojson():
    dest = os.path.join(RAW, "counties")
    os.makedirs(dest, exist_ok=True)
    # Census TIGER 2022 counties shapefile (500k simplified)
    url = "https://www2.census.gov/geo/tiger/GENZ2022/shp/cb_2022_us_county_500k.zip"
    try:
        download_zip_extract(url, dest, "Census TIGER Counties")
    except Exception as e:
        print(f"  FAIL County shapefile: {e}")

# ── 5. HHS emPOWER Program (electricity-dependent Medicare beneficiaries) ─────
def download_empower():
    dest = os.path.join(RAW, "empower")
    os.makedirs(dest, exist_ok=True)
    # emPOWER county-level data via public OpenFEMA/HHS data endpoint
    urls = [
        "https://empowerprogram.hhs.gov/docs/emPOWER_County_Data_Master.xlsx",
        "https://empowermap.hhs.gov/data/emPOWER_Map_Data_County_Level.xlsx",
    ]
    for url in urls:
        try:
            download_file(url, os.path.join(dest, "empower_county.xlsx"), "HHS emPOWER")
            break
        except Exception as e:
            print(f"  emPOWER attempt failed ({url[:60]}...): {e}")
    else:
        print("  WARN emPOWER: all URLs failed, will use Census-based estimate")

if __name__ == "__main__":
    print("=" * 60)
    print("Power Grid Fragility - Data Download")
    print("=" * 60)
    download_eia861()
    download_fema_nri()
    download_eia860()
    download_county_geojson()
    download_empower()
    print("\nAll downloads attempted.")

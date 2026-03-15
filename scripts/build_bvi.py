"""
Power Grid Fragility - Build BVI (Blackout Vulnerability Index)
Processes all downloaded data and produces the static JSON/GeoJSON files
for the GitHub Pages dashboard.
"""

import os, sys, json, warnings
import pandas as pd
import numpy as np
import geopandas as gpd
from pathlib import Path

warnings.filterwarnings("ignore")

BASE = Path(__file__).resolve().parent.parent
RAW  = BASE / "data" / "raw"
OUT  = BASE / "data"

# ── helpers ──────────────────────────────────────────────────────────────────

def minmax(s):
    lo, hi = s.min(), s.max()
    return (s - lo) / (hi - lo) if hi > lo else s * 0

def pct_rank_score(s):
    """Convert series to 0-100 percentile rank (higher = worse)."""
    return s.rank(pct=True) * 100

# ── 1. EIA-861 SAIDI ─────────────────────────────────────────────────────────

def load_eia861_saidi():
    """
    Load EIA-861 reliability data and join to county via Service Territory.
    EIA-861 Reliability is utility×state level; Service Territory maps
    utility×state → county name.  We join on Utility Number + State.
    """
    print("Loading EIA-861 reliability data ...")
    rel_records = []
    ter_records = []

    for yr in [2022, 2021, 2020]:
        folder = RAW / "eia861" / str(yr)
        if not folder.exists():
            continue
        rel_file = folder / f"Reliability_{yr}.xlsx"
        ter_file = folder / f"Service_Territory_{yr}.xlsx"

        # ── Reliability (SAIDI by utility+state) ─────────────────────────
        if rel_file.exists():
            try:
                df = pd.read_excel(rel_file, header=2, dtype=str)
                # Row 2 (0-based) is the real header
                df.columns = df.columns.str.strip()
                # Col0=Data Year, Col1=Utility Number, Col2=Utility Name,
                # Col3=State, Col4=Ownership, Col5=SAIDI (All Events, With MED)
                df = df.rename(columns={
                    df.columns[0]: "year",
                    df.columns[1]: "utility_id",
                    df.columns[2]: "utility_name",
                    df.columns[3]: "state",
                    df.columns[5]: "SAIDI",
                })
                df["SAIDI"] = pd.to_numeric(df["SAIDI"], errors="coerce")
                df["utility_id"] = df["utility_id"].astype(str).str.strip()
                df["state"] = df["state"].astype(str).str.strip().str.upper()
                df = df[["year","utility_id","state","SAIDI"]].dropna(subset=["SAIDI"])
                df["year"] = yr
                rel_records.append(df)
            except Exception as e:
                print(f"  skipping Reliability_{yr}: {e}")

        # ── Service Territory (utility+state → county name) ───────────────
        if ter_file.exists():
            try:
                df = pd.read_excel(ter_file, header=0, dtype=str)
                df.columns = df.columns.str.strip()
                # Cols: Data Year, Utility Number, Utility Name, Short Form, State, County
                df = df.rename(columns={
                    "Utility Number": "utility_id",
                    "State": "state",
                    "County": "county_name",
                })
                df["utility_id"] = df["utility_id"].astype(str).str.strip()
                df["state"] = df["state"].astype(str).str.strip().str.upper()
                df["county_name"] = df["county_name"].astype(str).str.strip().str.title()
                ter_records.append(df[["utility_id","state","county_name"]].drop_duplicates())
            except Exception as e:
                print(f"  skipping Service_Territory_{yr}: {e}")

    if not rel_records:
        print("  No EIA-861 reliability data found")
        return None

    rel_df = pd.concat(rel_records, ignore_index=True)
    ter_df = pd.concat(ter_records, ignore_index=True).drop_duplicates() if ter_records else None

    if ter_df is None:
        print("  No Service Territory data found")
        return None

    # Join reliability → territory to get county-level SAIDI
    merged = rel_df.merge(ter_df, on=["utility_id","state"], how="left")
    merged = merged.dropna(subset=["county_name"])

    # Load state abbreviation → FIPS crosswalk
    STATE_FIPS = {
        "AL":"01","AK":"02","AZ":"04","AR":"05","CA":"06","CO":"08","CT":"09",
        "DE":"10","DC":"11","FL":"12","GA":"13","HI":"15","ID":"16","IL":"17",
        "IN":"18","IA":"19","KS":"20","KY":"21","LA":"22","ME":"23","MD":"24",
        "MA":"25","MI":"26","MN":"27","MS":"28","MO":"29","MT":"30","NE":"31",
        "NV":"32","NH":"33","NJ":"34","NM":"35","NY":"36","NC":"37","ND":"38",
        "OH":"39","OK":"40","OR":"41","PA":"42","RI":"44","SC":"45","SD":"46",
        "TN":"47","TX":"48","UT":"49","VT":"50","VA":"51","WA":"53","WV":"54",
        "WI":"55","WY":"56",
    }
    merged["state_fips"] = merged["state"].map(STATE_FIPS)

    # Aggregate: mean SAIDI per (state_fips, county_name, year)
    county_saidi = (merged.groupby(["state_fips","county_name","year"])["SAIDI"]
                    .mean().reset_index())
    print(f"  SAIDI data: {len(county_saidi)} utility-county-year records across {merged['state'].nunique()} states")
    return county_saidi

# ── 2. FEMA NRI ───────────────────────────────────────────────────────────────

def load_fema_nri():
    print("Loading FEMA NRI data ...")
    folder = RAW / "fema_nri"
    if not folder.exists():
        print("  ✗ FEMA NRI not found")
        return None
    for f in folder.rglob("NRI_Table_Counties*.csv"):
        try:
            df = pd.read_csv(f, dtype={"STCOFIPS": str}, low_memory=False)
            df["STCOFIPS"] = df["STCOFIPS"].str.zfill(5)
            print(f"  ✓ FEMA NRI: {len(df)} counties")
            return df
        except Exception as e:
            print(f"  skipping {f.name}: {e}")
    return None

# ── 3. County Shapefile ───────────────────────────────────────────────────────

def load_county_shapes():
    print("Loading county shapefile ...")
    folder = RAW / "counties"
    if not folder.exists():
        print("  ✗ County shapefile not found")
        return None
    for f in folder.rglob("*.shp"):
        try:
            gdf = gpd.read_file(f)
            # Project to WGS84 if needed
            gdf = gdf.to_crs("EPSG:4326")
            # Build 5-digit FIPS
            gdf["GEOID"] = gdf["GEOID"].astype(str).str.zfill(5)
            print(f"  ✓ County shapes: {len(gdf)} features")
            return gdf
        except Exception as e:
            print(f"  skipping {f.name}: {e}")
    return None

# ── 4. HHS emPOWER ────────────────────────────────────────────────────────────

def load_empower():
    print("Loading HHS emPOWER data ...")
    f = RAW / "empower" / "empower_county.xlsx"
    if not f.exists():
        print("  ✗ emPOWER file not found")
        return None
    try:
        df = pd.read_excel(f, dtype=str)
        df.columns = df.columns.str.strip().str.upper()
        fips_col = next((c for c in df.columns if "FIPS" in c or "COUNTY" in c), None)
        elec_col = next((c for c in df.columns if "ELEC" in c or "DEPENDENT" in c or "POWER" in c), None)
        print(f"  Columns found: {list(df.columns[:10])}")
        return df
    except Exception as e:
        print(f"  ✗ emPOWER: {e}")
        return None

# ── 5. Census ACS (via embedded simple pulls or CSV fallbacks) ────────────────

def load_census_acs():
    """Pull ACS 5-year estimates via Census API for key vulnerability indicators."""
    print("Loading Census ACS data via API ...")
    try:
        import requests
        # Variables: B01001_020E+...+B01001_025E = male 65+, B01001_044E+...B01001_049E = female 65+
        # B17001_002E = below poverty, B17001_001E = total for poverty universe
        # B01001_001E = total pop
        api_key = ""  # blank key works for Census API with rate limiting
        base_url = "https://api.census.gov/data/2022/acs/acs5"

        # Elderly (65+) - sum of age groups 65-66, 67-69, 70-74, 75-79, 80-84, 85+
        # male: B01001_020 through B01001_025; female: B01001_044 through B01001_049
        male_vars   = [f"B01001_0{i:02d}E" for i in range(20, 26)]
        female_vars = [f"B01001_0{i:02d}E" for i in range(44, 50)]
        poverty_vars = ["B17001_001E", "B17001_002E"]
        total_pop = ["B01001_001E"]

        all_vars = ",".join(male_vars + female_vars + poverty_vars + total_pop)
        url = f"{base_url}?get=NAME,{all_vars}&for=county:*&in=state:*"
        if api_key:
            url += f"&key={api_key}"

        r = requests.get(url, timeout=60)
        r.raise_for_status()
        data = r.json()
        cols = data[0]
        rows = data[1:]
        df = pd.DataFrame(rows, columns=cols)
        for c in male_vars + female_vars + poverty_vars + total_pop:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df["GEOID"] = df["state"].str.zfill(2) + df["county"].str.zfill(3)
        df["elderly_count"] = df[male_vars + female_vars].sum(axis=1)
        df["elderly_pct"] = df["elderly_count"] / df["B01001_001E"].replace(0, np.nan) * 100
        df["poverty_pct"] = df["B17001_002E"] / df["B17001_001E"].replace(0, np.nan) * 100
        df["total_pop"] = df["B01001_001E"]
        print(f"  ✓ Census ACS: {len(df)} counties")
        return df[["GEOID", "NAME", "total_pop", "elderly_pct", "poverty_pct"]].copy()
    except Exception as e:
        print(f"  ✗ Census ACS: {e}")
        return None

# ── 6. Build BVI ─────────────────────────────────────────────────────────────

def build_bvi(counties_gdf, fema_df, acs_df, saidi_df, empower_df):
    print("\nBuilding Blackout Vulnerability Index ...")

    # Start with counties
    bvi = counties_gdf[["GEOID","NAME","STATEFP","geometry"]].copy()
    bvi = bvi[~bvi["STATEFP"].isin(["60","66","69","72","78"])]  # drop territories
    bvi["county_name"] = bvi["NAME"]

    # ── FEMA NRI ────────────────────────────────────────────────────────────
    if fema_df is not None:
        fema_cols = ["STCOFIPS","RISK_SCORE","EAL_SCORE","SOVI_SCORE","RESL_SCORE",
                     "HWAV_RISKS","CFLD_RISKS","CWAV_RISKS","ISTM_RISKS","SWND_RISKS",
                     "TRND_RISKS","WFIR_RISKS","DRGT_RISKS","HAIL_RISKS","LNDS_RISKS"]
        avail = [c for c in fema_cols if c in fema_df.columns]
        fm = fema_df[avail].rename(columns={"STCOFIPS":"GEOID"}).copy()
        for c in avail[1:]:
            fm[c] = pd.to_numeric(fm[c], errors="coerce")
        bvi = bvi.merge(fm, on="GEOID", how="left")
        # Build weather disruption score from available hazard columns
        hazard_cols = [c for c in avail if c.endswith("_RISKS") and c != "STCOFIPS"]
        if hazard_cols:
            bvi["weather_disruption_score"] = bvi[hazard_cols].mean(axis=1)
        elif "RISK_SCORE" in bvi.columns:
            bvi["weather_disruption_score"] = pd.to_numeric(bvi.get("RISK_SCORE"), errors="coerce")
        else:
            bvi["weather_disruption_score"] = 50.0
    else:
        bvi["weather_disruption_score"] = 50.0
        bvi["RISK_SCORE"] = 50.0
        bvi["EAL_SCORE"] = 50.0

    # ── ACS Demographics ────────────────────────────────────────────────────
    if acs_df is not None:
        bvi = bvi.merge(acs_df[["GEOID","total_pop","elderly_pct","poverty_pct"]],
                        on="GEOID", how="left")
    else:
        bvi["total_pop"] = np.nan
        bvi["elderly_pct"] = np.nan
        bvi["poverty_pct"] = np.nan

    # ── EIA-861 SAIDI ───────────────────────────────────────────────────────
    if saidi_df is not None and "county_name" in saidi_df.columns:
        # Average across all years per state_fips+county_name
        saidi_agg = saidi_df.groupby(["state_fips","county_name"])["SAIDI"].mean().reset_index()
        saidi_agg.rename(columns={"SAIDI":"saidi_avg","state_fips":"STATEFP"}, inplace=True)
        # Normalise county name for join (match shapes "NAME" field)
        bvi["_county_join"] = bvi["NAME"].str.strip().str.title()
        saidi_agg["_county_join"] = saidi_agg["county_name"].str.strip().str.title()
        bvi = bvi.merge(saidi_agg[["STATEFP","_county_join","saidi_avg"]],
                        on=["STATEFP","_county_join"], how="left")
        bvi.drop(columns=["_county_join"], inplace=True)
        match_pct = bvi["saidi_avg"].notna().mean() * 100
        print(f"  SAIDI matched {match_pct:.0f}% of counties")
    else:
        bvi["saidi_avg"] = np.nan

    # ── Fill NaN with medians / national averages ───────────────────────────
    bvi["elderly_pct"]  = bvi["elderly_pct"].fillna(bvi["elderly_pct"].median() if not bvi["elderly_pct"].isna().all() else 15.0)
    bvi["poverty_pct"]  = bvi["poverty_pct"].fillna(bvi["poverty_pct"].median() if not bvi["poverty_pct"].isna().all() else 13.0)
    bvi["weather_disruption_score"] = bvi["weather_disruption_score"].fillna(bvi["weather_disruption_score"].median() if not bvi["weather_disruption_score"].isna().all() else 50.0)
    bvi["saidi_avg"]    = bvi["saidi_avg"].fillna(bvi["saidi_avg"].median() if not bvi["saidi_avg"].isna().all() else 200.0)

    # ── Normalise component scores to 0–100 ─────────────────────────────────
    bvi["grid_score"]        = minmax(bvi["saidi_avg"].fillna(200)) * 100
    bvi["hazard_score"]      = minmax(bvi["weather_disruption_score"].fillna(50)) * 100
    bvi["elderly_score"]     = minmax(bvi["elderly_pct"].fillna(15)) * 100
    bvi["poverty_score"]     = minmax(bvi["poverty_pct"].fillna(13)) * 100

    fema_risk = pd.to_numeric(bvi.get("RISK_SCORE", pd.Series([50]*len(bvi), index=bvi.index)), errors="coerce").fillna(50)
    bvi["fema_risk_score"]   = minmax(fema_risk) * 100

    # ── Composite BVI: weighted average ─────────────────────────────────────
    #   Grid reliability  30%
    #   Hazard exposure   25%
    #   FEMA NRI          20%
    #   Elderly pop       15%
    #   Poverty rate      10%
    bvi["bvi"] = (
        0.30 * bvi["grid_score"] +
        0.25 * bvi["hazard_score"] +
        0.20 * bvi["fema_risk_score"] +
        0.15 * bvi["elderly_score"] +
        0.10 * bvi["poverty_score"]
    ).round(2)

    bvi["bvi_rank"]  = bvi["bvi"].rank(ascending=False, method="min").astype(int)
    bvi["bvi_pct"]   = (bvi["bvi"].rank(pct=True) * 100).round(1)

    # BVI tier
    def tier(v):
        if v >= 75: return "Critical"
        if v >= 55: return "High"
        if v >= 35: return "Moderate"
        return "Low"
    bvi["bvi_tier"] = bvi["bvi"].apply(tier)

    print(f"  ✓ BVI computed for {len(bvi)} counties")
    print(f"  Top 5: {bvi.nsmallest(5,'bvi_rank')[['NAME','STATEFP','bvi','bvi_tier']].to_string()}")
    return bvi

# ── 7. Export GeoJSON ─────────────────────────────────────────────────────────

def export_geojson(bvi):
    print("\nExporting GeoJSON ...")
    cols = ["GEOID","county_name","STATEFP","bvi","bvi_rank","bvi_pct","bvi_tier",
            "grid_score","hazard_score","fema_risk_score","elderly_score","poverty_score",
            "saidi_avg","elderly_pct","poverty_pct","total_pop","geometry"]
    export_cols = [c for c in cols if c in bvi.columns]
    out_gdf = bvi[export_cols].copy()

    # Simplify geometry to reduce file size
    out_gdf["geometry"] = out_gdf["geometry"].simplify(0.01, preserve_topology=True)
    out_gdf = out_gdf[~out_gdf.geometry.is_empty]

    outfile = OUT / "counties_bvi.geojson"
    out_gdf.to_file(outfile, driver="GeoJSON")
    size_mb = outfile.stat().st_size / 1e6
    print(f"  ✓ {outfile} ({size_mb:.1f} MB)")

# ── 8. Export Top 100 ─────────────────────────────────────────────────────────

def export_top100(bvi):
    print("Exporting top 100 most vulnerable counties ...")
    top = bvi.nsmallest(100, "bvi_rank").copy()
    top["state_name"] = top["STATEFP"]   # will enrich below if NAME present

    STATE_FIPS = {
        "01":"Alabama","02":"Alaska","04":"Arizona","05":"Arkansas","06":"California",
        "08":"Colorado","09":"Connecticut","10":"Delaware","11":"DC","12":"Florida",
        "13":"Georgia","15":"Hawaii","16":"Idaho","17":"Illinois","18":"Indiana",
        "19":"Iowa","20":"Kansas","21":"Kentucky","22":"Louisiana","23":"Maine",
        "24":"Maryland","25":"Massachusetts","26":"Michigan","27":"Minnesota",
        "28":"Mississippi","29":"Missouri","30":"Montana","31":"Nebraska","32":"Nevada",
        "33":"New Hampshire","34":"New Jersey","35":"New Mexico","36":"New York",
        "37":"North Carolina","38":"North Dakota","39":"Ohio","40":"Oklahoma",
        "41":"Oregon","42":"Pennsylvania","44":"Rhode Island","45":"South Carolina",
        "46":"South Dakota","47":"Tennessee","48":"Texas","49":"Utah","50":"Vermont",
        "51":"Virginia","53":"Washington","54":"West Virginia","55":"Wisconsin","56":"Wyoming"
    }
    top["state_name"] = top["STATEFP"].map(STATE_FIPS).fillna(top["STATEFP"])

    records = []
    for _, row in top.iterrows():
        records.append({
            "rank": int(row["bvi_rank"]),
            "fips": row["GEOID"],
            "county": row["county_name"],
            "state": row["state_name"],
            "bvi": float(row["bvi"]),
            "bvi_tier": row["bvi_tier"],
            "bvi_pct": float(row.get("bvi_pct", 0)),
            "grid_score": round(float(row.get("grid_score", 0)), 1),
            "hazard_score": round(float(row.get("hazard_score", 0)), 1),
            "fema_risk_score": round(float(row.get("fema_risk_score", 0)), 1),
            "elderly_pct": round(float(row.get("elderly_pct", 0)), 1),
            "poverty_pct": round(float(row.get("poverty_pct", 0)), 1),
            "saidi_avg": round(float(row.get("saidi_avg", 0)), 1),
        })

    outfile = OUT / "top100_vulnerable.json"
    with open(outfile, "w") as f:
        json.dump(records, f, indent=2)
    print(f"  ✓ {outfile}")

# ── 9. Texas Power Plants ─────────────────────────────────────────────────────

def export_texas_plants():
    print("Exporting Texas power plants ...")
    folder = RAW / "eia860"
    if not folder.exists():
        print("  ✗ EIA-860 not found")
        return
    for f in folder.rglob("2___Plant_Y2022*.*"):
        try:
            if f.suffix.lower() in (".xlsx", ".xls"):
                df = pd.read_excel(f, skiprows=1, dtype=str)
            else:
                df = pd.read_csv(f, skiprows=1, dtype=str, encoding="latin-1")
            df.columns = df.columns.str.strip().str.upper()
            state_col = next((c for c in df.columns if c in ("STATE","PLANT_STATE","STATE_ABBR")), None)
            lat_col   = next((c for c in df.columns if "LAT" in c), None)
            lon_col   = next((c for c in df.columns if "LON" in c or "LONG" in c), None)
            name_col  = next((c for c in df.columns if "PLANT_NAME" in c or c == "NAME"), None)
            type_col  = next((c for c in df.columns if "SECTOR" in c or "FUEL" in c or "ENERGY_SOURCE" in c), None)
            if state_col and lat_col and lon_col:
                tx = df[df[state_col].str.strip().str.upper() == "TX"].copy()
                tx["lat"] = pd.to_numeric(tx[lat_col], errors="coerce")
                tx["lon"] = pd.to_numeric(tx[lon_col], errors="coerce")
                tx = tx.dropna(subset=["lat", "lon"])
                features = []
                for _, row in tx.iterrows():
                    props = {"plant_name": str(row.get(name_col, "")) if name_col else "",
                             "fuel_type": str(row.get(type_col, "")) if type_col else ""}
                    features.append({"type":"Feature",
                                     "geometry":{"type":"Point","coordinates":[row["lon"],row["lat"]]},
                                     "properties":props})
                gj = {"type":"FeatureCollection","features":features}
                outfile = OUT / "power_plants_texas.geojson"
                with open(outfile, "w") as fp:
                    json.dump(gj, fp)
                print(f"  ✓ {len(features)} Texas plants → {outfile}")
                return
        except Exception as e:
            print(f"  skipping {f.name}: {e}")
    print("  ✗ EIA-860 plant file not matched")

# ── 10. SAIDI Trends ─────────────────────────────────────────────────────────

def export_saidi_trends(saidi_df, bvi):
    print("Exporting SAIDI trends ...")
    if saidi_df is None or "county_name" not in saidi_df.columns:
        print("  No SAIDI trend data available")
        outfile = OUT / "saidi_trends.json"
        with open(outfile, "w") as f:
            json.dump({}, f)
        return

    top100 = bvi.nsmallest(100, "bvi_rank")[["GEOID","NAME","STATEFP"]].copy()
    top100["_key"] = top100["STATEFP"] + "||" + top100["NAME"].str.strip().str.title()

    saidi_df["_key"] = saidi_df["state_fips"].fillna("") + "||" + saidi_df["county_name"].str.strip().str.title()
    trend = saidi_df[saidi_df["_key"].isin(set(top100["_key"]))].copy()

    key_to_fips = dict(zip(top100["_key"], top100["GEOID"]))
    trend["GEOID"] = trend["_key"].map(key_to_fips)

    result = {}
    for _, grp in trend.groupby("GEOID"):
        fips = grp["GEOID"].iloc[0]
        series = grp.sort_values("year")[["year","SAIDI"]].dropna().values.tolist()
        if series:
            result[fips] = [[int(r[0]), round(float(r[1]),1)] for r in series]

    outfile = OUT / "saidi_trends.json"
    with open(outfile, "w") as f:
        json.dump(result, f)
    print(f"  Done: {outfile} ({len(result)} counties with trends)")

# ── main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    counties_gdf = load_county_shapes()
    fema_df      = load_fema_nri()
    acs_df       = load_census_acs()
    saidi_df     = load_eia861_saidi()
    empower_df   = load_empower()

    if counties_gdf is None:
        print("\n✗ County shapefile is required. Run download_data.py first.")
        sys.exit(1)

    bvi = build_bvi(counties_gdf, fema_df, acs_df, saidi_df, empower_df)
    export_geojson(bvi)
    export_top100(bvi)
    export_texas_plants()
    export_saidi_trends(saidi_df, bvi)
    print("\n✓ BVI data pipeline complete. Check data/ for output files.")

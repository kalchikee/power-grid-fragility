# Power Grid Fragility — Blackout Vulnerability Index

**Live Demo:** [kalchikee.github.io/power-grid-fragility](https://kalchikee.github.io/power-grid-fragility)

A national-scale interactive dashboard mapping the **Blackout Vulnerability Index (BVI)** for every US county — combining grid reliability history, extreme weather exposure, FEMA hazard risk, and population susceptibility into a single composite score.

---

## Why This Matters

Extended power outages kill people. During Winter Storm Uri (2021), 246+ Texans died during prolonged blackouts. Hurricane Maria caused ~3,000 deaths in Puerto Rico partly from months of power loss. Yet most communities have no accessible tool to understand their relative vulnerability. This project builds that tool.

---

## Dashboard Features

- **National choropleth map** — BVI tiers (Critical / High / Moderate / Low) for all 3,144 US counties
- **County search** — fuzzy-search any county with instant card popup
- **Layer switcher** — toggle between BVI, Grid Score, Hazard Exposure, Elderly %, and Poverty %
- **County detail card** — component breakdown bars, SAIDI trend sparkline, demographic stats
- **Texas deep dive** — isolated ERCOT grid with 1,061 power plant locations overlay
- **Top 100 rankings** — sortable table with state/tier filters

---

## Blackout Vulnerability Index (BVI)

| Component | Weight | Source |
|-----------|--------|--------|
| Grid Reliability (SAIDI) | 30% | EIA-861 Annual Electric Power Industry Report |
| Hazard Exposure | 25% | FEMA National Risk Index v1.20 |
| FEMA NRI Risk Score | 20% | FEMA National Risk Index v1.20 |
| Elderly Population (65+) | 15% | Census ACS 5-Year Estimates |
| Poverty Rate | 10% | Census ACS 5-Year Estimates |

BVI scores range 0–100. Counties scoring ≥75 are classified **Critical**, ≥55 **High**, ≥35 **Moderate**, and below **Low**.

---

## Data Sources

| Dataset | Source | Year |
|---------|--------|------|
| SAIDI/SAIFI Reliability | [EIA Form 861](https://www.eia.gov/electricity/data/eia861/) | 2020–2022 |
| Power Plant Locations | [EIA Form 860](https://www.eia.gov/electricity/data/eia860/) | 2022 |
| Hazard Risk Index | [FEMA NRI v1.20](https://www.fema.gov/flood-maps/products-tools/national-risk-index) | Dec 2025 |
| Elderly & Poverty | [Census ACS 5-Year](https://data.census.gov) | 2022 |
| County Boundaries | [Census TIGER 2022](https://www.census.gov/geographies/mapping-files/time-series/geo/carto-boundary-file.html) | 2022 |

---

## Repository Structure

```
/
├── index.html                  # Dashboard entry point
├── style.css                   # Dark-theme UI styles
├── app.js                      # Mapbox GL JS + Chart.js dashboard
├── data/
│   ├── counties_bvi.geojson    # 3,144 counties with BVI attributes
│   ├── power_plants_texas.geojson  # 1,061 TX power plant locations
│   ├── top100_vulnerable.json  # Top 100 most vulnerable counties
│   └── saidi_trends.json       # Year-over-year SAIDI trends
├── scripts/
│   ├── download_data.py        # Downloads all raw source data
│   └── build_bvi.py            # Processes data → GeoJSON/JSON
├── notebooks/
│   ├── 01_eia_reliability.ipynb
│   ├── 02_weather_hazard_scoring.ipynb
│   ├── 03_population_vulnerability.ipynb
│   └── 04_bvi_construction.ipynb
└── README.md
```

---

## Reproduce the Data

```bash
# Install dependencies
pip install pandas geopandas requests openpyxl

# Download source data (~500MB total)
python scripts/download_data.py

# Build BVI and export GeoJSON/JSON
python scripts/build_bvi.py
```

Outputs: `data/counties_bvi.geojson`, `data/top100_vulnerable.json`, `data/power_plants_texas.geojson`, `data/saidi_trends.json`

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Map Engine | [Mapbox GL JS v3](https://docs.mapbox.com/mapbox-gl-js/) |
| Charts | [Chart.js v4](https://www.chartjs.org/) |
| Search | [Fuse.js v7](https://fusejs.io/) |
| Data Processing | Python (pandas, geopandas) |
| Hosting | GitHub Pages |

---

## Portfolio Context

This project demonstrates multi-source data integration (EIA, FEMA, Census), composite index construction, infrastructure analysis, and national-scale web deployment. Energy resilience is one of the fastest-growing domains in government and consulting, driven by climate change and grid modernization investment.

**Relevant to:** DOE, FEMA, utility companies, emergency management agencies, resilience consulting firms.

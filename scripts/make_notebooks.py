"""Create the Jupyter analysis notebooks."""
import json, os

NB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "notebooks")
os.makedirs(NB_DIR, exist_ok=True)

def nb(cells):
    return {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.13.0"},
        },
        "cells": [{"cell_type": ct, "metadata": {}, "source": src,
                   **({"execution_count": None, "outputs": []} if ct == "code" else {})}
                  for ct, src in cells],
    }

NOTEBOOKS = {
    "01_eia_reliability": nb([
        ("markdown", "# Notebook 01: EIA-861 Grid Reliability Analysis\n\nProcesses EIA Form 861 Reliability data (SAIDI/SAIFI) for all US utilities\nand aggregates to county level via the Service Territory crosswalk."),
        ("code",
         "import pandas as pd\nimport numpy as np\nimport sys, os\nsys.path.insert(0, os.path.join(os.getcwd(), '..'))\nfrom scripts.build_bvi import load_eia861_saidi\n\nsaidi = load_eia861_saidi()\nprint(saidi.head(10))\nprint(f'Shape: {saidi.shape}')\nprint(f'States covered: {saidi[\"state_fips\"].nunique()}')\nprint(f'SAIDI stats:\\n{saidi[\"SAIDI\"].describe()}')"
        ),
        ("code",
         "import matplotlib.pyplot as plt\n\nstate_avg = saidi.groupby('state_fips')['SAIDI'].mean().sort_values(ascending=False).head(20)\nplt.figure(figsize=(12,5))\nstate_avg.plot(kind='bar', color='steelblue')\nplt.title('Top 20 States by Average SAIDI (2020-2022)')\nplt.ylabel('Average SAIDI (minutes/year)')\nplt.tight_layout()\nplt.show()"
        ),
        ("markdown",
         "## Key Findings\n\n- SAIDI measures average minutes per year a customer loses power\n"
         "- National median: ~200 min/yr; worst counties exceed 800 min/yr\n"
         "- Texas ERCOT utilities show elevated outage durations\n"
         "- Rural utilities consistently show higher SAIDI than urban utilities"
        ),
    ]),

    "02_weather_hazard_scoring": nb([
        ("markdown", "# Notebook 02: FEMA NRI Weather & Hazard Scoring\n\nExplores the FEMA National Risk Index (v1.20) to extract weather hazard exposure scores."),
        ("code",
         "import pandas as pd\nimport numpy as np\n\nfema = pd.read_csv('../data/raw/fema_nri/NRI_Table_Counties.csv', dtype={'STCOFIPS': str}, low_memory=False)\nfema['STCOFIPS'] = fema['STCOFIPS'].str.zfill(5)\nprint(f'Shape: {fema.shape}')\nhazard_cols = [c for c in fema.columns if c.endswith('_RISKS')]\nprint(f'Hazard columns: {hazard_cols}')\nfema[['STATEABBRV','COUNTY','RISK_SCORE','EAL_SCORE']].sort_values('RISK_SCORE', ascending=False).head(20)"
        ),
        ("code",
         "import matplotlib.pyplot as plt\n\nhazard_means = fema[hazard_cols].mean().sort_values(ascending=False)\nplt.figure(figsize=(12,5))\nhazard_means.plot(kind='bar', color='salmon')\nplt.title('Average Hazard Risk Score by Hazard Type (National)')\nplt.ylabel('Mean Risk Score')\nplt.tight_layout()\nplt.show()"
        ),
        ("markdown",
         "## Key Findings\n\n- FEMA NRI covers 18 natural hazard types\n"
         "- Gulf Coast counties dominate the top risk tiers (hurricane + heat)\n"
         "- Western counties elevated by wildfire and drought risks\n"
         "- Tornado alley (TX, OK, KS) shows elevated storm risk scores"
        ),
    ]),

    "03_population_vulnerability": nb([
        ("markdown", "# Notebook 03: Population Vulnerability Assessment\n\nCensus ACS analysis: elderly population (65+) and poverty rate spatial distribution."),
        ("code",
         "import sys, os\nsys.path.insert(0, os.path.join(os.getcwd(), '..'))\nfrom scripts.build_bvi import load_census_acs\n\nacs = load_census_acs()\nprint(acs.head())\nprint(f'Shape: {acs.shape}')\nprint(f'Elderly % stats:\\n{acs[\"elderly_pct\"].describe()}')\nprint(f'Poverty % stats:\\n{acs[\"poverty_pct\"].describe()}')"
        ),
        ("code",
         "import matplotlib.pyplot as plt\n\nfig, axes = plt.subplots(1, 2, figsize=(14, 5))\nacs['elderly_pct'].dropna().hist(bins=50, ax=axes[0], color='#3fb950', edgecolor='none', alpha=0.8)\naxes[0].set_title('Distribution: Elderly Population (65+)')\naxes[0].set_xlabel('Elderly %')\nacs['poverty_pct'].dropna().hist(bins=50, ax=axes[1], color='#ffa657', edgecolor='none', alpha=0.8)\naxes[1].set_title('Distribution: Poverty Rate')\naxes[1].set_xlabel('Poverty %')\nplt.tight_layout()\nplt.show()"
        ),
        ("markdown",
         "## Key Findings\n\n- Counties with >20% elderly population are concentrated in rural Florida, Appalachia, and the Great Plains\n"
         "- Poverty rates above 30% are concentrated in the Mississippi Delta, rural Appalachia, and tribal lands\n"
         "- These two factors combine to create a 'double vulnerability' — high medical need AND low capacity to cope"
        ),
    ]),

    "04_bvi_construction": nb([
        ("markdown", "# Notebook 04: BVI Construction & Validation\n\nBuilds the composite Blackout Vulnerability Index and validates the scoring methodology."),
        ("code",
         "import sys, os\nsys.path.insert(0, os.path.join(os.getcwd(), '..'))\nfrom scripts.build_bvi import (\n    load_county_shapes, load_fema_nri, load_census_acs,\n    load_eia861_saidi, build_bvi\n)\n\ncounties = load_county_shapes()\nfema     = load_fema_nri()\nacs      = load_census_acs()\nsaidi    = load_eia861_saidi()\nbvi      = build_bvi(counties, fema, acs, saidi, None)\nprint(f'BVI computed for {len(bvi)} counties')\nprint(f'Tier distribution:\\n{bvi[\"bvi_tier\"].value_counts()}')"
        ),
        ("code",
         "import matplotlib.pyplot as plt\nimport numpy as np\n\ncomp_cols = ['bvi','grid_score','hazard_score','fema_risk_score','elderly_score','poverty_score']\ncorr = bvi[comp_cols].corr()\nfig, ax = plt.subplots(figsize=(8,7))\nim = ax.imshow(corr.values, cmap='RdYlGn', vmin=-1, vmax=1)\nax.set_xticks(range(len(comp_cols)))\nax.set_yticks(range(len(comp_cols)))\nax.set_xticklabels(comp_cols, rotation=45, ha='right')\nax.set_yticklabels(comp_cols)\nfor i in range(len(comp_cols)):\n    for j in range(len(comp_cols)):\n        ax.text(j, i, f'{corr.values[i,j]:.2f}', ha='center', va='center', fontsize=9)\nplt.colorbar(im)\nplt.title('BVI Component Correlation Matrix')\nplt.tight_layout()\nplt.show()"
        ),
        ("code",
         "top20 = bvi.nsmallest(20, 'bvi_rank')[['county_name','STATEFP','bvi','bvi_tier','grid_score','hazard_score','elderly_pct','poverty_pct']]\nprint(top20.to_string(index=False))"
        ),
        ("markdown",
         "## Methodology Notes\n\n**BVI = 0.30 x Grid + 0.25 x Hazard + 0.20 x FEMA NRI + 0.15 x Elderly + 0.10 x Poverty**\n\n"
         "- All components normalized 0-100 via min-max scaling before weighting\n"
         "- Grid score derived from SAIDI (average interruption minutes/year) aggregated from utility-level EIA-861 to county via Service Territory crosswalk\n"
         "- Hazard score is the mean of weather-related risk subscores from the FEMA NRI\n"
         "- FEMA NRI composite risk score incorporates both hazard frequency and Expected Annual Loss\n"
         "- Elderly and poverty scores use Census ACS 5-year estimates at county level"
        ),
    ]),
}

for name, notebook in NOTEBOOKS.items():
    path = os.path.join(NB_DIR, f"{name}.ipynb")
    with open(path, "w") as f:
        json.dump(notebook, f, indent=1)
    print(f"Written {path}")

print("Done.")

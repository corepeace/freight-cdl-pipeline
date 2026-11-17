"""
ANLY 615 — Question 5: Is trucking splitting into many small carriers?

Plots U.S. trucking (NAICS 484) establishments and jobs for 2018-2023 as
an index (2018 = 100) with seaborn, and saves question_5_trucking_sites_VS_jobs.png.
Average site size = jobs / establishments.

Data flow:
  1. Connect to the project MySQL database with SQLAlchemy.
  2. Run ../carrier_size_query.sql with pd.read_sql(). It returns every
     region x industry x year; this script keeps the 484 rows and sums
     them to U.S. totals.
  3. Build the index table in pandas and plot it.

Credentials are read from DATABASE_URL, or from the git-ignored
CrossWalk/aiven_config.env (DB_USER, DB_PASSWORD, DB_HOST, DB_PORT,
DB_NAME). Optional: set MYSQL_SSL_CA to Aiven's ca.pem to verify the
server certificate.

Run from the freight-cdl-pipeline folder:
  py Question\\question_5_trucking_sites_VS_jobs.py
"""

import os
import ssl
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
SQL_FILE = PROJECT_DIR / "carrier_size_query.sql"
CONFIG_FILE = PROJECT_DIR / "CrossWalk" / "aiven_config.env"
CHART_PATH = BASE_DIR / "question_5_trucking_sites_VS_jobs.png"

COLORS = {"Establishments": "#7A3E9D", "Jobs": "#E07A35"}


# ---------------------------------------------------------------------------
# 1. CONNECT TO MYSQL AND QUERY LIVE (SQLAlchemy + pd.read_sql)
# ---------------------------------------------------------------------------
def get_engine():
    """Build the Aiven MySQL engine from DATABASE_URL or aiven_config.env."""
    if os.getenv("DATABASE_URL"):
        url = make_url(os.environ["DATABASE_URL"])
    else:
        settings = {}
        for line in CONFIG_FILE.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                key, value = line.split("=", 1)
                settings[key.strip()] = value.strip().strip('"').strip("'")
        url = URL.create(
            "mysql+pymysql",
            username=settings["DB_USER"],
            password=settings["DB_PASSWORD"],
            host=settings["DB_HOST"],
            port=int(settings["DB_PORT"]),
            database=settings["DB_NAME"],
        )
    # Aiven requires TLS. Set MYSQL_SSL_CA to Aiven's ca.pem to also verify
    # the server certificate.
    if os.getenv("MYSQL_SSL_CA"):
        ssl_context = ssl.create_default_context(cafile=os.environ["MYSQL_SSL_CA"])
    else:
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE
    return create_engine(url, connect_args={"ssl": ssl_context})


engine = get_engine()
with engine.connect() as connection:
    data = pd.read_sql(text(SQL_FILE.read_text(encoding="utf-8")), connection)
engine.dispose()
print(f"Queried {len(data)} region-industry-year rows live from MySQL.")


# ---------------------------------------------------------------------------
# 2. BUILD THE ANSWER TABLE (pandas)
# ---------------------------------------------------------------------------
# U.S. trucking (NAICS 484) totals by year, published counties only.
truck = data[data["industry_code"].astype(str) == "484"]
us = truck.groupby("year")[["establishments", "employment"]].sum().astype(float)
us["avg_size"] = us["employment"] / us["establishments"]
first, last = int(us.index.min()), int(us.index.max())

trend = pd.DataFrame({
    "Establishments": us["establishments"] / us.loc[first, "establishments"] * 100,
    "Jobs": us["employment"] / us.loc[first, "employment"] * 100,
}).reset_index().melt(id_vars="year", var_name="measure", value_name="index")

estab_growth = 100 * (us.loc[last, "establishments"] / us.loc[first, "establishments"] - 1)
job_growth = 100 * (us.loc[last, "employment"] / us.loc[first, "employment"] - 1)

print("\n=== U.S. TRUCKING (NAICS 484) ===")
print(us.round(1).to_string())
print(f"Establishments {estab_growth:+.1f}%, jobs {job_growth:+.1f}%, "
      f"average size {us.loc[first, 'avg_size']:.1f} -> {us.loc[last, 'avg_size']:.1f}")


# ---------------------------------------------------------------------------
# 3. THE ANSWER CHART (seaborn)
# ---------------------------------------------------------------------------
sns.set_theme(style="whitegrid", font_scale=1.2)
fig, ax = plt.subplots(figsize=(12, 7.5))

sns.lineplot(data=trend, x="year", y="index", hue="measure", marker="o",
             linewidth=3.5, markersize=9, palette=COLORS, ax=ax)
ax.axhline(100, color="#667085", linewidth=1, linestyle="--")
for measure, growth in (("Establishments", estab_growth), ("Jobs", job_growth)):
    value = trend.loc[(trend["measure"] == measure) & (trend["year"] == last), "index"].iloc[0]
    ax.annotate(f"{growth:+.0f}%", (last, value), xytext=(10, 0),
                textcoords="offset points", va="center", fontsize=17,
                fontweight="bold", color=COLORS[measure])

ax.set_xlim(first - 0.3, last + 0.7)
ax.set_xticks(range(first, last + 1))
ax.set_xlabel("")
ax.set_ylabel("Index (2018 = 100)")
ax.legend(title="", loc="upper left", frameon=False)
sns.despine()

ax.set_title(
    f"Trucking is splitting into small carriers: the average trucking site\n"
    f"shrank from {us.loc[first, 'avg_size']:.1f} to "
    f"{us.loc[last, 'avg_size']:.1f} workers since {first}",
    loc="left", fontsize=18, fontweight="bold", color="#1D2939", pad=36)
ax.text(0, 1.03,
        f"U.S. trucking sites grew {estab_growth:+.0f}% while trucking jobs "
        f"grew only {job_growth:+.0f}%.",
        transform=ax.transAxes, fontsize=13, color="#475467")
fig.text(0.01, 0.01,
         "Source: BLS QCEW, private NAICS 484, queried live from the project "
         "MySQL database. An establishment is a worksite with employees;\n"
         "owner-operators without employees are not counted. Suppressed "
         "counties are left out of both jobs and establishments.",
         fontsize=10, color="#667085")

fig.subplots_adjust(left=0.08, right=0.95, top=0.82, bottom=0.13)
fig.savefig(CHART_PATH, dpi=300, facecolor="white")
print(f"\nChart saved to {CHART_PATH}")
plt.show()

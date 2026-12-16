# Executive Industry Brief: Warehouse Site Check — Freight Demand & Labor Capacity (2018–2025)

> **Executive Thesis:** Across **2018–2024**, warehousable U.S. inter-zone freight (truck, rail, and intermodal combined; excluding non-warehousable bulk such as gravel, coal, and crude oil) stayed roughly flat (**−2.4 log pts**) while private trucking and warehousing payrolls expanded rapidly, leaving the U.S. **Hiring vs. Freight Gap** at **−26.1 log pts**. In a market where warehouse and transport headcount expanded ~26 points faster than physical cargo, choosing locations from headline job or population growth risks lease-up delays and thin utilization. The winning strategy is **discipline**: prioritize major hubs where hiring stayed closest to actual cargo (**Minneapolis–St. Paul, Northern New Jersey, Boston, Columbus, and New York NY Part**, with **Chicago** right behind as the #1-volume national gateway), engineer each facility for its true perishable vs. dry commodity mix, and treat high-hiring Sunbelt markets cautiously with flexible leases.

---

## 1. The Business Problem & Analytical Upgrade

Warehouse developers, 3PL operators, and fleet managers frequently allocate capital into booming job-growth metros without verifying whether inbound **warehousable** cargo kept pace. Integrating four federal public datasets inside **Azure Database for MySQL 8.0** (**FAF5.7.1 2018–2024**, **BLS QCEW 2018–2025**, **BLS CPI-U 2018–2025**, and **DOT FMCSA Motor Carrier Census**) resolves key pitfalls of naive screenings:

1. **Warehousable Cargo & Multi-Modal Flows (`dms_mode IN ('1','2','5')`):** Excludes non-warehousable bulk minerals/fuels (`SCTG` gravel, sand, coal, crude, live animals) and internal intrazone shuffles (`is_interzone = 1`), while adding direct rail and intermodal ramps alongside truck tonnage. This lifts rail/intermodal hubs like **Chicago** (`23.7%` rail/intermodal) to #1 overall volume and removes bulk-skewed Sunbelt distortions (`Austin`, `San Antonio`, `Miami`).
2. **Symmetric Log-Point Gap Formula:** Measures the **Hiring vs. Freight Gap** as $\ln(\text{End}/\text{Start}) \times 100$ minus hiring log growth so shrinking and growing metros are compared symmetrically without percentage-base asymmetry.
3. **One Canonical Balanced Panel & CPI-U Inflation Adjustment:** A single Python module ([`Question/analytics_core.py`](./Question/analytics_core.py)) enforces identical balanced-county flags (`is_bal_2024`, `is_bal_2025`) and annual BLS CPI-U wage deflation (`dim_cpi`: `251.107` in `2018` to `313.689` in `2024` and `321.943` in `2025`) across all SQL queries, static charts, and the interactive app.
4. **Honest Lease & Staffing Sensitivity:** Rather than asserting one fixed dollar NPV without local submarket leases, [`dashboard_app.py`](./dashboard_app.py) pairs local BLS wages and headcount with editable CapEx, Year-1 ramp-up months, utilization, and a tornado sensitivity chart.

---

## 2. The End-to-End Analytical Story (`Question/`)

```text
1. RANKED MARKETS (01)          ──▶ Top 15 warehousable hubs (44.5% of U.S. metro tons) split at -26.1 U.S. avg gap:
       │                            5 Shortlist markets (Minneapolis, NJ, Boston, Columbus, NY) + Chicago beat -26.1.
       ▼
2. HIRING VS. FREIGHT (02, 03)  ──▶ Zero Top-15 hubs sit above 1:1 parity; Atlanta (+2.7) & Houston (+0.6) grew freight
       │                            slightly while hiring surged +41.1 / +35.2 log pts (-38.4 / -34.6 gap).
       ▼
3. HARDEST TO STAFF (04)        ──▶ Minneapolis (-6.6% load/wk, +1.4% real pay), Northern NJ (-8.6%, +2.0%), Boston (-9.4%,
       │                            +2.1%), and Columbus (-11.0%, +3.7%) beat national load & wage benchmarks.
       ▼
4. FACILITY DESIGN (05)         ──▶ Minneapolis (30.8% perishable cold-chain), Northern NJ (13.0%), Los Angeles (14.1%),
       │                            Boston (7.4% high-value/secure), Columbus (72.9% dry) & Chicago (67.0% dry).
       ▼
5. SMALLER CARRIERS (06)        ──▶ NAICS 484 establishments +27.7% vs. jobs -1.6% (2018–2025; 11.7 → 9.0 workers/site)
                                    + 1,174,385 FMCSA single-truck owner-operators (52.8% of 2,222,379 active carriers).
```

### Unified Visual Color Language
- **Green (`#1B7837`):** **Shortlist / Closest to Freight** — Top-15 metros outperforming the `−26.1` pt U.S. benchmark (`#86EFAC` marks #6 selective entry Chicago).
- **Red (`#C0392B`):** **Hiring Ahead of Freight** — Top-15 metros worse than the `−26.1` pt U.S. benchmark.
- **Blue (`#2563EB`, chart 02):** **Small Above-Parity Corridors** — Non-Top-15 markets (`8 of 78` qualifying metros; all 8 experienced shrinking freight where jobs contracted faster).

---

## 3. Capital Allocation & Market Playbook (2018–2024 Top-15 Screen)

| Priority Tier | Market (FAF5 Zone) | Gap (log pts) | 2024 Volume (Rail+IM %) | Facility Profile | Staffing & Carrier Signal |
|---|---|---|---|---|---|
| **Wave 1** | **Minneapolis–St. Paul, MN** | **−6.8** | 34.9M (16.7%) | **30.8% perishable cold-chain** + 11.6% mixed food | Tightest market (+1.4% real pay); budget wage premium & early automation |
| **Wave 1** | **New York Metro (NJ Part)** | **−9.0** | 50.3M (18.3%) | **13.0% cold-chain** + 16.8% mixed food | Gateways NYC (`NY Part`: −13.5 gap, 50.4M tons); rising real pay (+2.0%) |
| **Wave 2** | **Boston, MA** | **−9.9** | 28.0M (16.0%) | **7.4% secure/high-value** + 69.7% general dry | Tight labor (+2.1% real pay); pharma/electronics security spec |
| **Wave 2** | **Columbus, OH** | **−11.7** | 32.0M (13.6%) | **72.9% general dry** + 9.7% perishable | Strongest real wage bid among Top 5 (+3.7%); Midwest distribution hub |
| **Selective** | **Chicago, IL** | **−15.5** | 86.3M (23.7%) | **67.0% dry** + **10.5% high-value** | #1 volume gateway; massive rail/intermodal access + softer real wage (−5.5%) |
| **Watchlist** | **Dallas–Fort Worth** / **Houston** | −28.8 / −34.6 | 64.3M / 54.0M | Selective / short leases | Positive/flat freight (`−0.4` / `+0.6`), monitor absorption of heavy `+28.4` / `+35.2` hiring |
| **Short Leases Only** | **Atlanta (−38.4), San Francisco (−38.9), Seattle (−38.9), Philadelphia (−38.9), Los Angeles (−40.7), Detroit (−45.3), Cleveland (−45.7)** | −38.4 to −45.7 | 27.5M–76.5M | Flexible 1–3 yr commitments | Severe hiring surge ahead of cargo (`+33` to `+42` log pts jobs); favor tenant concessions |

---

## 4. Industry Due-Diligence FAQ

### Why combine Truck, Rail, and Intermodal (`1 + 2 + 5`) while excluding bulk?
1. Filtering to `storage_class != 'Bulk (non-warehouse)'` drops open-yard commodities (`SCTG` gravel, crushed stone, sand, coal, crude petroleum, live animals) so tonnage tracks goods that actually move through warehouse docks and racking.
2. Including Rail (`2`) and Multiple/Intermodal (`5`) alongside Truck (`1`) prevents penalizing major inland port/intermodal hubs (Chicago `23.7%`, Houston `31.8%`, Seattle `29.6%`, Los Angeles `26.7%`). Users can toggle modes and bulk inclusion live inside [`dashboard_app.py`](./dashboard_app.py).

### Why `78` qualifying metros out of `84`?
BLS and Census transitioned Connecticut from 8 legacy county FIPS codes (`09001–09015`) to 9 planning regions (`09110–09190`) starting in 2024 QCEW. Both delineations are preserved cleanly in [`CrossWalk/xwalk_region_county.csv`](./CrossWalk/xwalk_region_county.csv), but multi-year `2018–2024` continuity drops Connecticut zones below the strict `80%` same-county coverage floor (`Hartford` / `New Haven`), leaving `78` clean qualifying metros nationwide.

### Geographic Naming Standard: Los Angeles (`CA`) vs. Louisiana (`LA`)
In FAF5 and BLS tables, `LA` always denotes **Louisiana** (`Lake Charles-Jennings LA`, `Baton Rouge LA`), whereas Los Angeles is **`Los Angeles CA`**. Prose spells out **Los Angeles** in full.

---

## 5. Lean Cloud Warehouse & Interactive App

- **Azure MySQL (`freight-cdl-db.mysql.database.azure.com`):** Stores a compact **10-table InnoDB schema** (`59.32 MB` total) after Pandas pre-filtering, suppression NULL enforcement (`NAICS 493` `63.2%` suppressed cells), and CPI/FMCSA integration (`schema_mysql.sql`, `load_warehouse.py`).
- **Interactive App ([`dashboard_app.py`](./dashboard_app.py)):** Live Streamlit + Plotly site check with collapsed methodology controls, **county-level workforce & FMCSA carrier drill-downs** inside any metro, **one-click Markdown Market Memo download**, and an **illustrative 10-year Lease + Staffing Tornado Sensitivity Calculator**.

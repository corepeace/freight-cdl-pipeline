# Executive Industry Brief: Warehouse Site Check — Freight Demand & Labor Capacity (2018–2025)

> **Executive Thesis:** Across **2018–2024**, warehousable U.S. inter-zone freight plus arriving gateway imports (truck, rail, and intermodal combined; excluding non-warehousable bulk such as gravel, coal, and crude oil) slipped **−2.3 log pts** while logistics hiring surged **+23.8 log pts** (warehousing alone **+52.2 log pts**), leaving the U.S. **Hiring vs. Freight Gap** at **−26.1 log pts**. In a cycle where payroll headcount grew ~26 log points faster than physical cargo, selecting warehouse locations from headline job or population growth risks slow absorption and thin utilization. The winning strategy is **discipline**: focus on the unranked top tier of six large hubs where hiring stayed closest to actual cargo (**Minneapolis, Northern New Jersey, Boston, Columbus OH, New York NY Part, and Chicago**), engineer each facility for its true perishable vs. dry commodity mix, and treat high-hiring corridors cautiously with flexible leases.

---

## 1. The Business Problem & Analytical Standard

Warehouse developers, 3PL operators, and fleet managers frequently allocate capital into booming job-growth metros without checking whether inbound **warehousable** freight kept pace. Integrating four federal datasets inside **Azure Database for MySQL 8.0** (**FAF5.7.1 2018–2024**, **BLS QCEW 2018–2025**, **BLS CPI-U 2018–2025**, and **DOT FMCSA Motor Carrier Census**) eliminates four common analytical errors:

1. **Gateway Imports + Warehousable Multi-Modal Freight (`dms_mode IN ('1','2','5')`):** Excludes non-warehousable bulk commodities (gravel, sand, coal, crude, live animals) while defining inbound cargo strictly as **inter-zone domestic flows (`flow_type = 'domestic' AND is_interzone = 1`) plus all foreign imports (`flow_type = 'import'`)**, so same-zone port gateways (**Los Angeles CA**, **Northern New Jersey**, **Houston**) keep cargo arriving from ocean ports alongside direct rail and intermodal ramps.
2. **Symmetric Log-Point Gap Formula:** Measures the **Hiring vs. Freight Gap** as $\ln(\text{End}/\text{Start}) \times 100$ minus hiring log growth so growing and contracting markets compare cleanly without percentage-base asymmetry.
3. **One Canonical Balanced Panel & CPI-U Deflation:** [`Question/analytics_core.py`](./Question/analytics_core.py) shares identical balanced-county rules (`is_bal_2024`, `is_bal_2025`) and annual BLS CPI-U wage deflation (`dim_cpi`: `251.107` in `2018` to `313.689` in `2024` and `321.943` in `2025`) across all SQL views, static charts, and the interactive app.
4. **Honest Lease & Staffing Sensitivity:** Rather than claiming one fixed dollar NPV without local submarket rent quotes, [`dashboard_app.py`](./dashboard_app.py) models editable Scenario A/B utilization assumptions, tight-market wage premiums (`+6%` default), volume-scaled labor (`25%` fixed core + `75%` variable headcount), Year-0 CapEx, Year-1 ramp-up months, and a tornado sensitivity chart.

---

## 2. The End-to-End Analytical Story (`Question/`)

```text
1. RANKED MARKETS (01)          ──▶ Top 15 warehousable hubs (45.7% of U.S. metro tons) split at −26.1 U.S. avg gap:
       │                            the same 6 hubs lead above the −26.1 benchmark in both 2023 and 2024 windows.
       ▼
2. HIRING VS. FREIGHT (02, 03)  ──▶ Zero Top-15 hubs sit above 1:1 parity; Atlanta (+2.7) & Miami (+2.0) grew freight
       │                            modestly while hiring surged +41.1 / +53.4 log pts (−38.4 / −51.4 gap).
       ▼
3. HARDEST TO STAFF (04)        ──▶ Minneapolis (−6.6% load/wk, +1.4% real pay), Northern NJ (−7.7%, +2.0%), Boston (−9.3%,
       │                            +2.1%), and Columbus (−11.0%, +3.7%) beat national load & wage benchmarks.
       ▼
4. FACILITY DESIGN (05)         ──▶ Minneapolis (30.8% perishable cold-chain), Seattle (22.5%), Northern NJ (12.9%),
       │                            Los Angeles (12.7%), Boston (7.4% high-value/secure), and Chicago (67.4% dry).
       ▼
5. SMALLER CARRIERS (06)        ──▶ NAICS 484 establishments +27.7% vs. jobs −1.6% (2018–2025; 11.7 → 9.0 workers/site)
                                    + 756,406 FMCSA single-truck for-hire owner-ops (65.0% of 1,164,325 carriers).
```

### Unified Visual Color Language
- **Green (`#1B7837`):** **Top tier beating U.S. benchmark** — Top-15 metros outperforming `−26.1` log pts (`#86EFAC` marks #6 selective entry Chicago).
- **Red (`#C0392B`):** **Hiring ahead of freight** — Top-15 metros worse than `−26.1` log pts.
- **Blue (`#2563EB`, chart 02):** **Small above-parity corridors** — Non-Top-15 markets (`8 of 78` qualifying metros; all 8 experienced shrinking freight where jobs contracted faster).

---

## 3. Market profiles

**Top tier (unranked):** **Minneapolis, Northern New Jersey, Boston, Columbus, New York NY Part, Chicago.** Order shifts if provisional 2024 FAF data is excluded; membership does not.

| Market Profile | Gap (2018–2024 log pts) | 2024 Inbound Volume (Rail+IM %) | Cargo & Facility Spec | Staffing & Carrier Signal |
|---|---|---|---|---|
| **Top tier: Minneapolis–St. Paul, MN** | **−6.8** | 35.0M (16.7%) | **30.8% perishable cold-chain** + 11.6% mixed food | Tight labor (+1.4% real pay); budget wage premium; NAICS 493120 county data suppressed (`0 of 19` reporting) |
| **Top tier: New York Metro (NJ Part)** | **−8.4** | 59.5M (16.1%) | **12.9% perishable** + 16.9% mixed food | Major import gateway paired w/ NY Part (`−13.5` gap, `51.2M`); `+2.0%` real pay; `2,847` cold-storage jobs (`5 of 13` counties) |
| **Top tier: Boston, MA** | **−9.7** | 29.0M (16.1%) | **7.4% secure/high-value** + 69.8% general dry | Tight labor (`+2.1%` real pay); `#1` tightest in `2018–2023` non-provisional cut (`−10.4`) |
| **Top tier: Columbus, OH** | **−11.7** | 32.0M (13.6%) | **72.9% general dry** + 9.7% perishable | Strongest real wage growth in top tier (`+3.7%`); central Midwest distribution corridor |
| **Top tier: New York Metro (NY Part)** | **−13.5** | 51.2M (9.9%) | **9.6% perishable** + 13.9% mixed food | Paired operationally with Northern NJ gateway; denser urban distribution profile |
| **Top tier: Chicago, IL** | **−15.4** | 89.0M (23.0%) | **67.4% dry** + **10.6% secure/high-value** | `#2` overall volume gateway; extensive rail/intermodal access; `1,507` cold-storage jobs (`1 of 13` counties) |
| **Watchlist: Dallas–Fort Worth** / **Houston** | −28.8 / −34.9 | 64.4M / 56.9M | General dry / `31.9%` rail+intermodal (HOU) | Flat/slightly positive freight (`−0.4` / `+0.3`); monitor absorption of `+28.4` / `+35.2` hiring growth |
| **High Labor Competition (Short Leases)** | −38.4 to −51.4 | 29.3M–93.0M | **Miami (−51.4), Cleveland (−45.8), Detroit (−45.4), Los Angeles (−39.8, #1 vol), Seattle (−39.7), San Francisco (−39.0), Atlanta (−38.4)** | Hiring ran 33 to 53 log pts ahead of cargo; favor flexible terms & tenant concessions |

---

## 4. Appendix: Top-Tier Stability (`2018–2023` Final vs. `2018–2024` w/ Provisional FAF)

Because `2024` FAF5.7.1 tonnage carries `is_preliminary = 1`, we test the top tier ending in **2023** versus **2024**. Every single member of the six-market top tier remains identical across both windows:

| Metro (`CFS Area`) | Gap (`2018–2023`, final FAF) | Rank (`2018–2023`) | Gap (`2018–2024`, incl. prov. FAF) | Rank (`2018–2024`) | Beats U.S. Avg Both Windows? |
|---|---|---|---|---|---|
| **Minneapolis–St. Paul MN** | −12.7 log pts | 3 | −6.8 log pts | 1 | Yes (`-26.1` in '24) |
| **New York Metro (NJ Part)** | −17.3 log pts | 5 | −8.4 log pts | 2 | Yes |
| **Boston, MA** | −10.4 log pts | 1 | −9.7 log pts | 3 | Yes |
| **Columbus, OH** | −12.2 log pts | 2 | −11.7 log pts | 4 | Yes |
| **New York Metro (NY Part)** | −14.5 log pts | 4 | −13.5 log pts | 5 | Yes |
| **Chicago, IL** | −17.4 log pts | 6 | −15.4 log pts | 6 | Yes |

---

## 5. Industry Due-Diligence FAQ

### Why `78` qualifying metros out of `84`?
BLS and Census transitioned Connecticut from 8 legacy counties (`09001–09015`) to 9 planning regions (`09110–09190`) starting in 2024 QCEW. Both vintages are preserved cleanly in [`CrossWalk/xwalk_region_county.csv`](./CrossWalk/xwalk_region_county.csv), but multi-year single-FIPS continuity excludes CT zones under the strict `80%` threshold, leaving `78` qualifying metros nationwide. Meanwhile, `appendix_data_coverage.py` confirms **0** `is_naics22_jump` counties across all six top-tier markets (`15` in NAICS 484 and `24` in NAICS 493 nationwide).

### Geographic Naming Standard: Los Angeles (`CA`) vs. Louisiana (`LA`)
In FAF5 and BLS tables, `LA` always denotes **Louisiana** (`Lake Charles-Jennings LA`, `Baton Rouge LA`), whereas Los Angeles is **`Los Angeles CA`**. Prose spells out **Los Angeles** in full.

---

## 6. Lean Cloud Warehouse & Interactive App

- **Azure MySQL (`freight-cdl-db.mysql.database.azure.com`):** Compact **10-table InnoDB schema** (`71.32 MB` total) after Pandas filtering, FMCSA GVWR/for-hire cleaning (`classdef like '%AUTHORIZED FOR HIRE%'`, `power_units 1–20,000` w/ driver-ratio sanity check), and suppression `NULL` preservation (`schema_mysql.sql`, `load_warehouse.py`).
- **Interactive App ([`dashboard_app.py`](./dashboard_app.py)):** Plain-language site check (`Which markets?`, `Can you staff it?`, `What should you build?`, `Drivers and economics`) featuring **county workforce & FMCSA for-hire drill-downs**, **PDF + Markdown Market Memo export**, and the **Scenario A/B Tornado Lease Calculator**.

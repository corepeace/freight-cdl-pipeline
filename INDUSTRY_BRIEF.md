# Executive Industry Brief: U.S. Distribution Center Siting & Freight–Labor Gap Analysis (2018–2023)

> **Executive Thesis:** Between 2018 and 2023, U.S. trucking and warehousing jobs surged **+28.3%** (warehousing **+67%**) while national inbound truck tonnage slipped **−1.5%**. In an industry where capacity expanded **29.8 percentage points** faster than physical cargo, building a new distribution center (DC) into a "fast-growing" market without screening capacity risks slow lease-up, price erosion, and margin compression. The winning strategy is **discipline**: site flagship facilities in the few major freight gateways that stayed closest to cargo–labor parity, engineer each building for its local commodity mix, and avoid locking into long-term leases in oversupplied Sunbelt corridors.

---

## 1. The Business Problem & Financial Stakes

Third-party logistics (3PL) operators and supply-chain real estate teams typically chase booming population and headline job-growth markets. Our live integration of federal freight flows (**FHWA/BTS FAF5**) and county-level private payrolls (**BLS QCEW**) across **2018–2023** shows why that intuition fails in the current cycle:

- **Cargo stayed flat; capacity exploded.** Nationally, inbound truck tonnage changed **−1.5%** while NAICS 484 (Trucking) + NAICS 493 (Warehousing) employment grew **+28.3%**.
- **The Freight–Labor Gap Index:**
  $$\text{Gap Index} = \Delta\text{Inbound Truck Tons}_{\%\,(2018\to 2023)} - \Delta\text{Logistics Jobs}_{\%\,(2018\to 2023)}$$
  The U.S. benchmark sits at **−29.8 percentage points**. Every single one of the 15 largest U.S. freight metros recorded a negative gap—meaning no major metro avoided capacity expansion outpacing tonnage.
- **Why siting right matters:** In an illustrative 10-year model of a leased 250,000 sq. ft. DC (8% discount rate, ~80% break-even utilization), a facility sited in a tight, shortlisted market yields **+$4.1M NPV** versus **−$5.7M NPV** in an oversupplied avoid-list market—a **~$9.8M advantage per site** *(illustrative sensitivity model; local submarket rent and construction costs are external to this dataset)*.

---

## 2. The End-to-End Analytical Story

```text
1. MACRO REALITY (best_1)       ──▶ Hiring outran cargo in ALL 15 largest metros.
       │                            Small "above-parity" hubs lack flagship scale (and 6 of 9 shrank).
       ▼
2. MARKET SCREEN (best_0, best_4) ─▶ Top 15 metros (47.3% of metro truck tons) split at −29.8 U.S. hurdle:
       │                            5 Shortlist (Green) vs. 10 Below-Benchmark (Red / Watchlist).
       ▼
3. TIGHTNESS PROOF (best_3)     ──▶ Minneapolis, Boston & Northern NJ show rising real wages + load/worker,
       │                            confirming tight markets rather than pre-existing 2018 oversupply.
       ▼
4. FACILITY SPEC (best_2)       ──▶ Cold-chain (Minneapolis 39%, NJ 32%), Secure (Boston ~10%), Dry (Chicago 70%).
       │
       ▼
5. WORKFORCE & CDL (Q5, Q6)     ──▶ Carrier sites +34% vs. jobs +4% (avg. site 11.5 → 8.9 workers);
                                    small fleets rely on external CDL schools in high-leverage hubs.
```

### Unified Visual Color Language
Across all updated analytical charts ([Question/](file:///c:/Users/habib/Desktop/HABIB/Texas%20A%26M%20Univ/Github/freight-cdl-pipeline/Question/README.md)):
- **Green (`#1B7837`):** **Shortlist / Selective Entry** — Top-15 metros outperforming the −29.8 pt U.S. benchmark.
- **Red (`#C0392B`):** **Avoid Long-Term Commitments** — Top-15 metros worse than the −29.8 pt U.S. benchmark (severe hiring overhang).
- **Blue (`#2563EB`, `best_1` only):** **Small / Specialized Above-Parity Hubs** — Non-Top-15 markets above the 45° line (distinct from green so smaller or shrinking corridors are never confused with flagship DC build sites).

---

## 3. Capital Allocation & Operational Playbook

| Wave / Tier | Market | Gap Index | 2023 Truck Tons | Facility Specification | Staffing & Workforce Action |
|---|---|---|---|---|---|
| **Wave 1 (2027)** | **Minneapolis–St. Paul, MN** | **−4.0** | 192.2M | **35–40% cold-chain** (39.0% refrigerated cargo share) | Budget 5–8% wage premium; automate early; partner with local reefer/CDL schools |
| **Wave 1 (2027)** | **New York Metro (NJ Part)** | **−18.8** | 181.8M | **~30% cold-chain** gateway serving NYC (`NY Part`: −14.8) | Budget 5–8% wage premium; secure anchor tenants pre-build |
| **Wave 2 (2028)** | **Boston, MA** | **−8.3** | 131.6M | **~10% high-value / secure zone** + general dry racking | Budget 5–8% wage premium; invest in automation to offset tight labor |
| **Wave 2 (2028)** | **Chicago, IL** | **−18.7** | 276.0M | **General dry cross-dock** (70.2% dry freight share) | Partner with local CDL schools across fragmented small carriers |
| **Watchlist** | **Dallas–Fort Worth, TX** / **Houston, TX** | −32.9 / −37.8 | 380.8M / 299.0M | Defer owned / long-term capital | Monitor capacity absorption (both still posted positive +2.9% / +3.7% freight growth) |
| **Avoid Long-Term** | **Austin (−109.2), San Antonio (−71.3), Miami (−62.5), Detroit (−55.6), San Francisco (−52.6), Los Angeles (−50.5), Atlanta (−48.8), Seattle (−46.5)** | −46.5 to −109.2 | 122.7M–356.2M | **1–3 year flexible leases only** | Avoid heavy fixed capex; negotiate tenant-favorable concessions in oversupplied submarkets |

*(Note: The `New York NY-NJ-CT-PA (NY Part)` zone ranks #3 at −14.8, and is paired operationally with the `NJ Part` gateway due to land availability, highway access, and industrial zoning.)*

---

## 4. Industry Due-Diligence FAQ (Addressing Key Analytical Questions)

### Why emphasize truck freight (`dms_mode = 1`) when rail can feed a DC?
1. **Demand–Labor Alignment:** The Gap Index matches inbound freight volume to **local county trucking (NAICS 484) and warehousing (NAICS 493)** jobs from BLS QCEW. Rail line-haul crews (NAICS 482) are largely outside state UI/QCEW coverage and do not scale with local DC dock and drayage headcount. Even rail-fed DCs require local drayage trucks from the intermodal ramp and outbound regional truck distribution.
2. **Scope Limitation:** Omitting direct rail (`dms_mode = 2`) and multiple-mode/intermodal (`dms_mode = 5`) flows is an explicit boundary of this model—particularly relevant for major rail gateways such as Chicago, Dallas–Fort Worth, Los Angeles, and Northern New Jersey. A natural Phase-2 check is adding FAF5 rail + intermodal inbound tonnage alongside truck volume.

### Why Top 15 metros—and not Top 10 or Top 20?
Across all **84** U.S. metropolitan FAF zones (`CFS Area`), a cutoff sensitivity check ([best_0_main_top5_shortlist.py](file:///c:/Users/habib/Desktop/HABIB/Texas%20A%26M%20Univ/Github/freight-cdl-pipeline/Question/best_0_main_top5_shortlist.py)) shows:
- **Top 10 (36.7% of metro tons):** Too narrow—it drops **#14 Boston, MA** (131.6M tons, Gap −8.3), which is our **#2 tightest major market**.
- **Top 15 (47.3% of metro tons):** Captures nearly half of all U.S. metro inbound truck tonnage with a clear volume step-down after #15 (`Detroit MI` at **122.7M tons** vs. #16 `Nashville TN` at **110.9M tons**), while keeping executive charts legible.
- **Top 20 (55.1% of metro tons):** Expanding the cutoff to Top 20 introduces **#19 Columbus, OH** (103.8M tons, Gap **−6.9**) as a strong emerging candidate ahead of Boston, NY, Chicago, and NJ—worth evaluating if the network strategy includes mid-sized Midwest hubs.

### Why are all the "above-parity" circles on the scatter chart so small?
On [best_1_where_freight_outruns_labor.py](file:///c:/Users/habib/Desktop/HABIB/Texas%20A%26M%20Univ/Github/freight-cdl-pipeline/Question/best_1_where_freight_outruns_labor.py), bubble area represents **2023 inbound truck tonnage**. Only **9 of 84** metros sit above the 45° parity line, and all 9 are smaller or specialized corridors outside the Top 15 (ranks #22 to #84). Furthermore, **6 of those 9 actually experienced declining freight** and crossed above parity only because jobs shrank even faster (`Washington DC Part`: −6.0% tons / −71.0% jobs; `Lake Charles-Jennings LA`: −7.1% / −10.0%; `Salt Lake City UT`: −1.7% / −6.2%). Only **3** (`Corpus Christi TX` +16.4%, `Boston RI Part` +5.9%, `Beaumont TX` +0.6%) combined positive freight growth with positive Gap Index—which is why those corridors fit **targeted driver/CDL capacity** rather than flagship national DCs.

### Growth vs. Levels: Could a low-growth market simply have been oversupplied in 2018?
Percentage growth (`2018 → 2023`) alone cannot distinguish disciplined capacity from a market that started 2018 already saturated. We address this in [best_3_labor_tightness.py](file:///c:/Users/habib/Desktop/HABIB/Texas%20A%26M%20Univ/Github/freight-cdl-pipeline/Question/best_3_labor_tightness.py) by pairing **baseline and 2023 tons per worker** with **CPI-adjusted real wage growth**: **Minneapolis, Boston, and Northern NJ** beat national benchmarks on both load retention and real pay increases, indicating active competition for scarce workers rather than pre-existing labor slack. Physical warehouse vacancy rates and submarket asking rents remain external Phase-2 inputs before signing leases.

### Geographic Naming Standard: Los Angeles (`CA`) vs. Louisiana (`LA`)
In federal FAF5 and BLS tables, **`LA`** is exclusively the U.S. postal abbreviation for **Louisiana** (e.g., `Lake Charles-Jennings LA`, `Baton Rouge LA`), whereas Los Angeles is **`Los Angeles CA`** (FAF ID `061`). All prose references spell out **Los Angeles** in full to prevent ambiguity with Louisiana corridors.

---

## 5. Methodological Boundaries & Next Steps

1. **Modal & Real-Estate Enrichment:** Incorporate FAF5 rail/intermodal inbound tonnage (`dms_mode IN ('1','2','5')`), CBRE/CoStar submarket warehouse vacancy and triple-net (NNN) asking rents, and 2024–2025 QCEW releases.
2. **County-Level Site Selection:** Drill inside the 4 recommended metro corridors (Twin Cities, Northern NJ, Greater Boston, Chicagoland) using county-level QCEW wage/establishment density and interstate/rail-ramp proximity.
3. **Scope Disclosures:** FAF5 flows are modeled federal freight estimates rather than weigh-station counts; QCEW tracks private-sector payroll establishments (`own_code = 5`) and excludes non-employer owner-operators; suppressed small-county cells are stored strictly as `NULL` (never `0`) and validated via an 80% establishment-coverage balanced panel.

---

## 6. Production Platform Architecture & Interactive Decision App

- **Cloud Relational Warehouse:** Hosted on **Azure Database for MySQL 8.0 (Flexible Server)** (`freight-cdl-db.mysql.database.azure.com`, TLS-encrypted, InnoDB, 8 normalized tables: 5 dimensions, 1 county-to-FAF bridge, 2 fact tables). Credentials are isolated locally in `CrossWalk/db_config.env` (git-ignored).
- **Interactive What-If Command Center ([dashboard_app.py](file:///c:/Users/habib/Desktop/HABIB/Texas%20A%26M%20Univ/Github/freight-cdl-pipeline/dashboard_app.py)):** Live Streamlit + Plotly decision application (`.\.venv\Scripts\streamlit.exe run dashboard_app.py`) enabling stakeholders to test study-year sub-windows, industry scope (`484+493` vs. `484` vs. `493`), `Top-N` metro cutoffs (`5–84`), county coverage thresholds, and 10-year DC lease economics in real time.
- **SQL & BI Readiness:** Compatible with **DBeaver** (for live SQL execution and ER inspection) and **Power BI Desktop** (Import mode against the 8-table schema).

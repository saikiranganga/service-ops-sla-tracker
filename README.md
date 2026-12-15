# NYC 311 Service Operations, Resolution SLA & Backlog Tracker

An end-to-end automated data analytics and early-warning ML pipeline tracking real-world service requests, 48-hour SLA compliance, agency bottlenecks, and unresolved ticket backlogs.

---

## Architecture

```text
[NYC 311 Socrata API]
        │  (Daily 03:00 UTC / 8:30 AM IST via GitHub Actions)
        ▼
[Python ETL (etl.py)] ──► Cleans negative TATs, flags >48h SLA breaches, 3x auto-retry
        │
        ▼
[Supabase Cloud PostgreSQL] ──► Star Schema (dim_date, dim_agency, dim_complaint_type, fact_service_tickets)
        │
        ├──► [SQL Analytical Views] ──► P90 latency, agency scorecard, backlog aging buckets
        ├──► [Colab Notebook]       ──► EDA, IQR/skewness, Simpson's Paradox, Logistic Regression (0.931 AUC)
        └──► [Power BI Dashboard]   ──► 3-page interactive executive report
```

---

## Key Business & Analytical Findings

- **Severe Right-Skew in Turnaround Time:** Across closed tickets (notebook audit, n = 26,539), **Median TAT is `2.21 hrs`** while **Mean TAT is `22.35 hrs`** (`Skew = 4.63`, `17.8%` statistical outliers above the `37.27h` IQR fence) and **P90 reaches `80.95 hrs`** across the refreshed `37,113`-ticket live dataset (`09 Nov – 13 Dec 2026`).
- **80/20 Pareto Bottleneck:** Out of 14 agencies, **just 3 agencies drive `81.2%` of all `8,733` SLA breaches**—led by **HPD (`65.1%` share, `32.8%` SLA compliance)**, **DEP (`8.2%`)**, and **DOT (`7.8%`)**—while **NYPD maintains `99.9%+` compliance** across `>56%` of total volume.
- **Weekday Mix-Shift / Simpson's Paradox:** Statistical testing (`χ² = 113.81`, `p < 0.0001`) revealed higher overall weekday SLA failures, driven by complex **HPD housing complaints jumping from `17.4%` on weekends to `25.0%` on weekdays** while fast NYPD tickets drop from `69.7%` to `56.4%`.
- **Critical Open Backlog:** **`6,559` tickets (`17.7%`)** remain unresolved, with **`3.1K` stuck in the `7+ Days (Critical)` bucket**—concentrated heavily in `HEAT/HOT WATER` (`2.9K` breaches) and `UNSANITARY CONDITION` (`0.8K`).
- **Data Quality Catch:** Raw API feeds split `HEAT/HOT WATER` (`2,655`) and `Heat/Hot Water` (`1,345`) by inconsistent casing in SQL/Python (normalized/merged cleanly for reporting).
- **Zero-Leakage Early-Warning ML (`0.931` ROC-AUC):** Using only arrival-time features (`agency_code`, `complaint_type`, `borough`, `created_hour`, `is_weekend` — Cramér's V `0.76` & `0.71` for top drivers) with a chronological 80/20 split and `class_weight="balanced"`, **Logistic Regression** achieved **`0.931` Test ROC-AUC (`99%` recall on SLA breaches)**, outperforming Random Forest (`0.892` AUC).

---

## Power BI Dashboard (3 Pages)

### 1. Executive SLA Command Center
![Overview](screenshots/page1_overview.png)

### 2. Agency Bottlenecks & Root-Cause Analysis
![Agency Bottlenecks](screenshots/page2_agency_bottlenecks.png)

### 3. Open Backlog Aging & Borough Heatmap
![Backlog and Boroughs](screenshots/page3_backlog_boroughs.png)

---

## Tech Stack
- **Ingestion & Automation:** Python (`requests`, `pandas`, `sqlalchemy`, `psycopg`), GitHub Actions
- **Database & SQL:** Supabase Cloud PostgreSQL (Star Schema, `ON CONFLICT DO UPDATE` upsert, `PERCENTILE_CONT`, `DENSE_RANK`)
- **EDA, Stats & ML:** `scipy.stats` (Chi-Square, Mann-Whitney U, Cramér's V), `scikit-learn` (Logistic Regression, Random Forest), `seaborn`, `matplotlib`
- **BI & Visualization:** Power BI Desktop (DAX measures, Page Navigator, Synced Slicers, Conditional Formatting)
- **Deploy Arrival Triage:** Use the 0.931 ROC-AUC Logistic Regression score at hour 0 to auto-escalate high-risk HPD / DOHMH tickets (99% breach recall).
- **Rebalance Weekday HPD Staffing:** Shift inspection capacity toward Monday–Wednesday intake peaks (25.0% HPD share vs. 17.4% weekends) and fast-track HEAT/HOT WATER + UNSANITARY CONDITION (3.7K combined breaches).
- **Clear Critical Backlog & Fix Upstream Casing:** Prioritize the 3.1K tickets stuck 7+ Days (starting with Manhattan 29.8% and Bronx 25.8% breach rates) and normalize HEAT/HOT WATER casing at ingestion.

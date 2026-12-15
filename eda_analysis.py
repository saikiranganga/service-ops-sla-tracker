import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()
engine = create_engine(os.environ["DATABASE_URL"])
os.makedirs("charts", exist_ok=True)
sns.set_theme(style="whitegrid")

# Load joined analytical dataset from Supabase
query = """
SELECT
    t.unique_key,
    t.created_ts,
    t.closed_ts,
    t.borough,
    t.status,
    t.resolution_hours,
    t.is_sla_breached,
    d.full_date,
    d.day_of_week,
    d.is_weekend,
    a.agency_code,
    c.complaint_type
FROM fact_service_tickets t
JOIN dim_date d           ON t.created_date_id = d.date_id
JOIN dim_agency a         ON t.agency_id = a.agency_id
JOIN dim_complaint_type c ON t.complaint_id = c.complaint_id
"""
df = pd.read_sql(query, engine, parse_dates=["created_ts", "closed_ts", "full_date"])
df["created_hour"] = df["created_ts"].dt.hour
df["day_type"] = np.where(df["is_weekend"], "Weekend", "Weekday")

# ==========================================================
# 1. DATA QUALITY & DISTRIBUTION AUDIT
# ==========================================================
print("=== 1. DATA QUALITY & SKEWNESS AUDIT ===")
total = len(df)
open_cnt = df["closed_ts"].isna().sum()
closed = df.dropna(subset=["resolution_hours"]).copy()

print(f"Total Tickets        : {total:,}")
print(f"Open Backlog         : {open_cnt:,} ({open_cnt / total * 100:.1f}%)")
print(f"Overall SLA Breach % : {df['is_sla_breached'].mean() * 100:.2f}%")
print(
    f"TAT Summary (Closed) : Mean={closed['resolution_hours'].mean():.2f}h | "
    f"Median={closed['resolution_hours'].median():.2f}h | "
    f"P90={closed['resolution_hours'].quantile(0.90):.2f}h | "
    f"Skew={closed['resolution_hours'].skew():.2f}"
)

# ==========================================================
# 2. PARETO (80/20): TOP AGENCIES DRIVING SLA BREACHES
# ==========================================================
print("\n=== 2. AGENCY BREACH PARETO (WHO DRIVES THE PROBLEM?) ===")
breaches = df[df["is_sla_breached"]]
agency_pareto = (
    df.groupby("agency_code")
    .agg(
        total_tickets=("unique_key", "count"),
        breached_tickets=("is_sla_breached", "sum"),
        breach_rate_pct=("is_sla_breached", lambda s: round(s.mean() * 100, 1)),
        median_tat_hrs=("resolution_hours", "median"),
    )
    .sort_values("breached_tickets", ascending=False)
)
agency_pareto["share_of_all_breaches_pct"] = (
    agency_pareto["breached_tickets"] / breaches.shape[0] * 100
).round(1)
agency_pareto["cum_breach_share_pct"] = agency_pareto["share_of_all_breaches_pct"].cumsum().round(1)
print(agency_pareto.head(8).to_string())

# ==========================================================
# 3. ROOT CAUSE: WHY DO WEEKDAYS BREACH MORE THAN WEEKENDS?
# ==========================================================
print("\n=== 3. WEEKDAY vs WEEKEND AGENCY MIX-SHIFT (%) ===")
mix = pd.crosstab(df["agency_code"], df["day_type"], normalize="columns") * 100
mix["diff_wkdy_minus_wknd"] = (mix["Weekday"] - mix["Weekend"]).round(2)
print(mix.sort_values("diff_wkdy_minus_wknd", ascending=False).head(6).round(2).to_string())

print("\n=== 4. TOP 5 COMPLAINT TYPES BY BREACH VOLUME ===")
top_comp = (
    df.groupby("complaint_type")
    .agg(
        total=("unique_key", "count"),
        breaches=("is_sla_breached", "sum"),
        breach_pct=("is_sla_breached", lambda s: round(s.mean() * 100, 1)),
    )
    .sort_values("breaches", ascending=False)
    .head(5)
)
print(top_comp.to_string())

# ==========================================================
# 4. GENERATE 4 CLEAN PORTFOLIO CHARTS
# ==========================================================
# Chart 1: Agency Breach Volume vs Breach Rate
top8 = agency_pareto.head(8).reset_index()
fig, ax1 = plt.subplots(figsize=(9, 4.8))
sns.barplot(data=top8, x="agency_code", y="breached_tickets", color="#2b5c8f", ax=ax1)
ax1.set_title("Top Agencies Driving SLA Breaches (>48h)", fontsize=13, fontweight="bold")
ax1.set_xlabel("Agency")
ax1.set_ylabel("Breached Tickets")
ax2 = ax1.twinx()
ax2.plot(top8["agency_code"], top8["breach_rate_pct"], color="#d95f02", marker="o", linewidth=2)
ax2.set_ylabel("SLA Breach Rate (%)", color="#d95f02")
plt.tight_layout()
plt.savefig("charts/1_agency_sla_pareto.png", dpi=150)
plt.close()

# Chart 2: Weekday vs Weekend Agency Mix-Shift
top_mix_agencies = mix.reindex(top8["agency_code"]).dropna()[["Weekday", "Weekend"]]
top_mix_agencies.plot(kind="bar", figsize=(9, 4.8), color=["#1f77b4", "#ff7f0e"])
plt.title("Ticket Composition Shift: Weekday vs. Weekend (%)", fontsize=13, fontweight="bold")
plt.ylabel("Share of Tickets (%)")
plt.xlabel("Agency")
plt.xticks(rotation=0)
plt.tight_layout()
plt.savefig("charts/2_weekday_vs_weekend_mix.png", dpi=150)
plt.close()

# Chart 3: Resolution Time Distribution (Log Scale to show heavy right-skew)
plt.figure(figsize=(9, 4.5))
valid_pos = closed[closed["resolution_hours"] > 0]["resolution_hours"]
sns.histplot(np.log10(valid_pos), bins=35, kde=True, color="#2ca02c")
plt.axvline(np.log10(48), color="red", linestyle="--", linewidth=2, label="48h SLA Threshold")
plt.xticks([0, 1, np.log10(48), 2, 3], ["1h", "10h", "48h SLA", "100h", "1000h"])
plt.title("Resolution Time Distribution (Log Scale)", fontsize=13, fontweight="bold")
plt.xlabel("Turnaround Time")
plt.legend()
plt.tight_layout()
plt.savefig("charts/3_resolution_time_distribution.png", dpi=150)
plt.close()

# Chart 4: Hourly Ticket Volume vs Breach Rate
hourly = df.groupby("created_hour").agg(
    tickets=("unique_key", "count"),
    breach_pct=("is_sla_breached", lambda s: s.mean() * 100),
).reset_index()
fig, ax1 = plt.subplots(figsize=(9, 4.5))
sns.barplot(data=hourly, x="created_hour", y="tickets", color="#6baed6", ax=ax1)
ax1.set_title("Hourly Ticket Arrivals vs. SLA Breach Rate", fontsize=13, fontweight="bold")
ax1.set_xlabel("Hour of Day (0-23)")
ax1.set_ylabel("Ticket Volume")
ax2 = ax1.twinx()
ax2.plot(hourly["created_hour"], hourly["breach_pct"], color="#cb181d", marker="o", linewidth=2)
ax2.set_ylabel("SLA Breach Rate (%)", color="#cb181d")
plt.tight_layout()
plt.savefig("charts/4_hourly_ticket_volume.png", dpi=150)
plt.close()

print("\nSaved 4 EDA charts inside charts/ folder!")
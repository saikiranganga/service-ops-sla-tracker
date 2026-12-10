import os
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine
from scipy.stats import chi2_contingency, mannwhitneyu

load_dotenv()
engine = create_engine(os.environ["DATABASE_URL"])

df = pd.read_sql("""
    SELECT d.is_weekend, t.is_sla_breached, t.resolution_hours
    FROM fact_service_tickets t
    JOIN dim_date d ON t.created_date_id = d.date_id
""", engine)

# 1. Chi-Square Test: Weekend vs Weekday SLA Breach Rate
ct = pd.crosstab(df["is_weekend"], df["is_sla_breached"])
chi2, p_val, _, _ = chi2_contingency(ct)

wknd_breach = df[df["is_weekend"]]["is_sla_breached"].mean() * 100
wkdy_breach = df[~df["is_weekend"]]["is_sla_breached"].mean() * 100

print("=== 1. Chi-Square Test: Weekend vs Weekday SLA Breach ===")
print(f"Weekday SLA Breach % : {wkdy_breach:.2f}%")
print(f"Weekend SLA Breach % : {wknd_breach:.2f}%")
print(f"Chi2 = {chi2:.2f} | p-value = {p_val:.6f}")

# 2. Mann-Whitney U Test: Resolution Hours (Weekend vs Weekday)
closed = df.dropna(subset=["resolution_hours"])
wknd_hrs = closed[closed["is_weekend"]]["resolution_hours"]
wkdy_hrs = closed[~closed["is_weekend"]]["resolution_hours"]
u_stat, u_pval = mannwhitneyu(wknd_hrs, wkdy_hrs, alternative="two-sided")

print("\n=== 2. Mann-Whitney U Test: Resolution Time (Hours) ===")
print(f"Weekday Median TAT : {wkdy_hrs.median():.2f} hrs")
print(f"Weekend Median TAT : {wknd_hrs.median():.2f} hrs")
print(f"p-value = {u_pval:.6f}")
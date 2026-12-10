import os
import time
from datetime import datetime, timedelta, timezone
import requests
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

DB_URL = os.environ["DATABASE_URL"]
APP_TOKEN = os.getenv("NYC_APP_TOKEN", "").strip()
DAYS_BACK = int(os.getenv("DAYS_BACK", "3"))
PER_DAY_LIMIT = int(os.getenv("PER_DAY_LIMIT", "1000"))
SLA_HOURS = 48.0

engine = create_engine(DB_URL)


def fetch_day_tickets(day_dt: datetime, limit: int = 1000) -> pd.DataFrame:
    url = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
    day_start = day_dt.strftime("%Y-%m-%dT00:00:00")
    day_end = (day_dt + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00")

    headers = {"User-Agent": "ServiceOpsSLATracker/1.0"}
    if APP_TOKEN:
        headers["X-App-Token"] = APP_TOKEN

    params = {
        "$select": "unique_key,created_date,closed_date,agency,agency_name,complaint_type,borough,status",
        "$where": f"created_date >= '{day_start}' AND created_date < '{day_end}'",
        "$limit": limit,
    }

    for attempt in range(1, 4):
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=45)
            if resp.status_code in (429, 500, 502, 503, 504):
                print(f"  Server busy ({resp.status_code}) for {day_start[:10]}, retrying ({attempt}/3)...")
                time.sleep(3 * attempt)
                continue
            resp.raise_for_status()
            df = pd.DataFrame(resp.json())
            break
        except requests.RequestException as exc:
            if attempt == 3:
                print(f"  Skipping {day_start[:10]} after 3 failed attempts: {exc}")
                return pd.DataFrame()
            time.sleep(3 * attempt)
    else:
        return pd.DataFrame()

    if df.empty:
        return df

    df["unique_key"] = pd.to_numeric(df["unique_key"], errors="coerce")
    df["created_ts"] = pd.to_datetime(df["created_date"], errors="coerce")
    df["closed_ts"] = pd.to_datetime(df.get("closed_date"), errors="coerce")
    df = df.dropna(subset=["unique_key", "created_ts", "agency", "complaint_type"]).copy()

    df["agency"] = df["agency"].astype(str).str.strip().str.upper()
    df["agency_name"] = df.get("agency_name", df["agency"]).fillna(df["agency"]).astype(str).str.strip()
    df["complaint_type"] = df["complaint_type"].astype(str).str.strip()
    df["borough"] = df.get("borough", "Unspecified").fillna("Unspecified").astype(str).str.strip().str.title()
    df["status"] = df.get("status", "Open").fillna("Open").astype(str).str.strip().str.title()

    raw_hours = (df["closed_ts"] - df["created_ts"]).dt.total_seconds() / 3600.0
    df["resolution_hours"] = raw_hours.where(raw_hours >= 0).round(2)

    now_naive = pd.Timestamp.utcnow().tz_localize(None)
    elapsed_if_open = (now_naive - df["created_ts"]).dt.total_seconds() / 3600.0

    df["is_sla_breached"] = False
    closed_breach = df["resolution_hours"].notna() & (df["resolution_hours"] > SLA_HOURS)
    open_breach = df["closed_ts"].isna() & (elapsed_if_open > SLA_HOURS)
    df.loc[closed_breach | open_breach, "is_sla_breached"] = True
    return df


def load_to_postgres(df: pd.DataFrame):
    if df.empty:
        return 0

    with engine.begin() as conn:
        unique_dates = pd.to_datetime(df["created_ts"].dt.date.unique())
        date_rows = [
            {
                "date_id": int(dt.strftime("%Y%m%d")),
                "full_date": dt.date(),
                "year": int(dt.year),
                "month": int(dt.month),
                "month_name": dt.strftime("%B"),
                "day_of_week": dt.strftime("%A"),
                "is_weekend": bool(dt.weekday() >= 5),
            }
            for dt in unique_dates
        ]
        conn.execute(
            text("""
                INSERT INTO dim_date (date_id, full_date, year, month, month_name, day_of_week, is_weekend)
                VALUES (:date_id, :full_date, :year, :month, :month_name, :day_of_week, :is_weekend)
                ON CONFLICT (full_date) DO NOTHING;
            """),
            date_rows,
        )

        agencies = (
            df[["agency", "agency_name"]]
            .drop_duplicates(subset=["agency"])
            .rename(columns={"agency": "agency_code"})
            .to_dict("records")
        )
        conn.execute(
            text("""
                INSERT INTO dim_agency (agency_code, agency_name)
                VALUES (:agency_code, :agency_name)
                ON CONFLICT (agency_code) DO NOTHING;
            """),
            agencies,
        )

        complaints = [{"complaint_type": c[:120]} for c in df["complaint_type"].unique()]
        conn.execute(
            text("""
                INSERT INTO dim_complaint_type (complaint_type)
                VALUES (:complaint_type)
                ON CONFLICT (complaint_type) DO NOTHING;
            """),
            complaints,
        )

        agency_map = {r.agency_code: r.agency_id for r in conn.execute(text("SELECT agency_id, agency_code FROM dim_agency"))}
        comp_map = {r.complaint_type: r.complaint_id for r in conn.execute(text("SELECT complaint_id, complaint_type FROM dim_complaint_type"))}

        fact_rows = [
            {
                "unique_key": int(r["unique_key"]),
                "created_date_id": int(r["created_ts"].strftime("%Y%m%d")),
                "created_ts": r["created_ts"].to_pydatetime(),
                "closed_ts": None if pd.isna(r["closed_ts"]) else r["closed_ts"].to_pydatetime(),
                "agency_id": agency_map[r["agency"]],
                "complaint_id": comp_map[r["complaint_type"][:120]],
                "borough": r["borough"][:40],
                "status": r["status"][:40],
                "resolution_hours": None if pd.isna(r["resolution_hours"]) else float(r["resolution_hours"]),
                "is_sla_breached": bool(r["is_sla_breached"]),
            }
            for _, r in df.iterrows()
        ]

        conn.execute(
            text("""
                INSERT INTO fact_service_tickets (
                    unique_key, created_date_id, created_ts, closed_ts,
                    agency_id, complaint_id, borough, status, resolution_hours, is_sla_breached
                )
                VALUES (
                    :unique_key, :created_date_id, :created_ts, :closed_ts,
                    :agency_id, :complaint_id, :borough, :status, :resolution_hours, :is_sla_breached
                )
                ON CONFLICT (unique_key) DO UPDATE SET
                    closed_ts        = EXCLUDED.closed_ts,
                    status           = EXCLUDED.status,
                    resolution_hours = EXCLUDED.resolution_hours,
                    is_sla_breached  = EXCLUDED.is_sla_breached,
                    updated_at       = CURRENT_TIMESTAMP;
            """),
            fact_rows,
        )
    return len(fact_rows)


if __name__ == "__main__":
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    total = 0
    for d in range(DAYS_BACK, -1, -1):
        target_day = today - timedelta(days=d)
        day_df = fetch_day_tickets(target_day, limit=PER_DAY_LIMIT)
        loaded = load_to_postgres(day_df)
        total += loaded
        print(f"{target_day.strftime('%Y-%m-%d')}: upserted {loaded} tickets")
        time.sleep(0.3)
    print(f"Done! Total upserted: {total} tickets.")
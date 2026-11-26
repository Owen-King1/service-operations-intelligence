"""NYC street infrastructure requests + NYC city-centre historical weather.

Usage:
    python -m src.pipeline
    python -m src.pipeline --start-date 2026-08-01 --end-date 2026-10-31

Date range arguments are inclusive. By default uses rolling 90 complete
calendar days ending seven days before the local NYC run date.
"""

from __future__ import annotations

import argparse
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

NYC_API = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
WEATHER_API = "https://archive-api.open-meteo.com/v1/archive"
PAGE_SIZE = 2000
NYC_LAT = 40.7128
NYC_LON = -74.0060
OUTPUT = Path(__file__).resolve().parents[1] / "data" / "processed"
CATEGORIES = ("Street Light Condition", "Traffic Signal Condition")


def session_with_retries() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=5, backoff_factor=1.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers["User-Agent"] = "BI-Portfolio-Educational-Project/1.0"
    if os.getenv("NYC_APP_TOKEN"):
        session.headers["X-App-Token"] = os.environ["NYC_APP_TOKEN"]
    return session


def get_requests(session: requests.Session, start: date, end: date) -> list[dict]:
    """Return ALL matching rows for the inclusive time window; paginate."""
    end_exclusive = end + timedelta(days=1)
    where = (
        f"created_date >= '{start.isoformat()}T00:00:00' "
        f"AND created_date < '{end_exclusive.isoformat()}T00:00:00' "
        "AND complaint_type in ('Street Light Condition','Traffic Signal Condition')"
    )
    records: list[dict] = []
    offset = 0
    while True:
        params = {
            "$select": (
                "unique_key,created_date,closed_date,agency,"
                "complaint_type,descriptor,borough,status"
            ),
            "$where": where,
            "$order": "created_date ASC, unique_key ASC",
            "$limit": PAGE_SIZE,
            "$offset": offset,
        }
        resp = session.get(NYC_API, params=params, timeout=90)
        resp.raise_for_status()
        batch = resp.json()
        if not isinstance(batch, list):
            raise ValueError(f"Expected a list from NYC 311 API, got: {str(batch)[:300]}")
        records.extend(batch)
        print(f"311 extraction: fetched {len(records):,} rows", flush=True)
        if len(batch) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
        time.sleep(0.15)
    return records


def get_weather(session: requests.Session, start: date, end: date) -> dict:
    params = {
        "latitude": NYC_LAT,
        "longitude": NYC_LON,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": "precipitation_sum,temperature_2m_max",
        "timezone": "America/New_York",
    }
    resp = session.get(WEATHER_API, params=params, timeout=90)
    resp.raise_for_status()
    payload = resp.json()
    if "daily" not in payload:
        raise ValueError(f"Weather API didn't return daily data: {str(payload)[:300]}")
    return payload


def transform_requests(records: list[dict], as_of: date) -> pd.DataFrame:
    if not records:
        raise ValueError("NYC API returned zero matching rows. Check dates and filters.")
    df = pd.DataFrame(records)
    fields = [
        "unique_key", "created_date", "closed_date", "agency",
        "complaint_type", "descriptor", "borough", "status",
    ]
    for field in fields:
        if field not in df.columns:
            df[field] = None
    df = df[fields].copy()
    df["unique_key"] = df["unique_key"].astype("string")
    df = df.dropna(subset=["unique_key"]).drop_duplicates(subset=["unique_key"])

    created = pd.to_datetime(df["created_date"], errors="coerce")
    closed = pd.to_datetime(df["closed_date"], errors="coerce")
    dropped = int(created.isna().sum())
    df = df.loc[created.notna()].copy()
    created = created.loc[df.index]
    closed = closed.loc[df.index]
    if dropped:
        print(f"Data-quality note: dropped {dropped} rows with invalid creation timestamps")
    if df.empty:
        raise ValueError("No usable creation timestamps remain after cleaning.")

    # Closure dates are only valid for duration analysis if on/after creation.
    valid_close = closed.notna() & (closed >= created)
    status_closed = df["status"].fillna("").str.strip().str.lower().eq("closed")
    closed_flag = status_closed & valid_close
    open_flag = ~status_closed
    df["borough"] = df["borough"].fillna("UNSPECIFIED").str.upper().str.strip()
    df["request_date"] = created.dt.strftime("%Y-%m-%d")
    df["created_at"] = created.dt.strftime("%Y-%m-%d %H:%M:%S")
    df["closed_at"] = closed.where(valid_close).dt.strftime("%Y-%m-%d %H:%M:%S")
    df["closed_flag"] = closed_flag.astype(int)
    df["open_flag"] = open_flag.astype(int)
    df["closed_date_missing_flag"] = (status_closed & ~valid_close).astype(int)
    hours = ((closed - created).dt.total_seconds() / 3600).where(closed_flag)
    df["resolution_hours"] = hours.round(2)
    df["within_7d_flag"] = (closed_flag & (hours <= 7 * 24)).astype(int)
    open_days = ((pd.Timestamp(as_of) - created).dt.total_seconds() / 86400).where(open_flag)
    df["open_age_days"] = open_days.round(2)
    df["open_over_7d_flag"] = (open_flag & (open_days > 7)).astype(int)
    df["extracted_as_of"] = as_of.isoformat()
    df = df.rename(columns={"unique_key": "request_id", "complaint_type": "problem_type", "descriptor": "problem_detail"})
    columns = [
        "request_id", "request_date", "created_at", "closed_at", "borough",
        "agency", "problem_type", "problem_detail", "status", "closed_flag",
        "open_flag", "closed_date_missing_flag", "resolution_hours",
        "within_7d_flag", "open_age_days", "open_over_7d_flag", "extracted_as_of",
    ]
    return df[columns].sort_values(["request_date", "request_id"]).reset_index(drop=True)


def transform_weather(payload: dict) -> pd.DataFrame:
    daily = payload["daily"]
    df = pd.DataFrame({
        "weather_date": daily["time"],
        "precipitation_mm": daily["precipitation_sum"],
        "max_temperature_c": daily["temperature_2m_max"],
    })
    df["precipitation_mm"] = pd.to_numeric(df["precipitation_mm"], errors="coerce")
    df["max_temperature_c"] = pd.to_numeric(df["max_temperature_c"], errors="coerce")
    # Project threshold only, NOT an official precipitation classification.
    df["rainy_day_flag"] = (df["precipitation_mm"] >= 1).astype(int)
    if df.empty or df["weather_date"].duplicated().any():
        raise ValueError("Weather data empty or contains duplicate dates.")
    return df.sort_values("weather_date").reset_index(drop=True)


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start-date", help="YYYY-MM-DD inclusive")
    p.add_argument("--end-date", help="YYYY-MM-DD inclusive")
    return p.parse_args()


def main():
    args = parse_args()
    as_of = datetime.now(ZoneInfo("America/New_York")).date()
    end = date.fromisoformat(args.end_date) if args.end_date else as_of - timedelta(days=7)
    start = date.fromisoformat(args.start_date) if args.start_date else end - timedelta(days=89)
    if start > end:
        raise ValueError("Start date must be on or before end date.")
    if end >= as_of:
        raise ValueError("Choose a historical end date before today for the archive API.")
    print(f"Extracting requests from {start} through {end}; snapshot date: {as_of}")
    session = session_with_retries()
    records = get_requests(session, start, end)
    weather_payload = get_weather(session, start, end)
    requests_df = transform_requests(records, as_of)
    weather_df = transform_weather(weather_payload)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    requests_df.to_csv(OUTPUT / "service_requests.csv", index=False)
    weather_df.to_csv(OUTPUT / "weather_daily.csv", index=False)
    print(f"Wrote {len(requests_df):,} requests and {len(weather_df):,} daily weather rows to {OUTPUT}")
    print(f"Missing closure timestamps for Closed-status rows: {requests_df['closed_date_missing_flag'].sum():,}")


if __name__ == "__main__":
    main()

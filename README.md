# Service Operations Intelligence | BI consultancy portfolio project

> **Status:** Portfolio training project based on public NYC 311 service requests and historical weather, **not** a commissioned project. The model's seven-day resolution benchmark is illustrative, **not** an official NYC SLA.

## Business question
How can a service organisation monitor demand, verified closures, unresolved workload, location-specific issues and possible associations with rain?

## Architecture
NYC 311 Socrata API + Open-Meteo Historical Weather API -> Python cleaning, validation and joins through a calendar -> versioned CSV outputs -> Power BI Desktop semantic model -> three-page report. GitHub Actions refreshes the CSV exports weekly; **Power BI Desktop still needs to refresh its connections** and any Power BI Service refresh requires separate configuration/licensing.

## Source data
- NYC Open Data: https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9
- Socrata endpoint: https://data.cityofnewyork.us/resource/erm2-nwe9.json
- Open-Meteo historical archive: https://open-meteo.com/en/docs/historical-weather-api

The project uses a rolling 90 complete days ending 7 days before today's New York local date. It filters 311 records to **Street Light Condition** and **Traffic Signal Condition** only. Weather refers to one central-NYC coordinate, not a borough-specific station. Weather correlation is exploratory and not proof of causation.

## Run
```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m src.pipeline
```
Or choose dates: `python -m src.pipeline --start-date 2026-08-01 --end-date 2026-10-31`.

Output: `data/processed/service_requests.csv` and `data/processed/weather_daily.csv`.

## Key definitions
- `closed_flag` = status **Closed** and a plausible `closed_date` (on/after creation).
- `open_flag` = status not **Closed**; do **not** interpret historical created-date charts as backlog history.
- `closed_date_missing_flag` = Closed-status records without a valid closure timestamp; flagged for QA.
- `resolution_hours` = verified closure timestamp minus creation timestamp; for verified closures only.
- `within_7d_flag` = verified closure within an **illustrative** seven-day benchmark.
- `open_over_7d_flag` = non-Closed record older than 7 days as of extraction.
- `rainy_day_flag` = precipitation >= 1 mm at the chosen central NYC grid location.

## Your assignment
Read [PROJECT_GUIDE.md](PROJECT_GUIDE.md), create a Power BI semantic model and dashboard, and replace this README's assignment status with your own case-study findings. Save your PBIX and add screenshots.

## Limitations
311 requests are not commercial work orders; closure time is administrative closure, not proof of a physical repair; there is no verified job cost, technician assignment or official benchmark in this project. Current request status is a snapshot, and weather is a city-centre estimate rather than borough-specific precipitation. Do not imply causation from trends. Never upload secrets or employer data.

# Step-by-step build guide: Service Operations Intelligence

**Goal:** Build a client-ready, 3-page Power BI report from two real sources, with an automated Python ETL pipeline in GitHub.

**Time:** 12–18 hours spread across 6–8 sessions. **Cost:** £0 for the local portfolio demo, subject to software and data-service terms. **Prerequisite:** Power BI Desktop on Windows.

## 1. Set up your local environment (45 minutes)

Install Python 3.11+, VS Code, Git, and Power BI Desktop. Create a free GitHub account. Extract this starter ZIP into a folder called `service-operations-intelligence` and open that folder in VS Code.

In the VS Code terminal on Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

If execution policies prevent activation, use `.\.venv\Scripts\python.exe` in place of `python` without activating.

**Done when:** both local tests pass.

## 2. Inspect both public sources (20 minutes)

1. Open https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9.
2. Confirm the metadata lists: `unique_key`, `created_date`, `closed_date`, `complaint_type`, `borough`, `status`.
3. Open https://open-meteo.com/en/docs/historical-weather-api; find the `daily` parameters `precipitation_sum` and `temperature_2m_max`.
4. Note that the dataset's visible **Problem** label still has API field name `complaint_type`.

**Done when:** you can explain the grain and update frequency of each source.

## 3. Run the Python ETL (30–60 minutes)

```powershell
python -m src.pipeline
```

Outputs will be generated inside `data/processed/`. It requests **all matches**, paginated 2,000 rows per request, for the 90-day window; the final row counts vary. The filters include two infrastructure problem types. If anonymous API rate limiting occurs, register for a NYC Socrata app token, set the environment variable `NYC_APP_TOKEN`, and retry; never commit tokens.

For a reproducible historic period:

```powershell
python -m src.pipeline --start-date 2026-08-01 --end-date 2026-10-31
```

If the request returns no data or changed field names, inspect the source's metadata, adjust `src/pipeline.py` accordingly and document the change.

**Done when:** you have a populated `service_requests.csv` and `weather_daily.csv`.

## 4. Validate the outputs (45 minutes)

Open both CSVs in VS Code or Excel. Check:

- `request_id` unique; no null creation dates.
- `request_date` falls in the selected extraction period.
- `resolution_hours` is nonnegative where present.
- `closed_flag` and `open_flag` are correctly understood; `closed_date_missing_flag` counts non-verifiable closures.
- Weather has one row per date, with rainfall measured in millimetres.
- No address, name, phone number, client credentials or employer data has been included in this project.

Run `python -m unittest discover -s tests -v` again. Add a third test that checks a Closed request without a valid timestamp is flagged by `closed_date_missing_flag`.

**Done when:** the tests pass and you can explain three data quality checks.

## 5. Create your GitHub repo (30 minutes)

Create a new **public** GitHub repository named `service-operations-intelligence`, **without** generating an initial README on GitHub. In the project's terminal:

```bash
git init
git branch -M main
git add .
git commit -m "Initial portfolio ETL and documentation"
git remote add origin https://github.com/YOUR_USERNAME/service-operations-intelligence.git
git push -u origin main
```

Use GitHub's browser sign-in or a supported credential helper if prompted. Never paste passwords or secrets into GitHub files.

**Done when:** GitHub displays your Python pipeline, tests, README and `.github/workflows/refresh-data.yml`.

## 6. Connect Power BI to GitHub CSVs (45 minutes)

1. Open Power BI Desktop > **Get data > Web**.
2. Enter the CSV URL below, replacing the placeholders:

`https://raw.githubusercontent.com/YOUR_USERNAME/service-operations-intelligence/main/data/processed/service_requests.csv`

3. For public raw URLs, select **Anonymous** credentials if asked. Select **Transform Data**.
4. Rename the table `service_requests`; set `request_date` to Date; `created_at` and `closed_at` to Date/Time; request ID to Text; numeric flags to Whole Number and hours/days to Decimal Number.
5. Add the second web source:

`https://raw.githubusercontent.com/YOUR_USERNAME/service-operations-intelligence/main/data/processed/weather_daily.csv`

6. Rename it `weather_daily`; set `weather_date` to Date, `precipitation_mm` and `max_temperature_c` to Decimal Number, and `rainy_day_flag` to Whole Number.
7. Select **Close & Apply**.

If your GitHub raw source hasn't appeared yet, confirm both generated CSVs were committed. A local **Text/CSV** connection also works, but a Web connection better demonstrates a hosted public data pipeline. Power BI's refresh is separate from the GitHub Actions data refresh.

**Done when:** both tables appear in the Fields/Data pane.

## 7. Build a star schema using a Calendar table (30 minutes)

Choose **Modeling > New table** and paste:

```dax
Calendar = CALENDAR(MIN('weather_daily'[weather_date]), MAX('weather_daily'[weather_date]))
```

Add these **calculated columns** to `Calendar`:

```dax
Month Label = FORMAT('Calendar'[Date], "MMM yyyy")
Month Sort = YEAR('Calendar'[Date]) * 100 + MONTH('Calendar'[Date])
```

Sort `Month Label` by `Month Sort`. In Model view create **single-direction, one-to-many** relationships:

- `Calendar[Date]` (one) -> `service_requests[request_date]` (many)
- `Calendar[Date]` (one) -> `weather_daily[weather_date]` (one or many depending on model UI; one row/date expected)

Keep `Calendar` filtering both tables; do **not** connect requests directly to weather on date, because multiple service requests can be created on a single day.

**Done when:** selecting a Calendar date filters both fact and weather tables.

## 8. Write the DAX measures (60 minutes)

Create the measures under the `service_requests` table (Modeling > New measure):

```dax
Total Requests = COUNTROWS('service_requests')

Verified Closures = SUM('service_requests'[closed_flag])

Current Open Requests = SUM('service_requests'[open_flag])

Closure Rate = DIVIDE([Verified Closures], [Total Requests])

Median Resolution Hours = MEDIAN('service_requests'[resolution_hours])

Closed Within 7 Days % =
DIVIDE(SUM('service_requests'[within_7d_flag]), [Verified Closures])

Current Open Over 7 Days = SUM('service_requests'[open_over_7d_flag])
```

Create weather measures under `weather_daily`:

```dax
Daily Rainfall mm = SUM('weather_daily'[precipitation_mm])

Average Maximum Temperature C = AVERAGE('weather_daily'[max_temperature_c])
```

Formatting: Closure Rate and Closed Within 7 Days % -> Percentage, 1 decimal. Median Resolution Hours -> 1 decimal. Others -> Whole Number.

**Done when:** a blank report page with 4 KPI cards produces sensible figures. Never call the 7-day threshold an official agency SLA.

## 9. Build page 1: Executive Overview (90 minutes)

Create a 16:9 page. Suggested visuals:

- Four KPI cards: Total Requests; Verified Closures; Current Open Requests; Median Resolution Hours.
- Line chart: Calendar[Date] vs Total Requests.
- Horizontal bar: Borough vs Total Requests (filter out UNSPECIFIED if appropriate and disclose that).
- Stacked bar: Problem Type vs Verified Closures and Current Open Requests.
- Slicers: Date, Borough, Problem Type.

Title: **Infrastructure Service Delivery | Executive Overview**. Add a note that these are NYC 311 service requests, not commercial work orders.

**Done when:** all visuals respond to slicers and have clear titles and units.

## 10. Build page 2: Operational Performance (75 minutes)

- Four KPI cards: Verified Closures; Closure Rate; Closed Within 7 Days %; Current Open Over 7 Days.
- Column chart: Borough vs Median Resolution Hours.
- Matrix: Borough × Problem Type with counts, closure rate and median resolution hours.
- Detail table: request_id, request_date, borough, status, resolution_hours, open_age_days.

Show `closed_date_missing_flag` total somewhere as a data-quality annotation. Avoid treating a missing closure timestamp as proven open. Don't build a **historical backlog trend** using current status; the source is a current snapshot, not historical status-change events.

**Done when:** you can explain where problem types differ and the limits of the comparison.

## 11. Build page 3: Weather & Demand (60 minutes)

- Line chart: Calendar[Date] vs Total Requests.
- Separate line or bar chart: Calendar[Date] vs Daily Rainfall mm.
- A date-aligned table: Date, Total Requests, Daily Rainfall mm, Average Maximum Temperature C.
- Optional scatterplot after constructing a daily summary table (one row/day), plotting rainfall vs requests.

**Interpretation rule:** rain is measured at one NYC city-centre coordinate and is not borough-specific. Association does not establish weather caused any service request or delay.

**Done when:** the weather and demand dates align and you can describe an observed pattern without causal claims.

## 12. Enable weekly GitHub Actions refresh (30 minutes)

1. On GitHub, open **Actions** > **Refresh public-data extract**.
2. Click **Run workflow** for an initial manual run.
3. Check that test and extract stages succeed and commit the new CSVs.
4. The included schedule runs **every Monday at approximately 06:17 UTC**. Scheduled workflows can be delayed or disabled after inactivity in public repositories.
5. Return to Power BI Desktop and select **Refresh** to pick up the updated web CSVs. GitHub Actions alone does **not** refresh your Power BI report or make it a live website.

Optional: Set `NYC_APP_TOKEN` under **Settings > Secrets and variables > Actions > New repository secret** if you're rate-limited. Do not print it.

**Done when:** the workflow succeeds and the CSVs have updated GitHub commits.

## 13. Test it like a consultant (60 minutes)

Write down your validation results:

- Row count in Power BI equals the source CSV count.
- Total Requests = Verified Closures + Current Open Requests + Closed-status records without valid closure date (subject to any other status anomalies).
- Median duration excludes unverified closures.
- Different borough and problem type filters change the measures appropriately.
- Calendar dates contain no unintended gaps in the weather dataset.
- A source refresh does not break the semantic model.
- You can distinguish administrative closure from verified physical repair (the latter is **not** established by this dataset).

**Done when:** you have a simple QA checklist and screenshots of your tests.

## 14. Package a client-facing case study (60 minutes)

1. Save the `.pbix` in `powerbi/Service_Operations_Intelligence.pbix`.
2. Add 3 screenshots to `docs/screenshots/` (create this folder).
3. Replace `README.md`'s project status and assignment text with the finished outcome.
4. Document: fictional client problem; data sources; architecture; cleaning rules; KPIs; 3 observed findings; limitations; potential next steps.
5. Avoid invented performance statistics or claiming this was a real paid engagement.
6. Share the GitHub repo URL in your LinkedIn Featured section with a brief, plain-English project summary.

**Done when:** a small-business owner could understand the problem and your solution without knowing DAX or Python.

## Optional stretch goals

- Add a daily SQL model with SQLite and use SQL views for business KPIs.
- Add data-quality assertions in GitHub Actions to fail when the schema breaks.
- Add a filterable map only if location data can be responsibly included and accurately interpreted.
- Build a page with monitored activity and a documented dataset refresh timestamp.
- Compare an additional complete period and discuss seasonality responsibly.

## Likely problems and fixes

| Problem | What to try |
|---|---|
| Socrata 429 | Run later or configure a Socrata app token as a secret |
| Dataset returns 0 rows | Check the date window, exact category values and source metadata |
| Power BI shows text instead of dates | Change data types in Power Query before building relationships |
| GitHub raw CSV is 404 | Commit generated CSVs and confirm the username, repository name and branch |
| Weather line seems misaligned | Ensure both `request_date` and `weather_date` are typed Date and linked to Calendar |
| Actions fails to push | Grant repository workflow write permissions (`contents: write`) and check branch protection |
| No free sharing of the report | Share screenshots and the `.pbix` in a public repo; Power BI Service sharing may require a Pro licence |

## Source links and usage caveats

- NYC 311: https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9
- Dataset update note: https://www.nyc.gov/opendata/news/all-news/311-Service-Requests-Updates
- NYC Data Terms: https://data.cityofnewyork.us/stories/s/Terms-of-Use/k9k7-3cje
- Historical weather: https://open-meteo.com/en/docs/historical-weather-api
- GitHub Actions: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
- Power BI Web data: https://learn.microsoft.com/en-us/power-bi/connect-data/desktop-connect-to-web

This project is an educational portfolio demo using real public information and a modelled seven-day benchmark. Review the data providers' licences and usage terms before repurposing it commercially.

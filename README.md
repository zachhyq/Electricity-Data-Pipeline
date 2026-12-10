# Electricity Data Pipelining + Analysis Project

An ETL pipeline that collects hourly wholesale electricity price and demand for each National Electricity Market (NEM) region from the [OpenElectricity](https://openelectricity.org.au) API, pairs it with hourly temperature from [Open-Meteo](https://open-meteo.com), and stores it in MySQL. A notebook and a Streamlit dashboard use that data to look at how weather relates to price spikes.

All timestamps are NEM market time (AEST, UTC+10, no daylight saving).

## Setup

```bash
uv sync
```

Two env files in the project root (both are git-ignored):

| File | Contents |
| --- | --- |
| `.env` | `OPENELECTRICITY_API_KEY=...` and nothing else |
| `.env.db` | `APP_DB_URL=mysql+pymysql://user:password@host:port/dbname` |

Keep them separate: `openelectricity` rejects any other variable in `.env`.

Create the table with [sql/schema.sql](sql/schema.sql).

## Run the pipeline

```bash
uv run python src/etl/main.py
```

This fetches the last 24 hours for VIC, NSW, QLD, SA and TAS and upserts them into `electricity_prices`. It is safe to re-run, so run it daily to build up history.

## Dashboard

```bash
uv run streamlit run dashboard/app.py
```

## Notebook

[notebooks/analysis.ipynb](notebooks/analysis.ipynb) holds the time series analysis (price by region, variance, temperature effects). Planned: generation mix and an LSTM price forecast.

## Layout

```
src/etl/        extract (ElectricityData, WeatherData), load, and main entry point
dashboard/      Streamlit app
notebooks/      analysis notebook
sql/            table definition
```

# Plan: fix the pipeline, reorganise folders, add a dashboard

## 0. Packages (run these yourself in the terminal first)

```bash
uv add streamlit plotly
uv remove ipynb pytz
```

- `streamlit` and `plotly` are for the dashboard.
- `ipynb` and `pytz` are never imported anywhere. The notebook only needs `ipykernel`, which stays.
- Keep `cryptography`: PyMySQL needs it to log in to MySQL 8.

---

## Instructions for the executing agent

- Work through the steps in order. Do not commit; the user will review and commit.
- **Never print or log `APP_DB_URL` or the API key.** The DB URL contains the password.
- **Do not merge `.env` and `.env.db`.** `openelectricity` reads `.env` through pydantic-settings with extra keys forbidden. Any variable in `.env` other than `OPENELECTRICITY_*` raises the `extra_forbidden` error the user already hit. `.env` holds only `OPENELECTRICITY_API_KEY`, and `.env.db` holds only `APP_DB_URL` (a `mysql+pymysql://` URL).
- Don't read the values in the `.env` files. You only need the variable names above.

---

## 1. Reorganise folders

Target layout:

```
electricity_pricing_etl/
├── src/etl/            # pipeline (was src/app)
│   ├── config.py
│   ├── ElectricityData.py
│   ├── WeatherData.py
│   ├── load.py
│   └── main.py
├── notebooks/
│   └── analysis.ipynb  # moved out of src
├── dashboard/
│   └── app.py          # new Streamlit dashboard
├── sql/
│   └── schema.sql      # new: table definition
├── PLAN.md
└── README.md
```

```bash
git mv src/app src/etl
mkdir -p notebooks && git mv src/etl/analysis.ipynb notebooks/analysis.ipynb
```

The rename makes the pipeline folder's name say what it does, and avoids confusing it with the dashboard. The notebook has uncommitted edits. `git mv` keeps them, so do not discard or reset anything.

The modules keep using sibling imports (`import load`). These work because the pipeline is run as a script: `uv run python src/etl/main.py`.

---

## 2. `src/etl/config.py`: one place that loads settings

Problems now:
- It is never imported, because the import in `ElectricityData.py` is commented out.
- `os.environ[...] = api_key` raises `TypeError` when the key is missing.
- It builds `DB_URL` from `APP_DB_USER`, `APP_DB_PASSWORD` and other variables that don't exist. The real setting is `APP_DB_URL` in `.env.db`.
- `load.py` and the notebook load `.env.db` with paths relative to the current working directory. These paths break depending on where you run from.

Replace the file with:

```python
"""Load settings for the pipeline. Import this before importing openelectricity."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]  # project root
load_dotenv(ROOT / ".env")     # OPENELECTRICITY_API_KEY only (see PLAN.md warning)
load_dotenv(ROOT / ".env.db")  # APP_DB_URL


def _require(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is not set. Add it to .env or .env.db in {ROOT}")
    return value


OPENELECTRICITY_API_KEY = _require("OPENELECTRICITY_API_KEY")
DB_URL = _require("APP_DB_URL")
```

`openelectricity` reads `OPENELECTRICITY_API_KEY` from the environment when the package is imported. The `OPEN_ELECTRICITY_API_KEY` alias was never used, so drop it.

---

## 3. `src/etl/ElectricityData.py`

1. Put `import config  # noqa: F401  (loads the API key before openelectricity is imported)` as the **first** import, before `from openelectricity ...`.
2. In the `except` branch, return an empty DataFrame instead of falling through to `None`: `return pd.DataFrame(columns=["timestamp", "price", "demand"])`. At the moment `main.py` crashes in `pd.merge(None, ...)` whenever one API call fails.
3. Change the `__main__` block to `getMarketPrices("VIC1")`. It currently calls the function without the required `region`.
4. Rewrite the comment on the `- timedelta(hours=10)` line.
   - Cause: `openelectricity` (`models/timeseries.py`, `_create_network_date`) strips the timezone from the timestamp and then adds the network offset (+10:00) again. The timestamps come out 10 hours ahead, and subtracting 10 hours undoes that.
   - The intended result is a naive timestamp in **NEM market time (AEST, UTC+10 all year, no daylight saving)**. Say that in the comment.
   - **Check it:** run the module and compare the latest `timestamp` with the current time in `Australia/Brisbane`. The latest row should be within about 2 hours *before* that time. If it is about 10 hours off, or ahead of now, stop and report to the user rather than guessing.

---

## 4. `src/etl/WeatherData.py`: fix the timezone mismatch

**Bug:** weather is requested in `Australia/Sydney` time. Sydney uses daylight saving (UTC+11 in summer), but electricity timestamps are in NEM time (always UTC+10). From October to April the inner join therefore matches each price with the temperature from the wrong hour. The same Sydney zone is also used for every region.

Fix: request every region's weather in `Australia/Brisbane`, which is UTC+10 all year and identical to NEM time.

```python
from zoneinfo import ZoneInfo

NEM_TZ = "Australia/Brisbane"  # UTC+10 all year = NEM market time

# inside get_temps:
now = datetime.now(ZoneInfo(NEM_TZ)).replace(tzinfo=None)
start_time = now - timedelta(hours=24)
end_time = now - timedelta(hours=1)
...
"timezone": NEM_TZ,
```

Also:
- Remove the debug `print(start_time, end_time)`.
- Fix the `__main__` block, which also misses its argument: `get_temps({"latitude": -37.8136, "longitude": 144.9631})`.

---

## 5. `src/etl/main.py`

Problems: all the code runs when the module is imported, there is a leftover `print("reached")` debug line, a failure in one region crashes the whole run, and the DataFrame is rebuilt by repeated `concat` onto an empty frame.

Rewrite to:

```python
import config  # noqa: F401  (must be imported first)

import pandas as pd

import ElectricityData
import load
import WeatherData

# Capital-city coordinates for each NEM region (used for temperature)
REGIONS = {
    "VIC1": {"latitude": -37.8136, "longitude": 144.9631},
    "NSW1": {"latitude": -33.8688, "longitude": 151.2093},
    "QLD1": {"latitude": -27.4698, "longitude": 153.0251},
    "SA1":  {"latitude": -34.9285, "longitude": 138.6007},
    "TAS1": {"latitude": -42.8821, "longitude": 147.3272},
}
COLUMNS = ["timestamp", "region", "price", "demand", "temperature"]


def build_dataset() -> pd.DataFrame:
    frames = []
    for region, coords in REGIONS.items():
        electricity = ElectricityData.getMarketPrices(region)
        weather = WeatherData.get_temps(coords)
        if electricity.empty or weather.empty:
            print(f"Skipping {region}: no electricity or weather data returned")
            continue
        merged = electricity.merge(weather, on="timestamp", how="inner")
        if merged.empty:
            print(f"Skipping {region}: no matching timestamps (check timezones)")
            continue
        merged["region"] = region
        frames.append(merged[COLUMNS])
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)


def main() -> None:
    df = build_dataset()
    print(df)
    load.load_data(df)


if __name__ == "__main__":
    main()
```

---

## 6. `src/etl/load.py`

Problems:
- `load_dotenv(".env.db")` only works when run from the project root.
- The `__main__` block **prints the DB URL, which includes the password**.
- `to_sql` runs on a separate connection from the upsert.
- The temp table is left behind if the upsert fails.
- An empty DataFrame still goes through the whole load.
- The engine is never disposed.

Rewrite to:

```python
"""Upsert a DataFrame into the electricity_prices table.

The DataFrame must have the columns: timestamp, region, demand, price, temperature.
The table's primary key is (timestamp, region), so re-running updates existing rows.
"""
from sqlalchemy import create_engine, text

import config

UPSERT = text("""
    INSERT INTO electricity_prices (timestamp, region, demand, price, temperature)
    SELECT timestamp, region, demand, price, temperature FROM temp_electricity_prices
    ON DUPLICATE KEY UPDATE
        demand = VALUES(demand),
        price = VALUES(price),
        temperature = VALUES(temperature)
""")


def load_data(df) -> None:
    if df.empty:
        print("No rows to load.")
        return
    engine = create_engine(config.DB_URL)
    try:
        with engine.begin() as conn:
            df.to_sql("temp_electricity_prices", con=conn, if_exists="replace", index=False)
            try:
                conn.execute(UPSERT)
            finally:
                conn.execute(text("DROP TABLE IF EXISTS temp_electricity_prices"))
    finally:
        engine.dispose()
    print(f"✅ Upserted {len(df)} rows into electricity_prices.")
```

Delete the old `__main__` block. Keep the `VALUES()` syntax: MySQL 8.0.20+ only gives a deprecation warning, and the newer syntax is awkward with `INSERT ... SELECT`.

---

## 7. `sql/schema.sql`

The repo doesn't record how the table was created. Don't invent a definition. Get the real one and save it:

```bash
uv run python -c "
import sys; sys.path.insert(0, 'src/etl')
import config
from sqlalchemy import create_engine, text
e = create_engine(config.DB_URL)
with e.connect() as c:
    print(c.execute(text('SHOW CREATE TABLE electricity_prices')).fetchone()[1])
"
```

Write the output to `sql/schema.sql` as `CREATE TABLE IF NOT EXISTS ...;`, with a one-line comment above it. Check that the primary key is `(timestamp, region)`. If it isn't, the upsert creates duplicates; tell the user instead of changing the table.

---

## 8. `notebooks/analysis.ipynb`

Use the notebook edit tool. Keep existing outputs and the user's markdown commentary, except for the fixes below.

1. **Load cell:**
   - Remove `print(url)`, which leaks the password.
   - The notebook moved, so fix the env path and use `read_sql`:
   ```python
   from pathlib import Path
   ROOT = Path.cwd().parent  # the notebook runs from notebooks/
   load_dotenv(ROOT / ".env.db")
   engine = create_engine(os.environ["APP_DB_URL"])
   df = pd.read_sql("SELECT * FROM electricity_prices ORDER BY timestamp", engine, parse_dates=["timestamp"])
   df[["price", "demand", "temperature"]] = df[["price", "demand", "temperature"]].astype(float)
   df.head()
   ```
2. **Split cell:**
   - Use `dfs = {region: g.copy() for region, g in df.groupby("region")}`. Without `.copy()`, later assignments write into slices of `df`.
   - Remove the five `pd.to_datetime` lines in the next cell and the `astype(float)` lines in the variance cell; the load cell now does that work.
3. **Mosaic plot cell:** delete `plt.tight_layout()`. It conflicts with `constrained_layout=True`, which the figure already uses.
4. **Heading:** rename "LSTM Prediction Model for Temperature" to "LSTM Prediction Model for Price". The text under it is about price.
5. Run the cells you changed to confirm they work, if the DB is reachable.

---

## 9. `dashboard/app.py`: Streamlit dashboard

Run with `uv run streamlit run dashboard/app.py`.

**Data loading**
- `ROOT = Path(__file__).resolve().parents[1]`, then `load_dotenv(ROOT / ".env.db")`.
- Read the whole `electricity_prices` table in a function decorated with `@st.cache_data(ttl=600)`. Use `pd.read_sql(..., parse_dates=["timestamp"])`, cast `price`, `demand` and `temperature` to float, and dispose of the engine.
- The table is small (5 regions × 24 rows a day), so load everything and filter in pandas.
- If the table is empty or unreachable, show `st.info` / `st.error` with "Run `uv run python src/etl/main.py` to collect data". Never show the URL.

**Constants**
- Region names: `{"NSW1": "New South Wales", "VIC1": "Victoria", "QLD1": "Queensland", "SA1": "South Australia", "TAS1": "Tasmania"}`.
- Fixed region colours, the same as the notebook's: VIC blue, NSW red, SA green, QLD purple, TAS orange. Use these in every chart.
- Units: price in $/MWh, demand in MW, temperature in °C. Timestamps are AEST (NEM time). Say so in a caption under the title.

**Layout** (`st.set_page_config(layout="wide", page_title="NEM Electricity Prices")`)
- **Sidebar:**
  - Region multiselect (default: all).
  - Date range picker, limited to the data's minimum and maximum (default: the last 7 days of data).
  - A "Cap price axis at 99th percentile" checkbox, ticked by default. NEM prices spike to thousands of $/MWh and flatten everything else; they can also be negative, so don't use a log scale.
- **KPI row:** one `st.metric` per selected region showing the latest price, with the change from the previous hour as delta. Underneath, the range average and maximum price.
- **Tabs:**
  1. **Prices:** Plotly line chart of price over time, one line per region. Below it, a demand line chart with the same x-axis range.
  2. **Price vs temperature:** scatter plot, x = temperature and y = price, coloured by region. Next to it, a small table of the Pearson correlation between price and temperature for each region. This tests the notebook's claim that hot days cause spikes.
  3. **Daily pattern:** heatmap of average price by hour of day (0–23) × region, and a line chart of average demand by hour of day.
  4. **Data:** the filtered table and an `st.download_button` for CSV.

**Check it**
```bash
uv run python -c "
from streamlit.testing.v1 import AppTest
at = AppTest.from_file('dashboard/app.py', default_timeout=60).run()
assert not at.exception, at.exception
print('dashboard OK')
"
```

---

## 10. README and pyproject

- `pyproject.toml`: set `description = "ETL pipeline and dashboard for NEM electricity prices, demand and temperature"`.
- `README.md`: keep the title and add short sections:
  - What it does (one paragraph).
  - Setup: `uv sync`. `.env` holds `OPENELECTRICITY_API_KEY` only; `.env.db` holds `APP_DB_URL`. Create the table from `sql/schema.sql`.
  - Run the pipeline: `uv run python src/etl/main.py`. It fetches the last 24 hours and is safe to re-run, so run it daily to build history.
  - Dashboard: `uv run streamlit run dashboard/app.py`.
  - Notebook: `notebooks/analysis.ipynb`.

---

## 11. Final checks

1. `uv run python src/etl/WeatherData.py` and `uv run python src/etl/ElectricityData.py` each print a DataFrame. Check the timestamp alignment as in step 3.
2. `uv run python src/etl/main.py` prints about 23 rows per region and the ✅ line. Run it a second time: the row count in the DB should not grow, which confirms the upsert works.
3. Run the dashboard check in step 9.
4. `git status`: confirm the moves appear as renames and that no `.env` file is staged.
5. Report to the user what changed, anything that didn't check out (especially the timezone check and the primary key), and do not commit.

"""Streamlit dashboard for NEM electricity prices, demand and temperature.

Run with:  uv run streamlit run dashboard/app.py
"""
import os
from datetime import timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env.db")

REGION_NAMES = {
    "NSW1": "New South Wales",
    "VIC1": "Victoria",
    "QLD1": "Queensland",
    "SA1": "South Australia",
    "TAS1": "Tasmania",
}
# Same hues as the analysis notebook
REGION_COLOURS = {
    "VIC1": "#1f77b4",  # blue
    "NSW1": "#d62728",  # red
    "SA1": "#2ca02c",   # green
    "QLD1": "#9467bd",  # purple
    "TAS1": "#ff7f0e",  # orange
}
NUMERIC = ["price", "demand", "temperature"]

st.set_page_config(layout="wide", page_title="NEM Electricity Prices")


@st.cache_data(ttl=600, show_spinner="Loading data from MySQL...")
def load_table() -> pd.DataFrame:
    url = os.getenv("APP_DB_URL")
    if not url:
        raise RuntimeError("APP_DB_URL is not set in .env.db")
    engine = create_engine(url)
    try:
        df = pd.read_sql(
            "SELECT * FROM electricity_prices ORDER BY timestamp",
            engine,
            parse_dates=["timestamp"],
        )
    finally:
        engine.dispose()
    df[NUMERIC] = df[NUMERIC].astype(float)
    return df


def style(fig, height=420):
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=30, b=10),
        legend_title_text="",
        hovermode="x unified",
    )
    return fig


st.title("NEM electricity prices")
st.caption(
    "Hourly wholesale price, demand and temperature for each National Electricity Market region. "
    "Timestamps are NEM market time (AEST, UTC+10, no daylight saving). "
    "Price is in $/MWh and temperature in °C. Demand is shown as stored in the database."
)

try:
    data = load_table()
except Exception as exc:  # never show the connection URL
    st.error(f"Could not load data from the database ({type(exc).__name__}). Check APP_DB_URL in .env.db.")
    st.stop()

if data.empty:
    st.info("The electricity_prices table is empty. Run `uv run python src/etl/main.py` to collect data.")
    st.stop()

# ---------------------------------------------------------------- sidebar
all_regions = [r for r in REGION_NAMES if r in set(data["region"])]
with st.sidebar:
    st.header("Filters")
    regions = st.multiselect(
        "Regions",
        options=all_regions,
        default=all_regions,
        format_func=lambda r: f"{REGION_NAMES[r]} ({r})",
    )
    min_day = data["timestamp"].min().date()
    max_day = data["timestamp"].max().date()
    picked = st.date_input(
        "Date range",
        value=(max(min_day, max_day - timedelta(days=6)), max_day),
        min_value=min_day,
        max_value=max_day,
    )
    cap_axis = st.checkbox(
        "Cap price axis at 99th percentile",
        value=True,
        help="Prices spike to thousands of $/MWh, which flattens everything else. "
        "This only changes the chart's axis; the data is not removed.",
    )
    st.caption(f"Data from {min_day} to {max_day}")
    if st.button("Reload data"):
        st.cache_data.clear()
        st.rerun()

if not regions:
    st.warning("Select at least one region.")
    st.stop()

if isinstance(picked, tuple) and len(picked) == 2:
    start_day, end_day = picked
elif isinstance(picked, tuple) and len(picked) == 1:
    start_day = end_day = picked[0]
else:
    start_day = end_day = picked

mask = (
    data["region"].isin(regions)
    & (data["timestamp"].dt.date >= start_day)
    & (data["timestamp"].dt.date <= end_day)
)
df = data[mask].copy()
if df.empty:
    st.warning("No data for that selection.")
    st.stop()

# ---------------------------------------------------------------- KPI row
st.subheader("Latest price")
cols = st.columns(len(regions))
for col, region in zip(cols, regions):
    sub = df[df["region"] == region].sort_values("timestamp")
    if sub.empty:
        col.metric(REGION_NAMES[region], "n/a")
        continue
    latest = sub["price"].iloc[-1]
    delta = latest - sub["price"].iloc[-2] if len(sub) > 1 else None
    col.metric(
        REGION_NAMES[region],
        f"${latest:,.2f}",
        delta=f"{delta:+,.2f}" if delta is not None else None,
        delta_color="inverse",  # a price rise is bad news for consumers
    )
    col.caption(f"Avg ${sub['price'].mean():,.2f} · Max ${sub['price'].max():,.2f}")

# ---------------------------------------------------------------- tabs
tab_prices, tab_temp, tab_daily, tab_data = st.tabs(
    ["Prices", "Price vs temperature", "Daily pattern", "Data"]
)

colour_map = {r: REGION_COLOURS[r] for r in regions}

with tab_prices:
    fig = px.line(
        df, x="timestamp", y="price", color="region",
        color_discrete_map=colour_map,
        labels={"price": "Price ($/MWh)", "timestamp": "", "region": ""},
    )
    if cap_axis:
        fig.update_yaxes(range=[df["price"].min(), df["price"].quantile(0.99)])
    st.plotly_chart(style(fig), width="stretch")

    st.markdown("**Demand**")
    fig = px.line(
        df, x="timestamp", y="demand", color="region",
        color_discrete_map=colour_map,
        labels={"demand": "Demand", "timestamp": "", "region": ""},
    )
    st.plotly_chart(style(fig, height=320), width="stretch")

with tab_temp:
    left, right = st.columns([3, 2])
    with left:
        plot_df = df
        if cap_axis:
            plot_df = df[df["price"] <= df["price"].quantile(0.99)]
        fig = px.scatter(
            plot_df, x="temperature", y="price", color="region",
            color_discrete_map=colour_map, opacity=0.6,
            labels={"temperature": "Temperature (°C)", "price": "Price ($/MWh)", "region": ""},
        )
        st.plotly_chart(style(fig, height=460).update_layout(hovermode="closest"), width="stretch")
    with right:
        st.markdown("**Correlation between price and temperature**")
        corr = (
            df.groupby("region")[["price", "temperature"]]
            .apply(lambda g: g["price"].corr(g["temperature"]))
            .rename("Pearson r")
            .round(3)
            .reset_index()
        )
        corr["Region"] = corr["region"].map(REGION_NAMES)
        st.dataframe(corr[["Region", "Pearson r"]], hide_index=True, width="stretch")
        st.caption(
            "Values near +1 mean higher prices go with higher temperatures; "
            "near 0 means no linear relationship. Uses the date range selected on the left, "
            "and prices are not capped."
        )

with tab_daily:
    df["hour"] = df["timestamp"].dt.hour
    left, right = st.columns(2)
    with left:
        st.markdown("**Average price by hour of day ($/MWh)**")
        pivot = df.pivot_table(index="region", columns="hour", values="price", aggfunc="mean")
        pivot.index = [REGION_NAMES[r] for r in pivot.index]
        fig = px.imshow(
            pivot, aspect="auto", color_continuous_scale="Blues",
            labels={"x": "Hour of day (AEST)", "y": "", "color": "$/MWh"},
        )
        st.plotly_chart(style(fig, height=340).update_layout(hovermode="closest"), width="stretch")
    with right:
        st.markdown("**Average demand by hour of day**")
        hourly = df.groupby(["hour", "region"], as_index=False)["demand"].mean()
        fig = px.line(
            hourly, x="hour", y="demand", color="region",
            color_discrete_map=colour_map,
            labels={"hour": "Hour of day (AEST)", "demand": "Demand", "region": ""},
        )
        st.plotly_chart(style(fig, height=340), width="stretch")

with tab_data:
    shown = df[["timestamp", "region", "price", "demand", "temperature"]].sort_values(
        ["timestamp", "region"], ascending=[False, True]
    )
    st.dataframe(shown, hide_index=True, width="stretch")
    st.download_button(
        "Download CSV",
        shown.to_csv(index=False).encode("utf-8"),
        file_name="electricity_prices.csv",
        mime="text/csv",
    )

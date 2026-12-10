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

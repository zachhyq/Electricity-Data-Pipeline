import requests
import pandas as pd
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

NEM_TZ = "Australia/Brisbane"  # UTC+10 all year = NEM market time

def get_temps(coords_dict):
    try:
        now = datetime.now(ZoneInfo(NEM_TZ)).replace(tzinfo=None)
        start_time = now - timedelta(hours=24)
        end_time = now - timedelta(hours=1)  # Get data up to the last full hour

        # Define the API endpoint and parameters
        url = "https://api.open-meteo.com/v1/forecast"
        params = {
            "latitude": coords_dict["latitude"],
            "longitude": coords_dict["longitude"],
            "hourly": "temperature_2m",
            "start_hour": start_time.strftime("%Y-%m-%dT%H:00"),
            "end_hour": end_time.strftime("%Y-%m-%dT%H:00"),
            "forecast_days": 0,
            "timezone": NEM_TZ
        }

        # Make the API request
        response = requests.get(url, params=params)
        response.raise_for_status()  # Check for HTTP errors

        # Parse the JSON response
        data = response.json()
        hourly_data = data.get("hourly", {})
        temperatures = hourly_data.get("temperature_2m", [])
        timestamps = hourly_data.get("time", [])

        # Create a DataFrame from the temperatures and timestamps
        df_temps = pd.DataFrame({
            "timestamp": pd.to_datetime(timestamps),
            "temperature": temperatures
        })


        return df_temps

    except requests.exceptions.RequestException as e:
        print(f"An error occurred while fetching temperature data: {e}")
        return pd.DataFrame()  # Return an empty DataFrame on error

if __name__ == "__main__":
    df_temps = get_temps({"latitude": -37.8136, "longitude": 144.9631})
    print(df_temps)

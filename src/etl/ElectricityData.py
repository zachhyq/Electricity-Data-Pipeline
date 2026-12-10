import config  # noqa: F401  (loads the API key before openelectricity is imported)

import pandas as pd
from openelectricity import OEClient
from openelectricity.types import MarketMetric
from datetime import datetime, timedelta


NETWORK = "NEM"

def getMarketPrices(region):

    try:
        with OEClient() as client:

            start_time = datetime.now() - timedelta(days=1) - timedelta(hours=1)

            #Requesting Price and Demand data for specified region in past 24 hours
            response = client.get_market(
                network_code = NETWORK,
                network_region = region,
                metrics = [MarketMetric.PRICE, MarketMetric.DEMAND],
                interval="1h",
                date_start=start_time
            )

            df = response.to_pandas()
            # openelectricity strips the timezone from each timestamp and then adds the
            # network offset (+10:00) again, so the values come out 10 hours ahead.
            # Subtracting 10 hours undoes that. The result is a naive timestamp in
            # NEM market time (AEST, UTC+10 all year, no daylight saving).
            df['interval'] = pd.to_datetime(df['interval']) - timedelta(hours=10)


            df = df.reset_index(drop=True)

            df_aligned = df.groupby('interval').first().reset_index()
            df_aligned.rename(columns={'interval': 'timestamp'}, inplace=True)

            return df_aligned

    except Exception as e:
        print(f"An error occurred: {e}")
        return pd.DataFrame(columns=["timestamp", "price", "demand"])

if __name__ == "__main__":
    df = getMarketPrices("VIC1")
    print(df)

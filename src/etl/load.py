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

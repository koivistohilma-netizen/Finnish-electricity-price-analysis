import os
import pandas as pd
import numpy as np

os.makedirs("processed_data", exist_ok=True)

# 1. LOAD & CLEAN FINGRID DATA (3-MIN -> HOURLY)
elec = pd.read_csv("ElectricityData.csv", sep=";")

# Rename
elec = elec.rename(columns={
    "startTime": "Timestamp_UTC",
    "Wind power production - real-time data": "Wind_MW",
    "Nuclear power production - real-time data": "Nuclear_MW",
    "Hydro power production - real-time data": "Hydro_MW",
    "Electricity production in Finland - real-time data": "Production_MW",
    "Electricity consumption in Finland - real-time data": "Consumption_MW",
})

# Parse UTC timestamps and drop endTime
elec["Timestamp_UTC"] = pd.to_datetime(elec["Timestamp_UTC"], utc=True)
elec = elec.drop(columns=["endTime"], errors="ignore")

# Ensure numeric types
metric_cols = ["Wind_MW", "Nuclear_MW", "Hydro_MW", "Production_MW", "Consumption_MW"]
for col in metric_cols:
    elec[col] = pd.to_numeric(elec[col], errors="coerce")

# Deduplicate, sort, and resample 3-min power (MW) -> 1-hour energy (MWh)
hourly_utc = (
    elec.set_index("Timestamp_UTC")
    .sort_index()
    .loc[lambda df: ~df.index.duplicated(keep="first")]
    .resample("1h")
    .mean()
)

# Bonus: Intra-hour wind volatility (std dev of 3-min readings within each hour)
wind_volatility = (
    elec.set_index("Timestamp_UTC")["Wind_MW"]
    .sort_index()
    .resample("1h")
    .std()
    .rename("Wind_Volatility_MW")
)
hourly_utc = hourly_utc.join(wind_volatility)

# Inspect where the 40 missing hours occurred
missing_hours = hourly_utc[hourly_utc["Production_MW"].isna()]
print(f"\nFound {len(missing_hours)} missing hours. Sample timestamps:")
print(missing_hours.index[:5])

# Interpolate short telemetry gaps (up to 3 consecutive hours)
power_cols = ["Wind_MW", "Nuclear_MW", "Hydro_MW", "Production_MW", "Consumption_MW"]
hourly_utc[power_cols] = hourly_utc[power_cols].interpolate(method="time", limit=3)
hourly_utc["Wind_Volatility_MW"] = hourly_utc["Wind_Volatility_MW"].fillna(0)

# Convert UTC index to Europe/Helsinki (notice 2023-12-31 22:01Z becomes 2024-01-01 00:00+02:00!)
hourly_fi = hourly_utc.copy()
hourly_fi.index = hourly_fi.index.tz_convert("Europe/Helsinki")

# Build clean columns
fact_hourly = hourly_fi.reset_index().rename(columns={"Timestamp_UTC": "Timestamp_Helsinki"})
fact_hourly["Date_Key"] = fact_hourly["Timestamp_Helsinki"].dt.strftime("%Y-%m-%d")
fact_hourly["Hour"] = fact_hourly["Timestamp_Helsinki"].dt.hour
fact_hourly["Timestamp_Helsinki"] = fact_hourly["Timestamp_Helsinki"].dt.strftime("%Y-%m-%d %H:%M:%S")

# Rename MW -> MWh (1-hour average MW == MWh)
fact_hourly = fact_hourly.rename(columns={
    "Wind_MW": "Wind_MWh",
    "Nuclear_MW": "Nuclear_MWh",
    "Hydro_MW": "Hydro_MWh",
    "Production_MW": "Production_MWh",
    "Consumption_MW": "Consumption_MWh",
})

# Feature Engineering: Grid Balance & Generation Mix
fact_hourly["Other_MWh"] = (
    fact_hourly["Production_MWh"]
    - (fact_hourly["Wind_MWh"] + fact_hourly["Nuclear_MWh"] + fact_hourly["Hydro_MWh"])
).clip(lower=0)

fact_hourly["Net_Import_MWh"] = fact_hourly["Consumption_MWh"] - fact_hourly["Production_MWh"]
fact_hourly["Wind_Share_Pct"] = (fact_hourly["Wind_MWh"] / fact_hourly["Production_MWh"]).round(4)
fact_hourly["Clean_Share_Pct"] = (
    (fact_hourly["Wind_MWh"] + fact_hourly["Nuclear_MWh"] + fact_hourly["Hydro_MWh"])
    / fact_hourly["Production_MWh"]
).round(4)

# Round numeric columns cleanly
num_cols = ["Wind_MWh", "Nuclear_MWh", "Hydro_MWh", "Other_MWh", "Production_MWh", "Consumption_MWh", "Net_Import_MWh", "Wind_Volatility_MW"]
fact_hourly[num_cols] = fact_hourly[num_cols].round(2)

# 2. LOAD & CLEAN DAILY SPOT PRICES
spot = pd.read_csv("SpotPrice.csv")
spot["day"] = pd.to_datetime(spot["day"])

# Filter SpotPrice.csv to match the exact date range of ElectricityData.csv
min_date = pd.to_datetime(fact_hourly["Date_Key"].min())
max_date = pd.to_datetime(fact_hourly["Date_Key"].max())
spot = spot[(spot["day"] >= min_date) & (spot["day"] <= max_date)].copy()

spot["Date_Key"] = spot["day"].dt.strftime("%Y-%m-%d")

# Note: Finnish electricity VAT changed from 24% to 25.5% on Sept 1, 2024 (and 10% Dec 2022–Apr 2023)
vat_rate = np.where(spot["day"] >= "2024-09-01", 1.255, 1.24)
spot["avg_snt_kwh_excl_vat"] = (spot["avg_snt_kwh_incl_vat"] / vat_rate).round(3)
spot["avg_eur_mwh_excl_vat"] = (spot["avg_snt_kwh_excl_vat"] * 10).round(2)
spot["daily_spread_snt_kwh"] = (spot["max_snt_kwh"] - spot["min_snt_kwh"]).round(3)

# Price Regime buckets (based on snt/kWh incl. VAT)
spot["Price_Regime"] = pd.cut(
    spot["avg_snt_kwh_incl_vat"],
    bins=[-np.inf, 0, 5, 10, 20, np.inf],
    labels=["Negative (<0 snt)", "Cheap (0–5 snt)", "Normal (5–10 snt)", "High (10–20 snt)", "Spike (>20 snt)"]
)

fact_spot = spot[[
    "Date_Key", "avg_snt_kwh_incl_vat", "avg_snt_kwh_excl_vat",
    "avg_eur_mwh_excl_vat", "min_snt_kwh", "max_snt_kwh",
    "daily_spread_snt_kwh", "hours_covered", "Price_Regime"
]]

# 3. BUILD CALENDAR TABLE
cal_dates = pd.date_range(start=min_date, end=max_date, freq="D")
dim_calendar = pd.DataFrame({"Date": cal_dates})
dim_calendar["Date_Key"] = dim_calendar["Date"].dt.strftime("%Y-%m-%d")
dim_calendar["Year"] = dim_calendar["Date"].dt.year
dim_calendar["Month"] = dim_calendar["Date"].dt.month
dim_calendar["Month_Name"] = dim_calendar["Date"].dt.strftime("%b")
dim_calendar["Year_Month"] = dim_calendar["Date"].dt.strftime("%Y-%m")
dim_calendar["Quarter"] = "Q" + dim_calendar["Date"].dt.quarter.astype(str)
dim_calendar["Week_Number"] = dim_calendar["Date"].dt.isocalendar().week.astype(int)
dim_calendar["Day_of_Week"] = dim_calendar["Date"].dt.strftime("%a")
dim_calendar["Is_Weekend"] = np.where(dim_calendar["Date"].dt.day_of_week >= 5, "Weekend", "Weekday")
season_map = {12: "Winter", 1: "Winter", 2: "Winter",
              3: "Spring", 4: "Spring", 5: "Spring",
              6: "Summer", 7: "Summer", 8: "Summer",
              9: "Autumn", 10: "Autumn", 11: "Autumn"}
dim_calendar["Season"] = dim_calendar["Month"].map(season_map)

# 4. EXPORT & DATA QUALITY SUMMARY
fact_hourly.to_csv("processed_data/fact_energy_hourly.csv", index=False)
fact_spot.to_csv("processed_data/fact_spot_daily.csv", index=False)
dim_calendar.drop(columns=["Date"]).to_csv("processed_data/dim_calendar.csv", index=False)

print(f"Exported fact_energy_hourly.csv: {len(fact_hourly):,} hourly rows ({min_date.date()} to {max_date.date()})")
print(f"Exported fact_spot_daily.csv:    {len(fact_spot):,} daily rows")
print(f"Exported dim_calendar.csv:       {len(dim_calendar):,} calendar days")
print("\nMissing values check (Hourly):")
print(fact_hourly[num_cols].isna().sum())
# Finnish electricity price analysis
This project has a Python pipeline to clean and transform raw Fingrid and Nord Pool electricity spot price data and then models the data in Power BI to analyze how Finland's electricity generation mix and volatility impacts Nord Pool spot prices between 2024 and 2026.

## Problem and objective
Finland's power grid has rapidly transitioned toward renewable and clean energy, creating sharp price fluctuations depending on weather and generation mix. This project transforms raw, high-frequency grid telemetry and daily spot price records into a star-schema data model and interactive Power BI dashboard to answer: 
1. How self-sufficient and clean is Finland's electricity generation across seasons?
2. How strongly does wind power share drive daily electricity spot prices?
3. How often do extreme price regimes (negative prices vs. >20 snt/kWh spikes) occur?

## Approach and methods
- *AI*: Built this project with AI coding assistants (Gemini and Claude) to speed up writing the Python pipeline and the data model. I defined the research questions, chose the data sources and the wind share and price regime thresholds, and validated the results by spot-checking sample days against the Fingrid and Nord Pool source data.
- *Python*: Automated ETL pipeline to clean raw telemetry, handle missing intervals, convert time zones, engineer domain features, and export a dimensional star schema. For data modeling, star schema separating hourly energy telemetry (fact_energy_hourly), daily spot prices (fact_spot_daily), and calendar attributes (dim_calendar).
- *Power BI*: Two-page interactive executive report featuring KPI cards, seasonal slicers, time-series combo charts, scatter correlation plots, and hourly generation profiles.

## Data pipeline and handling features
- *Granularity & Timezone Alignment*: Resampled 3-minute Fingrid real-time power readings (MW) into hourly energy totals (MWh), deduplicated timestamps, interpolated short telemetry gaps (up to 3 hours), and converted UTC timestamps to Europe/Helsinki.
- *Grid & Volatility Metrics*: Engineered intra-hour wind volatility (standard deviation of 3-minute wind readings), net imports (Consumption - Production), wind generation share (%), and clean energy share (%).
- *Finnish VAT & Price Normalization*: Adjusted historical spot prices (snt/kWh) to account for Finland's VAT increase from 24% to 25.5% on September 1, 2024, calculated daily price spreads, and categorized days into five Price_Regime buckets.

## Findings and insights 
- Grid Performance: Across 246.38 TWh of total consumption, Finland achieved 94.4% self-sufficiency and 81.1% clean generation, with an overall average spot price of 6.04 snt/kWh.
- Generation Mix: Nuclear led production at 38.58%, followed by Wind (26.37%), Other (18.9%), and Hydro (16.16%).
- Seasonal Pricing: Winter demand spikes drive sharp price surges (such as early 2024 and February–March 2026), while summer months consistently see low consumption and depressed spot prices.
- The "Wind Discount" Effect: On high-wind days (Wind > 30% of generation), the average spot price drops to 2.63 snt/kWh. On low-wind days (Wind < 15%), the average price nearly quadruples to 10.29 snt/kWh.
- Negative & Cheap Price Regimes: Cheap prices (0–5 snt/kWh) represent the most common daily regime across all three years, alongside 200 negative-price days driven by high renewable output and low demand.
- Hourly Generation Profiles: Nuclear acts as a steady baseload (~3.75M MWh cumulative across the period), while Hydro ramps up during morning and evening peak demand hours to balance wind fluctuations.

## Power BI dashboards
### Executive overview
![Executive Overview](Electricity_project_overview.png)
### Wind and price dynamics
![Wind and Price Dynamics](Electricity_project_wind_and_price_dynamics.png)

# Dataset inspection — OPSD 2020-10-06

Inspected the actual [hourly single-index CSV](https://data.open-power-system-data.org/time_series/2020-10-06/time_series_60min_singleindex.csv) and [data package metadata](https://data.open-power-system-data.org/time_series/2020-10-06/datapackage.json) before modeling. CSV: 130,339,665 bytes; SHA-256 `6a7f2bc571314cbf9c321cc03437691cd4be95c3a6f075e60ff99e8035c704c8`. 300 columns, 50,401 rows, 50,401 unique UTC instants. Every consecutive interval is 3,600 seconds, from 2014-12-31 23:00 through 2020-09-30 23:00 UTC. `utc_timestamp` is ISO 8601 UTC; `cet_cest_timestamp` includes the local offset but is not used as a key. Numeric fields are decimal text (up to 4 fractional digits in the inspected file); empty cells are missing, not zero.

| Exact column | Meaning | Whole file blanks | 2019 UTC blanks | 2019 range |
|---|---|---:|---:|---|
| `DE_load_actual_entsoe_transparency` | Germany actual load, MW | 1 | 0 | 33,295–76,311 |
| `DE_solar_generation_actual` | Germany actual solar, MW | 104 | 0 | 0–30,028 |
| `DE_wind_onshore_generation_actual` | Germany actual onshore wind, MW | 73 | 0 | 270–40,225 |
| `DE_LU_price_day_ahead` | Germany–Luxembourg day-ahead bidding-zone price, EUR/MWh | 32,861 | 2 | −90.01–121.46 |

No `DE_price_day_ahead` field exists in this release. OPSD metadata labels the price unit `EUR` and describes a day-ahead spot price; the ENTSO-E market series is quoted per MWh. Do not attribute the price to Germany alone or map any country-level metrics to individual plants.

Default scope: `[2019-01-01T00:00Z, 2020-01-01T00:00Z)` (8,760 country observations, 8,758 price observations). This includes a full seasonal cycle while keeping the database small. A blank power metric is stored as NULL if another metric exists at that hour; completely empty power observations and empty prices are not inserted. Missing prices are excluded from the arithmetic mean, not imputed. See `scripts/inspect_opsd.py` to reproduce the inspection. Attribution: Open Power System Data, Time Series, version 2020-10-06; underlying ENTSO-E Transparency Platform data. The project does not redistribute the CSV.

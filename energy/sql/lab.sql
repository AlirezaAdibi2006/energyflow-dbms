-- EnergyFlow PostgreSQL lab. Run with psql -v ON_ERROR_STOP=1 -f energy/sql/lab.sql
BEGIN;
-- lab: load_peaks
SELECT hour, load_mw FROM ef_history
WHERE country_id = (SELECT id FROM ef_country WHERE code = 'DE') AND load_mw >= 70000
ORDER BY load_mw DESC, hour LIMIT 12;

-- lab: negative_prices
SELECT p.hour, p.eur_mwh FROM ef_opsd_price p JOIN ef_zone z ON z.id = p.zone_id
WHERE z.code = 'DE_LU' AND p.eur_mwh < 0 ORDER BY p.eur_mwh, p.hour LIMIT 12;

-- lab: daily_solar
SELECT (h.hour AT TIME ZONE 'UTC')::date AS day, SUM(h.solar_mw) AS solar_mwh
FROM ef_history h JOIN ef_country c ON c.id = h.country_id
WHERE c.code = 'DE' AND h.hour >= TIMESTAMPTZ '2019-06-01 00:00+00' AND h.hour < TIMESTAMPTZ '2019-07-01 00:00+00'
GROUP BY day ORDER BY day;

-- lab: high_wind_months
SELECT date_trunc('month', h.hour AT TIME ZONE 'UTC')::date AS month, SUM(h.wind_mw) AS wind_mwh
FROM ef_history h JOIN ef_country c ON c.id = h.country_id WHERE c.code = 'DE'
GROUP BY month HAVING SUM(h.wind_mw) >= 5000000 ORDER BY month LIMIT 36;

-- lab: plant_directory
SELECT p.code AS plant_code, p.name, c.code AS country_code, s.code AS source_code, p.capacity_mw
FROM ef_plant p INNER JOIN ef_country c ON c.id = p.country_id
INNER JOIN ef_source s ON s.id = p.source_id ORDER BY p.code LIMIT 30;

-- lab: source_inventory
SELECT s.code AS source_code, COUNT(p.id) AS plants, COALESCE(SUM(p.capacity_mw), 0) AS capacity_mw
FROM ef_source s LEFT JOIN ef_plant p ON p.source_id = s.id GROUP BY s.code ORDER BY s.code;

-- lab: plant_readings
SELECT g.hour, p.code AS plant_code, c.code AS country_code, s.code AS source_code, g.mwh
FROM ef_generation g JOIN ef_plant p ON p.id = g.plant_id
JOIN ef_country c ON c.id = p.country_id JOIN ef_source s ON s.id = p.source_id
ORDER BY g.hour DESC, g.id DESC LIMIT 30;

-- lab: idle_plants
SELECT p.code AS plant_code, p.name FROM ef_plant p
WHERE NOT EXISTS (SELECT 1 FROM ef_generation g WHERE g.plant_id = p.id) ORDER BY p.code LIMIT 30;

-- lab: price_summary
SELECT MIN(p.eur_mwh) AS min_price, MAX(p.eur_mwh) AS max_price, AVG(p.eur_mwh) AS avg_price, COUNT(*) AS price_hours
FROM ef_opsd_price p JOIN ef_zone z ON z.id = p.zone_id WHERE z.code = 'DE_LU';

-- lab: price_gaps
WITH hours AS (
    SELECT generate_series(TIMESTAMPTZ '2019-01-01 00:00+00', TIMESTAMPTZ '2019-12-31 23:00+00', INTERVAL '1 hour') AS hour
)
SELECT h.hour FROM hours h LEFT JOIN ef_opsd_price p
ON p.hour = h.hour AND p.zone_id = (SELECT id FROM ef_zone WHERE code = 'DE_LU')
WHERE p.id IS NULL ORDER BY h.hour LIMIT 30;

-- lab: monthly_change
WITH monthly AS (
    SELECT date_trunc('month', h.hour AT TIME ZONE 'UTC')::date AS month, SUM(h.load_mw) AS load_mwh
    FROM ef_history h JOIN ef_country c ON c.id = h.country_id WHERE c.code = 'DE'
    GROUP BY month
)
SELECT month, load_mwh, load_mwh - LAG(load_mwh) OVER (ORDER BY month) AS change_mwh
FROM monthly ORDER BY month LIMIT 36;

-- lab: renewable_share
SELECT date_trunc('year', h.hour AT TIME ZONE 'UTC')::date AS year,
       100 * SUM(h.solar_mw + h.wind_mw) / NULLIF(SUM(h.load_mw), 0) AS renewable_pct,
       COUNT(*) AS matched_hours
FROM ef_history h JOIN ef_country c ON c.id = h.country_id
WHERE c.code = 'DE' AND h.load_mw IS NOT NULL AND h.solar_mw IS NOT NULL AND h.wind_mw IS NOT NULL
GROUP BY year ORDER BY year;

-- lab: setup
CREATE TEMP TABLE lab_plant (LIKE ef_plant INCLUDING ALL) ON COMMIT DROP;
INSERT INTO pg_temp.lab_plant (code, name, country_id, source_id, capacity_mw)
SELECT v.code, v.name, c.id, s.id, 10
FROM (VALUES ('LAB-UPDATE', 'Synthetic update fixture'), ('LAB-DELETE', 'Synthetic delete fixture')) AS v(code, name)
CROSS JOIN ef_country c CROSS JOIN ef_source s WHERE c.code = 'DE' AND s.code = 'SOLAR';

-- lab: update_capacity
UPDATE pg_temp.lab_plant SET capacity_mw = 12.5 WHERE code = 'LAB-UPDATE'
RETURNING code AS plant_code, capacity_mw;

-- lab: delete_fixture
DELETE FROM pg_temp.lab_plant WHERE code = 'LAB-DELETE' RETURNING code AS plant_code, name;
-- lab: finish
ROLLBACK;

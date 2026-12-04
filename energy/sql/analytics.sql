WITH settings AS (
    SELECT %s::text AS grain, %s::timestamptz AS from_hour, %s::timestamptz AS to_hour
), energy AS (
    SELECT date_trunc(s.grain, h.hour AT TIME ZONE 'UTC')::date AS period,
           load_mw, solar_mw, wind_mw,
           CASE WHEN load_mw IS NOT NULL AND solar_mw IS NOT NULL AND wind_mw IS NOT NULL
                THEN load_mw END AS matched_load,
           CASE WHEN load_mw IS NOT NULL THEN solar_mw + wind_mw END AS matched_generation
    FROM ef_history h JOIN ef_country c ON c.id = h.country_id CROSS JOIN settings s
    WHERE c.code = 'DE' AND (s.from_hour IS NULL OR h.hour >= s.from_hour)
      AND (s.to_hour IS NULL OR h.hour < s.to_hour)
), prices AS (
    SELECT date_trunc(s.grain, p.hour AT TIME ZONE 'UTC')::date AS period, eur_mwh
    FROM ef_opsd_price p JOIN ef_zone z ON z.id = p.zone_id CROSS JOIN settings s
    WHERE z.code = 'DE_LU' AND (s.from_hour IS NULL OR p.hour >= s.from_hour)
      AND (s.to_hour IS NULL OR p.hour < s.to_hour)
), e AS (
    SELECT period, SUM(load_mw) / 1000 AS load_gwh, SUM(solar_mw) / 1000 AS solar_gwh,
           SUM(wind_mw) / 1000 AS wind_gwh,
           100 * SUM(matched_generation) / NULLIF(SUM(matched_load), 0) AS renewable_pct,
           COUNT(load_mw) AS load_hours, COUNT(solar_mw) AS solar_hours,
           COUNT(wind_mw) AS wind_hours, COUNT(matched_load) AS matched_hours
    FROM energy GROUP BY GROUPING SETS ((), (period))
), p AS (
    SELECT period, AVG(eur_mwh) AS avg_price, COUNT(*) AS price_hours
    FROM prices GROUP BY GROUPING SETS ((), (period))
)
SELECT COALESCE(e.period, p.period) AS period, load_gwh, solar_gwh, wind_gwh,
       renewable_pct, avg_price, COALESCE(load_hours, 0) AS load_hours,
       COALESCE(solar_hours, 0) AS solar_hours, COALESCE(wind_hours, 0) AS wind_hours,
       COALESCE(matched_hours, 0) AS matched_hours, COALESCE(price_hours, 0) AS price_hours,
       CASE WHEN COALESCE(e.period, p.period) IS NULL THEN (SELECT COUNT(*) FROM ef_plant) END AS plants
FROM e FULL OUTER JOIN p ON e.period = p.period
WHERE COALESCE(e.period, p.period) IS NOT NULL
UNION ALL
SELECT NULL, e.load_gwh, e.solar_gwh, e.wind_gwh, e.renewable_pct, p.avg_price,
       e.load_hours, e.solar_hours, e.wind_hours, e.matched_hours, p.price_hours,
       (SELECT COUNT(*) FROM ef_plant)
FROM e CROSS JOIN p WHERE e.period IS NULL AND p.period IS NULL
ORDER BY period NULLS FIRST;

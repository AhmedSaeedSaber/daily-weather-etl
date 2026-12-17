-- Monthly heating degree days (HDD) per city.
-- HDD for a day = max(0, 15 - mean temperature); the monthly figure is the sum of the daily values.
-- 15 C is the common base temperature for German heating demand; it is a convention, not a measurement.

SELECT
    city_key,
    substr(obs_date, 1, 7)                                AS month,
    count(*)                                              AS days,
    round(avg(temp_mean_c), 2)                            AS avg_mean_temp_c,
    round(sum(CASE WHEN temp_mean_c < 15 THEN 15 - temp_mean_c ELSE 0 END), 1) AS hdd
FROM fact_daily_weather
GROUP BY city_key, substr(obs_date, 1, 7)
ORDER BY month, city_key;

-- 02_kpi_on_time.sql
-- Independent SQL calculation of On-Time Payment % by Segment and Month (Jan-Jun 2026)

SELECT
    segment,
    due_month,
    COUNT(*) AS total_invoices_due,
    SUM(is_on_time) AS paid_on_time_count,
    ROUND(100.0 * SUM(is_on_time) / COUNT(*), 2) AS on_time_pct,
    ROUND(SUM(amount_usd), 2) AS total_due_usd,
    ROUND(SUM(CASE WHEN is_on_time = 1 THEN amount_usd ELSE 0.0 END), 2) AS on_time_usd,
    ROUND(100.0 * SUM(CASE WHEN is_on_time = 1 THEN amount_usd ELSE 0.0 END) / SUM(amount_usd), 2) AS usd_weighted_on_time_pct
FROM v_kpi_eligible_invoices
GROUP BY segment, due_month
ORDER BY segment, due_month;

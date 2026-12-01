-- 05_controls_leakage.sql
-- Internal controls audit: Blocked vendors receiving invoices/payments & 2/10NT30 early discount capture

SELECT
    'BLOCKED_VENDOR_ACTIVITY' AS control_area,
    COUNT(DISTINCT f.invoice_id) AS invoice_count,
    SUM(CASE WHEN f.pay_count > 0 THEN 1 ELSE 0 END) AS paid_invoice_count,
    ROUND(SUM(f.amount_usd), 2) AS total_invoice_usd,
    ROUND(SUM(CASE WHEN f.pay_count > 0 THEN f.amount_usd ELSE 0.0 END), 2) AS paid_blocked_usd
FROM fact_invoices f
JOIN dim_vendor v ON f.vendor_id = v.vendor_id
WHERE v.vendor_status = 'Blocked'
  AND f.is_duplicate_copy = 0;

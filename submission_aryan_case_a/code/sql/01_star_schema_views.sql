-- 01_star_schema_views.sql
-- Reusable analytical views over the Gold Kimball Star Schema in ap_warehouse.db

DROP VIEW IF EXISTS v_payment_summary;
CREATE VIEW v_payment_summary AS
SELECT
    p.source_erp,
    p.invoice_ref AS invoice_id,
    COUNT(*) AS payment_lines,
    ROUND(SUM(p.amount_paid_clean), 2) AS total_paid_local,
    MIN(p.payment_date_dt) AS first_payment_date,
    MAX(p.payment_date_dt) AS last_payment_date,
    GROUP_CONCAT(DISTINCT p.payment_method) AS payment_methods
FROM fact_payments p
GROUP BY p.source_erp, p.invoice_ref;

DROP VIEW IF EXISTS v_kpi_eligible_invoices;
CREATE VIEW v_kpi_eligible_invoices AS
SELECT
    f.source_erp,
    f.company_code,
    c.entity_name,
    c.segment,
    c.region,
    f.invoice_id,
    f.doc_type,
    f.canonical_vendor_id AS vendor_id,
    v.vendor_name,
    v.vendor_category,
    v.payment_terms,
    v.vendor_status,
    f.invoice_num,
    f.invoice_num_norm,
    f.invoice_date,
    f.invoice_month,
    f.due_date,
    f.due_month,
    f.currency,
    f.amount,
    f.fx_rate_usd,
    f.amount_usd,
    f.has_po_flag,
    f.is_duplicate_copy,
    COALESCE(ps.payment_lines, 0) AS pay_count,
    COALESCE(ps.total_paid_local, 0.0) AS total_paid_local,
    ps.first_payment_date,
    ps.last_payment_date,
    ps.payment_methods,
    CASE
        WHEN COALESCE(ps.total_paid_local, 0.0) >= (f.amount - 0.01) THEN 1
        ELSE 0
    END AS is_paid_in_full,
    CASE
        WHEN COALESCE(ps.total_paid_local, 0.0) >= (f.amount - 0.01)
             AND ps.last_payment_date <= f.due_date THEN 1
        ELSE 0
    END AS is_on_time
FROM fact_invoices f
JOIN dim_company c ON f.company_code = c.company_code
LEFT JOIN dim_vendor v ON f.vendor_id = v.vendor_id
LEFT JOIN v_payment_summary ps
    ON f.source_erp = ps.source_erp
   AND f.invoice_id = ps.invoice_id
WHERE f.doc_type = 'INVOICE'
  AND f.is_duplicate_copy = 0
  AND f.due_month BETWEEN '2026-01' AND '2026-06';

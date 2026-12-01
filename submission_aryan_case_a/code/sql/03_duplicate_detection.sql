-- 03_duplicate_detection.sql
-- Independent SQL duplicate-invoice verification query over fact_invoices + v_payment_summary

WITH ranked AS (
    SELECT
        f.source_erp,
        f.company_code,
        c.segment,
        f.invoice_id,
        f.canonical_vendor_id,
        f.invoice_num,
        f.invoice_num_norm,
        f.invoice_date,
        f.currency,
        f.amount,
        f.amount_usd,
        COALESCE(ps.payment_lines, 0) AS pay_count,
        COUNT(*) OVER (
            PARTITION BY f.canonical_vendor_id, f.invoice_num_norm, f.currency, f.amount
        ) AS grp_size,
        ROW_NUMBER() OVER (
            PARTITION BY f.canonical_vendor_id, f.invoice_num_norm, f.currency, f.amount
            ORDER BY f.invoice_date ASC, f.invoice_id ASC
        ) AS rn,
        MAX(CASE WHEN COALESCE(ps.payment_lines, 0) > 0 THEN 1 ELSE 0 END) OVER (
            PARTITION BY f.canonical_vendor_id, f.invoice_num_norm, f.currency, f.amount
            ORDER BY f.invoice_date ASC, f.invoice_id ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS prior_paid_flag
    FROM fact_invoices f
    JOIN dim_company c ON f.company_code = c.company_code
    LEFT JOIN v_payment_summary ps
        ON f.source_erp = ps.source_erp AND f.invoice_id = ps.invoice_id
    WHERE f.doc_type = 'INVOICE'
)
SELECT
    COUNT(*) AS duplicate_invoice_count,
    ROUND(SUM(amount_usd), 2) AS total_duplicate_exposure_usd,
    SUM(CASE WHEN pay_count > 0 AND COALESCE(prior_paid_flag, 0) = 1 THEN 1 ELSE 0 END) AS already_double_paid_count,
    ROUND(SUM(CASE WHEN pay_count > 0 AND COALESCE(prior_paid_flag, 0) = 1 THEN amount_usd ELSE 0.0 END), 2) AS double_paid_cash_leakage_usd
FROM ranked
WHERE grp_size > 1 AND rn > 1;

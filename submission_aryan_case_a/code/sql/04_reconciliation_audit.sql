-- 04_reconciliation_audit.sql
-- Source-to-target row conservation and DQ rule summary checks

SELECT
    source_table,
    target_table,
    grain,
    rows_in,
    rows_imputed,
    rows_loaded,
    rows_deduped,
    rows_quarantined,
    (rows_in + rows_imputed - rows_loaded - rows_deduped - rows_quarantined) AS variance,
    reconciled_ok
FROM etl_reconciliation
ORDER BY source_table;

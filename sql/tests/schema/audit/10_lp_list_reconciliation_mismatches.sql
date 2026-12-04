-- ============================================================
-- Script Name : 10_lp_list_reconciliation_mismatches.sql
-- Purpose     : List reconciliation mismatches between source
--               and target with row differences and checksums.
-- Output      : recon_id, batch_id, source_system, source_object, target_layer, target_object,
--               source_row_count, target_row_count, row_difference, difference_pct,
--               tolerance_pct, source_checksum, target_checksum, checksum_differs,
--               status, message, checked_at.
-- Source      : audit.reconciliation_results (status = 'MISMATCH').
-- Note        : ordered largest absolute row difference first.
-- ============================================================

SELECT
    recon_id,
    batch_id,
    source_system,
    source_object,
    target_layer,
    target_object,
    source_row_count,
    target_row_count,
    row_difference,
    ROUND(100.0 * row_difference / NULLIF(source_row_count, 0), 4) AS difference_pct,
    tolerance_pct,
    source_checksum,
    target_checksum,
    source_checksum IS DISTINCT FROM target_checksum AS checksum_differs,
    status,
    message,
    checked_at
FROM audit.reconciliation_results
WHERE status = 'MISMATCH'
ORDER BY ABS(row_difference) DESC;

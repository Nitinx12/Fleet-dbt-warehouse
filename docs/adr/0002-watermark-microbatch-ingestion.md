Purpose: Record how source data is landed incrementally and replayed safely.
Audience: Contributors changing ingestion, contracts, watermarks, or lookbacks.
[Root README](../../README.md)

# 0002 — Watermark micro-batch ingestion

## Context
The 12 source tables (9 MySQL, 3 MongoDB) are read with read-only credentials. Full-table nightly replacement would reread everything and lose a bounded change window; source rows can arrive late or change. Ingestion is Python and only moves data into bronze.

## Decision
The extraction window includes both endpoints, from the saved watermark minus the contract's `lookback_days` through the captured source maximum. MySQL binds native dates or timestamps. Mongo compares raw timestamp strings, which requires consistent sortable formatting within a collection. The first load reads through the upper bound.

Bronze upserts on the contract key when a non-key field is distinct. A full load stages the complete extract and removes absent keys in the same transaction as the upsert. Ingestion advances the incremental checkpoint after the bronze commit. It then compares source and bronze keys and payload checksums for the entire table.

## Consequences
- Replaying identical input preserves bronze values and `_ingested_at`, including rows with null fields.
- The current cursors measure business time. Changes older than the overlap and hard deletes from incremental sources can remain in discrepancy reports until repaired.
- Reconciliation is report-only. Read the status, counts, checksums and missing/extra/changed key counts in `audit.reconciliation_results`. An incomplete scan produces a `RECON_SCAN_INCOMPLETE` entry in `audit.error_log` and no comparison result. Scans observe each store separately, so concurrent writes can appear as drift. Memory use grows with the number of scanned keys.
- Bronze and checkpoint writes are separate transactions. Reconciliation supplies evidence about observed current state. It cannot reconstruct intervening mutations or prevent stale writes.
- Fixture loading uses the same bronze writer but does not run live extraction or advance watermarks.

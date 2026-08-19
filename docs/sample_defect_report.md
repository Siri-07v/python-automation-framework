# Data Reconciliation Report: customers_source vs customers_target

**Reconciliation Status:** CRITICAL
**Overall Severity Score:** 35.5%
**Primary Key:** `id`

## Summary Statistics
| Strategy | Status | Drift % | Details |
|---|---|---|---|
| RowCount | WARNING | 5.00% | Source: 100, Target: 95 (Diff: 5) |
| ValueDiff | CRITICAL | 15.79% | Compared: 95, Mismatched: 15 |
| SchemaCompare | WARNING | 14.28% | Missing Cols: 0, Extra: 1, Type Mismatch: 1 |

---

## Open Defects (4)

### [CRITICAL] Defect DEF-9A1F82B3
- **Description:** Value Level Mismatch: Found 15 of 95 rows with differing values in columns: ['email', 'phone']
- **Root Cause Hypothesis:** Single-field sync failure on column 'email': Only this column differs for most mismatched records, indicating a partial update failure or transient sync latency during replication. | Value drift on column 'phone'.
- **Tables Affected:** `customers_source vs customers_target`
- **Steps to Reproduce:** Run reconciliation check between customers_source and customers_target with primary key customer_id using ValueDiffStrategy.
- **Affected Row Sample (Keys):** `[14, 28, 42, 57, 89]`

### [CRITICAL] Defect DEF-F21C8A3B
- **Description:** Data Integrity Violation: Duplicate primary keys found (Source: 0, Target: 2)
- **Root Cause Hypothesis:** Duplicate Primary Keys: Target table is missing a unique index or primary key constraint on column 'id', leading to duplicated records (keys `[105, 203]`) during synchronisation.
- **Tables Affected:** `customers_source vs customers_target`
- **Steps to Reproduce:** Query target table 'customers_target' for duplicate values of column 'id'.
- **Affected Row Sample (Keys):** `[105, 203]`

### [WARNING] Defect DEF-3C42D9A7
- **Description:** Row Count Mismatch: Source has 100 rows, Target has 95 rows. 5 missing, 0 extra rows in target.
- **Root Cause Hypothesis:** Migration insertion failure: Rows exist in source but are missing in target. A migration or batch insert script might have failed midway, or a sync filter excluded these records.
- **Tables Affected:** `customers_source vs customers_target`
- **Steps to Reproduce:** Perform row count verification on source 'customers_source' and target 'customers_target'.
- **Affected Row Sample (Keys):** `[96, 97, 98, 99, 100]`

### [WARNING] Defect DEF-8E1A0F4C
- **Description:** Schema Mismatch: Target table has unexpected extra columns ['notes']
- **Root Cause Hypothesis:** Target schema drift: Target has extra columns ['notes']. Schema drift may be due to an uncoordinated patch or manual additions to target.
- **Tables Affected:** `customers_source vs customers_target`
- **Steps to Reproduce:** Compare schema of source table 'customers_source' and target table 'customers_target' using SchemaCompare strategy.
- **Affected Row Sample (Keys):** `['notes']`

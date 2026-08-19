# Requirement Traceability Matrix

| Req ID | Requirement | Scenario(s) |
|---|---|---|
| **R1** | System must detect any row-count mismatch between source/target | Detect row count mismatch between source and target tables |
| **R2** | System must identify which specific rows and columns differ | Detect value-level drift in matched rows |
| **R3** | System must not crash on malformed/duplicate/NULL key data | Handle duplicate primary keys in the target table, Handle NULL values in primary key columns |
| **R4** | System must flag schema differences without failing unrelated checks | Handle a target table with unexpected extra columns |
| **R5** | System must produce a severity-scored, triageable output | (Covered across all scenarios - all strategy comparisons calculate a drift score and output structured triageable defects) |

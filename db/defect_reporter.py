"""Defect reporter translating data drift results into actionable bug reports."""
import json
import hashlib
from typing import Dict, Any, List, Optional
from db.reconciliation_engine import ReconciliationReport


class DefectReporter:
    """Reporter that converts reconciliation drift findings into structured bug reports."""

    def __init__(self, warning_threshold: float = 2.0, critical_threshold: float = 10.0):
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
        self._defect_counter = 0

    def generate_defects(self, report: ReconciliationReport) -> List[Dict[str, Any]]:
        """
        Analyze a ReconciliationReport and generate structured defects if drift is above threshold.
        
        Args:
            report: ReconciliationReport instance
            
        Returns:
            List of dictionaries containing structured defect information
        """
        defects = []
        
        # If the report is PASS and has no duplicates/NULLs, return empty list
        if report.status == "PASS" and not self._has_integrity_issues(report):
            return defects

        source_table = report.source_table
        target_table = report.target_table
        primary_key = report.primary_key

        # Set overall report severity based on threshold or status
        overall_severity = "CRITICAL" if report.severity_score >= self.critical_threshold else "WARNING"

        # 1. Analyze Schema Drift
        schema_res = report.strategy_results.get("SchemaCompare")
        if schema_res and schema_res.get("drift_percentage", 0.0) > 0.0:
            missing_cols = schema_res.get("missing_columns", [])
            extra_cols = schema_res.get("extra_columns", [])
            type_mismatches = schema_res.get("type_mismatches", {})

            if missing_cols:
                defects.append(self._create_defect(
                    severity=overall_severity,
                    tables=f"{source_table} vs {target_table}",
                    description=f"Schema Mismatch: Target table is missing columns {missing_cols} present in source",
                    hypothesis=f"Schema migration omission: Column(s) {missing_cols} were not created in the target table. Check table creation scripts or schema migration version.",
                    steps=f"Compare schema of source table '{source_table}' and target table '{target_table}' using SchemaCompare strategy.",
                    sample=missing_cols[:5]
                ))

            if extra_cols:
                defects.append(self._create_defect(
                    severity="WARNING",  # Extra columns are usually warning unless they cause crash
                    tables=f"{source_table} vs {target_table}",
                    description=f"Schema Mismatch: Target table has unexpected extra columns {extra_cols}",
                    hypothesis=f"Target schema drift: Target has extra columns {extra_cols}. Schema drift may be due to an uncoordinated patch or manual additions to target.",
                    steps=f"Compare schema of source table '{source_table}' and target table '{target_table}' using SchemaCompare strategy.",
                    sample=extra_cols[:5]
                ))

            if type_mismatches:
                type_desc = ", ".join([f"'{c}' ({m['source_type']} -> {m['target_type']})" for c, m in type_mismatches.items()])
                defects.append(self._create_defect(
                    severity=overall_severity,
                    tables=f"{source_table} vs {target_table}",
                    description=f"Schema Type Mismatch: Columns have conflicting data types: {type_desc}",
                    hypothesis="Data type mapping mismatch: Conflicting types in source and target might cause database insert/update exceptions or query failures.",
                    steps=f"Inspect data types for columns in source '{source_table}' and target '{target_table}'.",
                    sample=list(type_mismatches.keys())[:5]
                ))

        # 2. Analyze Row Count Drift (Integrity Checks first)
        row_res = report.strategy_results.get("RowCount")
        if row_res:
            null_source = row_res.get("null_primary_keys", {}).get("source_count", 0)
            null_target = row_res.get("null_primary_keys", {}).get("target_count", 0)
            missing_keys = row_res.get("missing_keys", [])
            extra_keys = row_res.get("extra_keys", [])

            if null_source > 0 or null_target > 0:
                defects.append(self._create_defect(
                    severity="CRITICAL",
                    tables=f"{source_table} vs {target_table}",
                    description=f"Data Integrity Violation: Found rows with NULL primary key values (Source: {null_source}, Target: {null_target})",
                    hypothesis=f"NULL Primary Keys: Uniqueness or primary key constraint is violated or missing. NULL keys prevent matching.",
                    steps=f"Query {source_table} or {target_table} for rows where primary key '{primary_key}' is NULL.",
                    sample=["NULL_PK"]
                ))

            if missing_keys or extra_keys:
                drift_pct = row_res.get("drift_percentage", 0.0)
                sev = "CRITICAL" if drift_pct >= self.critical_threshold else "WARNING"
                
                # Check for extreme asymmetry
                source_cnt = row_res.get("source_count", 0)
                target_cnt = row_res.get("target_count", 0)
                asymmetry_desc = ""
                if source_cnt > 0 and target_cnt > 0:
                    ratio = max(source_cnt, target_cnt) / max(min(source_cnt, target_cnt), 1)
                    if ratio > 10.0:
                        asymmetry_desc = f" Extreme row count asymmetry detected (ratio {ratio:.1f}x)."

                desc = f"Row Count Mismatch: Source has {source_cnt} rows, Target has {target_cnt} rows. {len(missing_keys)} missing, {len(extra_keys)} extra rows in target.{asymmetry_desc}"
                hypothesis = "Migration insertion failure: Rows exist in source but are missing in target. A migration or batch insert script might have failed midway, or a sync filter excluded these records."
                if not missing_keys and extra_keys:
                    hypothesis = "Orphaned target records: Target has extra rows but source is empty/smaller. Target might have local insertions, or source was truncated."

                defects.append(self._create_defect(
                    severity=sev,
                    tables=f"{source_table} vs {target_table}",
                    description=desc,
                    hypothesis=hypothesis,
                    steps=f"Perform row count verification on source '{source_table}' and target '{target_table}'.",
                    sample=(missing_keys + extra_keys)[:5]
                ))

        # 3. Analyze Value Level Drift
        val_res = report.strategy_results.get("ValueDiff")
        if val_res:
            mismatched_rows = val_res.get("mismatched_rows", [])
            dup_source = val_res.get("duplicate_keys", {}).get("source_count", 0)
            dup_target = val_res.get("duplicate_keys", {}).get("target_count", 0)
            dup_target_keys = val_res.get("duplicate_keys", {}).get("target_keys", [])

            if dup_source > 0 or dup_target > 0:
                defects.append(self._create_defect(
                    severity="CRITICAL",
                    tables=f"{source_table} vs {target_table}",
                    description=f"Data Integrity Violation: Duplicate primary keys found (Source: {dup_source}, Target: {dup_target})",
                    hypothesis=f"Duplicate Primary Keys: Target table is missing a unique/primary key index, leading to duplicated records during sync.",
                    steps=f"Query target table '{target_table}' for duplicate values of column '{primary_key}'.",
                    sample=dup_target_keys[:5]
                ))

            if mismatched_rows:
                drift_pct = val_res.get("drift_percentage", 0.0)
                sev = "CRITICAL" if drift_pct >= self.critical_threshold else "WARNING"
                
                # Heuristic: Analyze column mismatch distributions
                column_counts = {}
                for row in mismatched_rows:
                    for col in row.get("column_mismatches", {}).keys():
                        column_counts[col] = column_counts.get(col, 0) + 1

                # Generate hypotheses based on counts
                total_compared = val_res.get("total_compared_rows", 1)
                
                column_hypotheses = []
                for col, count in column_counts.items():
                    mismatch_rate = (count / total_compared) * 100
                    if mismatch_rate >= 99.0:
                        column_hypotheses.append(f"Column-wide sync issue on '{col}' ({mismatch_rate:.1f}% mismatched): all compared values differ. Likely a system timezone mismatch, conversion format issue, or default value difference.")
                    elif count == 1 or mismatch_rate <= 5.0:
                        column_hypotheses.append(f"Partial sync failure on column '{col}': only few rows differ. Suggests a transient sync failure, a single dropped update, or a concurrent write lag.")
                    else:
                        column_hypotheses.append(f"Value drift on column '{col}' ({mismatch_rate:.1f}% mismatched).")

                combined_hypothesis = " | ".join(column_hypotheses) if column_hypotheses else "Data mismatch between source and target tables."
                sample_pks = [row["primary_key"] for row in mismatched_rows]

                defects.append(self._create_defect(
                    severity=sev,
                    tables=f"{source_table} vs {target_table}",
                    description=f"Value Level Mismatch: Found {len(mismatched_rows)} of {total_compared} rows with differing values in columns: {list(column_counts.keys())}",
                    hypothesis=combined_hypothesis,
                    steps=f"Validate row column values for primary keys in source '{source_table}' and target '{target_table}'.",
                    sample=sample_pks[:5]
                ))

        return defects

    def _has_integrity_issues(self, report: ReconciliationReport) -> bool:
        """Check if report contains database integrity violations like duplicates/NULLs."""
        row_res = report.strategy_results.get("RowCount")
        if row_res:
            null_source = row_res.get("null_primary_keys", {}).get("source_count", 0)
            null_target = row_res.get("null_primary_keys", {}).get("target_count", 0)
            if null_source > 0 or null_target > 0:
                return True

        val_res = report.strategy_results.get("ValueDiff")
        if val_res:
            dup_source = val_res.get("duplicate_keys", {}).get("source_count", 0)
            dup_target = val_res.get("duplicate_keys", {}).get("target_count", 0)
            if dup_source > 0 or dup_target > 0:
                return True
        return False

    def _create_defect(
        self, 
        severity: str, 
        tables: str, 
        description: str, 
        hypothesis: str, 
        steps: str, 
        sample: List[Any]
    ) -> Dict[str, Any]:
        """Helper to create a structured defect dict."""
        self._defect_counter += 1
        
        # Generate a stable hash-based ID
        hash_input = f"{tables}-{description}-{self._defect_counter}"
        defect_hash = hashlib.md5(hash_input.encode()).hexdigest()[:8].upper()
        defect_id = f"DEF-{defect_hash}"

        return {
            "defect_id": defect_id,
            "severity": severity,
            "tables_affected": tables,
            "description": description,
            "root_cause_hypothesis": hypothesis,
            "steps_to_reproduce": steps,
            "affected_row_sample": sample
        }

    def render_markdown_report(self, report: ReconciliationReport, defects: List[Dict[str, Any]]) -> str:
        """Render a clean human-readable Markdown reconciliation defect report."""
        md = []
        md.append(f"# Data Reconciliation Report: {report.source_table} vs {report.target_table}")
        md.append("")
        md.append(f"**Reconciliation Status:** {report.status}")
        md.append(f"**Overall Severity Score:** {report.severity_score}%")
        md.append(f"**Primary Key:** `{report.primary_key}`")
        md.append("")
        
        md.append("## Summary Statistics")
        md.append("| Strategy | Status | Drift % | Details |")
        md.append("| --- | --- | --- | --- |")
        
        for name, res in report.strategy_results.items():
            drift_pct = res.get("drift_percentage", 0.0)
            status = "PASS"
            if drift_pct >= self.critical_threshold:
                status = "CRITICAL"
            elif drift_pct >= self.warning_threshold:
                status = "WARNING"
                
            details = ""
            if name == "RowCount":
                details = f"Source: {res.get('source_count')}, Target: {res.get('target_count')} (Diff: {res.get('difference')})"
            elif name == "ValueDiff":
                details = f"Compared: {res.get('total_compared_rows')}, Mismatched: {res.get('mismatched_count')}"
            elif name == "SchemaCompare":
                details = f"Missing Cols: {len(res.get('missing_columns', []))}, Extra: {len(res.get('extra_columns', []))}"
                
            md.append(f"| {name} | {status} | {drift_pct:.2f}% | {details} |")
        
        md.append("")
        md.append(f"## Open Defects ({len(defects)})")
        if not defects:
            md.append("No defects detected. Database is synchronized within tolerance thresholds.")
        else:
            for d in defects:
                md.append(f"### [{d['severity']}] Defect {d['defect_id']}")
                md.append(f"- **Description:** {d['description']}")
                md.append(f"- **Root Cause Hypothesis:** {d['root_cause_hypothesis']}")
                md.append(f"- **Tables Affected:** `{d['tables_affected']}`")
                md.append(f"- **Steps to Reproduce:** {d['steps_to_reproduce']}")
                md.append(f"- **Affected Row Sample (Keys):** `{d['affected_row_sample']}`")
                md.append("")
                
        return "\n".join(md)

"""Unit tests for the Defect Reporter."""
import pytest
from db.reconciliation_engine import ReconciliationReportBuilder
from db.defect_reporter import DefectReporter


def test_defect_reporter_no_drift():
    """Test that no defects are reported on PASS reports with zero drift."""
    builder = ReconciliationReportBuilder()
    builder.set_sources("src", "tgt", "id", {}, {})
    builder.add_strategy_result("RowCount", {"drift_percentage": 0.0})
    builder.add_strategy_result("ValueDiff", {
        "drift_percentage": 0.0,
        "mismatched_rows": [],
        "duplicate_keys": {"source_count": 0, "target_count": 0}
    })
    builder.set_severity_score(0.0)
    builder.set_status("PASS")
    report = builder.build()

    reporter = DefectReporter()
    defects = reporter.generate_defects(report)
    assert len(defects) == 0


def test_defect_reporter_row_drift():
    """Test row drift defect generation and warning/critical thresholds."""
    builder = ReconciliationReportBuilder()
    builder.set_sources("src", "tgt", "id", {}, {})
    builder.add_strategy_result("RowCount", {
        "drift_percentage": 15.0,
        "source_count": 100,
        "target_count": 85,
        "difference": 15,
        "missing_keys": [1, 2, 3],
        "extra_keys": [],
        "null_primary_keys": {"source_count": 0, "target_count": 0}
    })
    builder.set_severity_score(15.0)
    builder.set_status("CRITICAL")
    report = builder.build()

    reporter = DefectReporter(warning_threshold=2.0, critical_threshold=10.0)
    defects = reporter.generate_defects(report)
    assert len(defects) == 1
    assert defects[0]["severity"] == "CRITICAL"
    assert "Row Count Mismatch" in defects[0]["description"]
    assert "Migration insertion failure" in defects[0]["root_cause_hypothesis"]


def test_defect_reporter_value_drift_heuristics():
    """Test value drift defect generation and root cause analysis heuristics."""
    builder = ReconciliationReportBuilder()
    builder.set_sources("src", "tgt", "id", {}, {})
    
    # Simulate a column-wide sync issue where a column is 100% mismatched
    builder.add_strategy_result("ValueDiff", {
        "drift_percentage": 100.0,
        "total_compared_rows": 5,
        "mismatched_count": 5,
        "mismatched_rows": [
            {"primary_key": 1, "column_mismatches": {"status": {"source": "Active", "target": "active"}}},
            {"primary_key": 2, "column_mismatches": {"status": {"source": "Active", "target": "active"}}},
            {"primary_key": 3, "column_mismatches": {"status": {"source": "Active", "target": "active"}}},
            {"primary_key": 4, "column_mismatches": {"status": {"source": "Active", "target": "active"}}},
            {"primary_key": 5, "column_mismatches": {"status": {"source": "Active", "target": "active"}}}
        ],
        "duplicate_keys": {"source_count": 0, "target_count": 0}
    })
    builder.set_severity_score(100.0)
    builder.set_status("CRITICAL")
    report = builder.build()

    reporter = DefectReporter()
    defects = reporter.generate_defects(report)
    assert len(defects) == 1
    # Heuristics should flag this as column-wide sync issue
    assert "Column-wide sync" in defects[0]["root_cause_hypothesis"]


def test_defect_reporter_markdown_rendering():
    """Test rendering of the Markdown report format."""
    builder = ReconciliationReportBuilder()
    builder.set_sources("src_table", "tgt_table", "id", {}, {})
    builder.add_strategy_result("RowCount", {
        "drift_percentage": 5.0, 
        "source_count": 100, 
        "target_count": 95,
        "difference": 5,
        "missing_keys": [96, 97, 98, 99, 100],
        "extra_keys": [],
        "null_primary_keys": {"source_count": 0, "target_count": 0}
    })
    builder.set_severity_score(5.0)
    builder.set_status("WARNING")
    report = builder.build()

    reporter = DefectReporter()
    defects = reporter.generate_defects(report)
    
    markdown_out = reporter.render_markdown_report(report, defects)
    assert "# Data Reconciliation Report: src_table vs tgt_table" in markdown_out
    assert "WARNING" in markdown_out
    assert "Defect DEF-" in markdown_out


def test_defect_reporter_schema_drift():
    """Test schema compare strategy defect generation (missing, extra, type mismatches)."""
    builder = ReconciliationReportBuilder()
    builder.set_sources("src", "tgt", "id", {}, {})
    builder.add_strategy_result("SchemaCompare", {
        "drift_percentage": 50.0,
        "missing_columns": ["age"],
        "extra_columns": ["location"],
        "type_mismatches": {
            "name": {"source_type": "int64", "target_type": "object"}
        }
    })
    builder.set_severity_score(50.0)
    builder.set_status("CRITICAL")
    report = builder.build()

    reporter = DefectReporter()
    defects = reporter.generate_defects(report)
    
    # We expect 3 separate defects: missing column, extra column, type mismatch
    assert len(defects) == 3
    descriptions = [d["description"] for d in defects]
    assert any("missing columns" in desc for desc in descriptions)
    assert any("unexpected extra columns" in desc for desc in descriptions)
    assert any("conflicting data types" in desc for desc in descriptions)


def test_defect_reporter_integrity_and_asymmetry():
    """Test NULL primary keys, duplicate primary keys, extreme asymmetry, and other minor branches."""
    builder = ReconciliationReportBuilder()
    builder.set_sources("src", "tgt", "id", {}, {})
    
    builder.add_strategy_result("RowCount", {
        "drift_percentage": 95.0,
        "source_count": 1000,
        "target_count": 10,  # ratio 100x asymmetry
        "difference": 990,
        "missing_keys": [1, 2],
        "extra_keys": [],
        "null_primary_keys": {"source_count": 1, "target_count": 0}
    })
    builder.add_strategy_result("ValueDiff", {
        "drift_percentage": 0.0,
        "mismatched_rows": [],
        "duplicate_keys": {"source_count": 0, "target_count": 1, "target_keys": [105]}
    })
    builder.set_severity_score(95.0)
    builder.set_status("CRITICAL")
    report = builder.build()

    reporter = DefectReporter()
    defects = reporter.generate_defects(report)
    
    # NULL key defect, asymmetry/missing keys defect, duplicate key defect
    assert len(defects) == 3
    descriptions = [d["description"] for d in defects]
    assert any("NULL primary key values" in desc for desc in descriptions)
    assert any("Extreme row count asymmetry" in desc for desc in descriptions)
    assert any("Duplicate primary keys found" in desc for desc in descriptions)

    # Test Markdown rendering with no defects
    empty_builder = ReconciliationReportBuilder()
    empty_builder.set_sources("src", "tgt", "id", {}, {})
    empty_builder.set_severity_score(0.0)
    empty_builder.set_status("PASS")
    empty_report = empty_builder.build()
    
    empty_defects = reporter.generate_defects(empty_report)
    assert len(empty_defects) == 0
    
    md_empty = reporter.render_markdown_report(empty_report, empty_defects)
    assert "No defects detected" in md_empty

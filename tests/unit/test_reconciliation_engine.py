"""Unit tests for the Reconciliation Engine and Report Builder."""
import pytest
from unittest.mock import MagicMock
import pandas as pd

from db.reconciliation_engine import (
    ReconciliationReport,
    ReconciliationReportBuilder,
    ReconciliationEngine
)
from db.comparison_strategy import RowCountStrategy, ValueDiffStrategy


def test_reconciliation_report_builder():
    """Test report building using the Builder Pattern."""
    builder = ReconciliationReportBuilder()
    builder.set_sources(
        source_table="src_table",
        target_table="tgt_table",
        primary_key="id",
        source_info={"host": "src_host"},
        target_info={"host": "tgt_host"}
    )
    builder.add_strategy_result("RowCount", {"drift_percentage": 5.0})
    builder.set_severity_score(5.0)
    builder.set_status("WARNING")
    builder.set_metadata({"run_id": "test_run"})

    report = builder.build()
    
    assert isinstance(report, ReconciliationReport)
    assert report.source_table == "src_table"
    assert report.target_table == "tgt_table"
    assert report.primary_key == "id"
    assert report.severity_score == 5.0
    assert report.status == "WARNING"
    assert report.strategy_results["RowCount"]["drift_percentage"] == 5.0
    assert report.metadata["run_id"] == "test_run"


def test_reconciliation_engine_orchestration():
    """Test that the engine coordinates strategies and computes aggregated score."""
    # Mock connectors
    mock_src_conn = MagicMock()
    mock_tgt_conn = MagicMock()
    
    mock_src_conn.get_connection_info.return_value = {"host": "src"}
    mock_tgt_conn.get_connection_info.return_value = {"host": "tgt"}

    # Mock DB data retrieval
    mock_src_conn.execute_query.return_value = [
        {"id": 1, "val": "A"},
        {"id": 2, "val": "B"},
        {"id": 3, "val": "C"}
    ]
    mock_tgt_conn.execute_query.return_value = [
        {"id": 1, "val": "A"},
        {"id": 2, "val": "Diff"}, # 1 mismatch in ValueDiff
        # Row key 3 is missing in target (1 mismatch in RowCount)
    ]

    # Initialize strategies
    strategies = [RowCountStrategy(), ValueDiffStrategy()]
    weights = {"RowCount": 0.4, "ValueDiff": 0.6}

    engine = ReconciliationEngine(
        strategies=strategies,
        weights=weights,
        warning_threshold=2.0,
        critical_threshold=10.0
    )

    report = engine.reconcile(
        source_connector=mock_src_conn,
        target_connector=mock_tgt_conn,
        source_table="source_t",
        target_table="target_t",
        primary_key="id"
    )

    # Let's verify details
    assert report.source_table == "source_t"
    assert report.target_table == "target_t"
    
    # RowCount drift: 1 missing out of 3 = 33.33%
    # ValueDiff drift: 1 mismatched out of 2 compared = 50.0%
    # Weighted score: (33.33 * 0.4) + (50.0 * 0.6) = 13.332 + 30.0 = 43.33%
    assert abs(report.severity_score - 43.33) < 0.1
    assert report.status == "CRITICAL"  # 43.33% >= 10.0% critical threshold

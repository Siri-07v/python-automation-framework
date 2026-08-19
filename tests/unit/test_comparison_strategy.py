"""Unit tests for the Data Reconciliation comparison strategies."""
import pytest
import pandas as pd
import numpy as np

from db.comparison_strategy import RowCountStrategy, ValueDiffStrategy, SchemaCompareStrategy


def test_row_count_strategy_identical():
    """Test RowCountStrategy with identical row counts and keys."""
    strategy = RowCountStrategy()
    df_src = pd.DataFrame({"id": [1, 2, 3], "name": ["A", "B", "C"]})
    df_tgt = pd.DataFrame({"id": [1, 2, 3], "name": ["A", "B", "C"]})

    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["source_count"] == 3
    assert result["target_count"] == 3
    assert result["difference"] == 0
    assert result["drift_percentage"] == 0.0
    assert len(result["missing_keys"]) == 0
    assert len(result["extra_keys"]) == 0


def test_row_count_strategy_drift():
    """Test RowCountStrategy with missing and extra rows."""
    strategy = RowCountStrategy()
    df_src = pd.DataFrame({"id": [1, 2, 3], "name": ["A", "B", "C"]})
    df_tgt = pd.DataFrame({"id": [2, 3, 4], "name": ["B", "C", "D"]})

    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["source_count"] == 3
    assert result["target_count"] == 3
    assert result["difference"] == 0
    # 1 missing (key 1), 1 extra (key 4) => drift = (1 + 1) / 3 = 66.67%
    assert abs(result["drift_percentage"] - 66.67) < 0.1
    assert result["missing_keys"] == [1]
    assert result["extra_keys"] == [4]


def test_row_count_strategy_null_keys():
    """Test RowCountStrategy excludes NULL keys from matching."""
    strategy = RowCountStrategy()
    df_src = pd.DataFrame({"id": [1, None, 3], "name": ["A", "B", "C"]})
    df_tgt = pd.DataFrame({"id": [1, 3, None], "name": ["A", "C", "D"]})

    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["null_primary_keys"]["source_count"] == 1
    assert result["null_primary_keys"]["target_count"] == 1
    assert result["missing_keys"] == []
    assert result["extra_keys"] == []


def test_value_diff_strategy_no_drift():
    """Test ValueDiffStrategy with identical data."""
    strategy = ValueDiffStrategy()
    df_src = pd.DataFrame({"id": [1, 2], "value": ["X", "Y"]})
    df_tgt = pd.DataFrame({"id": [1, 2], "value": ["X", "Y"]})

    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["total_compared_rows"] == 2
    assert result["mismatched_count"] == 0
    assert result["drift_percentage"] == 0.0


def test_value_diff_strategy_drift():
    """Test ValueDiffStrategy with mismatched data and column identification."""
    strategy = ValueDiffStrategy()
    df_src = pd.DataFrame({"id": [1, 2], "value": ["X", "Y"], "num": [10, 20]})
    df_tgt = pd.DataFrame({"id": [1, 2], "value": ["Z", "Y"], "num": [10, 99]})

    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["total_compared_rows"] == 2
    assert result["mismatched_count"] == 2  # both rows have some mismatch
    assert result["drift_percentage"] == 100.0
    
    # Check details
    mismatches = result["mismatched_rows"]
    assert mismatches[0]["primary_key"] == 1
    assert "value" in mismatches[0]["column_mismatches"]
    assert mismatches[0]["column_mismatches"]["value"]["source"] == "X"
    assert mismatches[0]["column_mismatches"]["value"]["target"] == "Z"

    assert mismatches[1]["primary_key"] == 2
    assert "num" in mismatches[1]["column_mismatches"]


def test_value_diff_strategy_numeric_normalization():
    """Test value diff strategy treats float 1.0 and int 1 as equal."""
    strategy = ValueDiffStrategy()
    df_src = pd.DataFrame({"id": [1], "num": [1.0]})
    df_tgt = pd.DataFrame({"id": [1], "num": [1]})

    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["mismatched_count"] == 0


def test_value_diff_strategy_omit_columns():
    """Test ValueDiffStrategy ignores omitted columns."""
    strategy = ValueDiffStrategy()
    df_src = pd.DataFrame({"id": [1], "value": ["X"], "ignored": ["A"]})
    df_tgt = pd.DataFrame({"id": [1], "value": ["X"], "ignored": ["B"]})

    # Without omit columns, there should be mismatch
    res1 = strategy.compare(df_src, df_tgt, primary_key="id")
    assert res1["mismatched_count"] == 1

    # With omit columns, should be perfect match
    res2 = strategy.compare(df_src, df_tgt, primary_key="id", omit_columns=["ignored"])
    assert res2["mismatched_count"] == 0


def test_value_diff_strategy_omit_values():
    """Test ValueDiffStrategy treats omitted values as equal."""
    strategy = ValueDiffStrategy()
    df_src = pd.DataFrame({"id": [1, 2], "val": ["None", "Active"]})
    df_tgt = pd.DataFrame({"id": [1, 2], "val": [None, "Active"]})

    # Normal check would flag the first row because "None" string != None object
    res1 = strategy.compare(df_src, df_tgt, primary_key="id")
    assert res1["mismatched_count"] == 1

    # With omit_values containing None/NULL/None strings, they should match
    res2 = strategy.compare(df_src, df_tgt, primary_key="id", omit_values=["None", "NULL"])
    assert res2["mismatched_count"] == 0


def test_value_diff_strategy_duplicate_keys():
    """Test ValueDiffStrategy handles duplicate primary keys without crashing."""
    strategy = ValueDiffStrategy()
    df_src = pd.DataFrame({"id": [1, 2], "val": ["A", "B"]})
    df_tgt = pd.DataFrame({"id": [1, 1, 2], "val": ["A", "A Duplicate", "B"]})

    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["duplicate_keys"]["target_count"] == 1
    assert result["duplicate_keys"]["target_keys"] == [1]
    assert result["mismatched_count"] == 0  # Deduplicated during run, so they match


def test_schema_compare_strategy():
    """Test SchemaCompareStrategy schema drift checks."""
    strategy = SchemaCompareStrategy()
    df_src = pd.DataFrame({"id": [1], "name": ["Alice"], "age": [30]})
    df_tgt = pd.DataFrame({"id": [1], "name": ["Alice"], "location": ["US"]})

    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["missing_columns"] == ["age"]
    assert result["extra_columns"] == ["location"]
    assert len(result["type_mismatches"]) == 0
    # age missing, location extra => 2 columns drifted out of 3 source columns => 66.67%
    assert abs(result["drift_percentage"] - 66.67) < 0.1


def test_schema_compare_strategy_type_mismatch():
    """Test SchemaCompareStrategy type conflict detection."""
    strategy = SchemaCompareStrategy()
    df_src = pd.DataFrame({"id": [1], "value": ["123"]})  # object/string
    df_tgt = pd.DataFrame({"id": [1], "value": [123.0]})  # float

    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert "value" in result["type_mismatches"]


def test_row_count_empty_source_nonempty_target():
    """Test RowCountStrategy when source is empty but target is not."""
    strategy = RowCountStrategy()
    df_src = pd.DataFrame(columns=["id", "name"])
    df_tgt = pd.DataFrame({"id": [1, 2], "name": ["A", "B"]})
    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["drift_percentage"] == 100.0


def test_value_diff_empty_common_keys():
    """Test ValueDiffStrategy when there are no common keys."""
    strategy = ValueDiffStrategy()
    df_src = pd.DataFrame({"id": [1, 2], "name": ["A", "B"]})
    df_tgt = pd.DataFrame({"id": [3, 4], "name": ["C", "D"]})
    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["total_compared_rows"] == 0
    assert result["drift_percentage"] == 0.0


def test_value_diff_both_nulls():
    """Test ValueDiffStrategy when values compared are both null."""
    strategy = ValueDiffStrategy()
    df_src = pd.DataFrame({"id": [1], "name": [None]})
    df_tgt = pd.DataFrame({"id": [1], "name": [np.nan]})
    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["mismatched_count"] == 0


def test_value_diff_one_null_one_omitted():
    """Test ValueDiffStrategy when one value is null and the other is omitted."""
    strategy = ValueDiffStrategy()
    df_src = pd.DataFrame({"id": [1], "name": [None]})
    df_tgt = pd.DataFrame({"id": [1], "name": ["NULL"]})
    result = strategy.compare(df_src, df_tgt, primary_key="id", omit_values=["NULL"])
    assert result["mismatched_count"] == 0


def test_value_diff_serialization_np_types():
    """Test serialization of np.floating and pd.Timestamp."""
    strategy = ValueDiffStrategy()
    df_src = pd.DataFrame({"id": [1], "num": [np.float64(3.14)], "time": [pd.Timestamp("2026-07-31")]})
    df_tgt = pd.DataFrame({"id": [1], "num": [np.float64(3.15)], "time": [pd.Timestamp("2026-07-31")]})
    result = strategy.compare(df_src, df_tgt, primary_key="id")
    assert result["mismatched_count"] == 1
    mismatch = result["mismatched_rows"][0]["column_mismatches"]["num"]
    assert isinstance(mismatch["source"], float)

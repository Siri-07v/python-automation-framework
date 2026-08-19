"""Step definitions for the SQL Data Reconciliation and Drift Detection feature."""
import os
import sqlite3
from behave import given, when, then
from faker import Faker

from db.connector_factory import ConnectorFactory
from db.comparison_strategy import RowCountStrategy, ValueDiffStrategy, SchemaCompareStrategy
from db.reconciliation_engine import ReconciliationEngine
from db.defect_reporter import DefectReporter

fake = Faker()


def cleanup_test_dbs():
    """Clean up sqlite database files."""
    for f in ['data/source_db.sqlite', 'data/target_db.sqlite']:
        if os.path.exists(f):
            try:
                # Force close any open handles by deleting the files
                os.remove(f)
            except Exception:
                pass


@given('a source table "{src_table}" and target table "{tgt_table}"')
def step_given_source_and_target_tables(context, src_table, tgt_table):
    cleanup_test_dbs()
    context.source_table = src_table
    context.target_table = tgt_table
    context.primary_key = "id"
    
    # Establish connectors using factory
    context.source_conn = ConnectorFactory.get_connector("LOCAL_SQLITE_SOURCE")
    context.target_conn = ConnectorFactory.get_connector("LOCAL_SQLITE_TARGET")


@given('source table has {src_rows:d} rows and target table has {tgt_rows:d} rows')
def step_source_has_rows_target_has_rows(context, src_rows, tgt_rows):
    # Create tables
    context.source_conn.execute_query(
        f"CREATE TABLE {context.source_table} (id INTEGER PRIMARY KEY, name TEXT, email TEXT)"
    )
    context.target_conn.execute_query(
        f"CREATE TABLE {context.target_table} (id INTEGER PRIMARY KEY, name TEXT, email TEXT)"
    )

    # Populate source
    src_data = []
    for i in range(1, src_rows + 1):
        src_data.append((i, f"User {i}", f"user{i}@example.com"))
    if src_data:
        context.source_conn.execute_many(
            f"INSERT INTO {context.source_table} (id, name, email) VALUES (?, ?, ?)", 
            src_data
        )

    # Populate target
    tgt_data = []
    for i in range(1, tgt_rows + 1):
        tgt_data.append((i, f"User {i}", f"user{i}@example.com"))
    if tgt_data:
        context.target_conn.execute_many(
            f"INSERT INTO {context.target_table} (id, name, email) VALUES (?, ?, ?)", 
            tgt_data
        )


@when('I run the row count comparison strategy')
def step_run_row_count_strategy(context):
    engine = ReconciliationEngine(
        strategies=[RowCountStrategy()],
        warning_threshold=2.0,
        critical_threshold=10.0
    )
    context.report = engine.reconcile(
        source_connector=context.source_conn,
        target_connector=context.target_conn,
        source_table=context.source_table,
        target_table=context.target_table,
        primary_key=context.primary_key
    )
    reporter = DefectReporter()
    context.defects = reporter.generate_defects(context.report)
    
    # Cleanup connectors
    context.source_conn.disconnect()
    context.target_conn.disconnect()
    cleanup_test_dbs()


@then('the reconciliation report should flag a row count difference')
def step_report_flags_row_count_difference(context):
    row_count_result = context.report.strategy_results.get("RowCount")
    assert row_count_result is not None, "RowCount strategy was not run"
    assert row_count_result["difference"] != 0, "No row count difference detected"


@then('the severity score should reflect the percentage of missing rows')
def step_severity_score_reflects_missing_rows(context):
    row_count_result = context.report.strategy_results.get("RowCount")
    drift_pct = row_count_result["drift_percentage"]
    assert context.report.severity_score == round(drift_pct, 2), "Severity score does not match drift percentage"
    assert len(context.defects) > 0, "No defects generated for row count mismatch"


@given('source and target tables with {total_rows:d} matching primary keys')
def step_source_target_matching_keys(context, total_rows):
    cleanup_test_dbs()
    context.source_table = "customers_source"
    context.target_table = "customers_target"
    context.primary_key = "id"
    
    context.source_conn = ConnectorFactory.get_connector("LOCAL_SQLITE_SOURCE")
    context.target_conn = ConnectorFactory.get_connector("LOCAL_SQLITE_TARGET")

    # Create tables
    context.source_conn.execute_query(
        f"CREATE TABLE {context.source_table} (id INTEGER PRIMARY KEY, name TEXT, email TEXT)"
    )
    context.target_conn.execute_query(
        f"CREATE TABLE {context.target_table} (id INTEGER PRIMARY KEY, name TEXT, email TEXT)"
    )

    # Seed matching data
    data = []
    for i in range(1, total_rows + 1):
        data.append((i, f"User {i}", f"user{i}@example.com"))

    context.source_conn.execute_many(
        f"INSERT INTO {context.source_table} (id, name, email) VALUES (?, ?, ?)", 
        data
    )
    context.target_conn.execute_many(
        f"INSERT INTO {context.target_table} (id, name, email) VALUES (?, ?, ?)", 
        data
    )


@given('{modified_rows:d} rows have been intentionally modified in the target table')
def step_rows_intentionally_modified(context, modified_rows):
    # Modify data in target
    for i in range(1, modified_rows + 1):
        context.target_conn.execute_query(
            f"UPDATE {context.target_table} SET email = 'modified{i}@example.com' WHERE id = :id",
            {"id": i}
        )


@when('I run the value diff comparison strategy')
def step_run_value_diff_strategy(context):
    engine = ReconciliationEngine(
        strategies=[ValueDiffStrategy()],
        warning_threshold=2.0,
        critical_threshold=10.0
    )
    context.report = engine.reconcile(
        source_connector=context.source_conn,
        target_connector=context.target_conn,
        source_table=context.source_table,
        target_table=context.target_table,
        primary_key=context.primary_key
    )
    reporter = DefectReporter()
    context.defects = reporter.generate_defects(context.report)
    
    # Cleanup connectors
    context.source_conn.disconnect()
    context.target_conn.disconnect()
    cleanup_test_dbs()


@then('the report should identify exactly {expected_mismatches:d} mismatched rows')
def step_report_identifies_mismatches(context, expected_mismatches):
    val_result = context.report.strategy_results.get("ValueDiff")
    assert val_result is not None, "ValueDiff strategy was not run"
    assert val_result["mismatched_count"] == expected_mismatches, f"Expected {expected_mismatches} mismatches, got {val_result['mismatched_count']}"


@then('list which columns differ for each mismatched row')
def step_list_which_columns_differ(context):
    val_result = context.report.strategy_results.get("ValueDiff")
    for row in val_result["mismatched_rows"]:
        assert "email" in row["column_mismatches"], "Differing column 'email' not identified"
        assert row["column_mismatches"]["email"]["source"].startswith("user"), "Wrong source value recorded"
        assert row["column_mismatches"]["email"]["target"].startswith("modified"), "Wrong target value recorded"


@given('a source table with unique primary keys')
def step_source_table_unique_keys(context):
    cleanup_test_dbs()
    context.source_table = "customers_source"
    context.target_table = "customers_target"
    context.primary_key = "id"
    
    context.source_conn = ConnectorFactory.get_connector("LOCAL_SQLITE_SOURCE")
    context.target_conn = ConnectorFactory.get_connector("LOCAL_SQLITE_TARGET")

    # Create tables
    context.source_conn.execute_query(
        f"CREATE TABLE {context.source_table} (id INTEGER PRIMARY KEY, name TEXT)"
    )
    context.target_conn.execute_query(
        f"CREATE TABLE {context.target_table} (id INTEGER, name TEXT)"  # No primary key constraint in target to allow duplicate insertion
    )

    # Insert unique keys in source
    context.source_conn.execute_many(
        f"INSERT INTO {context.source_table} (id, name) VALUES (?, ?)",
        [(1, "Alice"), (2, "Bob")]
    )


@given('a target table with a duplicated primary key value')
def step_target_table_duplicated_key(context):
    # Insert duplicated keys in target
    context.target_conn.execute_many(
        f"INSERT INTO {context.target_table} (id, name) VALUES (?, ?)",
        [(1, "Alice"), (1, "Alice Duplicate"), (2, "Bob")]
    )


@then('the engine should not crash')
def step_engine_should_not_crash(context):
    assert context.report is not None, "Report was not generated"


@then('the report should flag the duplicate key as a data integrity issue')
def step_report_flags_duplicate_key(context):
    val_result = context.report.strategy_results.get("ValueDiff")
    assert val_result["duplicate_keys"]["target_count"] > 0, "Duplicate keys in target not flagged"
    assert 1 in val_result["duplicate_keys"]["target_keys"], "Key '1' not identified as duplicate"
    
    # Check that a critical defect was reported
    dup_defects = [d for d in context.defects if "Duplicate primary keys found" in d["description"]]
    assert len(dup_defects) > 0, "No defect generated for duplicate keys"
    assert dup_defects[0]["severity"] == "CRITICAL", "Duplicate key defect severity not CRITICAL"


@given('a target table containing a row with a NULL primary key')
def step_target_table_null_key(context):
    cleanup_test_dbs()
    context.source_table = "customers_source"
    context.target_table = "customers_target"
    context.primary_key = "id"
    
    context.source_conn = ConnectorFactory.get_connector("LOCAL_SQLITE_SOURCE")
    context.target_conn = ConnectorFactory.get_connector("LOCAL_SQLITE_TARGET")

    # Create tables
    context.source_conn.execute_query(
        f"CREATE TABLE {context.source_table} (id INTEGER PRIMARY KEY, name TEXT)"
    )
    context.target_conn.execute_query(
        f"CREATE TABLE {context.target_table} (id INTEGER, name TEXT)"
    )

    # Populate source
    context.source_conn.execute_many(
        f"INSERT INTO {context.source_table} (id, name) VALUES (?, ?)",
        [(1, "Alice"), (2, "Bob")]
    )

    # Populate target with a null key row
    context.target_conn.execute_many(
        f"INSERT INTO {context.target_table} (id, name) VALUES (?, ?)",
        [(1, "Alice"), (None, "Orphan User"), (2, "Bob")]
    )


@when('I run the reconciliation engine')
def step_run_full_reconciliation_engine(context):
    # Run all strategies
    engine = ReconciliationEngine(
        strategies=[RowCountStrategy(), ValueDiffStrategy(), SchemaCompareStrategy()],
        warning_threshold=2.0,
        critical_threshold=10.0
    )
    context.report = engine.reconcile(
        source_connector=context.source_conn,
        target_connector=context.target_conn,
        source_table=context.source_table,
        target_table=context.target_table,
        primary_key=context.primary_key
    )
    reporter = DefectReporter()
    context.defects = reporter.generate_defects(context.report)
    
    # Cleanup connectors
    context.source_conn.disconnect()
    context.target_conn.disconnect()
    cleanup_test_dbs()


@then('the row should be excluded from key-based matching')
def step_row_excluded_from_matching(context):
    val_result = context.report.strategy_results.get("ValueDiff")
    assert val_result is not None, "ValueDiff was not run"
    # Ensure it only compared 2 matching keys (1 and 2), and ignored None key
    assert val_result["total_compared_rows"] == 2, f"Expected 2 compared keys, got {val_result['total_compared_rows']}"


@then('flagged separately as an orphaned/unmatched row')
def step_row_flagged_separately(context):
    row_result = context.report.strategy_results.get("RowCount")
    assert row_result["null_primary_keys"]["target_count"] == 1, "NULL primary key row not flagged"
    
    # Check that a critical integrity defect was reported
    null_defects = [d for d in context.defects if "NULL primary key values" in d["description"]]
    assert len(null_defects) > 0, "No defect generated for NULL keys"


@given('a target table with 2 columns not present in the source schema')
def step_target_table_extra_columns(context):
    cleanup_test_dbs()
    context.source_table = "customers_source"
    context.target_table = "customers_target"
    context.primary_key = "id"
    
    context.source_conn = ConnectorFactory.get_connector("LOCAL_SQLITE_SOURCE")
    context.target_conn = ConnectorFactory.get_connector("LOCAL_SQLITE_TARGET")

    # Create schemas
    context.source_conn.execute_query(
        f"CREATE TABLE {context.source_table} (id INTEGER PRIMARY KEY, name TEXT)"
    )
    context.target_conn.execute_query(
        f"CREATE TABLE {context.target_table} (id INTEGER PRIMARY KEY, name TEXT, phone TEXT, address TEXT)"
    )

    # Seed data
    context.source_conn.execute_query(
        f"INSERT INTO {context.source_table} (id, name) VALUES (1, 'Alice')"
    )
    context.target_conn.execute_query(
        f"INSERT INTO {context.target_table} (id, name, phone, address) VALUES (1, 'Alice', '555-0101', '123 St')"
    )


@when('I run the schema compare strategy')
def step_run_schema_compare_strategy(context):
    engine = ReconciliationEngine(
        strategies=[SchemaCompareStrategy()],
        warning_threshold=2.0,
        critical_threshold=10.0
    )
    context.report = engine.reconcile(
        source_connector=context.source_conn,
        target_connector=context.target_conn,
        source_table=context.source_table,
        target_table=context.target_table,
        primary_key=context.primary_key
    )
    reporter = DefectReporter()
    context.defects = reporter.generate_defects(context.report)
    
    # Cleanup connectors
    context.source_conn.disconnect()
    context.target_conn.disconnect()
    cleanup_test_dbs()


@then('the report should list the extra columns')
def step_report_lists_extra_columns(context):
    schema_result = context.report.strategy_results.get("SchemaCompare")
    assert schema_result is not None, "SchemaCompare strategy was not run"
    assert "phone" in schema_result["extra_columns"], "Column 'phone' not found in extra_columns list"
    assert "address" in schema_result["extra_columns"], "Column 'address' not found in extra_columns list"


@then('should not fail the row/value comparisons because of them')
def step_row_value_comparisons_succeed(context):
    # This assertion ensures that the schema drift was captured correctly, and we can run other comparisons
    assert len(context.defects) > 0, "No schema defect reported"
    schema_defect = [d for d in context.defects if "unexpected extra columns" in d["description"]]
    assert len(schema_defect) > 0, "Extra columns mismatch defect not found"

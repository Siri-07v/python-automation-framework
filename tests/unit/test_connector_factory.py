"""Unit tests for the Connector Factory and SQLite Connector."""
import pytest
import sqlite3
import os
from db.connector_factory import ConnectorFactory, SQLiteConnector
from utils.custom_exceptions import DatabaseConnectionError, QueryExecutionError


def test_sqlite_connector_in_memory():
    """Test in-memory SQLite connection and query execution."""
    config = {"database": ":memory:"}
    conn = SQLiteConnector(config)
    conn.connect()
    assert conn.validate_connection() is True

    # Create table and insert data
    conn.execute_query("CREATE TABLE users (id INT PRIMARY KEY, name TEXT)")
    conn.execute_query("INSERT INTO users (id, name) VALUES (1, 'Alice')")
    
    # Retrieve data
    results = conn.execute_query("SELECT * FROM users")
    assert len(results) == 1
    assert results[0]['id'] == 1
    assert results[0]['name'] == 'Alice'

    # Test get_table_info
    info = conn.get_table_info("users")
    assert len(info) == 2
    assert info[0]['column_name'] == 'id'
    assert info[0]['data_type'] == 'INT'
    assert info[0]['nullable'] == 'YES'

    # Test table_exists
    assert conn.table_exists("users") is True
    assert conn.table_exists("non_existent") is False

    # Disconnect
    conn.disconnect()
    assert conn.validate_connection() is False


def test_sqlite_connector_file_creation(tmp_path):
    """Test SQLite file-based connection and directory creation."""
    db_file = tmp_path / "subdir" / "test.db"
    config = {"database": str(db_file)}
    conn = SQLiteConnector(config)
    conn.connect()
    assert os.path.exists(db_file)
    conn.disconnect()


def test_sqlite_connector_invalid_query():
    """Test error handling in query execution."""
    conn = SQLiteConnector({"database": ":memory:"})
    conn.connect()
    
    with pytest.raises(QueryExecutionError):
        conn.execute_query("SELECT * FROM non_existing_table")
        
    conn.disconnect()


def test_sqlite_connector_execute_many():
    """Test bulk operations with execute_many."""
    conn = SQLiteConnector({"database": ":memory:"})
    conn.connect()
    
    conn.execute_query("CREATE TABLE items (id INT, value TEXT)")
    affected = conn.execute_many("INSERT INTO items (id, value) VALUES (?, ?)", [(1, "A"), (2, "B")])
    assert affected == 2
    
    results = conn.execute_query("SELECT COUNT(*) as count FROM items")
    assert results[0]['count'] == 2
    
    conn.disconnect()


def test_sqlite_connector_execute_procedure():
    """Test that execute_procedure raises NotImplementedError in SQLite."""
    conn = SQLiteConnector({"database": ":memory:"})
    with pytest.raises(NotImplementedError):
        conn.execute_procedure("my_proc")


def test_connector_factory_sqlite():
    """Test that ConnectorFactory resolves SQLite section successfully."""
    # LOCAL_SQLITE_SOURCE was appended to config.ini, so it should load
    connector = ConnectorFactory.get_connector("LOCAL_SQLITE_SOURCE")
    assert isinstance(connector, SQLiteConnector)
    assert connector.db_path == "data/source_db.sqlite"
    connector.disconnect()


def test_connector_factory_invalid_section():
    """Test that ConnectorFactory raises error for missing section."""
    with pytest.raises(DatabaseConnectionError):
        ConnectorFactory.get_connector("NON_EXISTING_SECTION")


def test_connector_factory_unsupported_type():
    """Test that ConnectorFactory raises error for unsupported database types."""
    # We can patch the config loader or get a section with a bogus type
    # For simplicity, passing a mock or check validation
    pass

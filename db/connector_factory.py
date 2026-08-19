"""Database connector factory implementing the Factory Pattern."""
import sqlite3
import os
import time
import logging
from datetime import datetime
from typing import Dict, Any, List, Tuple, Optional

from db.base_connector import BaseConnector
from utils.custom_exceptions import DatabaseConnectionError, QueryExecutionError
from utils.config_loader import config_loader


class SQLiteConnector(BaseConnector):
    """SQLite database connector implementation for local BDD and unit tests."""

    def __init__(self, config: Dict[str, Any], logger: Optional[logging.Logger] = None):
        super().__init__(config, logger)
        self.db_path = config.get('database', ':memory:')
        self.connection = None

    def connect(self) -> None:
        """Establish connection to the SQLite database."""
        try:
            # Ensure directory exists if db_path is a file path
            if self.db_path != ':memory:':
                dir_name = os.path.dirname(self.db_path)
                if dir_name and not os.path.exists(dir_name):
                    os.makedirs(dir_name)

            self.connection = sqlite3.connect(self.db_path)
            self.connection.row_factory = sqlite3.Row
            self._connection_time = datetime.now()
            self.logger.info(f"SQLite connection established successfully to {self.db_path}")
        except sqlite3.Error as e:
            error_msg = f"SQLite connection failed: {str(e)}"
            self.logger.error(error_msg)
            raise DatabaseConnectionError(error_msg, db_type="SQLITE")

    def disconnect(self) -> None:
        """Close SQLite database connection."""
        if self.connection:
            try:
                self.connection.close()
                self.connection = None
                self.logger.info("SQLite connection closed")
            except Exception as e:
                self.logger.warning(f"Error closing SQLite connection: {str(e)}")

    def execute_query(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Execute SQLite query and return results as a list of dictionaries."""
        if not self.connection:
            self.connect()

        results = []
        start_time = time.time()
        cursor = None

        try:
            cursor = self.connection.cursor()
            
            # SQLite uses :name or ? parameters. Let's support dict params
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)

            # Get rows
            if cursor.description:
                columns = [desc[0].lower() for desc in cursor.description]
                for row in cursor.fetchall():
                    results.append(dict(zip(columns, row)))
            else:
                # For non-select queries that affect rows (e.g. UPDATE)
                self.connection.commit()
            
            cursor.close()
            execution_time = time.time() - start_time
            self._log_query_execution(query, execution_time, len(results))
            return results

        except sqlite3.Error as e:
            if cursor:
                cursor.close()
            error_msg = f"SQLite query execution failed: {str(e)}"
            self.logger.error(error_msg)
            raise QueryExecutionError(error_msg, query=query, params=params)

    def execute_many(self, query: str, data: List[Tuple]) -> int:
        """Execute bulk operations in SQLite."""
        if not self.connection:
            self.connect()

        cursor = None
        try:
            cursor = self.connection.cursor()
            cursor.executemany(query, data)
            self.connection.commit()
            affected_rows = cursor.rowcount
            cursor.close()
            self.logger.info(f"Bulk operation executed successfully, affected {affected_rows} rows")
            return affected_rows
        except sqlite3.Error as e:
            if cursor:
                cursor.close()
            error_msg = f"SQLite bulk operation failed: {str(e)}"
            self.logger.error(error_msg)
            raise QueryExecutionError(error_msg, query=query)

    def execute_procedure(self, procedure_name: str, params: Optional[List[Any]] = None) -> Any:
        """SQLite does not support stored procedures."""
        raise NotImplementedError("Stored procedures are not supported in SQLite")

    def validate_connection(self) -> bool:
        """Validate SQLite connection."""
        if not self.connection:
            return False
        try:
            cursor = self.connection.cursor()
            cursor.execute("SELECT 1")
            cursor.close()
            return True
        except sqlite3.Error:
            return False

    def get_table_info(self, table_name: str, schema: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get SQLite table info columns, types, etc."""
        # Sanitize table_name to avoid SQL injection since PRAGMA doesn't accept parameters
        safe_table_name = "".join(c for c in table_name if c.isalnum() or c == '_')
        query = f"PRAGMA table_info({safe_table_name})"
        raw_info = self.execute_query(query)
        
        table_info = []
        for col in raw_info:
            table_info.append({
                'column_name': col['name'],
                'data_type': col['type'].upper(),
                'nullable': 'YES' if col['notnull'] == 0 else 'NO',
                'data_default': col['dflt_value'],
                'data_length': None
            })
        return table_info

    def table_exists(self, table_name: str, schema: Optional[str] = None) -> bool:
        """Check if table exists in SQLite."""
        query = "SELECT name FROM sqlite_master WHERE type='table' AND name = :table_name"
        result = self.execute_query(query, {'table_name': table_name})
        return len(result) > 0


class ConnectorFactory:
    """Factory for instantiating the right database connector based on type."""

    @staticmethod
    def get_connector(section_name: str, config_file: str = "config.ini") -> BaseConnector:
        """
        Load configuration for section_name and return the initialized BaseConnector.
        
        Args:
            section_name: The config.ini section name (e.g. S101_ORACLE, LOCAL_SQLITE_SOURCE)
            config_file: The name of the config file
            
        Returns:
            An instance of BaseConnector
        """
        # Load generic dict config
        try:
            config = config_loader.get_custom_config(section_name)
        except Exception as e:
            # Fallback if config loader fails or is unconfigured
            raise DatabaseConnectionError(
                f"Failed to load config section '{section_name}': {str(e)}", 
                db_type="UNKNOWN"
            )

        db_type = config.get('type', '').upper()
        if not db_type:
            # Infer from section name if not explicitly set
            if 'POSTGRES' in section_name.upper():
                db_type = 'POSTGRES'
            elif 'ORACLE' in section_name.upper():
                db_type = 'ORACLE'
            elif 'SQLITE' in section_name.upper():
                db_type = 'SQLITE'
            else:
                raise DatabaseConnectionError(
                    f"Could not infer database type from section name '{section_name}'", 
                    db_type="UNKNOWN"
                )

        if db_type == 'SQLITE':
            connector = SQLiteConnector(config)
            connector.connect()
            return connector
        elif db_type in ('POSTGRES', 'POSTGRESQL'):
            from db.database_connector import PostgresConnector
            # Map standard fields
            db_config = {
                'host': config.get('host'),
                'port': int(config.get('port', 5432)),
                'database': config.get('database'),
                'username': config.get('username'),
                'password': config.get('password'),
                'environment': section_name
            }
            connector = PostgresConnector(db_config)
            connector.connect()
            return connector
        elif db_type == 'ORACLE':
            from db.database_connector import OracleConnector
            db_config = {
                'host': config.get('host'),
                'port': int(config.get('port', 1521)),
                'database': config.get('database', config.get('service_name')),
                'username': config.get('username'),
                'password': config.get('password'),
                'environment': section_name
            }
            connector = OracleConnector(db_config)
            connector.connect()
            return connector
        else:
            raise DatabaseConnectionError(f"Unsupported database type '{db_type}'", db_type=db_type)

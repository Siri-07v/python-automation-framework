"""Reconciliation engine orchestrating database comparison strategies."""
import json
import logging
from typing import Dict, Any, List, Optional
import pandas as pd

from db.base_connector import BaseConnector
from db.comparison_strategy import ComparisonStrategy


class ReconciliationReport:
    """Object representing the final structured reconciliation report."""

    def __init__(self):
        self.source_table: str = ""
        self.target_table: str = ""
        self.primary_key: str = ""
        self.source_info: Dict[str, Any] = {}
        self.target_info: Dict[str, Any] = {}
        self.strategy_results: Dict[str, Any] = {}
        self.severity_score: float = 0.0
        self.status: str = "PASS"  # PASS, WARNING, CRITICAL
        self.metadata: Dict[str, Any] = {}

    def to_dict(self) -> Dict[str, Any]:
        """Convert the report to a dictionary structure."""
        return {
            "source_table": self.source_table,
            "target_table": self.target_table,
            "primary_key": self.primary_key,
            "source_info": self.source_info,
            "target_info": self.target_info,
            "strategy_results": self.strategy_results,
            "severity_score": self.severity_score,
            "status": self.status,
            "metadata": self.metadata
        }

    def to_json(self, indent: int = 4) -> str:
        """Serialise the report to a JSON string."""
        return json.dumps(self.to_dict(), indent=indent)


class ReconciliationReportBuilder:
    """Builder pattern implementation for constructing ReconciliationReport."""

    def __init__(self):
        self._report = ReconciliationReport()

    def set_sources(
        self, 
        source_table: str, 
        target_table: str, 
        primary_key: str, 
        source_info: Dict[str, Any], 
        target_info: Dict[str, Any]
    ) -> 'ReconciliationReportBuilder':
        self._report.source_table = source_table
        self._report.target_table = target_table
        self._report.primary_key = primary_key
        self._report.source_info = source_info
        self._report.target_info = target_info
        return self

    def add_strategy_result(self, strategy_name: str, result: Dict[str, Any]) -> 'ReconciliationReportBuilder':
        self._report.strategy_results[strategy_name] = result
        return self

    def set_severity_score(self, score: float) -> 'ReconciliationReportBuilder':
        self._report.severity_score = round(score, 2)
        return self

    def set_status(self, status: str) -> 'ReconciliationReportBuilder':
        self._report.status = status
        return self

    def set_metadata(self, metadata: Dict[str, Any]) -> 'ReconciliationReportBuilder':
        self._report.metadata.update(metadata)
        return self

    def build(self) -> ReconciliationReport:
        return self._report


class ReconciliationEngine:
    """Engine that coordinates comparison strategies and scores database reconciliation."""

    def __init__(
        self, 
        strategies: List[ComparisonStrategy],
        weights: Optional[Dict[str, float]] = None,
        warning_threshold: float = 2.0,
        critical_threshold: float = 10.0,
        logger: Optional[logging.Logger] = None
    ):
        """
        Initialize the Reconciliation Engine.
        
        Args:
            strategies: List of ComparisonStrategy concrete implementations
            weights: Weights per strategy for severity calculation (defaults to equal weighting)
            warning_threshold: Warning severity percentage threshold
            critical_threshold: Critical severity percentage threshold
            logger: Custom logger instance
        """
        self.strategies = strategies
        self.weights = weights or {s.name(): 1.0 for s in strategies}
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
        self.logger = logger or logging.getLogger(__name__)

    def reconcile(
        self,
        source_connector: BaseConnector,
        target_connector: BaseConnector,
        source_table: str,
        target_table: str,
        primary_key: str,
        **kwargs
    ) -> ReconciliationReport:
        """
        Orchestrate comparison strategies between source and target tables.
        
        Args:
            source_connector: BaseConnector for source DB
            target_connector: BaseConnector for target DB
            source_table: Table name on source
            target_table: Table name on target
            primary_key: Matching unique key
            **kwargs: Extra parameters like omit_columns, omit_values
        """
        self.logger.info(f"Starting reconciliation: {source_table} -> {target_table} (Key: {primary_key})")

        # 1. Load Data
        source_df = self._load_data(source_connector, source_table)
        target_df = self._load_data(target_connector, target_table)

        # Build Report Builder
        builder = ReconciliationReportBuilder()
        builder.set_sources(
            source_table=source_table,
            target_table=target_table,
            primary_key=primary_key,
            source_info=source_connector.get_connection_info(),
            target_info=target_connector.get_connection_info()
        )

        # 2. Run Strategies
        score_sum = 0.0
        weight_sum = 0.0

        for strategy in self.strategies:
            try:
                self.logger.info(f"Running strategy: {strategy.name()}")
                result = strategy.compare(source_df, target_df, primary_key, **kwargs)
                builder.add_strategy_result(strategy.name(), result)

                # Aggregate severity score
                weight = self.weights.get(strategy.name(), 1.0)
                drift_pct = result.get("drift_percentage", 0.0)
                
                score_sum += (drift_pct * weight)
                weight_sum += weight
            except Exception as e:
                self.logger.error(f"Strategy {strategy.name()} failed: {str(e)}")
                builder.add_strategy_result(strategy.name(), {"error": str(e), "drift_percentage": 100.0})
                weight = self.weights.get(strategy.name(), 1.0)
                score_sum += (100.0 * weight)
                weight_sum += weight

        # 3. Calculate Overall Severity Score
        overall_severity = (score_sum / weight_sum) if weight_sum > 0 else 0.0
        builder.set_severity_score(overall_severity)

        # 4. Map Status
        if overall_severity >= self.critical_threshold:
            status = "CRITICAL"
        elif overall_severity >= self.warning_threshold:
            status = "WARNING"
        else:
            status = "PASS"
        builder.set_status(status)

        # Metadata
        builder.set_metadata({
            "warning_threshold": self.warning_threshold,
            "critical_threshold": self.critical_threshold,
            "columns_compared": [c for c in source_df.columns if c in target_df.columns and c != primary_key]
        })

        report = builder.build()
        self.logger.info(f"Reconciliation completed with status {report.status} (Severity Score: {report.severity_score}%)")
        return report

    def _load_data(self, connector: BaseConnector, table_name: str) -> pd.DataFrame:
        """Safely fetch all columns and rows from the table name."""
        try:
            self.logger.debug(f"Fetching data from table: {table_name}")
            query = f"SELECT * FROM {table_name}"
            raw_data = connector.execute_query(query)
            if not raw_data:
                # Return empty dataframe
                return pd.DataFrame()
            return pd.DataFrame(raw_data)
        except Exception as e:
            self.logger.error(f"Failed to load table {table_name}: {str(e)}")
            raise QueryExecutionError(f"Load table {table_name} failed: {str(e)}", query=f"SELECT * FROM {table_name}")

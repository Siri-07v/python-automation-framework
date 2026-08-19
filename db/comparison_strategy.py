"""Comparison strategies implementing the Strategy Pattern."""
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Set, Union
import pandas as pd
import numpy as np


class ComparisonStrategy(ABC):
    """Abstract base class for all comparison strategies."""

    @abstractmethod
    def name(self) -> str:
        """Return the name of the strategy."""
        pass

    @abstractmethod
    def compare(
        self, 
        source_df: pd.DataFrame, 
        target_df: pd.DataFrame, 
        primary_key: str, 
        **kwargs
    ) -> Dict[str, Any]:
        """
        Compare source and target DataFrames.
        
        Args:
            source_df: Source DataFrame
            target_df: Target DataFrame
            primary_key: Name of primary key column
            **kwargs: Additional configuration parameters (e.g. omit_columns, omit_values)
            
        Returns:
            Dict containing detailed comparison results
        """
        pass


class RowCountStrategy(ComparisonStrategy):
    """Strategy to compare row counts and detect missing/extra rows."""

    def name(self) -> str:
        return "RowCount"

    def compare(
        self, 
        source_df: pd.DataFrame, 
        target_df: pd.DataFrame, 
        primary_key: str, 
        **kwargs
    ) -> Dict[str, Any]:
        source_count = len(source_df)
        target_count = len(target_df)
        difference = source_count - target_count

        # Exclude null primary keys from key-based matching
        null_source_rows = source_df[source_df[primary_key].isna()]
        null_target_rows = target_df[target_df[primary_key].isna()]
        
        # Clean DataFrames for unique key sets
        src_clean = source_df.dropna(subset=[primary_key])
        tgt_clean = target_df.dropna(subset=[primary_key])
        
        source_keys = set(src_clean[primary_key])
        target_keys = set(tgt_clean[primary_key])

        missing_keys = sorted(list(source_keys - target_keys))
        extra_keys = sorted(list(target_keys - source_keys))

        missing_count = len(missing_keys)
        extra_count = len(extra_keys)

        # Drift score is the percentage of missing and extra rows relative to source count
        drift_percentage = 0.0
        if source_count > 0:
            drift_percentage = ((missing_count + extra_count) / source_count) * 100
        elif target_count > 0:
            drift_percentage = 100.0  # From empty source to non-empty target is 100% drift

        return {
            "strategy": self.name(),
            "source_count": source_count,
            "target_count": target_count,
            "difference": difference,
            "missing_count": missing_count,
            "extra_count": extra_count,
            "missing_keys": missing_keys,
            "extra_keys": extra_keys,
            "null_primary_keys": {
                "source_count": len(null_source_rows),
                "target_count": len(null_target_rows)
            },
            "drift_percentage": min(drift_percentage, 100.0)
        }


class ValueDiffStrategy(ComparisonStrategy):
    """Strategy to compare column values for matching primary keys."""

    def name(self) -> str:
        return "ValueDiff"

    def compare(
        self, 
        source_df: pd.DataFrame, 
        target_df: pd.DataFrame, 
        primary_key: str, 
        **kwargs
    ) -> Dict[str, Any]:
        omit_columns = kwargs.get("omit_columns", [])
        omit_values = kwargs.get("omit_values", [])

        # Exclude rows with NULL primary keys
        src_clean = source_df.dropna(subset=[primary_key])
        tgt_clean = target_df.dropna(subset=[primary_key])

        # Flag duplicate primary keys
        dup_source_mask = src_clean[primary_key].duplicated()
        dup_target_mask = tgt_clean[primary_key].duplicated()
        
        dup_source_keys = sorted(list(set(src_clean[dup_source_mask][primary_key])))
        dup_target_keys = sorted(list(set(tgt_clean[dup_target_mask][primary_key])))

        # Drop duplicate keys for the value diff run to avoid cartesian products
        src_dedup = src_clean.drop_duplicates(subset=[primary_key], keep="first")
        tgt_dedup = tgt_clean.drop_duplicates(subset=[primary_key], keep="first")

        # Find overlapping primary keys
        source_keys = set(src_dedup[primary_key])
        target_keys = set(tgt_dedup[primary_key])
        common_keys = source_keys.intersection(target_keys)

        if not common_keys:
            return {
                "strategy": self.name(),
                "total_compared_rows": 0,
                "mismatched_count": 0,
                "mismatched_rows": [],
                "duplicate_keys": {
                    "source_count": len(dup_source_keys),
                    "target_count": len(dup_target_keys),
                    "source_keys": dup_source_keys,
                    "target_keys": dup_target_keys
                },
                "drift_percentage": 0.0
            }

        # Filter to common rows
        src_common = src_dedup[src_dedup[primary_key].isin(common_keys)].set_index(primary_key)
        tgt_common = tgt_dedup[tgt_dedup[primary_key].isin(common_keys)].set_index(primary_key)

        # Align columns
        cols_to_compare = [
            c for c in src_common.columns 
            if c in tgt_common.columns and c not in omit_columns and c != primary_key
        ]

        mismatched_rows = []
        for pk_val in sorted(list(common_keys)):
            row_mismatches = {}
            src_row = src_common.loc[pk_val]
            tgt_row = tgt_common.loc[pk_val]

            for col in cols_to_compare:
                val_s = src_row[col]
                val_t = tgt_row[col]

                # Normalise/Omit values comparison
                if self._are_values_mismatched(val_s, val_t, omit_values):
                    row_mismatches[col] = {
                        "source": self._serialize_value(val_s),
                        "target": self._serialize_value(val_t)
                    }

            if row_mismatches:
                mismatched_rows.append({
                    "primary_key": self._serialize_value(pk_val),
                    "column_mismatches": row_mismatches
                })

        total_compared = len(common_keys)
        mismatched_count = len(mismatched_rows)
        drift_percentage = (mismatched_count / total_compared) * 100 if total_compared > 0 else 0.0

        return {
            "strategy": self.name(),
            "total_compared_rows": total_compared,
            "mismatched_count": mismatched_count,
            "mismatched_rows": mismatched_rows,
            "duplicate_keys": {
                "source_count": len(dup_source_keys),
                "target_count": len(dup_target_keys),
                "source_keys": dup_source_keys,
                "target_keys": dup_target_keys
            },
            "drift_percentage": drift_percentage
        }

    def _are_values_mismatched(self, val_s: Any, val_t: Any, omit_values: List[str]) -> bool:
        """Normalize and compare values, considering omissions."""
        # Convert pandas null variants (NaN, NaT, None) to standard None
        is_s_null = pd.isna(val_s) or val_s is None
        is_t_null = pd.isna(val_t) or val_t is None

        # Check if values are in omit_values list
        str_s = str(val_s).strip() if not is_s_null else "NULL"
        str_t = str(val_t).strip() if not is_t_null else "NULL"

        # standardise representation of nulls in omit list
        normalized_omit = [str(o).strip().upper() for o in omit_values]
        
        # Check if either value is in the omit list
        if str_s.upper() in normalized_omit or (is_s_null and "NULL" in normalized_omit):
            val_s_omitted = True
        else:
            val_s_omitted = False

        if str_t.upper() in normalized_omit or (is_t_null and "NULL" in normalized_omit):
            val_t_omitted = True
        else:
            val_t_omitted = False

        # If both are omitted or one is omitted while matching the other
        if val_s_omitted and val_t_omitted:
            return False
        
        if is_s_null and is_t_null:
            return False
        if is_s_null or is_t_null:
            # If one is null and null is omitted
            if is_s_null and val_t_omitted:
                return False
            if is_t_null and val_s_omitted:
                return False
            return True

        # Number normalization (e.g. compare float 1.0 to int 1)
        try:
            float_s = float(val_s)
            float_t = float(val_t)
            # Use small epsilon tolerance for float comparisons
            return not np.isclose(float_s, float_t, atol=1e-9)
        except (ValueError, TypeError):
            pass

        # String whitespace trimming normalization
        if isinstance(val_s, str) and isinstance(val_t, str):
            return val_s.strip() != val_t.strip()

        # Fallback to direct comparison
        return val_s != val_t

    def _serialize_value(self, val: Any) -> Any:
        """Convert numpy/pandas types to native Python types for JSON compatibility."""
        if pd.isna(val):
            return None
        if isinstance(val, (np.integer, np.int64)):
            return int(val)
        if isinstance(val, (np.floating, np.float64)):
            return float(val)
        if isinstance(val, (pd.Timestamp, np.datetime64)):
            return str(val)
        return val


class SchemaCompareStrategy(ComparisonStrategy):
    """Strategy to compare source and target schemas."""

    def name(self) -> str:
        return "SchemaCompare"

    def compare(
        self, 
        source_df: pd.DataFrame, 
        target_df: pd.DataFrame, 
        primary_key: str, 
        **kwargs
    ) -> Dict[str, Any]:
        source_cols = set(source_df.columns)
        target_cols = set(target_df.columns)

        missing_columns = sorted(list(source_cols - target_cols))
        extra_columns = sorted(list(target_cols - source_cols))
        common_columns = source_cols.intersection(target_cols)

        # Compare column types for shared columns
        type_mismatches = {}
        for col in sorted(list(common_columns)):
            src_type = str(source_df[col].dtype)
            tgt_type = str(target_df[col].dtype)

            # Normalise basic pandas dtype categories
            if self._is_type_mismatch(src_type, tgt_type):
                type_mismatches[col] = {
                    "source_type": src_type,
                    "target_type": tgt_type
                }

        # Drift score: percentage of mismatched columns out of source column count
        drift_count = len(missing_columns) + len(extra_columns) + len(type_mismatches)
        total_cols = len(source_cols)
        drift_percentage = (drift_count / total_cols) * 100 if total_cols > 0 else 0.0

        return {
            "strategy": self.name(),
            "source_columns": sorted(list(source_cols)),
            "target_columns": sorted(list(target_cols)),
            "missing_columns": missing_columns,
            "extra_columns": extra_columns,
            "type_mismatches": type_mismatches,
            "drift_percentage": min(drift_percentage, 100.0)
        }

    def _is_type_mismatch(self, type_s: str, type_t: str) -> bool:
        """Check if dtypes are functionally mismatched."""
        # Treat numeric types (int, float) as compatible if normalisable,
        # but warn if they are totally distinct (e.g. object/string vs int)
        numeric_patterns = ('int', 'float', 'number')
        is_s_num = any(p in type_s for p in numeric_patterns)
        is_t_num = any(p in type_t for p in numeric_patterns)
        
        if is_s_num and is_t_num:
            return False  # Both numeric, allow normalisation in ValueDiff
        
        # Treat object and category/string as compatible
        string_patterns = ('object', 'string', 'category')
        is_s_str = any(p in type_s for p in string_patterns)
        is_t_str = any(p in type_t for p in string_patterns)

        if is_s_str and is_t_str:
            return False

        return type_s != type_t

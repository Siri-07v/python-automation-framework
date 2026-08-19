Feature: SQL Data Reconciliation and Drift Detection
  As a QA engineer
  I want to detect and score data drift between two tables
  So that I can catch silent data integrity issues before they reach production

  Background:
    Given I load configuration from "config.ini"

  @database @reconciliation @smoke
  Scenario: Detect row count mismatch between source and target tables
    Given a source table "customers_source" and target table "customers_target"
    And source table has 10 rows and target table has 8 rows
    When I run the row count comparison strategy
    Then the reconciliation report should flag a row count difference
    And the severity score should reflect the percentage of missing rows

  @database @reconciliation @regression
  Scenario: Detect value-level drift in matched rows
    Given source and target tables with 100 matching primary keys
    And 5 rows have been intentionally modified in the target table
    When I run the value diff comparison strategy
    Then the report should identify exactly 5 mismatched rows
    And list which columns differ for each mismatched row

  @database @reconciliation @negative
  Scenario: Handle duplicate primary keys in the target table
    Given a source table with unique primary keys
    And a target table with a duplicated primary key value
    When I run the value diff comparison strategy
    Then the engine should not crash
    And the report should flag the duplicate key as a data integrity issue

  @database @reconciliation @negative
  Scenario: Handle NULL values in primary key columns
    Given a target table containing a row with a NULL primary key
    When I run the reconciliation engine
    Then the row should be excluded from key-based matching
    And flagged separately as an orphaned/unmatched row

  @database @reconciliation @negative
  Scenario: Handle a target table with unexpected extra columns
    Given a target table with 2 columns not present in the source schema
    When I run the schema compare strategy
    Then the report should list the extra columns
    And should not fail the row/value comparisons because of them

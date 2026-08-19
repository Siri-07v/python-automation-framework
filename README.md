# Unified BDD Test Automation Framework & SQL Reconciliation Engine

An enterprise-grade test automation and data quality assurance framework built with Python. This framework supports end-to-end BDD testing across REST APIs, SQL databases (Oracle, PostgreSQL, SQLite), NoSQL databases (MongoDB), AWS infrastructure (S3, SQS), and message queue brokers (Kafka, IBM MQ, RabbitMQ). 

At its core, it features a **Dialect-Agnostic Database Reconciliation & Drift Detection Engine** that automates schema verification, row-count mismatch detection, and cell-by-cell value comparisons across disparate data systems, translating raw inconsistencies into structured, triageable developer bug reports.

---

## 📋 Table of Contents
1. [Problem Statement & Motivation](#-problem-statement--motivation)
2. [Key Features](#-key-features)
3. [Architecture & Workflow](#-architecture--workflow)
4. [Tech Stack](#-tech-stack)
5. [Project Structure](#-project-structure)
6. [Prerequisites](#-prerequisites)
7. [Installation & Virtual Environment](#-installation--virtual-environment)
8. [Configuration & Environment Setup](#-configuration--environment-setup)
9. [Running Tests](#-running-tests)
10. [CLI Runner Utility](#-cli-runner-utility)
11. [Data Reconciliation & Drift Detection Deep Dive](#-data-reconciliation--drift-detection-deep-dive)
12. [Documentation & Heuristic Artifacts](#-documentation--heuristic-artifacts)
13. [Future Enhancements](#-future-enhancements)

---

## 💡 Problem Statement & Motivation

In modern distributed microservices and multi-region database architectures, maintaining data integrity is a major operational challenge. Silent data corruption and database drift regularly occur due to:
* **Network Failures & Sync Latency**: Intermittent connectivity causing data replication pipelines to drop inserts or delay updates.
* **Migration Omissions**: Schema upgrades missing indices, constraints, or columns during blue-green database deployments.
* **Uncoordinated Patches**: Developers manually modifying local database tables (e.g., adding test columns or altering dtypes) causing inconsistencies.

Detecting these gaps manually is extremely slow and error-prone. This project provides an automated, test-driven solution by introducing BDD-driven test scenarios and a programmatic SQL reconciliation engine. The engine analyzes row mismatches, compares schemas, performs precise value checks, calculates overall drift severity scores, and structures failures into detailed bug reports featuring automatically generated root cause hypotheses.

---

## 🌟 Key Features

* **Multi-Database Support**: Dialect-agnostic SQL integration (Oracle, Postgres, local SQLite) using SQLAlchemy and MongoDB NoSQL support.
* **Database Reconciliation Engine**: 
  * **Strategy Pattern-Driven Comparisons**: Separates comparison routines (Row Count, Cell Value, and Schema).
  * **Precision-Aware Matching**: Epsilon tolerance (`1e-9`) for floating-point values and string normalization (whitespace trimming).
  * **Data Integrity Checks**: Isolates and flags duplicated primary keys and NULL-key records during value-level audits.
* **BDD Capabilities**: Human-readable test scenarios using Behave, mapping business requirements directly to functional test assertions.
* **Automated Defect Triage**: Generates machine-readable (JSON) and developer-readable (Markdown) bug reports complete with unique IDs, affected row samples, and hypothesized failure root causes.
* **REST API Audits**: Standard client for HTTP endpoints, validating response schema against predefined draft JSON schemas.
* **AWS Integration**: Interacts with SQS message queues and S3 object storage bucket structures, supporting SQS-to-SQL data sync validations.
* **Enterprise Reporting**: Generates standard HTML reports, JUnit XML files for CI/CD metrics, and application log directories categorized by component.

---

## 🏗️ Architecture & Workflow

The SQL Data Reconciliation framework leverages the **Strategy Pattern** to compare databases and the **Factory Pattern** to establish connection sessions:

```mermaid
graph TD
    subgraph Data Loading Phase
        A[config.ini / .env] --> B(ConnectorFactory)
        B --> C[Source DB Connector]
        B --> D[Target DB Connector]
        C --> E[(Source Table)]
        D --> F[(Target Table)]
    end

    subgraph Orchestration & Comparison
        E --> G(Pandas DataFrame: Source)
        F --> H(Pandas DataFrame: Target)
        G --> I[ReconciliationEngine]
        H --> I
        I --> J[RowCountStrategy]
        I --> K[ValueDiffStrategy]
        I --> L[SchemaCompareStrategy]
    end

    subgraph Reporting & Triage
        J --> M[Strategy Results & Drift Scores]
        K --> M
        L --> M
        M --> N[Overall Severity Score Calculation]
        N --> O[DefectReporter]
        O --> P[Structured Defect Log: JSON/MD]
        O --> Q[HTML & JUnit Reports via Behave]
    end
```

### Core Pipeline Components
1. **ConnectorFactory**: Instantiates the correct database wrapper class (e.g., `SQLiteConnector`, `PostgresConnector`) based on the section key configured in `config/config.ini`.
2. **ReconciliationEngine**: Manages the comparison process. It fetches target datasets as Pandas DataFrames, executes registered strategies, aggregates individual drift statistics, and round-scores overall drift severity.
3. **Comparison Strategies**:
   * [RowCountStrategy](file:///c:/Users/siri0/python-automation-framework/db/comparison_strategy.py#L39): Analyzes set-differences on key columns to identify missing and extra primary keys.
   * [ValueDiffStrategy](file:///c:/Users/siri0/python-automation-framework/db/comparison_strategy.py#L97): Aligns matching keys, normalizes columns (numeric, type, whitespace), applies exclusions, and audits matching cells.
   * [SchemaCompareStrategy](file:///c:/Users/siri0/python-automation-framework/db/comparison_strategy.py#L266): Compares columns names, checks for missing/extra columns, and validates datatype compatibility.
4. **DefectReporter**: Parses results to produce structured issues (`DEF-XXXX`), tagging them by severity (`CRITICAL`/`WARNING`) and appending reproduction instructions.

---

## 🛠️ Tech Stack

| Dependency | Purpose | Details |
| :--- | :--- | :--- |
| **Python 3.8+** | Primary Language | Core runtime for testing framework |
| **Behave** | BDD Framework | Interprets cucumber/gherkin specifications |
| **Pytest** | Unit Testing | Validates internal utility modules & connector classes |
| **Pandas & NumPy** | Data Wrangling | Fast dataframe alignment, dtype checks, & comparison arithmetic |
| **SQLAlchemy** | SQL Connector | Abstracted connectivity to PostgreSQL, Oracle, & SQLite |
| **PyMongo** | MongoDB Driver | CRUD and connection scenarios for MongoDB NoSQL tests |
| **Boto3** | AWS SDK | Interacts with SQS queues and S3 file directories |
| **Requests** | HTTP Client | REST API endpoints checking with timeout & session support |
| **PyMQI** | WebSphere MQ | Integration with IBM MQ message routing pipelines |
| **Kafka-Python**| Kafka Client | Produces and consumes Kafka streaming event messages |
| **Faker** | Mock Data | Seeds synthetic, randomized tables for reconciliation BDD tests |
| **jsonschema** | API Schema | Checks JSON schema structure constraints |

---

## 📂 Project Structure

```
.
├── api/                           # REST API client and schema validator modules
│   ├── json_validator.py
│   └── rest_client.py
├── aws/                           # AWS connection helper adapters (S3, SQS, SQS-SQL integration)
│   ├── s3_connector.py
│   ├── sql_integration.py
│   └── sqs_connector.py
├── config/                        # Shared environment configurations and parameters
│   ├── config.ini                 # Core connection strings and query definitions
│   └── environments.yaml          # Alternate environments mapping
├── data/                          # Input mock data, schema files, and SQLite target testing databases
│   ├── input/
│   └── schemas/
├── db/                            # Core SQL database connections, strategy classes, & reconciliation logic
│   ├── base_connector.py          # Abstract base DB connector
│   ├── comparison_strategy.py     # RowCount, ValueDiff, and SchemaCompare strategy implementations
│   ├── connector_factory.py       # Factory pattern loader returning SQLITE/POSTGRES/ORACLE connectors
│   ├── database_connector.py      # Postgres and Oracle connector concrete implementations
│   ├── database_manager.py        # Abstract database manager interface
│   ├── defect_reporter.py         # Formats structured drift defects and hypotheses
│   ├── mongodb_connector.py       # MongoDB NoSQL database connector wrapper
│   └── reconciliation_engine.py   # Reconciliation Orchestrator and report builder
├── docs/                          # Detailed scenario documentation and report samples
│   ├── sample_defect_report.md
│   └── test_scenarios.md
├── features/                      # Behave BDD Feature definitions and steps
│   ├── api/
│   ├── aws/
│   ├── database/
│   │   ├── cross_database/
│   │   ├── nosql/
│   │   └── sql/                   # SQL scenarios (including data_drift_detection.feature)
│   ├── steps/                     # Glue step Python definitions mapping to features
│   └── environment.py             # Behave hooks for setup/teardown
├── logs/                          # Run logs separated by components
├── mq/                            # IBM MQ and Kafka queue operations
├── output/                        # Test report assets (JSON, XML JUnit, HTML reports)
├── scripts/                       # Click CLI command utility entry points
│   └── run.py                     # CLI wrapper for testing components (S3, SQS, DB)
├── tests/                         # Pytest unit tests for utility modules and DB logic
│   └── unit/
├── behave.ini                     # Behave default settings (reports, output, standard captures)
├── generate_requirements.py       # Python script generating standard requirements
├── requirements.txt               # Main python packages listing
└── tox.ini                        # Tox testing suite configuration
```

---

## ⚙️ Prerequisites

Ensure your host machine has:
1. **Python 3.8** or higher installed.
2. **Pip** python package installer.
3. Access credentials for relational databases (PostgreSQL/Oracle) or AWS services (if running remote integration scenarios).
4. Local testing works automatically out of the box using embedded SQLite file databases.

---

## 🚀 Installation & Virtual Environment

1. **Clone the repository**:
   ```bash
   git clone https://github.com/Siri-07v/python-automation-framework.git
   cd python-automation-framework
   ```

2. **Set up a Python virtual environment**:
   * **Windows (PowerShell)**:
     ```powershell
     python -m venv venv
     .\venv\Scripts\activate
     ```
   * **Linux / macOS**:
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```

3. **Install dependencies**:
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

---

## ⚙️ Configuration & Environment Setup

### 1. Environment Variables (`.env`)
Copy the provided template to create your local variables configuration:
```bash
cp .env.template .env
```
Open [.env](file:///c:/Users/siri0/python-automation-framework/.env) and populate the values representing your environment parameters. The values in [.env.template](file:///c:/Users/siri0/python-automation-framework/.env.template) look like this:

```ini
# Oracle Database Passwords
DEV_ORACLE_PWD=your_dev_oracle_password
QA_ORACLE_PWD=your_qa_oracle_password
PROD_ORACLE_PWD=your_prod_oracle_password

# PostgreSQL Database Passwords
DEV_POSTGRES_PWD=your_dev_postgres_password
QA_POSTGRES_PWD=your_qa_postgres_password
PROD_POSTGRES_PWD=your_prod_postgres_password

# MongoDB Database Passwords
DEV_MONGODB_PWD=your_dev_mongodb_password

# API Authentication
API_TOKEN=your_api_bearer_token

# MQ Authentication
MQ_PWD=your_mq_password

# Logging Level
LOG_LEVEL=INFO
```
*Note: Your local `.env` is listed inside `.gitignore` and will never be committed to Git.*

### 2. Database Configurations (`config/config.ini`)
The connections configurations reside in [config/config.ini](file:///c:/Users/siri0/python-automation-framework/config/config.ini). It lists host, port, database, and username details for target environments. Password values represent references to environment variables from your `.env` file (e.g., `P101_POSTGRES_PWD`).

Local testing uses the database configuration block below:
```ini
[LOCAL_SQLITE_SOURCE]
type = sqlite
database = data/source_db.sqlite

[LOCAL_SQLITE_TARGET]
type = sqlite
database = data/target_db.sqlite
```

---

## 🏃 Running Tests

The project provides unified test runner wrapper scripts (`run_tests.sh`, `run_tests.bat`, and `run_tests.ps1`) which set the environment paths, create directory parameters, execute Behave scenarios, and write structured reports inside `output/reports`.

### 1. Run BDD Scenarios (Behave)

* **Windows Command Prompt**:
  ```cmd
  run_tests.bat --features features\database\sql\data_drift_detection.feature
  ```
* **Windows PowerShell**:
  ```powershell
  .\run_tests.ps1 -Features features\database\sql\data_drift_detection.feature
  ```
* **Linux / macOS**:
  ```bash
  chmod +x run_tests.sh
  ./run_tests.sh --features features/database/sql/data_drift_detection.feature
  ```

#### Filter by Tags
Executions can target specific tags or combination logic (defined in [behave.ini](file:///c:/Users/siri0/python-automation-framework/behave.ini)):
```bash
# Run smoke tests only
behave --tags=@smoke

# Run database BDD scenarios excluding NoSQL
behave --tags="@database and not @mongodb"
```

### 2. Run Unit Tests (Pytest)
Validate core comparison strategy engines, loader utilities, and factory adapters:
```bash
# Run all unit tests
pytest tests/

# Run unit tests with detailed coverage reporting on database modules
pytest tests/unit/ -v --cov=db
```

---

## 💻 CLI Runner Utility

The repository includes a helper command-line interface, [run.py](file:///c:/Users/siri0/python-automation-framework/scripts/run.py), built using `Click`. It allows users to quickly trigger individual integrations directly from the terminal.

```bash
# General CLI Command Structure
python scripts/run.py [OPTIONS] COMMAND [ARGS]...
```

### Core CLI Examples
* **Test AWS SQS Connectivity**:
  ```bash
  python scripts/run.py test-sqs --queue-url https://sqs.us-east-1.amazonaws.com/12345/my-queue
  ```
* **Send SQS messages**:
  ```bash
  python scripts/run.py sqs-send --queue-url https://sqs.us-east-1.amazonaws.com/12345/my-queue --message '{"action":"update","id":1}'
  ```
* **Download directory from S3**:
  ```bash
  python scripts/run.py s3-download-directory --bucket my-reports-bucket --prefix customers/2026/ --local-dir data/input/
  ```
* **Drain SQS queue directly into a SQL database**:
  ```bash
  python scripts/run.py sqs-to-sql --queue-url https://sqs.us-east-1.amazonaws.com/12345/my-queue --env DEV_POSTGRES --db-type POSTGRES --table-name audit_log --delete-after-save
  ```

---

## 🔍 Data Reconciliation & Drift Detection Deep Dive

The SQL reconciliation engine performs complex validations using mathematical and structural strategies. Here is how they operate internally:

### 1. RowCountStrategy
Calculates set differences on unique keys between tables. 
* **Calculation**:
  $$\text{Drift } \% = \frac{\text{Missing Keys} + \text{Extra Keys}}{\text{Total Source Rows}} \times 100$$
* If the source table is empty and target contains rows, drift defaults to `100%`.

### 2. ValueDiffStrategy
Aligns common primary keys and performs field-by-field value validation.
* **Floating Point Epsilon**: Compares numbers using `numpy.isclose` with a tolerance margin of `1e-9` (preventing floating point noise failures).
* **Whitespace Normalization**: Automatically trims string properties (`" John Doe "` $\rightarrow$ `"John Doe"`).
* **Null Normalization**: Groups `NaN`, `NaT`, and `None` categories, treating them as uniform database `NULL` properties.
* **Exclusions**: Allows omitting specific tables columns (`omit_columns`) or skipping rows containing defined values (`omit_values`).

### 3. SchemaCompareStrategy
Validates database schema design synchronization.
* Compares column list namespaces on source and target.
* Flag discrepancies when shared column datatypes are incompatible (e.g., trying to map database integer types to string datatypes).

### 4. DefectReporter Triage Logs
When drift exceeds warning ($2.0\%$) or critical ($10.0\%$) limits, [DefectReporter](file:///c:/Users/siri0/python-automation-framework/db/defect_reporter.py#L8) aggregates the results into structured bug entries. Each defect is assigned a unique SHA-hash identifier and details:
* Affected table namespaces.
* Sample lists of primary keys containing anomalies.
* Precise replication instructions.
* **Heuristic Root Causes**: Generates logical assumptions based on failure trends. For instance, if value mismatches are confined to the `email` column, it flags a "Single-field sync failure". If row counts are lower in the target database, it flags a "Migration insertion failure".

---

## 📄 Documentation & Heuristic Artifacts

Additional documentation and sample outputs are available in the repository:
* **[docs/test_scenarios.md](file:///c:/Users/siri0/python-automation-framework/docs/test_scenarios.md)**: Details the Requirement Traceability Matrix (RTM) mapping row mismatches, schema checks, duplicate key handling, and null-key filtering to specific BDD tests.
* **[docs/sample_defect_report.md](file:///c:/Users/siri0/python-automation-framework/docs/sample_defect_report.md)**: Displays a completed Markdown export report illustrating the generated summary statistics table, severity scoring, and structured open defects.

---

## 🚀 Future Enhancements

* **Auto-Remediation (Self-Healing)**: Enable the reconciliation engine to generate SQL scripts (`INSERT`/`UPDATE` patches) that synchronize target tables back with the source.
* **Real-time Drift Alerts**: Integrate Slack/Teams webhooks inside the [DefectReporter](file:///c:/Users/siri0/python-automation-framework/db/defect_reporter.py#L8) to trigger immediate alerts upon critical database drift detection.
* **Branch-Based Schema Diffing**: Extend schema validation to parse DDL SQL schema migration files across Git repository branches before changes are applied to staging environments.
* **Parallel Strategy Execution**: Utilize Python multithreading routines to run row, schema, and value-level audits concurrently on large datasets.
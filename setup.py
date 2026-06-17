"""Automated setup script for the BO Report Distribution Demo.

Creates schema, tables, sample data, and configures the environment.

Usage:
    pip install databricks-sdk
    python setup.py
"""

import json
import time
from databricks.sdk import WorkspaceClient

# ── CONFIGURE THESE ──
CATALOG = "your_catalog"  # Change to your catalog
SCHEMA = "bo_report_demo"
WH_ID = "your_warehouse_id"  # Your SQL warehouse ID

# ── Connect ──
w = WorkspaceClient()
print(f"Connected to: {w.config.host}")

# ── 1. Create Schema ──
print("\n1. Creating schema...")
try:
    w.schemas.create(name=SCHEMA, catalog_name=CATALOG,
                     comment="BO Report Distribution Demo — Config-driven per-recipient report delivery")
    print(f"   Created: {CATALOG}.{SCHEMA}")
except Exception as e:
    if "ALREADY_EXISTS" in str(e):
        print(f"   Already exists: {CATALOG}.{SCHEMA}")
    else:
        raise

FULL = f"{CATALOG}.{SCHEMA}"

# ── 2. Create Tables ──
print("\n2. Creating tables...")

tables_sql = [
    # Recipient config
    f"""CREATE TABLE IF NOT EXISTS {FULL}.recipient_config (
        recipient_id INT, recipient_name STRING, email STRING, company STRING,
        region STRING, report_type STRING, filter_column STRING, filter_value STRING,
        format STRING, is_active BOOLEAN,
        filters STRING COMMENT 'JSON array of filter conditions'
    )""",
    # Portfolio data
    f"""CREATE TABLE IF NOT EXISTS {FULL}.portfolio_data (
        portfolio_id INT, region STRING, client_name STRING, portfolio_type STRING,
        total_cases INT, total_outstanding_eur DOUBLE, collected_eur DOUBLE,
        collection_rate DOUBLE, avg_days_to_collect INT, month_date DATE
    )""",
    # Collection report
    f"""CREATE TABLE IF NOT EXISTS {FULL}.collection_report (
        report_id INT, region STRING, month_date DATE, new_cases INT,
        closed_cases INT, total_collected_eur DOUBLE, recovery_rate DOUBLE,
        avg_resolution_days INT, top_performer STRING
    )""",
    # Audit log
    f"""CREATE TABLE IF NOT EXISTS {FULL}.delivery_audit_log (
        delivery_id STRING NOT NULL, recipient_id INT NOT NULL,
        recipient_name STRING NOT NULL, email STRING NOT NULL,
        report_type STRING NOT NULL, region_filter STRING,
        format STRING NOT NULL, row_count INT, file_size_bytes INT,
        status STRING NOT NULL, error_message STRING,
        delivered_at TIMESTAMP NOT NULL, execution_duration_ms INT
    )""",
]

for sql in tables_sql:
    table_name = sql.split(f"{FULL}.")[1].split(" ")[0]
    w.statement_execution.execute_statement(statement=sql, warehouse_id=WH_ID)
    print(f"   Created: {table_name}")

# ── 3. Load Sample Data ──
print("\n3. Loading sample data...")

# Recipients
w.statement_execution.execute_statement(warehouse_id=WH_ID, statement=f"""
INSERT INTO {FULL}.recipient_config VALUES
(1, 'Anna Johansson', 'anna@example.com', 'Nordic Finance AB', 'Sweden', 'portfolio_summary', 'region', 'Sweden', 'PDF', true, '[{{"column":"region","operator":"=","value":"Sweden"}}]'),
(2, 'Erik Hansen', 'erik@example.com', 'Danish Holdings ApS', 'Denmark', 'portfolio_summary', 'region', 'Denmark', 'Excel', true, '[{{"column":"region","operator":"=","value":"Denmark"}}]'),
(3, 'Maija Virtanen', 'maija@example.com', 'Finnish Capital Oy', 'Finland', 'collection_report', 'region', 'Finland', 'CSV', true, '[{{"column":"region","operator":"=","value":"Finland"}}]'),
(4, 'Ole Nilsen', 'ole@example.com', 'Norwegian Invest AS', 'Norway', 'portfolio_summary', 'region', 'Norway', 'PDF', true, '[{{"column":"region","operator":"=","value":"Norway"}}]')
""")
print("   Loaded: recipient_config (4 rows)")

# Portfolio data
w.statement_execution.execute_statement(warehouse_id=WH_ID, statement=f"""
INSERT INTO {FULL}.portfolio_data VALUES
(101, 'Sweden', 'Nordea Bank', 'Consumer', 12500, 45000000, 18000000, 0.40, 45, '2026-05-01'),
(102, 'Sweden', 'SEB', 'Commercial', 3200, 28000000, 11200000, 0.40, 62, '2026-05-01'),
(103, 'Sweden', 'Handelsbanken', 'Consumer', 8900, 32000000, 14400000, 0.45, 38, '2026-05-01'),
(201, 'Denmark', 'Danske Bank', 'Consumer', 9800, 38000000, 16340000, 0.43, 41, '2026-05-01'),
(301, 'Finland', 'Nordea FI', 'Consumer', 7600, 29000000, 13050000, 0.45, 39, '2026-05-01'),
(401, 'Norway', 'DNB', 'Consumer', 11200, 42000000, 18480000, 0.44, 42, '2026-05-01')
""")
print("   Loaded: portfolio_data (6 rows)")

# Collection report
w.statement_execution.execute_statement(warehouse_id=WH_ID, statement=f"""
INSERT INTO {FULL}.collection_report VALUES
(1, 'Sweden', '2026-05-01', 2400, 1800, 8500000, 0.42, 41, 'Team Alpha'),
(2, 'Denmark', '2026-05-01', 1600, 1200, 5200000, 0.39, 44, 'Team Nord'),
(3, 'Finland', '2026-05-01', 1100, 850, 3800000, 0.41, 40, 'Team Suomi'),
(4, 'Norway', '2026-05-01', 1900, 1500, 7100000, 0.43, 39, 'Team Fjord')
""")
print("   Loaded: collection_report (4 rows)")

print(f"""
{'=' * 50}
Setup complete!

  Schema: {FULL}
  Tables: recipient_config, portfolio_data, collection_report, delivery_audit_log

Next steps:
  1. Import notebook/config_driven_report_job.py into your workspace
  2. Configure email credentials in Databricks Secrets
  3. Deploy the Recipient Manager app from app/
  4. Create a scheduled Job pointing to the notebook
{'=' * 50}
""")

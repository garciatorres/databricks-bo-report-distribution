# Config-Driven Report Distribution on Databricks

A complete, deployable solution for replacing SAP BusinessObjects Publications with Databricks Lakeflow Jobs. Sends per-recipient filtered reports (PDF, CSV, Excel) to external email addresses — governed, auditable, and extensible.

## What's Included

| Component | Description |
|-----------|-------------|
| `notebook/config_driven_report_job.py` | Lakeflow Job notebook — reads config table, queries per-recipient, renders HTML/CSV/Excel, sends email, logs to audit table |
| `app/` | Databricks App (Streamlit) — Recipient Manager with inline editing, filter builder, audit log viewer |
| `setup.py` | Automated setup — creates schema, tables, sample data |
| `docs/bo-report-distribution-deck.html` | Presentation deck (open in browser, arrow keys) |

## Architecture

```
┌─────────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│ recipient_config    │────▶│  Lakeflow Job     │────▶│  Email (SMTP)   │
│ (Delta config table)│     │  (this notebook)  │     │  + Audit Log    │
└─────────────────────┘     └──────────────────┘     └─────────────────┘
        WHO gets WHAT              RENDER                   DELIVER
        with WHICH filters         per-recipient            + LOG
```

### Three Complementary Delivery Options

| Option | Per-Recipient Filter | Push (Email) | CSV/Excel | Best For |
|--------|:---:|:---:|:---:|----------|
| **Lakeflow Job** (this repo) | Yes | Yes | Yes | Primary — full BO replacement |
| **AI/BI Dashboard Subscriptions** | Manual (~20 groups) | Yes | Yes | Zero-code broadcast |
| **Dashboard Embedding** | Yes (via app) | No (pull) | No | Interactive self-service portal |

## Prerequisites

- Databricks workspace with Unity Catalog
- Serverless compute enabled
- Email service credentials (SendGrid, SES, or SMTP)
- `databricks-cli` authenticated

## Quick Start

### 1. Configure and Run Setup

```bash
pip install databricks-sdk
# Edit setup.py: set CATALOG, SCHEMA, WH_ID
python setup.py
```

### 2. Configure Email Credentials

```bash
# Create secret scope
databricks secrets create-scope report-demo

# Store credentials (example for SendGrid)
databricks secrets put-secret report-demo smtp-host --string-value "smtp.sendgrid.net"
databricks secrets put-secret report-demo smtp-user --string-value "apikey"
databricks secrets put-secret report-demo smtp-password --string-value "SG.your-api-key"
```

### 3. Import and Run the Notebook

```bash
databricks workspace mkdirs /Users/<you>/bo_report_demo
databricks workspace import /Users/<you>/bo_report_demo/config_driven_report_job \
  --file notebook/config_driven_report_job.py \
  --format SOURCE --language PYTHON --overwrite
```

Open the notebook, set `DRY_RUN = True` for testing, and run all cells.

### 4. Deploy the Recipient Manager App

```bash
databricks workspace mkdirs /Users/<you>/bo_report_demo/recipient_manager
databricks workspace import /Users/<you>/bo_report_demo/recipient_manager/recipient_manager_app.py \
  --file app/recipient_manager_app.py --format AUTO --overwrite
databricks workspace import /Users/<you>/bo_report_demo/recipient_manager/app.yaml \
  --file app/app.yaml --format AUTO --overwrite
databricks workspace import /Users/<you>/bo_report_demo/recipient_manager/.streamlit/config.toml \
  --file app/.streamlit/config.toml --format AUTO --overwrite

databricks apps create bo-recipient-manager --description "Report Recipient Manager"
databricks apps deploy bo-recipient-manager \
  --source-code-path /Workspace/Users/<you>/bo_report_demo/recipient_manager
```

### 5. Create a Scheduled Job

```bash
databricks jobs create --json '{
  "name": "Config-Driven Report Distribution",
  "tasks": [{
    "task_key": "send_reports",
    "notebook_task": {
      "notebook_path": "/Users/<you>/bo_report_demo/config_driven_report_job"
    },
    "environment_key": "default"
  }],
  "environments": [{"environment_key": "default", "spec": {"client": "1"}}],
  "schedule": {
    "quartz_cron_expression": "0 0 7 ? * MON-FRI",
    "timezone_id": "Europe/Stockholm",
    "pause_status": "PAUSED"
  }
}'
```

## Recipient Manager App

The Streamlit app provides a UI for managing recipients:

- **Recipients tab** — Inline editable table with delete checkboxes, batch save
- **Filter Builder** — Visual filter builder with operators (=, !=, IN, BETWEEN, LIKE)
- **Add New** — Form to add recipients
- **Delivery Audit** — View every delivery with status, row count, duration
- **BO Comparison** — Feature-by-feature comparison with SAP BO

## What This Replaces in SAP BusinessObjects

| BO Concept | Databricks Equivalent | Advantage |
|---|---|---|
| Publication | Lakeflow Job | Serverless, scales to zero |
| Recipient list | `recipient_config` Delta table | Versioned, auditable, RBAC |
| Universe filters | SQL WHERE from config | Dynamic, any column |
| Crystal Reports | Python renderers (HTML/CSV/Excel) | Any format, custom branding |
| BO scheduling (CMS) | Databricks Jobs cron | Serverless compute |
| No audit trail | `delivery_audit_log` table | Full compliance trail |

## Presentation Deck

Open `docs/bo-report-distribution-deck.html` in a browser. Navigate with arrow keys.

## License

Provided as-is for educational and evaluation purposes.

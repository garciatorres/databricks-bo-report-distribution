# Databricks App — Recipient Manager for Config-Driven Report Distribution
# Replaces SAP BO Publications recipient management with a governed UI.
# Features: inline batch editing, multi-filter builder with operators, audit log.

import streamlit as st
import pandas as pd
from databricks import sql as dbsql
from databricks.sdk import WorkspaceClient
import json
import os

# ── Configuration ──
CATALOG = "your_catalog"
SCHEMA = "acme_bo_demo"
TABLE = f"{CATALOG}.{SCHEMA}.recipient_config"
AUDIT_TABLE = f"{CATALOG}.{SCHEMA}.delivery_audit_log"

REPORT_TYPES = ["portfolio_summary", "collection_report"]
FORMATS = ["PDF", "CSV", "Excel"]
OPERATORS = ["=", "!=", "IN", "NOT IN", ">=", "<=", "BETWEEN", "LIKE"]

# Columns available for filtering (from the data tables)
FILTERABLE_COLUMNS = {
    "region": "Region (country/geography)",
    "client_name": "Client Name",
    "portfolio_type": "Portfolio Type (Consumer/Commercial)",
    "month_date": "Report Month",
    "total_cases": "Total Cases (numeric)",
    "total_outstanding_eur": "Outstanding Amount EUR (numeric)",
    "collection_rate": "Collection Rate (decimal)",
}

# Acme brand
INTRUM_PURPLE = "#8750E5"
INTRUM_DARK = "#290A4A"
INTRUM_DARK_PURPLE = "#4F1D8D"
INTRUM_LIGHT = "#F5F4F2"
INTRUM_LIGHT_PURPLE = "#C9B0EF"


def get_connection():
    """Get a Databricks SQL connection using workspace OAuth."""
    w = WorkspaceClient()
    return dbsql.connect(
        server_hostname=os.getenv("DATABRICKS_SERVER_HOSTNAME", w.config.host.replace("https://", "")),
        http_path=os.getenv("DATABRICKS_HTTP_PATH", "/sql/1.0/warehouses/your_warehouse_id"),
        credentials_provider=lambda: w.config.authenticate,
    )


def run_query(query):
    """Execute a SQL query and return results as a DataFrame."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(query)
        if cursor.description:
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
            return pd.DataFrame(rows, columns=columns)
        return pd.DataFrame()
    finally:
        conn.close()


def run_statement(query):
    """Execute a SQL statement (INSERT/UPDATE/DELETE)."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(query)
    finally:
        conn.close()


def escape_sql(val):
    """Escape single quotes for SQL."""
    if val is None:
        return "NULL"
    return str(val).replace("'", "''")


def load_recipients():
    return run_query(f"SELECT * FROM {TABLE} ORDER BY recipient_id")


def load_audit_log(limit=50):
    return run_query(f"""
        SELECT delivered_at, recipient_name, email, report_type, region_filter,
               format, row_count, status, execution_duration_ms
        FROM {AUDIT_TABLE} ORDER BY delivered_at DESC LIMIT {limit}
    """)


def get_distinct_values(column):
    """Get distinct values for a column from data tables."""
    table_map = {
        "region": "portfolio_data",
        "client_name": "portfolio_data",
        "portfolio_type": "portfolio_data",
        "month_date": "portfolio_data",
    }
    src = table_map.get(column, "portfolio_data")
    try:
        df = run_query(f"SELECT DISTINCT {column} FROM {CATALOG}.{SCHEMA}.{src} ORDER BY {column}")
        return df[column].tolist()
    except Exception:
        return []


def parse_filters(filters_json):
    """Parse JSON filters string to human-readable text."""
    if not filters_json:
        return "No filters"
    try:
        filters = json.loads(filters_json)
        parts = []
        for f in filters:
            col = f.get("column", "?")
            op = f.get("operator", "=")
            val = f.get("value", "?")
            parts.append(f"{col} {op} {val}")
        return " AND ".join(parts)
    except (json.JSONDecodeError, TypeError):
        return str(filters_json)


# ── Page Config ──
st.set_page_config(page_title="Acme Report Manager", page_icon="📊", layout="wide")

# ── CSS — minimal, theme handles colors via .streamlit/config.toml ──
st.markdown(f"""
<style>
    .main-header {{
        background: linear-gradient(135deg, {INTRUM_DARK} 0%, {INTRUM_DARK_PURPLE} 100%);
        padding: 24px 32px; border-radius: 8px; margin-bottom: 24px;
    }}
    .main-header h1 {{ color: #ffffff !important; margin: 0; font-size: 28px; }}
    .main-header p {{ color: {INTRUM_LIGHT_PURPLE} !important; margin: 4px 0 0 0; font-size: 14px; }}
    .kpi-card {{
        background: {INTRUM_LIGHT}; border-radius: 8px; padding: 16px;
        text-align: center; border-top: 4px solid {INTRUM_PURPLE};
        border: 1px solid #d9d5d0;
    }}
    .kpi-value {{ font-size: 28px; font-weight: 700; color: {INTRUM_DARK_PURPLE} !important; }}
    .kpi-label {{ font-size: 12px; color: #555555 !important; text-transform: uppercase; letter-spacing: 0.5px; }}
    .filter-badge {{
        display: inline-block; background: {INTRUM_LIGHT}; border: 1px solid {INTRUM_LIGHT_PURPLE};
        border-radius: 16px; padding: 4px 12px; margin: 2px 4px; font-size: 13px;
        color: {INTRUM_DARK_PURPLE} !important;
    }}
    .sidebar-header span {{ color: #ffffff !important; }}
</style>
""", unsafe_allow_html=True)

# ── Header ──
st.markdown("""
<div class="main-header">
    <h1>acme</h1>
    <p>Report Recipient Manager — Config-Driven Distribution</p>
</div>
""", unsafe_allow_html=True)

# ── Tabs ──
tab_recipients, tab_filters, tab_add, tab_audit, tab_compare = st.tabs([
    "📋 Recipients (Editable)", "🔍 Filter Builder", "➕ Add New", "📊 Delivery Audit", "🔄 BO Comparison"
])

# ════════════════════════════════════════════════════════════
# TAB 1: Editable Recipients Table
# ════════════════════════════════════════════════════════════
with tab_recipients:
    st.markdown("### Recipient Configuration")
    st.caption("Edit directly in the table below. Changes are saved when you click **Save All Changes**. "
               "This replaces BO's Publication Recipient List with a governed, version-controlled Delta table.")

    try:
        df = load_recipients()
    except Exception as e:
        st.error(f"Failed to connect: {e}")
        st.stop()

    if df.empty:
        st.info("No recipients configured.")
    else:
        # KPIs
        active = df[df["is_active"] == True]
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(f'<div class="kpi-card"><div class="kpi-label">Total</div><div class="kpi-value">{len(df)}</div></div>', unsafe_allow_html=True)
        with c2:
            st.markdown(f'<div class="kpi-card"><div class="kpi-label">Active</div><div class="kpi-value">{len(active)}</div></div>', unsafe_allow_html=True)
        with c3:
            st.markdown(f'<div class="kpi-card"><div class="kpi-label">Report Types</div><div class="kpi-value">{df["report_type"].nunique()}</div></div>', unsafe_allow_html=True)
        with c4:
            regions = df["region"].nunique()
            st.markdown(f'<div class="kpi-card"><div class="kpi-label">Regions</div><div class="kpi-value">{regions}</div></div>', unsafe_allow_html=True)

        st.markdown("---")

        # Add a readable filters column and a select checkbox
        df["filters_display"] = df["filters"].apply(parse_filters)
        df["🗑️"] = False  # Selection column for deletion

        # Editable columns — select checkbox first
        edit_cols = ["🗑️", "recipient_id", "recipient_name", "email", "company", "region",
                     "report_type", "format", "is_active", "filters_display"]
        edit_df = df[edit_cols].copy()

        edited = st.data_editor(
            edit_df,
            use_container_width=True,
            hide_index=True,
            num_rows="fixed",
            disabled=["recipient_id", "filters_display"],
            column_config={
                "🗑️": st.column_config.CheckboxColumn("🗑️", width="small", help="Select rows to delete"),
                "recipient_id": st.column_config.NumberColumn("ID", width="small"),
                "recipient_name": st.column_config.TextColumn("Name", width="medium"),
                "email": st.column_config.TextColumn("Email", width="large"),
                "company": st.column_config.TextColumn("Company", width="medium"),
                "region": st.column_config.TextColumn("Region", width="small"),
                "report_type": st.column_config.SelectboxColumn("Report", options=REPORT_TYPES, width="medium"),
                "format": st.column_config.SelectboxColumn("Format", options=FORMATS, width="small"),
                "is_active": st.column_config.CheckboxColumn("Active", width="small"),
                "filters_display": st.column_config.TextColumn("Filters (edit in Filter Builder tab)", width="large"),
            },
            key="recipients_editor"
        )

        # Identify selected rows for deletion
        selected_for_delete = edited[edited["🗑️"] == True]
        selected_ids = [int(rid) for rid in selected_for_delete["recipient_id"].tolist()]

        # Action buttons row
        btn_cols = st.columns([1, 1, 1, 2])

        with btn_cols[0]:
            if st.button("💾 Save Changes", type="primary"):
                changes = 0
                for idx, row in edited.iterrows():
                    orig = edit_df.iloc[idx]
                    changed_fields = []
                    for col in ["recipient_name", "email", "company", "region", "report_type", "format", "is_active"]:
                        if str(row[col]) != str(orig[col]):
                            changed_fields.append(col)

                    if changed_fields:
                        rid = int(row["recipient_id"])
                        sets = []
                        for col in changed_fields:
                            val = row[col]
                            if col == "is_active":
                                sets.append(f"{col} = {'true' if val else 'false'}")
                            else:
                                sets.append(f"{col} = '{escape_sql(val)}'")
                        set_clause = ", ".join(sets)
                        run_statement(f"UPDATE {TABLE} SET {set_clause} WHERE recipient_id = {rid}")
                        changes += 1

                if changes > 0:
                    st.success(f"Saved {changes} change(s) to Unity Catalog.")
                    st.rerun()
                else:
                    st.info("No changes detected.")

        with btn_cols[1]:
            delete_disabled = len(selected_ids) == 0
            if st.button(
                f"🗑️ Delete Selected ({len(selected_ids)})" if selected_ids else "🗑️ Delete Selected",
                type="secondary",
                disabled=delete_disabled
            ):
                names = selected_for_delete["recipient_name"].tolist()
                ids_str = ", ".join(str(i) for i in selected_ids)
                run_statement(f"DELETE FROM {TABLE} WHERE recipient_id IN ({ids_str})")
                st.success(f"Deleted {len(selected_ids)} recipient(s): {', '.join(names)}")
                st.rerun()

        with btn_cols[2]:
            if st.button("🔄 Refresh"):
                st.rerun()

        # Show warning if rows are selected
        if selected_ids:
            names = selected_for_delete["recipient_name"].tolist()
            st.warning(f"⚠️ {len(selected_ids)} row(s) selected for deletion: **{', '.join(names)}**. "
                      f"Click **Delete Selected** to remove from the Lakehouse table.")

        # Bulk actions
        st.markdown("---")
        st.markdown("### Bulk Actions")
        bcol1, bcol2 = st.columns(2)
        with bcol1:
            if st.button("✅ Activate All"):
                run_statement(f"UPDATE {TABLE} SET is_active = true")
                st.success("All recipients activated.")
                st.rerun()
        with bcol2:
            if st.button("⏸️ Deactivate All"):
                run_statement(f"UPDATE {TABLE} SET is_active = false")
                st.success("All recipients deactivated.")
                st.rerun()

# ════════════════════════════════════════════════════════════
# TAB 2: Filter Builder
# ════════════════════════════════════════════════════════════
with tab_filters:
    st.markdown("### Filter Builder")
    st.caption("Build complex filter conditions for each recipient — more powerful than BO's personalization rules. "
               "Supports =, !=, IN, NOT IN, >=, <=, BETWEEN, and LIKE operators.")

    try:
        df = load_recipients()
    except Exception:
        st.error("Cannot load recipients.")
        st.stop()

    if df.empty:
        st.info("No recipients to configure.")
    else:
        # Select recipient
        options = {f"{int(row['recipient_id'])} — {row['recipient_name']} ({row['email']})": row
                  for _, row in df.iterrows()}
        selected_key = st.selectbox("Select Recipient", list(options.keys()))
        r = options[selected_key]
        rid = int(r["recipient_id"])

        # Load current filters
        current_filters = []
        if r["filters"]:
            try:
                current_filters = json.loads(r["filters"])
            except (json.JSONDecodeError, TypeError):
                current_filters = []

        st.markdown(f"**Current filters for {r['recipient_name']}:**")
        if current_filters:
            badges = " ".join(
                f'<span class="filter-badge">{f["column"]} {f["operator"]} <b>{f["value"]}</b></span>'
                for f in current_filters
            )
            st.markdown(badges, unsafe_allow_html=True)
        else:
            st.info("No filters configured — recipient will see ALL data.")

        st.markdown("---")
        st.markdown("#### Edit Filters")

        # Initialize session state for filter rows
        state_key = f"filters_{rid}"
        if state_key not in st.session_state:
            st.session_state[state_key] = current_filters if current_filters else []

        filters = st.session_state[state_key]

        # Render each filter row
        to_remove = None
        for i, f in enumerate(filters):
            cols = st.columns([3, 2, 3, 1])
            with cols[0]:
                f["column"] = st.selectbox(
                    "Column", list(FILTERABLE_COLUMNS.keys()),
                    index=list(FILTERABLE_COLUMNS.keys()).index(f.get("column", "region"))
                        if f.get("column") in FILTERABLE_COLUMNS else 0,
                    key=f"fcol_{rid}_{i}",
                    help=FILTERABLE_COLUMNS.get(f.get("column", ""), "")
                )
            with cols[1]:
                f["operator"] = st.selectbox(
                    "Operator", OPERATORS,
                    index=OPERATORS.index(f.get("operator", "=")) if f.get("operator") in OPERATORS else 0,
                    key=f"fop_{rid}_{i}"
                )
            with cols[2]:
                # For IN/NOT IN, show multi-select if we can get distinct values
                if f["operator"] in ("IN", "NOT IN"):
                    distinct = get_distinct_values(f["column"])
                    if distinct:
                        current_vals = [v.strip() for v in f.get("value", "").split(",") if v.strip()]
                        selected_vals = st.multiselect(
                            "Values", distinct, default=[v for v in current_vals if v in distinct],
                            key=f"fval_{rid}_{i}"
                        )
                        f["value"] = ",".join(str(v) for v in selected_vals)
                    else:
                        f["value"] = st.text_input("Value (comma-separated)", value=f.get("value", ""), key=f"fval_{rid}_{i}")
                elif f["operator"] == "BETWEEN":
                    f["value"] = st.text_input("Value (low,high)", value=f.get("value", ""), key=f"fval_{rid}_{i}",
                                               help="Enter two values separated by comma, e.g. 2026-01-01,2026-06-30")
                else:
                    # For = operator on known columns, show dropdown
                    distinct = get_distinct_values(f["column"])
                    if distinct and f["operator"] in ("=", "!="):
                        current_val = f.get("value", "")
                        opts = distinct if current_val in distinct else [current_val] + distinct
                        f["value"] = st.selectbox("Value", opts,
                                                  index=opts.index(current_val) if current_val in opts else 0,
                                                  key=f"fval_{rid}_{i}")
                    else:
                        f["value"] = st.text_input("Value", value=f.get("value", ""), key=f"fval_{rid}_{i}")
            with cols[3]:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.button("✕", key=f"fdel_{rid}_{i}"):
                    to_remove = i

        if to_remove is not None:
            filters.pop(to_remove)
            st.session_state[state_key] = filters
            st.rerun()

        # Add filter button
        acol1, acol2 = st.columns([1, 4])
        with acol1:
            if st.button("➕ Add Filter Condition"):
                filters.append({"column": "region", "operator": "=", "value": ""})
                st.session_state[state_key] = filters
                st.rerun()

        # Preview the SQL WHERE clause
        if filters:
            st.markdown("---")
            st.markdown("#### Preview: Generated SQL WHERE Clause")
            where_parts = []
            for f in filters:
                col, op, val = f["column"], f["operator"], f["value"]
                if op in ("IN", "NOT IN"):
                    vals = ", ".join(f"'{v.strip()}'" for v in val.split(",") if v.strip())
                    where_parts.append(f"`{col}` {op} ({vals})")
                elif op == "BETWEEN":
                    parts = [v.strip() for v in val.split(",")]
                    if len(parts) == 2:
                        where_parts.append(f"`{col}` BETWEEN '{parts[0]}' AND '{parts[1]}'")
                elif op == "LIKE":
                    where_parts.append(f"`{col}` LIKE '{val}'")
                else:
                    where_parts.append(f"`{col}` {op} '{val}'")

            where_sql = " AND ".join(where_parts)
            st.code(f"WHERE {where_sql}", language="sql")

        # Save filters
        st.markdown("---")
        if st.button("💾 Save Filters", type="primary"):
            filters_json = json.dumps(filters)
            run_statement(f"""
                UPDATE {TABLE}
                SET filters = '{escape_sql(filters_json)}'
                WHERE recipient_id = {rid}
            """)
            # Also update the legacy columns for backward compat
            if filters and filters[0].get("column") and filters[0].get("value"):
                run_statement(f"""
                    UPDATE {TABLE}
                    SET filter_column = '{escape_sql(filters[0]["column"])}',
                        filter_value = '{escape_sql(filters[0]["value"])}'
                    WHERE recipient_id = {rid}
                """)
            st.success(f"Saved {len(filters)} filter(s) for **{r['recipient_name']}**")
            st.session_state.pop(state_key, None)
            st.rerun()

# ════════════════════════════════════════════════════════════
# TAB 3: Add New Recipient
# ════════════════════════════════════════════════════════════
with tab_add:
    st.markdown("### Add New Recipient")
    st.caption("Add a report recipient with initial filter configuration.")

    with st.form("add_recipient", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            name = st.text_input("Name *", placeholder="Lars Johansson Blank")
            email = st.text_input("Email *", placeholder="lars.johanssonblank@acme.com")
            company = st.text_input("Company *", placeholder="Acme")
            region = st.text_input("Region *", placeholder="Sweden")
        with c2:
            report_type = st.selectbox("Report Type *", REPORT_TYPES)
            fmt = st.selectbox("Output Format *", FORMATS)
            filter_col = st.selectbox("Initial Filter Column", list(FILTERABLE_COLUMNS.keys()))
            filter_val = st.text_input("Initial Filter Value *", placeholder="Sweden")

        is_active = st.checkbox("Active immediately", value=False)
        submitted = st.form_submit_button("Add Recipient", type="primary")

        if submitted:
            if not all([name, email, company, region, filter_val]):
                st.error("Fill in all required fields.")
            elif "@" not in email:
                st.error("Invalid email.")
            else:
                try:
                    next_df = run_query(f"SELECT COALESCE(MAX(recipient_id), 0) + 1 AS nid FROM {TABLE}")
                    nid = int(next_df.iloc[0]["nid"])
                except Exception:
                    nid = 100

                filters_json = json.dumps([{"column": filter_col, "operator": "=", "value": filter_val}])
                active_str = "true" if is_active else "false"
                run_statement(f"""
                    INSERT INTO {TABLE} VALUES (
                        {nid}, '{escape_sql(name)}', '{escape_sql(email)}',
                        '{escape_sql(company)}', '{escape_sql(region)}',
                        '{report_type}', '{filter_col}', '{escape_sql(filter_val)}',
                        '{fmt}', {active_str}, '{escape_sql(filters_json)}'
                    )
                """)
                st.success(f"Added **{name}** (ID: {nid}). Use the **Filter Builder** tab to add more conditions.")

# ════════════════════════════════════════════════════════════
# TAB 4: Delivery Audit
# ════════════════════════════════════════════════════════════
with tab_audit:
    st.markdown("### Delivery Audit Log")
    st.caption("Every delivery is logged — who received what, when, with which filters. "
               "This is the compliance layer that BO never had.")

    try:
        audit_df = load_audit_log(50)
        if audit_df.empty:
            st.info("No deliveries yet. Run the Lakeflow Job.")
        else:
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                st.metric("Total", len(audit_df))
            with c2:
                st.metric("Success", len(audit_df[audit_df["status"] == "SUCCESS"]))
            with c3:
                st.metric("Dry Runs", len(audit_df[audit_df["status"] == "DRY_RUN"]))
            with c4:
                st.metric("Failed", len(audit_df[audit_df["status"] == "FAILED"]))

            st.dataframe(audit_df, use_container_width=True, hide_index=True)
    except Exception as e:
        st.warning(f"Could not load audit log: {e}")

# ════════════════════════════════════════════════════════════
# TAB 5: BO Comparison
# ════════════════════════════════════════════════════════════
with tab_compare:
    st.markdown("### SAP BO Publications vs. Databricks")
    st.caption("Feature-by-feature comparison showing how this solution replaces and improves on BO.")

    compare_data = {
        "Capability": [
            "Recipient Management",
            "Per-Recipient Filtering",
            "Filter Operators",
            "Multiple Filter Conditions",
            "Output Formats",
            "Scheduling",
            "Audit Trail",
            "Version History",
            "Self-Service Admin",
            "Extensibility",
            "Data Governance",
            "Cost Model",
        ],
        "SAP BO Publications": [
            "BO Publication Manager (GUI)",
            "Personalization via universe",
            "= only (universe parameters)",
            "Limited — one personalization per dimension",
            "PDF, Excel, CSV, HTML",
            "BO CMS scheduler",
            "Basic — CMS event logs",
            "None — no rollback",
            "Requires BO access + training",
            "Crystal Reports Designer",
            "Siloed in BO — no cross-platform lineage",
            "License-based (per-user)",
        ],
        "Databricks (This Solution)": [
            "This app → Delta table in Unity Catalog",
            "SQL WHERE from config table",
            "=, !=, IN, NOT IN, >=, <=, BETWEEN, LIKE",
            "Unlimited — JSON array of conditions, AND/OR",
            "PDF, Excel, CSV, HTML (any Python format)",
            "Databricks Jobs (cron) — serverless",
            "Full — delivery_audit_log with every detail",
            "Delta time travel — roll back any change",
            "This Streamlit app — no Databricks expertise needed",
            "Python functions — add report types in minutes",
            "Unity Catalog — lineage, RBAC, audit across platform",
            "Serverless — pay per query, scales to zero",
        ],
    }
    compare_df = pd.DataFrame(compare_data)
    st.dataframe(compare_df, use_container_width=True, hide_index=True, height=480)

# ── Sidebar ──
with st.sidebar:
    st.markdown(f"""
    <div class="sidebar-header" style="background:{INTRUM_DARK};padding:16px;border-radius:8px;margin-bottom:16px">
        <span style="color:#ffffff !important;font-size:20px;font-weight:700">acme</span><br>
        <span style="color:{INTRUM_LIGHT_PURPLE} !important;font-size:12px">Report Distribution Manager</span>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("""
    **How it works:**
    1. **Recipients tab** — Edit recipients inline (batch save)
    2. **Filter Builder** — Configure per-recipient filters with operators
    3. **Add New** — Add recipients with initial filters
    4. **Audit** — Track every delivery
    5. **BO Comparison** — Feature comparison

    **Data source:**
    """)
    st.code(TABLE, language=None)

    st.markdown("---")
    st.markdown("""
    **Filter operators:**
    - `=` / `!=` — Exact match
    - `IN` / `NOT IN` — Multiple values
    - `>=` / `<=` — Numeric/date ranges
    - `BETWEEN` — Range (two values)
    - `LIKE` — Pattern match (% wildcard)
    """)

    st.markdown("---")
    st.markdown(f"""
    <div style="font-size:11px;color:#999">
    Powered by Databricks Lakeflow<br>
    Governed by Unity Catalog<br>
    Replaces SAP BO Publications
    </div>
    """, unsafe_allow_html=True)

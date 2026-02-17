"""
SAR Narrative Generator with Audit Trail - Main Streamlit Application.
"""
import streamlit as st
import datetime
import uuid
import json
import pandas as pd

# --- Initialize database and seed data on first run ---
from database.db import init_db
from data.sample_data import seed_database, get_all_alerts, get_case_data
from utils.rbac import create_default_users, authenticate, check_permission
from engine.audit import AuditTrail
from engine.analysis import AnalysisEngine
from engine.narrative import NarrativeGenerator
try:
    from engine.rag import get_rag_pipeline, RAG_DEPENDENCIES_AVAILABLE
except ImportError:
    get_rag_pipeline = None
    RAG_DEPENDENCIES_AVAILABLE = False
from database.db import SessionLocal
from database.models import SARReport, AuditLog, Alert
from config import APP_TITLE, APP_VERSION, HOSTING_ENVIRONMENTS, CURRENCY_SYMBOL, RAG_ENABLED

# Page config
st.set_page_config(
    page_title=APP_TITLE,
    layout="wide",
    initial_sidebar_state="expanded",
)

# Initialize on first run
@st.cache_resource
def initialize():
    init_db()
    seed_result = seed_database()
    create_default_users()
    # RAG index is built lazily on first generation or via Settings page
    return seed_result

init_result = initialize()


# ==================== SESSION STATE ====================
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False
if "user" not in st.session_state:
    st.session_state.user = None
if "current_sar" not in st.session_state:
    st.session_state.current_sar = None
if "audit_entries" not in st.session_state:
    st.session_state.audit_entries = []


# ==================== LOGIN ====================
def show_login():
    st.title(APP_TITLE)
    st.caption(f"v{APP_VERSION}")

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", use_container_width=True)

            if submitted:
                user = authenticate(username, password)
                if user:
                    st.session_state.authenticated = True
                    st.session_state.user = user
                    st.rerun()
                else:
                    st.error("Invalid credentials.")

        with st.expander("Demo credentials"):
            st.code("analyst1 / analyst123\nsenior1 / senior123\nofficer1 / officer123\nauditor1 / auditor123")


# ==================== SIDEBAR ====================
def show_sidebar():
    with st.sidebar:
        st.markdown(f"### {APP_TITLE}")

        user = st.session_state.user
        st.caption(f"{user['full_name']} — {user['role'].replace('_', ' ').title()}")

        page = st.radio("Navigation", [
            "Alert Queue",
            "Generate SAR",
            "SAR Reports",
            "Audit Trail",
            "Settings",
        ], label_visibility="collapsed")

        st.markdown("---")
        if st.button("Logout", use_container_width=True):
            st.session_state.authenticated = False
            st.session_state.user = None
            st.session_state.current_sar = None
            st.rerun()

        return page


# ==================== ALERT QUEUE PAGE ====================
def page_alert_queue():
    st.header("Alert Queue")

    alerts = get_all_alerts()
    if not alerts:
        st.info("No alerts in queue.")
        return

    for alert in alerts:
        with st.expander(
            f"{alert['alert_id']} — {alert['alert_type']} | "
            f"{alert['severity']} | {alert['status']}"
        ):
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"**Alert ID:** {alert['alert_id']}")
                st.markdown(f"**Customer ID:** {alert['customer_id']}")
                st.markdown(f"**Date:** {alert['alert_date']}")
                st.markdown(f"**Rules Triggered:** {alert['rule_triggered']}")
            with col2:
                st.markdown(f"**Description:** {alert['description']}")
                if alert.get("data_points"):
                    st.json(alert["data_points"])

            if check_permission(st.session_state.user, "can_generate"):
                if st.button(f"Generate SAR for {alert['alert_id']}", key=f"gen_{alert['alert_id']}"):
                    st.session_state.selected_alert = alert["alert_id"]
                    st.session_state.page_override = "Generate SAR"
                    st.rerun()


# ==================== GENERATE SAR PAGE ====================
def page_generate_sar():
    st.header("Generate SAR Narrative")

    if not check_permission(st.session_state.user, "can_generate"):
        st.warning("You do not have permission to generate SAR reports.")
        return

    alerts = get_all_alerts()
    alert_options = {f"{a['alert_id']} - {a['alert_type']} ({a['severity']})": a['alert_id'] for a in alerts}

    # Pre-select if coming from alert queue
    default_idx = 0
    if hasattr(st.session_state, 'selected_alert'):
        for i, (label, aid) in enumerate(alert_options.items()):
            if aid == st.session_state.selected_alert:
                default_idx = i
                break

    selected_label = st.selectbox("Select Alert", list(alert_options.keys()), index=default_idx)
    selected_alert_id = alert_options[selected_label]

    # Environment selection
    env = st.selectbox("Hosting Environment", list(HOSTING_ENVIRONMENTS.keys()), index=0)

    # Load case data
    case = get_case_data(selected_alert_id)
    if not case:
        st.error("Could not load case data.")
        return

    # Show case overview
    with st.expander("Case Data", expanded=False):
        tab1, tab2, tab3 = st.tabs(["Customer Profile", "Transactions", "Alert Details"])

        with tab1:
            cust = case["customer"]
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"**Name:** {cust['full_name']}")
                st.markdown(f"**Customer ID:** {cust['customer_id']}")
                st.markdown(f"**Occupation:** {cust['occupation']}")
                st.markdown(f"**Nationality:** {cust['nationality']}")
                st.markdown(f"**Risk Rating:** {cust['risk_rating']}")
            with col2:
                st.markdown(f"**KYC Status:** {cust['kyc_status']}")
                st.markdown(f"**PEP:** {'Yes' if cust['pep_status'] else 'No'}")
                st.markdown(f"**Source of Funds:** {cust['source_of_funds']}")
                st.markdown(f"**Expected Monthly Turnover:** {CURRENCY_SYMBOL}{cust['expected_monthly_turnover']:,.0f}")
                st.markdown(f"**Account Since:** {cust['onboarding_date']}")

        with tab2:
            txn_df = pd.DataFrame(case["transactions"])
            if not txn_df.empty:
                display_cols = [
                    "transaction_date", "transaction_type", "amount",
                    "counterparty_name", "counterparty_country", "channel",
                    "purpose", "is_international"
                ]
                available_cols = [c for c in display_cols if c in txn_df.columns]
                st.dataframe(txn_df[available_cols], use_container_width=True, height=300)

                # Quick stats
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Total Transactions", len(txn_df))
                credits = txn_df[txn_df["transaction_type"] == "Credit"]["amount"].sum()
                col2.metric("Total Credits", f"{CURRENCY_SYMBOL}{credits:,.0f}")
                debits = txn_df[txn_df["transaction_type"].isin(["Debit", "Transfer"])]["amount"].sum()
                col3.metric("Total Debits/Transfers", f"{CURRENCY_SYMBOL}{debits:,.0f}")
                intl_count = txn_df[txn_df["is_international"] == True].shape[0]
                col4.metric("International", intl_count)

        with tab3:
            st.json(case["alert"])

    # Generate button
    st.markdown("---")
    st.markdown("""
        <style>
        div.stButton > button[kind="primary"] {
            background-color: #030533;
            border-color: #030533;
        }
        div.stButton > button[kind="primary"]:hover {
            background-color: #244e78;
            border-color: #244e78;
        }
        </style>
    """, unsafe_allow_html=True)
    if st.button("Generate SAR Narrative", type="primary", use_container_width=True):
        with st.spinner("Analyzing case data and generating narrative..."):
            # Create audit trail
            session_id = str(uuid.uuid4())
            audit = AuditTrail(
                user=st.session_state.user["username"],
                session_id=session_id,
            )

            # Run analysis
            analysis_engine = AnalysisEngine(audit)
            analysis_results = analysis_engine.analyze(
                customer=case["customer"],
                accounts=case["accounts"],
                transactions=case["transactions"],
                alert=case["alert"],
            )

            # Generate narrative
            generator = NarrativeGenerator(audit)
            gen_result = generator.generate(
                customer=case["customer"],
                transactions=case["transactions"],
                analysis=analysis_results,
                alert=case["alert"],
                environment=env,
            )

            # Save SAR to database
            sar_id = f"SAR-{uuid.uuid4().hex[:8].upper()}"
            db = SessionLocal()
            try:
                sar = SARReport(
                    sar_id=sar_id,
                    alert_id=selected_alert_id,
                    customer_id=case["customer"]["customer_id"],
                    status="Draft",
                    narrative=gen_result["narrative"],
                    generated_by=st.session_state.user["username"],
                    suspicious_activity_type=case["alert"]["alert_type"],
                    total_amount_involved=analysis_results.get("total_suspicious_amount", 0),
                    date_range_start=datetime.datetime.fromisoformat(
                        analysis_results["date_range"]["start"]
                    ) if analysis_results["date_range"].get("start") else None,
                    date_range_end=datetime.datetime.fromisoformat(
                        analysis_results["date_range"]["end"]
                    ) if analysis_results["date_range"].get("end") else None,
                    analysis_summary=analysis_results,
                    hosting_environment=env,
                    llm_model_used=gen_result["model"],
                )
                db.add(sar)
                db.commit()

                # Update audit entries with SAR ID
                db.query(AuditLog).filter(
                    AuditLog.session_id == session_id
                ).update({"sar_id": sar_id})
                db.commit()
            finally:
                db.close()

            # Log SAR creation
            audit.log(
                action="sar_created",
                category="generation",
                details={
                    "sar_id": sar_id,
                    "model": gen_result["model"],
                    "method": gen_result["method"],
                    "narrative_length": gen_result["narrative_length"],
                },
                reasoning=f"SAR report {sar_id} created using {gen_result['model']}",
                component="system",
                sar_id=sar_id,
                alert_id=selected_alert_id,
            )

            st.session_state.current_sar = {
                "sar_id": sar_id,
                "narrative": gen_result["narrative"],
                "analysis": analysis_results,
                "gen_result": gen_result,
                "audit_entries": audit.get_session_entries(),
            }

        st.success(f"SAR generated — ID: {sar_id}")

        # RAG status
        if gen_result.get("rag_augmented"):
            st.success(
                f"RAG active — {gen_result.get('rag_chunks', 0)} knowledge-base chunks retrieved.",
            )
        elif RAG_DEPENDENCIES_AVAILABLE and RAG_ENABLED:
            st.warning(
                "RAG enabled but no relevant context found for this case.",
            )
        else:
            reason = "dependencies not installed" if not RAG_DEPENDENCIES_AVAILABLE else "disabled"
            st.info(f"RAG inactive ({reason}).")

        st.caption(f"Model: {gen_result['model']} | Method: {gen_result['method']} | "
                   f"Length: {gen_result['narrative_length']} chars")

    # Display generated SAR
    if st.session_state.current_sar:
        sar = st.session_state.current_sar

        st.markdown("---")
        st.subheader(f"SAR Report: {sar['sar_id']}")

        # Analysis summary
        with st.expander("Analysis Results", expanded=True):
            analysis = sar["analysis"]

            # Detected patterns
            if analysis.get("patterns_detected"):
                st.markdown("**Detected Patterns:**")
                for p in analysis["patterns_detected"]:
                    st.markdown(f"- **{p['pattern']}**: {p['description']} "
                                f"(severity weight: {p.get('severity_weight', 0)})")

            # Typologies
            if analysis.get("typology_matches"):
                st.markdown("**Matched Typologies:**")
                for t in analysis["typology_matches"]:
                    st.markdown(f"- **{t['typology']}** (Confidence: {t['confidence']}): {t['description']}")

            # Risk
            col1, col2, col3 = st.columns(3)
            col1.metric("Overall Risk", analysis.get("overall_risk", "N/A"))
            col2.metric("Severity Score", analysis.get("severity_score", 0))
            col3.metric("Patterns Detected", len(analysis.get("patterns_detected", [])))

        # Narrative with edit capability
        st.markdown("**Draft Narrative:**")
        if check_permission(st.session_state.user, "can_edit"):
            edited_narrative = st.text_area(
                "Edit narrative below:",
                value=sar["narrative"],
                height=500,
                key="narrative_editor",
            )

            col1, col2, col3 = st.columns(3)
            with col1:
                if st.button("Save Edits", use_container_width=True):
                    db = SessionLocal()
                    try:
                        report = db.query(SARReport).filter(
                            SARReport.sar_id == sar["sar_id"]
                        ).first()
                        if report:
                            old_narrative = report.narrative
                            report.narrative = edited_narrative
                            report.edited_by = st.session_state.user["username"]
                            report.edited_at = datetime.datetime.now(datetime.UTC)
                            report.version += 1
                            db.commit()

                            # Audit log
                            audit = AuditTrail(user=st.session_state.user["username"])
                            audit.log_edit(
                                field_changed="narrative",
                                old_value_summary=old_narrative[:200] if old_narrative else "",
                                new_value_summary=edited_narrative[:200],
                                sar_id=sar["sar_id"],
                            )

                            st.session_state.current_sar["narrative"] = edited_narrative
                            st.success("Edits saved successfully.")
                    finally:
                        db.close()

            with col2:
                if check_permission(st.session_state.user, "can_approve"):
                    if st.button("Approve", type="primary", use_container_width=True):
                        db = SessionLocal()
                        try:
                            report = db.query(SARReport).filter(
                                SARReport.sar_id == sar["sar_id"]
                            ).first()
                            if report:
                                report.status = "Approved"
                                report.approved_by = st.session_state.user["username"]
                                report.approved_at = datetime.datetime.now(datetime.UTC)
                                db.commit()

                                audit = AuditTrail(user=st.session_state.user["username"])
                                audit.log_approval(
                                    decision="approved",
                                    comments=f"Approved by {st.session_state.user['full_name']}",
                                    sar_id=sar["sar_id"],
                                )
                                st.success("SAR Report Approved!")
                        finally:
                            db.close()

            with col3:
                if check_permission(st.session_state.user, "can_approve"):
                    if st.button("Reject", use_container_width=True):
                        db = SessionLocal()
                        try:
                            report = db.query(SARReport).filter(
                                SARReport.sar_id == sar["sar_id"]
                            ).first()
                            if report:
                                report.status = "Rejected"
                                db.commit()

                                audit = AuditTrail(user=st.session_state.user["username"])
                                audit.log_approval(
                                    decision="rejected",
                                    sar_id=sar["sar_id"],
                                )
                                st.warning("SAR Report Rejected.")
                        finally:
                            db.close()
        else:
            st.text_area("Narrative (read-only):", value=sar["narrative"],
                         height=500, disabled=True)

        # Session audit trail
        with st.expander("Generation Audit Trail", expanded=False):
            entries = sar.get("audit_entries", [])
            if entries:
                for entry in entries:
                    st.markdown(
                        f"**{entry['timestamp']}** | `{entry['action']}` | "
                        f"*{entry.get('category', '')}*"
                    )
                    if entry.get("reasoning"):
                        st.markdown(f"> {entry['reasoning']}")
                    if entry.get("data_points_used"):
                        st.caption(f"Data points: {', '.join(str(d) for d in entry['data_points_used'][:10])}")
                    if entry.get("rules_matched"):
                        st.caption(f"Rules matched: {', '.join(entry['rules_matched'])}")
                    st.markdown("---")
            else:
                st.info("No audit entries for this session.")


# ==================== SAR REPORTS PAGE ====================
def page_sar_reports():
    st.header("SAR Reports")

    db = SessionLocal()
    try:
        reports = db.query(SARReport).order_by(SARReport.generated_at.desc()).all()

        if not reports:
            st.info("No SAR reports generated yet.")
            return

        # Summary metrics
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total Reports", len(reports))
        col2.metric("Drafts", sum(1 for r in reports if r.status == "Draft"))
        col3.metric("Approved", sum(1 for r in reports if r.status == "Approved"))
        col4.metric("Rejected", sum(1 for r in reports if r.status == "Rejected"))

        st.markdown("---")

        for report in reports:
            with st.expander(
                f"{report.sar_id} | {report.suspicious_activity_type or 'N/A'} | "
                f"{report.status} | {report.generated_at.strftime('%Y-%m-%d %H:%M') if report.generated_at else 'N/A'}"
            ):
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown(f"**SAR ID:** {report.sar_id}")
                    st.markdown(f"**Alert ID:** {report.alert_id}")
                    st.markdown(f"**Customer:** {report.customer_id}")
                    st.markdown(f"**Status:** {report.status}")
                    st.markdown(f"**Version:** {report.version}")
                with col2:
                    st.markdown(f"**Generated by:** {report.generated_by}")
                    st.markdown(f"**Model:** {report.llm_model_used}")
                    st.markdown(f"**Amount:** {CURRENCY_SYMBOL}{report.total_amount_involved:,.0f}" if report.total_amount_involved else "N/A")
                    st.markdown(f"**Environment:** {report.hosting_environment}")
                    if report.approved_by:
                        st.markdown(f"**Approved by:** {report.approved_by} at {report.approved_at}")

                st.markdown("**Narrative:**")
                st.text_area(
                    "Narrative", value=report.narrative or "",
                    height=300, disabled=True, key=f"view_{report.sar_id}"
                )

                # View audit trail for this SAR
                if check_permission(st.session_state.user, "can_view_audit"):
                    if st.button(f"View Audit Trail", key=f"audit_{report.sar_id}"):
                        entries = AuditTrail.get_entries_for_sar(report.sar_id)
                        if entries:
                            for entry in entries:
                                st.markdown(
                                    f"**{entry['timestamp']}** | `{entry['action']}` | "
                                    f"by {entry['user']}"
                                )
                                if entry.get("reasoning"):
                                    st.markdown(f"> {entry['reasoning']}")
                                st.markdown("---")
                        else:
                            st.info("No audit entries found for this SAR.")
    finally:
        db.close()


# ==================== AUDIT TRAIL PAGE ====================
def page_audit_trail():
    st.header("Audit Trail")

    if not check_permission(st.session_state.user, "can_view_audit"):
        st.warning("You do not have permission to view the audit trail.")
        return

    # Filters
    col1, col2, col3 = st.columns(3)
    with col1:
        filter_category = st.selectbox("Category", [
            "All", "data_access", "analysis", "generation", "edit", "approval"
        ])
    with col2:
        filter_limit = st.number_input("Max entries", min_value=10, max_value=500, value=50)
    with col3:
        filter_sar = st.text_input("SAR ID (optional)")

    entries = AuditTrail.get_all_entries(limit=filter_limit)

    # Apply filters
    if filter_category != "All":
        entries = [e for e in entries if e.get("category") == filter_category]
    if filter_sar:
        entries = [e for e in entries if e.get("sar_id") == filter_sar]

    st.markdown(f"**Showing {len(entries)} entries**")
    st.markdown("---")

    if not entries:
        st.info("No audit entries found.")
        return

    # Summary stats
    categories = {}
    for e in entries:
        cat = e.get("category", "unknown")
        categories[cat] = categories.get(cat, 0) + 1

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Entries", len(entries))
    col2.metric("Data Access", categories.get("data_access", 0))
    col3.metric("Analysis", categories.get("analysis", 0))
    col4.metric("Generation", categories.get("generation", 0))

    st.markdown("---")

    # Display entries
    for entry in entries:
        with st.expander(
            f"{entry['timestamp']} | {entry['action']} | "
            f"{entry['user']} | SAR: {entry.get('sar_id', 'N/A')}"
        ):
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"**Action:** {entry['action']}")
                st.markdown(f"**Category:** {entry.get('category', 'N/A')}")
                st.markdown(f"**User:** {entry['user']}")
                st.markdown(f"**Component:** {entry.get('component', 'N/A')}")

            with col2:
                if entry.get("reasoning"):
                    st.markdown(f"**Reasoning:** {entry['reasoning']}")
                if entry.get("data_points_used"):
                    st.markdown(f"**Data Points Used:**")
                    st.json(entry["data_points_used"])
                if entry.get("rules_matched"):
                    st.markdown(f"**Rules Matched:** {', '.join(str(r) for r in entry['rules_matched'])}")

            if entry.get("details"):
                st.markdown("**Full Details:**")
                st.json(entry["details"])


# ==================== SETTINGS PAGE ====================
def page_settings():
    st.header("Settings")

    # ---- RAG Pipeline ----
    st.subheader("RAG Pipeline")
    from config import RAG_ENABLED

    if not RAG_DEPENDENCIES_AVAILABLE or get_rag_pipeline is None:
        st.warning(
            "RAG dependencies not installed. Run: pip install chromadb sentence-transformers"
        )
    else:
        try:
            rag = get_rag_pipeline()
            rag_status = rag.get_status()

            col1, col2, col3, col4 = st.columns(4)
            col1.metric("RAG Status", "Enabled" if rag_status["enabled"] else "Disabled")
            col2.metric("Chunks Indexed", rag_status["chunks_indexed"])
            col3.metric("KB Files", rag_status["knowledge_base_files"])
            col4.metric("Index Ready", "Yes" if rag_status["ready"] else "No")

            with st.expander("RAG Configuration Details"):
                st.markdown(f"**Embedding Model:** `{rag_status['embedding_model']}`")
                st.markdown(f"**Collection:** `{rag_status['collection_name']}`")
                st.markdown(f"**Chunk Size:** {rag_status['chunk_size']} chars | "
                            f"**Overlap:** {rag_status['chunk_overlap']} chars")
                st.markdown(f"**Top-K Retrieval:** {rag_status['top_k']} chunks per query")
                st.markdown(f"**Knowledge Base Dir:** `{rag_status['knowledge_base_dir']}`")
                st.markdown(f"**ChromaDB Dir:** `{rag_status['chroma_persist_dir']}`")

            col_a, col_b = st.columns(2)
            with col_a:
                if st.button("Rebuild RAG Index", use_container_width=True):
                    with st.spinner("Rebuilding RAG index (loading, chunking, embedding)…"):
                        result = rag.build_index(force=True)
                    if result["status"] in ("rebuilt", "up_to_date"):
                        st.success(f"RAG index rebuilt: **{result['chunks']}** chunks from "
                                   f"**{result['files']}** files.")
                    else:
                        st.warning(f"RAG index status: {result['status']}")

            with col_b:
                if st.button("Test RAG Retrieval", use_container_width=True):
                    test_query = "structuring transactions below reporting threshold"
                    results = rag.retrieve(test_query, top_k=3)
                    if results:
                        st.success(f"Retrieved {len(results)} chunks for test query.")
                        for i, r in enumerate(results, 1):
                            st.markdown(f"**Chunk {i}** (Source: {r['source']}, "
                                        f"Score: {r['score']:.3f})")
                            st.text(r["text"][:300] + "…" if len(r["text"]) > 300 else r["text"])
                    else:
                        st.warning("No results returned. Try rebuilding the index.")

        except Exception as e:
            st.error(f"RAG Pipeline error: {str(e)}")

    st.markdown("---")

    st.subheader("LLM")
    from config import OLLAMA_BASE_URL, OLLAMA_MODEL
    st.text(f"Endpoint: {OLLAMA_BASE_URL} | Model: {OLLAMA_MODEL}")

    # Test Ollama connection
    if st.button("Test Ollama Connection"):
        import requests
        try:
            resp = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
            if resp.status_code == 200:
                models = resp.json().get("models", [])
                st.success(f"Connected! Available models: {', '.join(m['name'] for m in models)}")
            else:
                st.warning(f"Connection returned status {resp.status_code}. Template fallback will be used.")
        except Exception as e:
            st.warning(f"Cannot connect to Ollama: {str(e)}. Template fallback will be used.")

    st.markdown("---")
    st.subheader("Database")
    db = SessionLocal()
    try:
        from database.models import Customer, Transaction, Alert, SARReport, AuditLog
        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric("Customers", db.query(Customer).count())
        col2.metric("Transactions", db.query(Transaction).count())
        col3.metric("Alerts", db.query(Alert).count())
        col4.metric("SAR Reports", db.query(SARReport).count())
        col5.metric("Audit Logs", db.query(AuditLog).count())
    finally:
        db.close()


# ==================== MAIN APP ====================
def main():
    if not st.session_state.authenticated:
        show_login()
        return

    page = show_sidebar()

    # Handle page override from alert queue
    if hasattr(st.session_state, 'page_override'):
        page = st.session_state.page_override
        del st.session_state.page_override

    if page == "Alert Queue":
        page_alert_queue()
    elif page == "Generate SAR":
        page_generate_sar()
    elif page == "SAR Reports":
        page_sar_reports()
    elif page == "Audit Trail":
        page_audit_trail()
    elif page == "Settings":
        page_settings()


if __name__ == "__main__":
    main()

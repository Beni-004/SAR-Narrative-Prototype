"""
Audit Trail Manager - tracks every action, data access, and decision.
"""
import datetime
import uuid
import json
from database.db import SessionLocal
from database.models import AuditLog


class AuditTrail:
    """Manages the complete audit trail for SAR generation."""

    def __init__(self, user: str, session_id: str = None):
        self.user = user
        self.session_id = session_id or str(uuid.uuid4())
        self._entries = []  # In-memory buffer for current session

    def log(self, action: str, category: str, details: dict = None,
            sar_id: str = None, alert_id: str = None,
            data_points_used: list = None, rules_matched: list = None,
            reasoning: str = None, component: str = None):
        """Log an audit entry."""
        entry = AuditLog(
            timestamp=datetime.datetime.now(datetime.UTC),
            sar_id=sar_id,
            alert_id=alert_id,
            user=self.user,
            action=action,
            category=category,
            details=details or {},
            data_points_used=data_points_used or [],
            rules_matched=rules_matched or [],
            reasoning=reasoning,
            component=component or "system",
            session_id=self.session_id,
        )
        # Persist to database
        db = SessionLocal()
        try:
            db.add(entry)
            db.commit()
            db.refresh(entry)
            self._entries.append({
                "id": entry.id,
                "timestamp": entry.timestamp.isoformat(),
                "action": action,
                "category": category,
                "details": details,
                "data_points_used": data_points_used,
                "rules_matched": rules_matched,
                "reasoning": reasoning,
                "component": component,
            })
        finally:
            db.close()
        return entry

    def log_data_access(self, data_source: str, fields: list,
                        record_count: int, purpose: str, **kwargs):
        """Log a data access event with domain boundary tracking."""
        return self.log(
            action=f"data_accessed:{data_source}",
            category="data_access",
            details={
                "data_source": data_source,
                "fields_accessed": fields,
                "record_count": record_count,
                "purpose": purpose,
                "domain": data_source,  # Track domain boundary
            },
            data_points_used=fields,
            reasoning=f"Accessed {record_count} records from {data_source} for {purpose}",
            component="data_layer",
            **kwargs,
        )

    def log_analysis(self, rule_name: str, matched: bool, evidence: dict,
                     reasoning: str, **kwargs):
        """Log a pattern analysis result."""
        return self.log(
            action=f"rule_evaluated:{rule_name}",
            category="analysis",
            details={
                "rule_name": rule_name,
                "matched": matched,
                "evidence": evidence,
            },
            rules_matched=[rule_name] if matched else [],
            reasoning=reasoning,
            component="analysis_engine",
            **kwargs,
        )

    def log_generation(self, model: str, prompt_summary: str,
                       narrative_length: int, **kwargs):
        """Log narrative generation event."""
        return self.log(
            action="narrative_generated",
            category="generation",
            details={
                "model": model,
                "prompt_summary": prompt_summary,
                "narrative_length": narrative_length,
            },
            reasoning=f"Generated narrative using {model} ({narrative_length} chars)",
            component="narrative_generator",
            **kwargs,
        )

    def log_edit(self, field_changed: str, old_value_summary: str,
                 new_value_summary: str, **kwargs):
        """Log an edit event."""
        return self.log(
            action=f"report_edited:{field_changed}",
            category="edit",
            details={
                "field_changed": field_changed,
                "old_value_summary": old_value_summary[:200],
                "new_value_summary": new_value_summary[:200],
            },
            reasoning=f"User edited {field_changed}",
            component="ui",
            **kwargs,
        )

    def log_approval(self, decision: str, comments: str = "", **kwargs):
        """Log approval/rejection."""
        return self.log(
            action=f"report_{decision}",
            category="approval",
            details={"decision": decision, "comments": comments},
            reasoning=f"Report {decision}: {comments}" if comments else f"Report {decision}",
            component="approval_workflow",
            **kwargs,
        )

    def get_session_entries(self):
        """Get all entries for current session."""
        return self._entries

    @staticmethod
    def get_entries_for_sar(sar_id: str):
        """Get all audit entries for a given SAR report."""
        db = SessionLocal()
        try:
            entries = db.query(AuditLog).filter(
                AuditLog.sar_id == sar_id
            ).order_by(AuditLog.timestamp).all()
            return [{
                "id": e.id,
                "timestamp": e.timestamp.isoformat(),
                "user": e.user,
                "action": e.action,
                "category": e.category,
                "details": e.details,
                "data_points_used": e.data_points_used,
                "rules_matched": e.rules_matched,
                "reasoning": e.reasoning,
                "component": e.component,
            } for e in entries]
        finally:
            db.close()

    @staticmethod
    def get_all_entries(limit=100):
        """Get recent audit entries."""
        db = SessionLocal()
        try:
            entries = db.query(AuditLog).order_by(
                AuditLog.timestamp.desc()
            ).limit(limit).all()
            return [{
                "id": e.id,
                "timestamp": e.timestamp.isoformat(),
                "user": e.user,
                "action": e.action,
                "category": e.category,
                "details": e.details,
                "data_points_used": e.data_points_used,
                "rules_matched": e.rules_matched,
                "reasoning": e.reasoning,
                "component": e.component,
                "sar_id": e.sar_id,
                "alert_id": e.alert_id,
            } for e in entries]
        finally:
            db.close()

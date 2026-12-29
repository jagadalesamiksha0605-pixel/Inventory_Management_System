from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.transactions import next_code
from ..models.commercial import AIStockAlert


def upsert_alerts(db: Session, candidates: list[dict]) -> dict:
    """
    Stage 12: Persist generated explainable alerts without creating duplicates,
    and automatically resolve Open alerts whose triggering condition no longer applies.
    """
    existing_all = db.scalars(select(AIStockAlert)).all()
    by_dedup = {a.dedup_key: a for a in existing_all}
    seen_keys = set()
    created = 0
    updated = 0
    resolved = 0

    for c in candidates:
        dk = c["dedup_key"]
        seen_keys.add(dk)
        existing = by_dedup.get(dk)
        if existing:
            existing.triggering_reason = c["triggering_reason"]
            existing.historical_demand = c["historical_demand"]
            existing.current_demand = c["current_demand"]
            existing.available_stock = c["available_stock"]
            existing.reserved_stock = c["reserved_stock"]
            existing.incoming_stock = c["incoming_stock"]
            existing.expected_demand = c["expected_demand"]
            existing.supplier_lead_time_days = c.get("supplier_lead_time_days")
            existing.risk_level = c["risk_level"]
            existing.recommendation = c["recommendation"]
            existing.analysis_metadata = c.get("analysis_metadata", {})
            existing.generated_at = datetime.now(timezone.utc)
            if existing.status == "Resolved":
                existing.status = "Open"
            updated += 1
        else:
            code = next_code(db, AIStockAlert, AIStockAlert.alert_code, "ALT-", 4)
            alert = AIStockAlert(
                alert_code=code,
                material_id=c["material_id"],
                branch_id=c["branch_id"],
                alert_category=c["alert_category"],
                triggering_reason=c["triggering_reason"],
                historical_demand=c["historical_demand"],
                current_demand=c["current_demand"],
                available_stock=c["available_stock"],
                reserved_stock=c["reserved_stock"],
                incoming_stock=c["incoming_stock"],
                expected_demand=c["expected_demand"],
                supplier_lead_time_days=c.get("supplier_lead_time_days"),
                risk_level=c["risk_level"],
                recommendation=c["recommendation"],
                analysis_metadata=c.get("analysis_metadata", {}),
                dedup_key=dk,
                status="Open",
            )
            db.add(alert)
            db.flush()
            created += 1

    for alert in existing_all:
        if alert.status == "Open" and alert.dedup_key not in seen_keys:
            alert.status = "Resolved"
            resolved += 1

    return {"created": created, "updated": updated, "resolved": resolved, "active_candidates": len(candidates)}

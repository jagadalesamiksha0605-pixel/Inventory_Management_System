import pandas as pd
from sqlalchemy.orm import Session

from .alert_manager import upsert_alerts
from .branch_compare import analyze_branch_redistribution
from .bulk_detector import detect_bulk_purchases
from .cleaner import clean_billing, clean_issues
from .demand import build_demand_history, compute_window_metrics
from .extractor import extract_datasets
from .incoming import compute_stock_and_incoming
from .lead_time import compute_supplier_delays, evaluate_lead_time_risk
from .seasonal import detect_seasonal_patterns
from .trends import detect_sustained_trends
from .waste_risk import evaluate_waste_risk


def run_demand_analysis(db: Session, as_of: pd.Timestamp | None = None) -> dict:
    """
    Execute all 12 modular stages of the Inventory Management System Demand Trend-Based Stock Alert Engine
    and return both explainable alerts and per-material demand summary metrics.
    """
    as_of_ts = as_of or pd.Timestamp.now("UTC").normalize().tz_localize(None)

    ds = extract_datasets(db)
    clean_bill = clean_billing(ds.billing)
    clean_iss = clean_issues(ds.issues)
    demand_df = build_demand_history(clean_bill, clean_iss)
    window_df = compute_window_metrics(demand_df, as_of_ts, window_days=15)

    bulk_map = detect_bulk_purchases(demand_df, as_of_ts, window_days=15)
    trend_map = detect_sustained_trends(window_df, bulk_map)
    stock_map = compute_stock_and_incoming(ds.balances, ds.incoming_pos)
    delays_map = compute_supplier_delays(ds.supplier_perf)
    seasonal_map = detect_seasonal_patterns(demand_df, as_of_ts)
    redistribution_ops = analyze_branch_redistribution(ds.materials, ds.branches, window_df, stock_map)
    waste_risks = evaluate_waste_risk(ds.materials, window_df, stock_map, ds.batches, as_of_ts)

    mat_lookup = {int(r["material_id"]): r for _, r in ds.materials.iterrows()}
    branch_lookup = {int(r["branch_id"]): r["branch_name"] for _, r in ds.branches.iterrows()}
    win_lookup = {(int(r["branch_id"]), int(r["material_id"])): r for _, r in window_df.iterrows()}

    candidates: list[dict] = []

    # Evaluate per (branch, material) demand, bulk, incoming, lead-time, seasonal & low-stock rules
    all_keys = set(stock_map.keys()) | set(win_lookup.keys())
    for br_id, mat_id in sorted(all_keys):
        mat = mat_lookup.get(mat_id)
        if mat is None or mat["status"] != "Active":
            continue
        br_name = branch_lookup.get(br_id, f"Branch {br_id}")
        st = stock_map.get((br_id, mat_id), {"usable_stock": 0.0, "reserved_stock": 0.0, "available_stock": 0.0, "incoming_stock": 0.0, "open_po_nos": [], "earliest_eta": None})
        win = win_lookup.get((br_id, mat_id))
        daily = float(win["daily_demand"]) if win is not None else 0.0
        cur_15 = float(win["current_window_qty"]) if win is not None else 0.0
        prev_15 = float(win["prior_window_qty"]) if win is not None else 0.0
        avail = float(st["available_stock"])
        reserved = float(st["reserved_stock"])
        incoming = float(st["incoming_stock"])
        expected_30 = round(daily * 30.0, 2)
        min_stock = float(mat["min_stock"]) if pd.notna(mat["min_stock"]) else 0.0
        safety_stock = float(mat["safety_stock"]) if pd.notna(mat["safety_stock"]) else 0.0
        lt_days = int(mat["supplier_lead_time_days"]) if pd.notna(mat["supplier_lead_time_days"]) else 7
        sup_delay = delays_map.get(int(mat["preferred_supplier_id"]), 0.0) if pd.notna(mat["preferred_supplier_id"]) else 0.0

        bulk = bulk_map.get((br_id, mat_id))
        trend = trend_map.get((br_id, mat_id))
        seasonal = seasonal_map.get((br_id, mat_id))

        # Scenario 2: Single isolated bulk purchase (do NOT generate false sustained demand procurement alert)
        if bulk and bulk["is_isolated"]:
            candidates.append(
                {
                    "material_id": mat_id,
                    "branch_id": br_id,
                    "alert_category": "BULK_PURCHASE_ISOLATED",
                    "triggering_reason": (
                        f"Isolated bulk transaction of {bulk['outlier_qty']:.0f} units on {bulk['latest_outlier_date']} "
                        f"at {br_name} (typical txn median {bulk['median_txn_qty']:.0f}); subsequent demand returned to baseline."
                    ),
                    "historical_demand": prev_15,
                    "current_demand": cur_15,
                    "available_stock": avail,
                    "reserved_stock": reserved,
                    "incoming_stock": incoming,
                    "expected_demand": round(bulk["non_outlier_current_qty"] * 2.0, 2),
                    "supplier_lead_time_days": lt_days,
                    "risk_level": "LOW",
                    "recommendation": "Bulk transaction preserved in history and excluded from sustained-growth calculation. No emergency PO triggered.",
                    "analysis_metadata": bulk,
                    "dedup_key": f"BULK_PURCHASE_ISOLATED:{br_id}:{mat_id}",
                }
            )

        # Scenario 5: Seasonal demand peak (distinguish from permanent growth)
        if seasonal:
            candidates.append(
                {
                    "material_id": mat_id,
                    "branch_id": br_id,
                    "alert_category": "SEASONAL_PATTERN",
                    "triggering_reason": (
                        f"Recurring seasonal peak detected for {seasonal['month_name']} at {br_name}: "
                        f"historical {seasonal['month_name']} average ({seasonal['prior_same_month_avg']:.0f}) is "
                        f"{seasonal['seasonal_index']:.2f}x the annual monthly average ({seasonal['annual_monthly_avg']:.0f})."
                    ),
                    "historical_demand": seasonal["prior_same_month_avg"],
                    "current_demand": seasonal["current_month_qty"],
                    "available_stock": avail,
                    "reserved_stock": reserved,
                    "incoming_stock": incoming,
                    "expected_demand": seasonal["prior_same_month_avg"],
                    "supplier_lead_time_days": lt_days,
                    "risk_level": "MEDIUM" if (avail + incoming) < seasonal["prior_same_month_avg"] else "LOW",
                    "recommendation": "Align replenishment for the seasonal window without permanently raising baseline reorder levels.",
                    "analysis_metadata": seasonal,
                    "dedup_key": f"SEASONAL_PATTERN:{br_id}:{mat_id}",
                }
            )

        # Scenario 1 & Scenario 3: Sustained demand increase + Incoming stock validation
        if trend and trend["is_sustained_increase"] and not seasonal:
            if avail < expected_30 and (avail + incoming) >= expected_30:
                candidates.append(
                    {
                        "material_id": mat_id,
                        "branch_id": br_id,
                        "alert_category": "INCOMING_COVERED",
                        "triggering_reason": (
                            f"Demand increased by {trend['growth_pct']}% ({prev_15:.0f} -> {trend['adjusted_current_qty']:.0f} in 15 days), "
                            f"but confirmed incoming PO(s) {', '.join(st['open_po_nos'])} ({incoming:.0f} units) cover projected {expected_30:.0f}-unit requirement."
                        ),
                        "historical_demand": prev_15,
                        "current_demand": trend["adjusted_current_qty"],
                        "available_stock": avail,
                        "reserved_stock": reserved,
                        "incoming_stock": incoming,
                        "expected_demand": expected_30,
                        "supplier_lead_time_days": lt_days,
                        "risk_level": "LOW",
                        "recommendation": "Demand is increasing, but the existing purchase order is expected to cover the projected requirement. Additional procurement may not be necessary at this time.",
                        "analysis_metadata": {"trend": trend, "open_pos": st["open_po_nos"], "eta": st["earliest_eta"]},
                        "dedup_key": f"INCOMING_COVERED:{br_id}:{mat_id}",
                    }
                )
            else:
                deficit = max(0.0, expected_30 - (avail + incoming))
                candidates.append(
                    {
                        "material_id": mat_id,
                        "branch_id": br_id,
                        "alert_category": "SUSTAINED_DEMAND_INCREASE",
                        "triggering_reason": (
                            f"Sustained demand increase of {trend['growth_pct']}% at {br_name} "
                            f"({prev_15:.0f} prior 15d -> {trend['adjusted_current_qty']:.0f} current 15d across {trend['active_days_current']} active days)."
                        ),
                        "historical_demand": prev_15,
                        "current_demand": trend["adjusted_current_qty"],
                        "available_stock": avail,
                        "reserved_stock": reserved,
                        "incoming_stock": incoming,
                        "expected_demand": expected_30,
                        "supplier_lead_time_days": lt_days,
                        "risk_level": "HIGH" if deficit > 0 else "MEDIUM",
                        "recommendation": (
                            f"Increase replenishment: projected 30-day demand is {expected_30:.0f}, available+incoming is {avail + incoming:.0f}. "
                            f"Suggested procurement: {max(deficit, min_stock - avail):.0f} units."
                        ),
                        "analysis_metadata": trend,
                        "dedup_key": f"SUSTAINED_DEMAND_INCREASE:{br_id}:{mat_id}",
                    }
                )

        # Scenario 4: Supplier delivery lead-time risk
        lt_eval = evaluate_lead_time_risk(
            daily_demand=daily,
            available_stock=avail,
            incoming_stock=incoming,
            safety_stock=safety_stock,
            lead_time_days=lt_days,
            avg_delay_days=sup_delay,
            earliest_eta=st["earliest_eta"],
            as_of=as_of_ts,
        )
        if lt_eval["at_risk"]:
            candidates.append(
                {
                    "material_id": mat_id,
                    "branch_id": br_id,
                    "alert_category": "LEAD_TIME_RISK",
                    "triggering_reason": (
                        f"At {daily:.1f} units/day over {lt_eval['effective_lead_time_days']:.0f}d effective lead time "
                        f"(consumption {lt_eval['consumption_during_lt']:.0f} + safety {safety_stock:.0f} = {lt_eval['required_cover']:.0f}), "
                        f"usable unreserved stock ({avail:.0f}) gives only {lt_eval['days_until_stockout']:.1f} days of cover."
                    ),
                    "historical_demand": prev_15,
                    "current_demand": cur_15,
                    "available_stock": avail,
                    "reserved_stock": reserved,
                    "incoming_stock": incoming,
                    "expected_demand": lt_eval["required_cover"],
                    "supplier_lead_time_days": int(round(lt_eval["effective_lead_time_days"])),
                    "risk_level": "CRITICAL" if lt_eval["days_until_stockout"] < lt_days else "HIGH",
                    "recommendation": f"Initiate early procurement of at least {lt_eval['shortfall']:.0f} units or expedite open POs.",
                    "analysis_metadata": lt_eval,
                    "dedup_key": f"LEAD_TIME_RISK:{br_id}:{mat_id}",
                }
            )

        # Baseline Low-Stock Check (always verify minimum stock threshold)
        if avail < min_stock and not any(
            c["material_id"] == mat_id and c["branch_id"] == br_id and c["alert_category"] in ("LEAD_TIME_RISK", "INCOMING_COVERED")
            for c in candidates
        ):
            if (avail + incoming) >= min_stock and incoming > 0:
                candidates.append(
                    {
                        "material_id": mat_id,
                        "branch_id": br_id,
                        "alert_category": "INCOMING_COVERED",
                        "triggering_reason": f"Available stock ({avail:.0f}) is below minimum ({min_stock:.0f}), but incoming PO(s) of {incoming:.0f} units cover the gap.",
                        "historical_demand": prev_15,
                        "current_demand": cur_15,
                        "available_stock": avail,
                        "reserved_stock": reserved,
                        "incoming_stock": incoming,
                        "expected_demand": max(expected_30, min_stock),
                        "supplier_lead_time_days": lt_days,
                        "risk_level": "LOW",
                        "recommendation": "Track open PO delivery; no duplicate purchase requisition needed.",
                        "analysis_metadata": {"open_pos": st["open_po_nos"], "eta": st["earliest_eta"]},
                        "dedup_key": f"INCOMING_COVERED:{br_id}:{mat_id}",
                    }
                )
            else:
                candidates.append(
                    {
                        "material_id": mat_id,
                        "branch_id": br_id,
                        "alert_category": "LOW_STOCK",
                        "triggering_reason": f"Available unreserved stock ({avail:.0f}) at {br_name} is below minimum level ({min_stock:.0f}).",
                        "historical_demand": prev_15,
                        "current_demand": cur_15,
                        "available_stock": avail,
                        "reserved_stock": reserved,
                        "incoming_stock": incoming,
                        "expected_demand": max(expected_30, min_stock),
                        "supplier_lead_time_days": lt_days,
                        "risk_level": "CRITICAL" if avail <= 0 else "HIGH",
                        "recommendation": f"Raise purchase requisition for {max(0.0, float(mat['max_stock'] or min_stock) - avail - incoming):.0f} units.",
                        "analysis_metadata": {"min_stock": min_stock},
                        "dedup_key": f"LOW_STOCK:{br_id}:{mat_id}",
                    }
                )

    # Scenario 6: Branch redistribution before purchasing
    for op in redistribution_ops:
        candidates.append(
            {
                "material_id": op["material_id"],
                "branch_id": op["target_branch_id"],
                "alert_category": "BRANCH_REDISTRIBUTION",
                "triggering_reason": (
                    f"{op['target_branch_name']} has projected shortage (avail {op['target_available']:.0f}, 30d demand {op['target_30d_demand']:.0f}) "
                    f"while {op['source_branch_name']} holds surplus ({op['source_available']:.0f} avail vs {op['source_30d_demand']:.0f} 30d demand)."
                ),
                "historical_demand": op["source_30d_demand"],
                "current_demand": op["target_30d_demand"],
                "available_stock": op["target_available"],
                "reserved_stock": 0.0,
                "incoming_stock": 0.0,
                "expected_demand": op["target_30d_demand"],
                "supplier_lead_time_days": None,
                "risk_level": "MEDIUM",
                "recommendation": f"Transfer {op['transfer_qty']:.0f} units from {op['source_branch_name']} to {op['target_branch_name']} before creating a new PO.",
                "analysis_metadata": op,
                "dedup_key": f"BRANCH_REDISTRIBUTION:{op['target_branch_id']}:{op['material_id']}",
            }
        )

    # Scenario 7: Inventory waste prevention
    for wr in waste_risks:
        candidates.append(
            {
                "material_id": wr["material_id"],
                "branch_id": wr["branch_id"],
                "alert_category": "WASTE_PREVENTION",
                "triggering_reason": wr["reason"],
                "historical_demand": wr["baseline_30d_demand"],
                "current_demand": wr["recent_30d_demand"],
                "available_stock": wr["available_stock"],
                "reserved_stock": 0.0,
                "incoming_stock": wr["incoming_stock"],
                "expected_demand": wr["recent_30d_demand"],
                "supplier_lead_time_days": None,
                "risk_level": wr["risk_level"],
                "recommendation": wr["recommendation"],
                "analysis_metadata": wr,
                "dedup_key": f"WASTE_PREVENTION:{wr['branch_id']}:{wr['material_id']}",
            }
        )

    summary = upsert_alerts(db, candidates)
    return {"summary": summary, "window_metrics": window_df.to_dict(orient="records")}

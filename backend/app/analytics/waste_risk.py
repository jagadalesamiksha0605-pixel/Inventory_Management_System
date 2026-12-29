import pandas as pd


def evaluate_waste_risk(
    materials_df: pd.DataFrame,
    window_df: pd.DataFrame,
    stock_map: dict[tuple[int, int], dict],
    batches_df: pd.DataFrame,
    as_of: pd.Timestamp,
) -> list[dict]:
    """
    Stage 10 (Scenario 7): Proactively detect inventory waste/obsolescence/expiry risk before stock
    becomes dead or expired — combining slow-down trends, excessive cover, incoming stock, and shelf life.
    """
    risks: list[dict] = []
    if materials_df.empty:
        return risks

    win_lookup: dict[tuple[int, int], dict] = {}
    if not window_df.empty:
        for _, r in window_df.iterrows():
            win_lookup[(int(r["branch_id"]), int(r["material_id"]))] = r.to_dict()

    earliest_expiry_by_mat: dict[int, pd.Timestamp] = {}
    if not batches_df.empty:
        b = batches_df.dropna(subset=["expiry_date"]).copy()
        b["expiry_date"] = pd.to_datetime(b["expiry_date"], errors="coerce")
        b = b[b["expiry_date"].notna() & (b["expiry_date"] >= as_of)]
        if not b.empty:
            for mat_id, grp in b.groupby("material_id"):
                earliest_expiry_by_mat[int(mat_id)] = grp["expiry_date"].min()

    mat_lookup = {int(r["material_id"]): r for _, r in materials_df.iterrows()}

    for (branch_id, material_id), st in stock_map.items():
        mat = mat_lookup.get(material_id)
        if mat is None:
            continue
        avail = float(st["available_stock"])
        incoming = float(st["incoming_stock"])
        if avail <= 0:
            continue

        win = win_lookup.get((branch_id, material_id), {})
        recent_30d = float(win.get("last_30d_qty", 0.0))
        baseline_30d = float(win.get("baseline_30d_avg", 0.0))
        daily = recent_30d / 30.0 if recent_30d > 0 else 0.0
        days_of_cover = (avail / daily) if daily > 0 else 999.0

        demand_slowdown = baseline_30d > 0 and recent_30d <= baseline_30d * 0.65
        excessive_cover = (recent_30d > 0 and days_of_cover >= 120) or (
            float(mat["max_stock"] or 0) > 0 and avail >= float(mat["max_stock"]) * 0.85 and demand_slowdown
        )

        exp_dt = earliest_expiry_by_mat.get(material_id)
        days_to_expiry = (exp_dt - as_of).days if exp_dt is not None else None
        expiry_risk = days_to_expiry is not None and (days_to_expiry <= 60 or days_to_expiry < days_of_cover)

        if excessive_cover or (demand_slowdown and avail > recent_30d * 2.5) or expiry_risk:
            reasons = []
            if demand_slowdown:
                reasons.append(f"30-day demand dropped from {baseline_30d:.0f} baseline to {recent_30d:.0f}")
            if excessive_cover:
                reasons.append(f"current stock ({avail:.0f}) covers ~{min(999, int(days_of_cover))} days")
            if expiry_risk and days_to_expiry is not None:
                reasons.append(f"batch expires in {days_to_expiry} days before projected depletion")
            if incoming > 0:
                reasons.append(f"{incoming:.0f} additional units are incoming on open POs")

            actions = ["Prioritize existing stock consumption (FIFO)"]
            if incoming > 0:
                actions.append("defer or reduce open purchase orders")
            else:
                actions.append("pause new replenishment")
            actions.append("evaluate inter-branch transfer or customer promotion")

            risks.append(
                {
                    "branch_id": branch_id,
                    "material_id": material_id,
                    "sku": mat["sku"],
                    "material_name": mat["name"],
                    "available_stock": round(avail, 2),
                    "incoming_stock": round(incoming, 2),
                    "recent_30d_demand": round(recent_30d, 2),
                    "baseline_30d_demand": round(baseline_30d, 2),
                    "days_of_cover": round(min(999.0, days_of_cover), 1),
                    "days_to_expiry": days_to_expiry,
                    "risk_level": "HIGH" if (expiry_risk or days_of_cover >= 180) else "MEDIUM",
                    "reason": "; ".join(reasons),
                    "recommendation": "Prevent waste: " + ", ".join(actions) + ".",
                }
            )
    return risks

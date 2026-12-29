import pandas as pd


def analyze_branch_redistribution(
    materials_df: pd.DataFrame,
    branches_df: pd.DataFrame,
    window_df: pd.DataFrame,
    stock_map: dict[tuple[int, int], dict],
) -> list[dict]:
    """
    Stage 9 (Scenario 6): Compare branch-wise demand & stock availability for each material,
    identifying transfer opportunities from surplus branches to shortage-risk branches.
    """
    opportunities: list[dict] = []
    if materials_df.empty or len(branches_df[branches_df["status"] == "Active"]) < 2:
        return opportunities

    branch_names = dict(zip(branches_df["branch_id"], branches_df["branch_name"]))
    active_branch_ids = branches_df[branches_df["status"] == "Active"]["branch_id"].tolist()

    win_lookup: dict[tuple[int, int], dict] = {}
    if not window_df.empty:
        for _, r in window_df.iterrows():
            win_lookup[(int(r["branch_id"]), int(r["material_id"]))] = r.to_dict()

    for _, mat in materials_df.iterrows():
        mat_id = int(mat["material_id"])
        min_stock = float(mat["min_stock"] or 0)
        branch_stats = []
        for br_id in active_branch_ids:
            br_id = int(br_id)
            st = stock_map.get((br_id, mat_id), {"available_stock": 0.0, "incoming_stock": 0.0})
            win = win_lookup.get((br_id, mat_id), {"daily_demand": 0.0, "last_30d_qty": 0.0, "current_window_qty": 0.0, "prior_window_qty": 0.0})
            avail = float(st["available_stock"])
            daily = float(win["daily_demand"])
            cover_days = (avail / daily) if daily > 0 else 999.0
            projected_30d = daily * 30.0
            surplus = max(0.0, avail - max(min_stock, projected_30d * 1.5))
            shortage = max(0.0, max(min_stock, projected_30d) - (avail + float(st["incoming_stock"])))
            branch_stats.append(
                {
                    "branch_id": br_id,
                    "branch_name": branch_names.get(br_id, str(br_id)),
                    "available": avail,
                    "incoming": float(st["incoming_stock"]),
                    "daily_demand": daily,
                    "last_30d_qty": float(win["last_30d_qty"]),
                    "cover_days": round(cover_days, 1),
                    "surplus": round(surplus, 2),
                    "shortage": round(shortage, 2),
                }
            )

        needy = [b for b in branch_stats if b["shortage"] > 0 and b["daily_demand"] > 0]
        donors = sorted([b for b in branch_stats if b["surplus"] > 0], key=lambda x: x["surplus"], reverse=True)
        for need in needy:
            if not donors:
                break
            donor = donors[0]
            if donor["branch_id"] == need["branch_id"]:
                continue
            transfer_qty = round(min(donor["surplus"], need["shortage"]), 2)
            if transfer_qty <= 0:
                continue
            opportunities.append(
                {
                    "material_id": mat_id,
                    "sku": mat["sku"],
                    "material_name": mat["name"],
                    "target_branch_id": need["branch_id"],
                    "target_branch_name": need["branch_name"],
                    "source_branch_id": donor["branch_id"],
                    "source_branch_name": donor["branch_name"],
                    "transfer_qty": transfer_qty,
                    "target_available": need["available"],
                    "target_30d_demand": round(need["last_30d_qty"], 2),
                    "source_available": donor["available"],
                    "source_30d_demand": round(donor["last_30d_qty"], 2),
                    "branch_comparison": branch_stats,
                }
            )
    return opportunities

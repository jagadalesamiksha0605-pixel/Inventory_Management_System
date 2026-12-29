import pandas as pd


def detect_sustained_trends(
    window_df: pd.DataFrame,
    bulk_map: dict[tuple[int, int], dict],
    growth_threshold: float = 0.30,
    min_active_days: int = 3,
) -> dict[tuple[int, int], dict]:
    """
    Stage 4 (Scenario 1): Identify consistent sustained demand increases over equivalent periods,
    ignoring single-day spikes or isolated bulk purchases.
    """
    trends: dict[tuple[int, int], dict] = {}
    if window_df.empty:
        return trends

    for _, row in window_df.iterrows():
        key = (int(row["branch_id"]), int(row["material_id"]))
        bulk = bulk_map.get(key)
        cur_qty = float(row["current_window_qty"])
        if bulk and bulk["is_isolated"]:
            cur_qty = float(bulk["non_outlier_current_qty"])

        prev_qty = float(row["prior_window_qty"])
        if prev_qty <= 0:
            continue

        growth_pct = (cur_qty - prev_qty) / prev_qty
        is_sustained = (
            growth_pct >= growth_threshold
            and int(row["active_days_current"]) >= min_active_days
            and not (bulk and bulk["is_isolated"] and cur_qty <= prev_qty * (1 + growth_threshold))
        )
        trends[key] = {
            "is_sustained_increase": bool(is_sustained),
            "adjusted_current_qty": round(cur_qty, 3),
            "prior_qty": round(prev_qty, 3),
            "growth_pct": round(growth_pct * 100.0, 1),
            "active_days_current": int(row["active_days_current"]),
        }
    return trends

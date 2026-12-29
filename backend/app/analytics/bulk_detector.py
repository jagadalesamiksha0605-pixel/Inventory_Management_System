import pandas as pd


def detect_bulk_purchases(
    demand_df: pd.DataFrame,
    as_of: pd.Timestamp,
    window_days: int = 15,
) -> dict[tuple[int, int], dict]:
    """
    Stage 5 (Scenario 2): Identify isolated single bulk purchases vs genuine sustained demand.
    Preserves transactions in history while tagging whether current window surge is driven by an isolated bulk order.
    """
    results: dict[tuple[int, int], dict] = {}
    if demand_df.empty:
        return results

    cur_start = as_of - pd.Timedelta(days=window_days - 1)
    sales = demand_df[demand_df["qty"] > 0].copy()

    for (branch_id, material_id), grp in sales.groupby(["branch_id", "material_id"]):
        hist = grp[grp["demand_date"] < cur_start]
        cur = grp[(grp["demand_date"] >= cur_start) & (grp["demand_date"] <= as_of)]
        if cur.empty:
            continue

        ref_qty = hist["qty"] if len(hist) >= 3 else grp["qty"]
        median_txn = float(ref_qty.median()) if not ref_qty.empty else 0.0
        q75 = float(ref_qty.quantile(0.75)) if not ref_qty.empty else 0.0
        q25 = float(ref_qty.quantile(0.25)) if not ref_qty.empty else 0.0
        iqr = max(q75 - q25, median_txn * 0.5, 1.0)
        threshold = max(median_txn * 3.0, q75 + 2.5 * iqr, 10.0)

        outliers = cur[cur["qty"] >= threshold]
        if outliers.empty:
            continue

        non_outlier_cur = cur[cur["qty"] < threshold]
        outlier_qty = float(outliers["qty"].sum())
        non_outlier_qty = float(non_outlier_cur["qty"].sum())
        prev_start = cur_start - pd.Timedelta(days=window_days)
        prev_qty = float(grp[(grp["demand_date"] >= prev_start) & (grp["demand_date"] < cur_start)]["qty"].sum())

        # Isolated if there are <= 2 outlier spikes and remaining demand stays near prior baseline
        is_isolated = len(outliers) <= 2 and (prev_qty == 0 or non_outlier_qty <= prev_qty * 1.2)
        results[(int(branch_id), int(material_id))] = {
            "has_bulk_outlier": True,
            "is_isolated": bool(is_isolated),
            "outlier_qty": round(outlier_qty, 3),
            "outlier_count": int(len(outliers)),
            "non_outlier_current_qty": round(non_outlier_qty, 3),
            "median_txn_qty": round(median_txn, 3),
            "threshold": round(threshold, 3),
            "latest_outlier_date": outliers["demand_date"].max().strftime("%Y-%m-%d"),
        }
    return results

import pandas as pd


def detect_seasonal_patterns(demand_df: pd.DataFrame, as_of: pd.Timestamp) -> dict[tuple[int, int], dict]:
    """
    Stage 8 (Scenario 5): Compare current month demand against historical same-month demand
    to identify recurring seasonal peaks vs permanent structural demand growth.
    """
    patterns: dict[tuple[int, int], dict] = {}
    if demand_df.empty:
        return patterns

    df = demand_df[demand_df["qty"] > 0].copy()
    if df.empty:
        return patterns

    df["year"] = df["demand_date"].dt.year
    df["month"] = df["demand_date"].dt.month
    cur_year = as_of.year
    cur_month = as_of.month

    for (branch_id, material_id), grp in df.groupby(["branch_id", "material_id"]):
        monthly = grp.groupby(["year", "month"])["qty"].sum().reset_index()
        prior_same_month = monthly[(monthly["month"] == cur_month) & (monthly["year"] < cur_year)]
        if prior_same_month.empty:
            continue

        overall_monthly_avg = float(monthly[monthly["year"] < cur_year]["qty"].mean()) if (monthly["year"] < cur_year).any() else float(monthly["qty"].mean())
        if overall_monthly_avg <= 0:
            continue

        same_month_hist_avg = float(prior_same_month["qty"].mean())
        seasonal_index = same_month_hist_avg / overall_monthly_avg
        cur_month_qty = float(monthly[(monthly["month"] == cur_month) & (monthly["year"] == cur_year)]["qty"].sum())

        if seasonal_index >= 1.25:
            patterns[(int(branch_id), int(material_id))] = {
                "is_seasonal_peak": True,
                "seasonal_index": round(seasonal_index, 2),
                "prior_same_month_avg": round(same_month_hist_avg, 2),
                "annual_monthly_avg": round(overall_monthly_avg, 2),
                "current_month_qty": round(cur_month_qty, 2),
                "month_name": as_of.strftime("%B"),
            }
    return patterns

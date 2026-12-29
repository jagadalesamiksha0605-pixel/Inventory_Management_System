import pandas as pd


def build_demand_history(clean_billing_df: pd.DataFrame, clean_issues_df: pd.DataFrame) -> pd.DataFrame:
    """Combine valid billing sales and internal plant material issues into unified daily demand series."""
    parts = []
    if not clean_billing_df.empty:
        b = clean_billing_df[["branch_id", "material_id", "customer_id", "txn_date", "net_qty", "txn_type"]].copy()
        b = b.rename(columns={"txn_date": "demand_date", "net_qty": "qty"})
        b["source"] = "BILLING"
        parts.append(b)
    if not clean_issues_df.empty:
        i = clean_issues_df[["branch_id", "material_id", "issue_date", "qty"]].copy()
        i["customer_id"] = -1
        i["txn_type"] = "ISSUE"
        i["demand_date"] = i["issue_date"]
        i["source"] = "ISSUE"
        parts.append(i[["branch_id", "material_id", "customer_id", "demand_date", "qty", "txn_type", "source"]])

    if not parts:
        return pd.DataFrame(columns=["branch_id", "material_id", "customer_id", "demand_date", "qty", "txn_type", "source"])
    return pd.concat(parts, ignore_index=True)


def compute_window_metrics(
    demand_df: pd.DataFrame,
    as_of: pd.Timestamp,
    window_days: int = 15,
) -> pd.DataFrame:
    """Stage 3: Compute equivalent-period demand metrics (current 15d vs prior 15d, 30d, 90d baseline)."""
    if demand_df.empty:
        return pd.DataFrame(
            columns=[
                "branch_id", "material_id", "current_window_qty", "prior_window_qty",
                "last_30d_qty", "baseline_30d_avg", "daily_demand", "active_days_current", "txn_count_current",
            ]
        )

    cur_start = as_of - pd.Timedelta(days=window_days - 1)
    prev_start = cur_start - pd.Timedelta(days=window_days)
    prev_end = cur_start - pd.Timedelta(days=1)
    d30_start = as_of - pd.Timedelta(days=29)
    d90_start = as_of - pd.Timedelta(days=89)

    rows = []
    for (branch_id, material_id), grp in demand_df.groupby(["branch_id", "material_id"]):
        cur = grp[(grp["demand_date"] >= cur_start) & (grp["demand_date"] <= as_of)]
        prev = grp[(grp["demand_date"] >= prev_start) & (grp["demand_date"] <= prev_end)]
        d30 = grp[(grp["demand_date"] >= d30_start) & (grp["demand_date"] <= as_of)]
        d90 = grp[(grp["demand_date"] >= d90_start) & (grp["demand_date"] <= as_of)]

        cur_qty = max(0.0, float(cur["qty"].sum()))
        prev_qty = max(0.0, float(prev["qty"].sum()))
        d30_qty = max(0.0, float(d30["qty"].sum()))
        d90_qty = max(0.0, float(d90["qty"].sum()))
        baseline_30d = d90_qty / 3.0 if d90_qty > 0 else d30_qty
        daily = max(cur_qty / window_days, d30_qty / 30.0)
        active_days_cur = int(cur.loc[cur["qty"] > 0, "demand_date"].dt.date.nunique())
        txn_count_cur = int((cur["qty"] > 0).sum())

        rows.append(
            {
                "branch_id": int(branch_id),
                "material_id": int(material_id),
                "current_window_qty": round(cur_qty, 3),
                "prior_window_qty": round(prev_qty, 3),
                "last_30d_qty": round(d30_qty, 3),
                "baseline_30d_avg": round(baseline_30d, 3),
                "daily_demand": round(daily, 3),
                "active_days_current": active_days_cur,
                "txn_count_current": txn_count_cur,
            }
        )
    return pd.DataFrame(rows)

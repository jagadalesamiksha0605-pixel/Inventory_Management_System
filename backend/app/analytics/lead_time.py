import pandas as pd


def compute_supplier_delays(supplier_perf_df: pd.DataFrame) -> dict[int, float]:
    """Compute average supplier delivery delay (in days) from historical GRNs vs PO expected dates."""
    if supplier_perf_df.empty:
        return {}
    df = supplier_perf_df.copy()
    df["expected_delivery_date"] = pd.to_datetime(df["expected_delivery_date"], errors="coerce")
    df["received_date"] = pd.to_datetime(df["received_date"], errors="coerce")
    df = df.dropna(subset=["expected_delivery_date", "received_date"])
    if df.empty:
        return {}
    df["delay_days"] = (df["received_date"] - df["expected_delivery_date"]).dt.days.clip(lower=0)
    return {int(k): round(float(v), 1) for k, v in df.groupby("supplier_id")["delay_days"].mean().items()}


def evaluate_lead_time_risk(
    daily_demand: float,
    available_stock: float,
    incoming_stock: float,
    safety_stock: float,
    lead_time_days: int,
    avg_delay_days: float,
    earliest_eta: str | None,
    as_of: pd.Timestamp,
) -> dict:
    """
    Stage 7 (Scenario 4): Evaluate whether available stock covers consumption during supplier lead time
    plus safety stock and supplier reliability delay.
    """
    effective_lt = max(1.0, float(lead_time_days) + avg_delay_days)
    consumption_during_lt = daily_demand * effective_lt
    required_cover = consumption_during_lt + float(safety_stock)
    shortfall_without_incoming = max(0.0, required_cover - available_stock)

    # Check if incoming PO arrives before stock runs out
    days_until_stockout = (available_stock / daily_demand) if daily_demand > 0 else 999.0
    incoming_arrives_in_time = False
    if incoming_stock > 0 and earliest_eta:
        eta_days = (pd.Timestamp(earliest_eta) - as_of).days
        incoming_arrives_in_time = eta_days <= days_until_stockout

    at_risk = daily_demand > 0 and available_stock < required_cover and not (
        incoming_arrives_in_time and (available_stock + incoming_stock) >= required_cover
    )

    return {
        "at_risk": bool(at_risk),
        "effective_lead_time_days": round(effective_lt, 1),
        "consumption_during_lt": round(consumption_during_lt, 2),
        "required_cover": round(required_cover, 2),
        "days_until_stockout": round(days_until_stockout, 1),
        "shortfall": round(shortfall_without_incoming, 2),
        "incoming_arrives_in_time": bool(incoming_arrives_in_time),
    }

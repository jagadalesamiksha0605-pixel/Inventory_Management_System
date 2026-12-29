import pandas as pd


def clean_billing(billing_df: pd.DataFrame) -> pd.DataFrame:
    """Stage 2: Exclude cancelled invoices/transactions, deduplicate billing lines, normalize dates & quantities."""
    if billing_df.empty:
        return billing_df.copy()

    df = billing_df.copy()
    df["qty"] = pd.to_numeric(df["qty"], errors="coerce").fillna(0.0)
    df["txn_date"] = pd.to_datetime(df["txn_date"], errors="coerce")

    # Exclude cancelled invoices or cancelled billing records from valid demand calculations
    df = df[
        (df["invoice_status"] != "Cancelled")
        & (df["status"] != "Cancelled")
        & (df["txn_type"] != "CANCELLATION")
        & (df["txn_date"].notna())
    ].copy()

    # Deduplicate accidental duplicate invoice line postings
    df = df.drop_duplicates(subset=["invoice_id", "material_id", "txn_date", "txn_type", "qty"])

    # Returns reduce net demand while keeping transaction history intact
    df["net_qty"] = df.apply(lambda r: -abs(r["qty"]) if r["txn_type"] == "RETURN" else abs(r["qty"]), axis=1)
    return df


def clean_issues(issues_df: pd.DataFrame) -> pd.DataFrame:
    """Normalize internal consumption / material issue dates and quantities."""
    if issues_df.empty:
        return issues_df.copy()
    df = issues_df.copy()
    df["qty"] = pd.to_numeric(df["qty"], errors="coerce").fillna(0.0)
    df["issue_date"] = pd.to_datetime(df["issue_date"], errors="coerce")
    return df[df["issue_date"].notna() & (df["qty"] > 0)].copy()

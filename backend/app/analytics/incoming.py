import pandas as pd


def compute_stock_and_incoming(
    balances_df: pd.DataFrame,
    incoming_pos_df: pd.DataFrame,
) -> dict[tuple[int, int], dict]:
    """
    Stage 6 (Scenario 3): Compute usable stock, reserved stock, unreserved available stock,
    and confirmed open PO incoming quantities + earliest ETA per (branch_id, material_id).
    """
    stock_map: dict[tuple[int, int], dict] = {}

    if not balances_df.empty:
        usable = balances_df[balances_df["stock_bucket"] == "USABLE"].copy()
        usable["on_hand_qty"] = pd.to_numeric(usable["on_hand_qty"], errors="coerce").fillna(0.0)
        usable["reserved_qty"] = pd.to_numeric(usable["reserved_qty"], errors="coerce").fillna(0.0)
        for (br_id, mat_id), grp in usable.groupby(["branch_id", "material_id"]):
            oh = float(grp["on_hand_qty"].sum())
            res = float(grp["reserved_qty"].sum())
            stock_map[(int(br_id), int(mat_id))] = {
                "usable_stock": round(oh, 3),
                "reserved_stock": round(res, 3),
                "available_stock": round(max(0.0, oh - res), 3),
                "incoming_stock": 0.0,
                "open_po_nos": [],
                "earliest_eta": None,
            }

    if not incoming_pos_df.empty:
        po = incoming_pos_df.copy()
        po["ordered_qty"] = pd.to_numeric(po["ordered_qty"], errors="coerce").fillna(0.0)
        po["received_qty"] = pd.to_numeric(po["received_qty"], errors="coerce").fillna(0.0)
        po["pending_qty"] = (po["ordered_qty"] - po["received_qty"]).clip(lower=0.0)
        po = po[po["pending_qty"] > 0]
        for (br_id, mat_id), grp in po.groupby(["branch_id", "material_id"]):
            key = (int(br_id), int(mat_id))
            entry = stock_map.setdefault(
                key,
                {
                    "usable_stock": 0.0,
                    "reserved_stock": 0.0,
                    "available_stock": 0.0,
                    "incoming_stock": 0.0,
                    "open_po_nos": [],
                    "earliest_eta": None,
                },
            )
            entry["incoming_stock"] = round(float(grp["pending_qty"].sum()), 3)
            entry["open_po_nos"] = sorted(grp["po_no"].dropna().unique().tolist())
            eta = pd.to_datetime(grp["expected_delivery_date"], errors="coerce").min()
            entry["earliest_eta"] = eta.strftime("%Y-%m-%d") if pd.notna(eta) else None

    return stock_map

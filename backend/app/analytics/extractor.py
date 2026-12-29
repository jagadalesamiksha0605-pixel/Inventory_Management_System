from dataclasses import dataclass
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.commercial import BillingTransaction, Invoice
from ..models.inventory import StockBalance
from ..models.master import Batch, Material, Supplier
from ..models.operations import MaterialIssue
from ..models.org import Branch
from ..models.procurement import GoodsReceipt, PurchaseOrder, PurchaseOrderItem


@dataclass
class ExtractedDatasets:
    materials: pd.DataFrame
    branches: pd.DataFrame
    balances: pd.DataFrame
    incoming_pos: pd.DataFrame
    billing: pd.DataFrame
    issues: pd.DataFrame
    batches: pd.DataFrame
    supplier_perf: pd.DataFrame


def extract_datasets(db: Session) -> ExtractedDatasets:
    """Stage 1: Extract normalized PostgreSQL data into Pandas DataFrames."""
    mats = db.execute(
        select(
            Material.id,
            Material.sku,
            Material.name,
            Material.min_stock,
            Material.max_stock,
            Material.reorder_point,
            Material.safety_stock,
            Material.unit_rate,
            Material.preferred_supplier_id,
            Material.shelf_life_days,
            Material.status,
            Supplier.default_lead_time_days,
        ).outerjoin(Supplier, Material.preferred_supplier_id == Supplier.id)
    ).all()
    materials_df = pd.DataFrame(
        mats,
        columns=[
            "material_id", "sku", "name", "min_stock", "max_stock", "reorder_point",
            "safety_stock", "unit_rate", "preferred_supplier_id", "shelf_life_days",
            "status", "supplier_lead_time_days",
        ],
    )

    branches = db.execute(select(Branch.id, Branch.branch_code, Branch.name, Branch.status)).all()
    branches_df = pd.DataFrame(branches, columns=["branch_id", "branch_code", "branch_name", "status"])

    bals = db.execute(
        select(
            StockBalance.branch_id,
            StockBalance.material_id,
            StockBalance.stock_bucket,
            StockBalance.on_hand_qty,
            StockBalance.reserved_qty,
        )
    ).all()
    balances_df = pd.DataFrame(
        bals, columns=["branch_id", "material_id", "stock_bucket", "on_hand_qty", "reserved_qty"]
    )

    po_rows = db.execute(
        select(
            PurchaseOrder.id.label("po_id"),
            PurchaseOrder.po_no,
            PurchaseOrder.branch_id,
            PurchaseOrder.supplier_id,
            PurchaseOrder.expected_delivery_date,
            PurchaseOrder.status,
            PurchaseOrderItem.material_id,
            PurchaseOrderItem.ordered_qty,
            PurchaseOrderItem.received_qty,
        )
        .join(PurchaseOrderItem, PurchaseOrder.id == PurchaseOrderItem.po_id)
        .where(PurchaseOrder.status.in_(["Open", "Partially Received", "Pending Authorization"]))
    ).all()
    incoming_pos_df = pd.DataFrame(
        po_rows,
        columns=[
            "po_id", "po_no", "branch_id", "supplier_id", "expected_delivery_date",
            "status", "material_id", "ordered_qty", "received_qty",
        ],
    )

    bills = db.execute(
        select(
            BillingTransaction.id,
            BillingTransaction.invoice_id,
            Invoice.invoice_no,
            Invoice.status.label("invoice_status"),
            BillingTransaction.branch_id,
            BillingTransaction.customer_id,
            BillingTransaction.material_id,
            BillingTransaction.qty,
            BillingTransaction.txn_date,
            BillingTransaction.txn_type,
            BillingTransaction.status,
        ).join(Invoice, BillingTransaction.invoice_id == Invoice.id)
    ).all()
    billing_df = pd.DataFrame(
        bills,
        columns=[
            "id", "invoice_id", "invoice_no", "invoice_status", "branch_id",
            "customer_id", "material_id", "qty", "txn_date", "txn_type", "status",
        ],
    )

    issues = db.execute(
        select(
            MaterialIssue.id,
            MaterialIssue.branch_id,
            MaterialIssue.material_id,
            MaterialIssue.qty,
            MaterialIssue.issue_date,
        )
    ).all()
    issues_df = pd.DataFrame(issues, columns=["id", "branch_id", "material_id", "qty", "issue_date"])

    batches = db.execute(
        select(Batch.id, Batch.material_id, Batch.batch_no, Batch.expiry_date)
    ).all()
    batches_df = pd.DataFrame(batches, columns=["batch_id", "material_id", "batch_no", "expiry_date"])

    grns = db.execute(
        select(
            GoodsReceipt.supplier_id,
            PurchaseOrder.expected_delivery_date,
            GoodsReceipt.received_date,
        ).join(PurchaseOrder, GoodsReceipt.po_id == PurchaseOrder.id)
    ).all()
    supplier_perf_df = pd.DataFrame(grns, columns=["supplier_id", "expected_delivery_date", "received_date"])

    return ExtractedDatasets(
        materials=materials_df,
        branches=branches_df,
        balances=balances_df,
        incoming_pos=incoming_pos_df,
        billing=billing_df,
        issues=issues_df,
        batches=batches_df,
        supplier_perf=supplier_perf_df,
    )

"""
Migration for PO-based multi-item GRN workflow.
Adds challan_date + remarks to goods_receipts and grn_item_id to quality_inspection_items.
Safe to re-run (IF NOT EXISTS).
"""
from sqlalchemy import create_engine, text
from app.config import settings


def migrate():
    engine = create_engine(settings.database_url)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE goods_receipts ADD COLUMN IF NOT EXISTS challan_date DATE"))
        conn.execute(text("ALTER TABLE goods_receipts ADD COLUMN IF NOT EXISTS remarks TEXT"))
        conn.execute(
            text(
                "ALTER TABLE quality_inspection_items "
                "ADD COLUMN IF NOT EXISTS grn_item_id INTEGER REFERENCES goods_receipt_items(id) ON DELETE SET NULL"
            )
        )
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_qc_items_grn_item ON quality_inspection_items (grn_item_id)"))
    print("GRN migration applied: challan_date, remarks, grn_item_id")


if __name__ == "__main__":
    migrate()

"""One-off data refresh for existing Inventory Management System databases.

Applies the new demo identities, Maharashtra locations and raw-material names
to a database that was seeded before this update. Idempotent: safe to re-run.
Run from backend/:  .venv\\Scripts\\python update_demo_data.py
"""
from sqlalchemy import select

from app.core.transactions import post_stock_movement
from app.database import SessionLocal
from app.models.auth import User
from app.models.commercial import Customer
from app.models.master import Category, Material, Supplier, UnitOfMeasure
from app.models.operations import MaterialIssue
from app.models.org import Branch, StorageZone, Warehouse
from app.models.procurement import QualityInspection

BRANCHES = {
    "PLT-01": ("Vadodara", "Industrial Estate West, Vadodara", "Samiksha Jagdale"),
    "PLT-02": ("Indore", "Industrial Estate Central, Indore", "Arjun Rao"),
    "PLT-03": ("Nashik", "Industrial Estate South, Nashik", "Leena Joshi"),
}

WAREHOUSE_MANAGERS = {
    "WH-01": ("Main Raw Material Store", "Ravi Desai"),
    "WH-02": ("Spare Parts Store", "Neel Shah"),
    "WH-03": ("Finished Goods Yard", "Amit Verma"),
    "WH-04": ("Indore Central Warehouse", "Sameer Iyer"),
    "WH-05": ("Nashik Foundry Store", "Tara Desai"),
}

USERS = {
    "USR-001": ("Samiksha Jagdale", "samiksha.jagdale@inventory.example"),
    "USR-002": ("Dev Patel", "dev.patel@inventory.example"),
    "USR-003": ("Mira Nair", "mira.nair@inventory.example"),
}

MATERIALS = {
    "RM-001": ("Stainless Steel Sheets", "ASTM 304 stainless steel sheets, 2 mm"),
    "RM-002": ("Aluminium Ingots", "Primary aluminium ingots, 99.7% purity"),
    "RM-003": ("Industrial Lubricants", "Hydraulic and gear oils, ISO VG 68"),
    "RM-004": ("Copper Rods", "Electrolytic copper rods, 8 mm"),
}

SUPPLIERS = {
    "SUP-001": ("Ravi Desai", "Vadodara"),
    "SUP-002": ("Neel Shah", "Nashik"),
    "SUP-003": ("Amit Verma", "Vadodara"),
}

CUSTOMERS = {
    "CUST-001": "Chakan",
    "CUST-002": "Nashik",
    "CUST-003": "Solapur",
}

RM005 = {
    "sku": "RM-005",
    "name": "Mild Steel Plates",
    "description": "IS 2062 mild steel plates, 6 mm",
    "min_stock": 8000,
    "max_stock": 45000,
    "reorder_point": 10000,
    "safety_stock": 5000,
    "unit_rate": 58,
    "opening_qty": 22000,
}


def main() -> None:
    with SessionLocal() as db:
        for code, (city, address, manager) in BRANCHES.items():
            br = db.scalar(select(Branch).where(Branch.branch_code == code))
            if br:
                br.city, br.address, br.manager_name = city, address, manager

        for code, (name, manager) in WAREHOUSE_MANAGERS.items():
            wh = db.scalar(select(Warehouse).where(Warehouse.warehouse_code == code))
            if wh:
                wh.name, wh.manager_name = name, manager

        for code, (name, email) in USERS.items():
            u = db.scalar(select(User).where(User.user_code == code))
            if u:
                u.name, u.email = name, email

        for sku, (name, desc) in MATERIALS.items():
            m = db.scalar(select(Material).where(Material.sku == sku))
            if m:
                m.name, m.description = name, desc

        for code, (contact, city) in SUPPLIERS.items():
            s = db.scalar(select(Supplier).where(Supplier.supplier_code == code))
            if s:
                s.contact_person, s.city = contact, city

        for code, city in CUSTOMERS.items():
            c = db.scalar(select(Customer).where(Customer.customer_code == code))
            if c:
                c.city = city

        # Person names embedded in transactional records
        for q in db.scalars(select(QualityInspection).where(QualityInspection.inspector_name.in_(["P. Joshi", "M. Rao"]))).all():
            q.inspector_name = "P. More" if q.inspector_name == "P. Joshi" else "R. Jadhav"
        for i in db.scalars(select(MaterialIssue).where(MaterialIssue.issued_by_name.in_(["K. Desai", "N. Kulkarni", "Neha Kulkarni"]))).all():
            i.issued_by_name = "Dev Patel"

        # Add Mild Steel Plates (RM-005) if missing, with ledger-backed opening stock
        if not db.scalar(select(Material).where(Material.sku == RM005["sku"])):
            cat = db.scalar(select(Category).where(Category.category_type == "Raw Material"))
            uom = db.scalar(select(UnitOfMeasure).where(UnitOfMeasure.code == "KG"))
            sup = db.scalar(select(Supplier).where(Supplier.supplier_code == "SUP-001"))
            wh = db.scalar(select(Warehouse).where(Warehouse.warehouse_code == "WH-01"))
            zone = db.scalar(select(StorageZone).where(StorageZone.warehouse_id == wh.id, StorageZone.zone_type == "RAW_MATERIAL"))
            br = db.scalar(select(Branch).where(Branch.branch_code == "PLT-01"))
            manager = db.scalar(select(User).where(User.user_code == "USR-001"))
            m = Material(
                sku=RM005["sku"], name=RM005["name"], description=RM005["description"],
                category_id=cat.id, uom_id=uom.id,
                min_stock=RM005["min_stock"], max_stock=RM005["max_stock"],
                reorder_point=RM005["reorder_point"], safety_stock=RM005["safety_stock"],
                unit_rate=RM005["unit_rate"], preferred_supplier_id=sup.id,
                status="Active",
            )
            db.add(m)
            db.flush()
            post_stock_movement(
                db, branch_id=br.id, warehouse_id=wh.id, zone_id=zone.id,
                material_id=m.id, qty_delta=RM005["opening_qty"], txn_type="OPENING_BALANCE",
                stock_bucket="USABLE", reference_type="SEED", reference_id="RM-005",
                unit_rate=RM005["unit_rate"], user_id=manager.id,
                remarks="Initial verified plant inventory",
            )
            print("Added RM-005 Mild Steel Plates with opening stock")

        db.commit()
        print("Demo data updated: branches, warehouses, users, materials, suppliers, customers, inspectors")


if __name__ == "__main__":
    main()

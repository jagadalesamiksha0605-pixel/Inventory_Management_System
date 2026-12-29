from datetime import date, datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from .analytics.pipeline import run_demand_analysis
from .core.security import hash_password
from .core.transactions import post_stock_movement
from .models.auth import Permission, Role, RolePermission, User, UserRole
from .models.commercial import BillingTransaction, Customer, Dispatch, Invoice, SystemSetting
from .models.inventory import StockAudit, StockAuditLine
from .models.master import Batch, Category, Material, Supplier, SupplierQuotation, UnitOfMeasure
from .models.operations import (
    BOM,
    BOMItem,
    Machine,
    MaintenanceWorkOrder,
    MaterialIssue,
    ProductionConsumption,
    ProductionOrder,
)
from .models.org import Bin, Branch, Rack, StorageZone, Warehouse
from .models.procurement import (
    GoodsReceipt,
    GoodsReceiptItem,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseRequisition,
    PurchaseRequisitionItem,
    QualityInspection,
    QualityInspectionItem,
)


def seed_database(db: Session) -> None:
    """Idempotently populate PostgreSQL with realistic Inventory Management System industrial, procurement, ledger & billing data."""
    if db.scalar(select(Branch.id).limit(1)):
        return

    today = date.today()
    d = lambda offset: today + timedelta(days=offset)

    # 1. Permissions & Roles
    perm_defs = [
        ("*", "All", "all", "Full administrative access"),
        # Material Master
        ("master.write", "Master", "write", "Manage material master and category data"),
        ("material.read", "Material", "read", "View materials"),
        ("material.create", "Material", "create", "Create materials"),
        ("material.edit", "Material", "edit", "Edit materials"),
        ("material.delete", "Material", "delete", "Delete materials"),
        # Procurement
        ("procurement.read", "Procurement", "read", "View procurement data"),
        ("procurement.create", "Procurement", "create", "Create PRs and POs"),
        ("procurement.edit", "Procurement", "edit", "Edit PRs and POs"),
        ("procurement.delete", "Procurement", "delete", "Delete PRs and POs"),
        ("procurement.approve", "Procurement", "approve", "Approve PRs and POs"),
        ("procurement.reject", "Procurement", "reject", "Reject PRs and POs"),
        ("procurement.write", "Procurement", "write", "Create PRs, POs, suppliers"),
        # Inward & GRN
        ("inward.read", "Inward", "read", "View gate entries and GRNs"),
        ("inward.create", "Inward", "create", "Create gate entries and GRNs"),
        ("inward.edit", "Inward", "edit", "Edit gate entries and GRNs"),
        ("inward.delete", "Inward", "delete", "Delete gate entries and GRNs"),
        ("inward.write", "Inward", "write", "Create gate entries and GRNs"),
        # Quality Control
        ("qc.read", "Quality", "read", "View QC inspections"),
        ("qc.create", "Quality", "create", "Create QC inspections"),
        ("qc.decide", "Quality", "decide", "Approve, reject, or hold QC inspections"),
        # Warehouse
        ("warehouse.read", "Warehouse", "read", "View warehouse data"),
        ("warehouse.create", "Warehouse", "create", "Create warehouse records"),
        ("warehouse.edit", "Warehouse", "edit", "Edit warehouse records"),
        ("warehouse.delete", "Warehouse", "delete", "Delete warehouse records"),
        ("warehouse.transfer", "Warehouse", "transfer", "Transfer stock between locations"),
        ("warehouse.write", "Warehouse", "write", "Manage warehouses, bins, transfers"),
        # Material Issue
        ("issue.read", "Issue", "read", "View material issues"),
        ("issue.create", "Issue", "create", "Create material issues"),
        ("issue.edit", "Issue", "edit", "Edit material issues"),
        ("issue.approve", "Issue", "approve", "Approve material issues"),
        ("issue.reject", "Issue", "reject", "Reject material issues"),
        ("issue.write", "Issue", "write", "Issue materials to production/maintenance"),
        # Production
        ("production.read", "Production", "read", "View production orders"),
        ("production.create", "Production", "create", "Create production orders"),
        ("production.edit", "Production", "edit", "Edit production orders"),
        ("production.delete", "Production", "delete", "Delete production orders"),
        ("production.write", "Production", "write", "Manage production orders and FG receipts"),
        # Finished Goods
        ("finished.read", "Finished", "read", "View finished goods"),
        ("finished.create", "Finished", "create", "Create finished goods receipts"),
        ("finished.edit", "Finished", "edit", "Edit finished goods"),
        # Dispatch
        ("dispatch.read", "Dispatch", "read", "View dispatches"),
        ("dispatch.create", "Dispatch", "create", "Create dispatches"),
        ("dispatch.edit", "Dispatch", "edit", "Edit dispatches"),
        ("dispatch.delete", "Dispatch", "delete", "Delete dispatches"),
        ("dispatch.write", "Dispatch", "write", "Create and update dispatches"),
        # Stock Audit
        ("audit.read", "Audit", "read", "View stock audits"),
        ("audit.create", "Audit", "create", "Create stock audits"),
        ("audit.write", "Audit", "write", "Record physical stock counts"),
        ("audit.approve", "Audit", "approve", "Approve audit adjustments"),
        # Reports
        ("reports.read", "Reports", "read", "View reports"),
        ("reports.export", "Reports", "export", "Export reports"),
        # Payment & Budget
        ("payment.read", "Payment", "read", "View payments and budgets"),
        ("payment.record", "Payment", "record", "Record supplier payments"),
        ("payment.invoice", "Payment", "invoice", "Create supplier invoices"),
        ("payment.edit", "Payment", "edit", "Edit payment records"),
        ("payment.reverse", "Payment", "reverse", "Reverse payments"),
        ("payment.approve", "Payment", "approve", "Approve payments"),
        ("budget.read", "Budget", "read", "View budget information"),
        ("budget.manage", "Budget", "manage", "Manage budgets and increases"),
        # Supplier Management
        ("supplier.read", "Suppliers", "read", "View suppliers"),
        ("supplier.create", "Suppliers", "create", "Create suppliers"),
        ("supplier.edit", "Suppliers", "edit", "Edit suppliers"),
        ("supplier.delete", "Suppliers", "delete", "Delete suppliers"),
        ("supplier.manage", "Suppliers", "manage", "Manage supplier quotations"),
        # Quotation Management
        ("quotation.read", "Quotations", "read", "View quotations"),
        ("quotation.create", "Quotations", "create", "Create quotations"),
        ("quotation.edit", "Quotations", "edit", "Edit quotations"),
        ("quotation.manage", "Quotations", "manage", "Manage quotation approvals"),
        # Administration
        ("admin.read", "Admin", "read", "View admin settings"),
        ("admin.manage", "Admin", "manage", "Manage users, roles, branches"),
        # AI Intelligence
        ("ai.read", "AI", "read", "View AI insights"),
        ("ai.analyze", "AI", "analyze", "Run AI analysis"),
    ]
    perms = {}
    for code, mod, act, desc in perm_defs:
        p = Permission(code=code, module=mod, action=act, description=desc)
        db.add(p)
        perms[code] = p
    db.flush()

    r_pm = Role(role_code="ROLE-01", name="Plant Manager", description="Full plant access", branch_scope="all")
    r_sk = Role(role_code="ROLE-02", name="Store Keeper", description="Store operations", branch_scope="assigned")
    r_qc = Role(role_code="ROLE-03", name="QC Inspector", description="Inspection and approval", branch_scope="assigned")
    r_bm = Role(role_code="ROLE-04", name="Branch Manager", description="Branch-specific operations oversight", branch_scope="assigned")
    r_fo = Role(role_code="ROLE-05", name="Finance Officer", description="Payment and budget management", branch_scope="all")
    r_po = Role(role_code="ROLE-06", name="Procurement Officer", description="Procurement and supplier management", branch_scope="all")
    db.add_all([r_pm, r_sk, r_qc, r_bm, r_fo, r_po])
    db.flush()

    # Plant Manager gets all permissions
    db.add(RolePermission(role_id=r_pm.id, permission_id=perms["*"].id))
    for pcode in ["material.read", "material.create", "material.edit", "material.delete",
                  "procurement.read", "procurement.create", "procurement.edit", "procurement.delete", "procurement.approve", "procurement.reject",
                  "inward.read", "inward.create", "inward.edit", "inward.delete",
                  "qc.read", "qc.create", "qc.decide",
                  "warehouse.read", "warehouse.create", "warehouse.edit", "warehouse.delete", "warehouse.transfer",
                  "issue.read", "issue.create", "issue.edit", "issue.approve", "issue.reject",
                  "production.read", "production.create", "production.edit", "production.delete",
                  "finished.read", "finished.create", "finished.edit",
                  "dispatch.read", "dispatch.create", "dispatch.edit", "dispatch.delete",
                  "audit.read", "audit.create", "audit.write", "audit.approve",
                  "reports.read", "reports.export",
                  "payment.read", "payment.record", "payment.edit", "payment.reverse", "payment.approve",
                  "budget.read", "budget.manage",
                  "supplier.read", "supplier.create", "supplier.edit", "supplier.delete", "supplier.manage",
                  "quotation.read", "quotation.create", "quotation.edit", "quotation.manage",
                  "admin.read", "admin.manage",
                  "ai.read", "ai.analyze"]:
        if pcode in perms:
            db.add(RolePermission(role_id=r_pm.id, permission_id=perms[pcode].id))

    # Store Keeper gets inventory-related permissions
    for pcode in ["inward.read", "inward.create", "inward.edit", "inward.write",
                  "warehouse.read", "warehouse.create", "warehouse.edit", "warehouse.transfer", "warehouse.write",
                  "issue.read", "issue.create", "issue.edit", "issue.write",
                  "dispatch.read", "dispatch.create", "dispatch.edit", "dispatch.write",
                  "audit.read", "audit.create", "audit.write",
                  "material.read",
                  "qc.read",
                  "production.read",
                  "finished.read",
                  "reports.read",
                  "ai.read"]:
        if pcode in perms:
            db.add(RolePermission(role_id=r_sk.id, permission_id=perms[pcode].id))

    # QC Inspector gets QC-related permissions
    for pcode in ["qc.read", "qc.decide", "inward.read", "material.read", "reports.read", "ai.read"]:
        if pcode in perms:
            db.add(RolePermission(role_id=r_qc.id, permission_id=perms[pcode].id))

    # Branch Manager gets branch-specific permissions
    for pcode in ["master.write",
                  "material.read", "material.create", "material.edit",
                  "procurement.read", "procurement.create", "procurement.edit", "procurement.write", "procurement.approve",
                  "inward.read", "inward.create", "inward.edit", "inward.write",
                  "qc.read", "qc.decide",
                  "warehouse.read", "warehouse.create", "warehouse.edit", "warehouse.transfer", "warehouse.write",
                  "issue.read", "issue.create", "issue.edit", "issue.write", "issue.approve",
                  "production.read", "production.create", "production.edit", "production.write",
                  "finished.read", "finished.create", "finished.edit",
                  "dispatch.read", "dispatch.create", "dispatch.edit", "dispatch.write",
                  "audit.read", "audit.create", "audit.write", "audit.approve",
                  "reports.read", "reports.export",
                  "payment.read",
                  "budget.read",
                  "supplier.read", "supplier.create", "supplier.edit",
                  "quotation.read", "quotation.create", "quotation.edit",
                  "admin.read",
                  "ai.read", "ai.analyze"]:
        if pcode in perms:
            db.add(RolePermission(role_id=r_bm.id, permission_id=perms[pcode].id))

    # Finance Officer gets financial permissions
    for pcode in ["payment.read", "payment.record", "payment.edit", "payment.reverse", "payment.approve", "payment.invoice",
                  "budget.read", "budget.manage",
                  "supplier.read", "supplier.create", "supplier.edit",
                  "reports.read", "reports.export",
                  "ai.read",
                  "material.read",
                  "procurement.read"]:
        if pcode in perms:
            db.add(RolePermission(role_id=r_fo.id, permission_id=perms[pcode].id))

    # Procurement Officer gets procurement permissions
    for pcode in ["procurement.read", "procurement.create", "procurement.edit", "procurement.write", "procurement.approve", "procurement.reject",
                  "supplier.read", "supplier.create", "supplier.edit", "supplier.manage",
                  "quotation.read", "quotation.create", "quotation.edit", "quotation.manage",
                  "material.read",
                  "inward.read",
                  "reports.read",
                  "ai.read",
                  "payment.read",
                  "budget.read"]:
        if pcode in perms:
            db.add(RolePermission(role_id=r_po.id, permission_id=perms[pcode].id))

    # 2. Branches & Warehouses (Single-warehouse default on PLT-01 + multi-branch ready)
    b1 = Branch(branch_code="PLT-01", name="Manufacturing Plant 01", city="Vadodara", address="Industrial Estate West, Vadodara", manager_name="Samiksha Jagdale", is_default=True)
    b2 = Branch(branch_code="PLT-02", name="Manufacturing Plant 02", city="Indore", address="Industrial Estate Central, Indore", manager_name="Arjun Rao", is_default=False)
    b3 = Branch(branch_code="PLT-03", name="Manufacturing Plant 03", city="Nashik", address="Industrial Estate South, Nashik", manager_name="Leena Joshi", is_default=False)
    db.add_all([b1, b2, b3])
    db.flush()

    # Users
    pw = hash_password("inventory123")
    u1 = User(user_code="USR-001", name="Samiksha Jagdale", email="samiksha.jagdale@inventory.example", password_hash=pw, default_branch_id=b1.id)
    u2 = User(user_code="USR-002", name="Dev Patel", email="dev.patel@inventory.example", password_hash=pw, default_branch_id=b1.id)
    u3 = User(user_code="USR-003", name="Mira Nair", email="mira.nair@inventory.example", password_hash=pw, default_branch_id=b1.id)
    u4 = User(user_code="USR-004", name="Arjun Rao", email="arjun.rao@inventory.example", password_hash=pw, default_branch_id=b2.id)
    u5 = User(user_code="USR-005", name="Nisha Kapoor", email="nisha.kapoor@inventory.example", password_hash=pw, default_branch_id=b1.id)
    u6 = User(user_code="USR-006", name="Kabir Shah", email="kabir.shah@inventory.example", password_hash=pw, default_branch_id=b1.id)
    db.add_all([u1, u2, u3, u4, u5, u6])
    db.flush()
    db.add_all([
        UserRole(user_id=u1.id, role_id=r_pm.id),
        UserRole(user_id=u2.id, role_id=r_sk.id),
        UserRole(user_id=u3.id, role_id=r_qc.id),
        UserRole(user_id=u4.id, role_id=r_bm.id),
        UserRole(user_id=u5.id, role_id=r_fo.id),
        UserRole(user_id=u6.id, role_id=r_po.id),
    ])

    # Warehouses & 6 zones each
    wh1 = Warehouse(warehouse_code="WH-01", branch_id=b1.id, name="Main Raw Material Store", manager_name="Ravi Desai", capacity=200000, is_default=True)
    wh2 = Warehouse(warehouse_code="WH-02", branch_id=b1.id, name="Spare Parts Store", manager_name="Neel Shah", capacity=5000, is_default=False)
    wh3 = Warehouse(warehouse_code="WH-03", branch_id=b1.id, name="Finished Goods Yard", manager_name="Amit Verma", capacity=8000, is_default=False)
    wh4 = Warehouse(warehouse_code="WH-04", branch_id=b2.id, name="Indore Central Warehouse", manager_name="Sameer Iyer", capacity=80000, is_default=True)
    wh5 = Warehouse(warehouse_code="WH-05", branch_id=b3.id, name="Nashik Foundry Store", manager_name="Tara Desai", capacity=60000, is_default=True)
    db.add_all([wh1, wh2, wh3, wh4, wh5])
    db.flush()

    zones_by_wh = {}
    for wh in (wh1, wh2, wh3, wh4, wh5):
        zmap = {}
        for zc, zn, zt in [
            ("Z-RM", "Raw Material Storage", "RAW_MATERIAL"),
            ("Z-SP", "Spare Parts Storage", "SPARE_PARTS"),
            ("Z-FG", "Finished Goods Storage", "FINISHED_GOODS"),
            ("Z-QH", "QC Hold Area", "QC_HOLD"),
            ("Z-RJ", "Rejected Material Area", "REJECTED"),
            ("Z-DP", "Dispatch Area", "DISPATCH"),
        ]:
            z = StorageZone(warehouse_id=wh.id, zone_code=zc, name=zn, zone_type=zt)
            db.add(z)
            zmap[zt] = z
        zones_by_wh[wh.id] = zmap
    db.flush()

    r1 = Rack(zone_id=zones_by_wh[wh1.id]["RAW_MATERIAL"].id, rack_code="A-01", rack_type="Rack")
    r2 = Rack(zone_id=zones_by_wh[wh2.id]["SPARE_PARTS"].id, rack_code="B-04", rack_type="Bin")
    r3 = Rack(zone_id=zones_by_wh[wh3.id]["FINISHED_GOODS"].id, rack_code="C-01", rack_type="Floor")
    db.add_all([r1, r2, r3])
    db.flush()
    db.add_all([
        Bin(rack_id=r1.id, bin_code="01", status="Occupied"),
        Bin(rack_id=r1.id, bin_code="02", status="Available"),
        Bin(rack_id=r2.id, bin_code="01", status="Occupied"),
        Bin(rack_id=r3.id, bin_code="01", status="Occupied"),
    ])

    # 3. Categories, UoMs, Suppliers, Materials
    cat_rm = Category(code="CAT-01", name="Raw Material", category_type="Raw Material", description="Production raw materials")
    cat_sp = Category(code="CAT-02", name="Spare Part", category_type="Spare Part", description="Machine spares and consumables")
    cat_fg = Category(code="CAT-03", name="Finished Good", category_type="Finished Good", description="Manufactured ready-to-dispatch products")
    cat_co = Category(code="CAT-04", name="Consumable", category_type="Consumable", description="Plant consumables")
    db.add_all([cat_rm, cat_sp, cat_fg, cat_co])

    uoms = {c: UnitOfMeasure(code=c, name=n) for c, n in [("KG", "Kilogram"), ("NOS", "Numbers"), ("LTR", "Litre"), ("MTR", "Metre")]}
    db.add_all(uoms.values())

    s1 = Supplier(supplier_code="SUP-001", name="Northstar Metals Supply", contact_person="Ravi Desai", phone="9100000001", city="Vadodara", gstin="24AAAAA1111A1Z1", payment_terms="Net 30", default_lead_time_days=7)
    s2 = Supplier(supplier_code="SUP-002", name="Meridian Alloy Supply", contact_person="Neel Shah", phone="9100000002", city="Nashik", gstin="23BBBBB2222B1Z2", payment_terms="Net 45", default_lead_time_days=10)
    s3 = Supplier(supplier_code="SUP-003", name="Precision Motion Supply", contact_person="Amit Verma", phone="9100000003", city="Vadodara", gstin="27CCCCC3333C1Z3", payment_terms="Net 30", default_lead_time_days=5)
    db.add_all([s1, s2, s3])
    db.flush()

    mat_specs = [
        ("RM-001", "Stainless Steel Sheets", cat_rm, uoms["KG"], 20000, 150000, 25000, 15000, 200, s1, wh1, "RAW_MATERIAL", 125000, "ASTM 304 stainless steel sheets, 2 mm", False),
        ("RM-002", "Aluminium Ingots", cat_rm, uoms["KG"], 10000, 60000, 12000, 5000, 300, s2, wh1, "RAW_MATERIAL", 48000, "Primary aluminium ingots, 99.7% purity", False),
        ("RM-003", "Industrial Lubricants", cat_rm, uoms["LTR"], 100, 1500, 150, 80, 420, s2, wh1, "RAW_MATERIAL", 80, "Hydraulic and gear oils, ISO VG 68", False),
        ("RM-004", "Copper Rods", cat_rm, uoms["KG"], 500, 5000, 600, 300, 750, s1, wh1, "RAW_MATERIAL", 300, "Electrolytic copper rods, 8 mm", False),
        ("RM-005", "Mild Steel Plates", cat_rm, uoms["KG"], 8000, 45000, 10000, 5000, 58, s1, wh1, "RAW_MATERIAL", 22000, "IS 2062 mild steel plates, 6 mm", False),
        ("SP-101", "Industrial Bearing", cat_sp, uoms["NOS"], 200, 2000, 300, 150, 419, s3, wh2, "SPARE_PARTS", 1150, "Deep groove ball bearing", True),
        ("SP-102", "Gear Box (SP-102)", cat_sp, uoms["NOS"], 100, 600, 120, 60, 13500, s3, wh2, "SPARE_PARTS", 420, "Helical gear box", True),
        ("SP-103", "Hydraulic Seal", cat_sp, uoms["NOS"], 60, 500, 80, 40, 350, s3, wh2, "SPARE_PARTS", 40, "Hydraulic cylinder seal kit", True),
        ("FG-001", "Finished Product-A", cat_fg, uoms["NOS"], 500, 5000, 600, 300, 1453, None, wh3, "FINISHED_GOODS", 3200, "Assembled unit A", False),
        ("FG-002", "Finished Product-B", cat_fg, uoms["NOS"], 400, 3000, 450, 200, 2210, None, wh3, "FINISHED_GOODS", 380, "Assembled unit B", False),
        ("FG-003", "Finished Product-C", cat_fg, uoms["NOS"], 100, 2000, 150, 50, 3150, None, wh3, "FINISHED_GOODS", 400, "Assembled unit C (slow-moving demo)", False),
    ]
    mats = {}
    for sku, name, cat, uom, mn, mx, rop, saf, rate, sup, wh, zt, init_qty, desc, crit in mat_specs:
        m = Material(
            sku=sku, name=name, category_id=cat.id, uom_id=uom.id,
            min_stock=mn, max_stock=mx, reorder_point=rop, safety_stock=saf,
            unit_rate=rate, preferred_supplier_id=sup.id if sup else None,
            description=desc, is_critical_spare=crit, batch_tracked=(sku in ("RM-003", "FG-001")),
            shelf_life_days=180 if sku == "RM-003" else None,
        )
        db.add(m)
        mats[sku] = (m, wh, zt, init_qty)
    db.flush()

    # Post opening stock into PLT-01 warehouses & surplus stock into PLT-02 for RM-004 (redistribution scenario!)
    for sku, (m, wh, zt, init_qty) in mats.items():
        if init_qty > 0:
            post_stock_movement(
                db, branch_id=b1.id, warehouse_id=wh.id, zone_id=zones_by_wh[wh.id][zt].id,
                material_id=m.id, qty_delta=init_qty, txn_type="OPENING_BALANCE", stock_bucket="USABLE",
                reference_type="SEED", reference_id=sku, unit_rate=float(m.unit_rate), user_id=u1.id,
                remarks="Initial verified plant inventory",
            )
    # Branch 2 surplus for RM-004 so Branch Redistribution recommendation triggers cleanly
    post_stock_movement(
        db, branch_id=b2.id, warehouse_id=wh4.id, zone_id=zones_by_wh[wh4.id]["RAW_MATERIAL"].id,
        material_id=mats["RM-004"][0].id, qty_delta=2500, txn_type="OPENING_BALANCE", stock_bucket="USABLE",
        reference_type="SEED", reference_id="RM-004-B2", unit_rate=750, user_id=u1.id,
        remarks="Branch 2 surplus stock",
    )

    # Batch with near-expiry for RM-003 (waste prevention)
    db.add(Batch(batch_no="B-LUB-2401", material_id=mats["RM-003"][0].id, manufactured_date=d(-140), expiry_date=d(35)))

    # Quotations
    db.add(SupplierQuotation(quotation_no="QTN-0001", supplier_id=s1.id, material_id=mats["RM-001"][0].id, quoted_rate=198, min_order_qty=5000, lead_time_days=7, valid_until=d(30)))
    db.add(SupplierQuotation(quotation_no="QTN-0002", supplier_id=s3.id, material_id=mats["SP-101"][0].id, quoted_rate=415, min_order_qty=100, lead_time_days=5, valid_until=d(30)))

    # 4. PRs, POs, GRNs, QC
    pr1 = PurchaseRequisition(pr_no="PR-1001", branch_id=b1.id, department="Production", requested_by=u1.id, required_by_date=d(7), purpose="Steel replenishment", status="Pending Approval")
    pr2 = PurchaseRequisition(pr_no="PR-1002", branch_id=b1.id, department="Maintenance", requested_by=u2.id, required_by_date=d(5), purpose="Hydraulic seal critical spare", status="Pending Approval")
    pr3 = PurchaseRequisition(pr_no="PR-1003", branch_id=b1.id, department="Production", requested_by=u1.id, required_by_date=d(10), purpose="Copper rods stock", status="Approved", approved_by=u1.id)
    db.add_all([pr1, pr2, pr3])
    db.flush()
    db.add_all([
        PurchaseRequisitionItem(pr_id=pr1.id, material_id=mats["RM-001"][0].id, requested_qty=20000),
        PurchaseRequisitionItem(pr_id=pr2.id, material_id=mats["SP-103"][0].id, requested_qty=100),
        PurchaseRequisitionItem(pr_id=pr3.id, material_id=mats["RM-004"][0].id, requested_qty=1000),
    ])

    po1 = PurchaseOrder(po_no="PO-4586", branch_id=b1.id, supplier_id=s3.id, order_date=d(-20), expected_delivery_date=d(-9), status="Closed", authorized_by=u1.id, created_by=u1.id)
    po2 = PurchaseOrder(po_no="PO-4587", branch_id=b1.id, supplier_id=s1.id, order_date=d(-12), expected_delivery_date=d(-2), status="Partially Received", authorized_by=u1.id, created_by=u1.id)
    po3 = PurchaseOrder(po_no="PO-4588", branch_id=b1.id, supplier_id=s2.id, order_date=d(-6), expected_delivery_date=d(6), status="Open", authorized_by=u1.id, created_by=u1.id)
    db.add_all([po1, po2, po3])
    db.flush()
    poi1 = PurchaseOrderItem(po_id=po1.id, material_id=mats["SP-101"][0].id, ordered_qty=500, received_qty=500, unit_rate=420)
    poi2 = PurchaseOrderItem(po_id=po2.id, material_id=mats["RM-001"][0].id, ordered_qty=25000, received_qty=10000, unit_rate=200)
    poi3 = PurchaseOrderItem(po_id=po3.id, material_id=mats["RM-002"][0].id, ordered_qty=10000, received_qty=0, unit_rate=300)
    db.add_all([poi1, poi2, poi3])
    db.flush()

    g1 = GoodsReceipt(grn_no="GRN-2001", branch_id=b1.id, warehouse_id=wh2.id, po_id=po1.id, supplier_id=s3.id, challan_no="CH-8841", invoice_no="INV-SKF-41", vehicle_no="MH12AB4501", received_date=d(-8), status="Accepted", created_by=u2.id)
    g2 = GoodsReceipt(grn_no="GRN-2002", branch_id=b1.id, warehouse_id=wh1.id, po_id=po2.id, supplier_id=s1.id, challan_no="CH-7733", invoice_no="INV-TS-88", vehicle_no="MH12EF1020", received_date=d(-1), status="Pending QC", created_by=u2.id)
    db.add_all([g1, g2])
    db.flush()
    db.add_all([
        GoodsReceiptItem(grn_id=g1.id, po_item_id=poi1.id, material_id=mats["SP-101"][0].id, po_qty=500, invoice_qty=500, received_qty=500, accepted_qty=480, rejected_qty=20),
        GoodsReceiptItem(grn_id=g2.id, po_item_id=poi2.id, material_id=mats["RM-001"][0].id, po_qty=25000, invoice_qty=10000, received_qty=10000, shortage_qty=15000),
    ])
    # Put GRN-2002 10000 KG into QC_HOLD
    post_stock_movement(
        db, branch_id=b1.id, warehouse_id=wh1.id, zone_id=zones_by_wh[wh1.id]["QC_HOLD"].id,
        material_id=mats["RM-001"][0].id, qty_delta=10000, txn_type="GRN_INWARD", stock_bucket="QC_HOLD",
        reference_type="GRN", reference_id="GRN-2002", unit_rate=200, user_id=u2.id, remarks="Awaiting QC",
    )

    qc1 = QualityInspection(inspection_no="QC-3001", branch_id=b1.id, grn_id=g1.id, inspector_id=u3.id, inspector_name="P. More", inspection_date=d(-8), status="Accepted", overall_remarks="All within tolerance")
    qc2 = QualityInspection(inspection_no="QC-3002", branch_id=b1.id, grn_id=g2.id, inspector_name="P. More", status="Pending")
    db.add_all([qc1, qc2])
    db.flush()
    db.add_all([
        QualityInspectionItem(inspection_id=qc1.id, material_id=mats["SP-101"][0].id, inspected_qty=500, accepted_qty=480, rejected_qty=20, result="Accepted", remarks="480 OK, 20 minor surface scratches"),
        QualityInspectionItem(inspection_id=qc2.id, material_id=mats["RM-001"][0].id, inspected_qty=10000, result="Pending"),
    ])

    # 5. Production, BOMs, Issues, Machines & Maintenance
    bom_a = BOM(bom_code="BOM-FG001", finished_material_id=mats["FG-001"][0].id, output_qty=100)
    db.add(bom_a)
    db.flush()
    db.add(BOMItem(bom_id=bom_a.id, component_material_id=mats["RM-001"][0].id, qty_per_batch=500))

    wo1 = ProductionOrder(order_no="WO-784", branch_id=b1.id, bom_id=bom_a.id, finished_material_id=mats["FG-001"][0].id, planned_output_qty=950, actual_output_qty=920, start_date=d(-9), end_date=d(-3), status="Completed", created_by=u1.id)
    wo2 = ProductionOrder(order_no="WO-785", branch_id=b1.id, finished_material_id=mats["FG-002"][0].id, planned_output_qty=500, actual_output_qty=0, start_date=d(-4), end_date=d(3), status="In Progress", created_by=u1.id)
    wo3 = ProductionOrder(order_no="WO-786", branch_id=b1.id, finished_material_id=mats["FG-001"][0].id, planned_output_qty=800, start_date=d(2), end_date=d(9), status="Planned", created_by=u1.id)
    db.add_all([wo1, wo2, wo3])
    db.flush()
    db.add_all([
        ProductionConsumption(production_order_id=wo1.id, material_id=mats["RM-001"][0].id, planned_qty=2000, issued_qty=2000, consumed_qty=1940, returned_qty=40, wastage_qty=20),
        ProductionConsumption(production_order_id=wo2.id, material_id=mats["RM-002"][0].id, planned_qty=1000, issued_qty=1050, consumed_qty=1050, returned_qty=0, wastage_qty=0),
        ProductionConsumption(production_order_id=wo3.id, material_id=mats["RM-003"][0].id, planned_qty=100, issued_qty=96, consumed_qty=96, returned_qty=0, wastage_qty=0),
    ])

    db.add_all([
        MaterialIssue(issue_no="ISS-5001", branch_id=b1.id, warehouse_id=wh1.id, material_id=mats["RM-001"][0].id, qty=2000, department="Production", reference_no="WO-784", issue_date=d(-6), issued_by_name="Dev Patel", issued_by=u2.id),
        MaterialIssue(issue_no="ISS-5002", branch_id=b1.id, warehouse_id=wh1.id, material_id=mats["RM-002"][0].id, qty=1050, department="Production", reference_no="WO-785", issue_date=d(-3), issued_by_name="Dev Patel", issued_by=u2.id),
        MaterialIssue(issue_no="ISS-5003", branch_id=b1.id, warehouse_id=wh2.id, material_id=mats["SP-102"][0].id, qty=10, department="Maintenance", reference_no="MWO-0001", issue_date=d(-2), issued_by_name="Dev Patel", issued_by=u2.id),
    ])

    # Historical StockLedger activity across last 23 days so dashboard Stock Movement chart has real DB history
    inward_hist = [527, 574, 553, 689, 574, 633, 731, 697, 770, 680, 808, 638, 697, 748, 876, 842, 804, 859, 1059, 889, 918, 986, 1088]
    issue_hist = [276, 340, 366, 400, 357, 404, 510, 463, 523, 438, 412, 332, 383, 485, 506, 485, 583, 566, 659, 621, 540, 604, 659]
    # Insert non-mutating historical ledger entries (or balanced in/out) with exact timestamps
    for idx in range(len(inward_hist)):
        dt_ts = datetime.combine(d(-(len(inward_hist) - 1 - idx)), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=10)
        lg_in = post_stock_movement(
            db, branch_id=b1.id, warehouse_id=wh1.id, zone_id=zones_by_wh[wh1.id]["RAW_MATERIAL"].id,
            material_id=mats["RM-001"][0].id, qty_delta=inward_hist[idx], txn_type="QC_ACCEPT", stock_bucket="USABLE",
            reference_type="HIST_IN", reference_id=f"H-IN-{idx+1}", unit_rate=200, user_id=u2.id, remarks="Historical inward",
        )
        lg_in.created_at = dt_ts
        lg_out = post_stock_movement(
            db, branch_id=b1.id, warehouse_id=wh1.id, zone_id=zones_by_wh[wh1.id]["RAW_MATERIAL"].id,
            material_id=mats["RM-001"][0].id, qty_delta=-issue_hist[idx], txn_type="ISSUE_OUT", stock_bucket="USABLE",
            reference_type="HIST_OUT", reference_id=f"H-OUT-{idx+1}", unit_rate=200, user_id=u2.id, remarks="Historical issue",
        )
        lg_out.created_at = dt_ts
        # Restore net so seeded closing balance stays accurate
        lg_bal = post_stock_movement(
            db, branch_id=b1.id, warehouse_id=wh1.id, zone_id=zones_by_wh[wh1.id]["RAW_MATERIAL"].id,
            material_id=mats["RM-001"][0].id, qty_delta=-(inward_hist[idx] - issue_hist[idx]), txn_type="AUDIT_ADJUSTMENT", stock_bucket="USABLE",
            reference_type="HIST_SYNC", reference_id=f"H-SYNC-{idx+1}", unit_rate=200, user_id=u1.id, remarks="Opening reconciliation",
        )
        lg_bal.created_at = dt_ts

    mc1 = Machine(machine_code="MCH-001", branch_id=b1.id, name="CNC Bending Press #2", location="Bay A", criticality="High")
    mc2 = Machine(machine_code="MCH-002", branch_id=b1.id, name="Hydraulic Shear Line 1", location="Bay B", criticality="Medium")
    db.add_all([mc1, mc2])
    db.flush()
    db.add(MaintenanceWorkOrder(mwo_no="MWO-0001", branch_id=b1.id, machine_id=mc1.id, maintenance_type="Breakdown", priority="High", description="Gear box vibration check & bearing swap", scheduled_date=d(-2), status="In Progress", created_by=u1.id))

    # 6. Customers, Dispatches & Historical Billing Data (driving all 7 Pandas Demand Trend Alert scenarios!)
    c1 = Customer(customer_code="CUST-001", name="Northstar Engineering Works", city="Vadodara", status="Active")
    c2 = Customer(customer_code="CUST-002", name="Meridian Mobility Works", city="Nashik", status="Active")
    c3 = Customer(customer_code="CUST-003", name="Summit Industrial Systems", city="Nashik", status="Active")
    db.add_all([c1, c2, c3])
    db.flush()

    db.add_all([
        Dispatch(dispatch_no="DSP-7001", branch_id=b1.id, warehouse_id=wh3.id, customer_id=c1.id, material_id=mats["FG-001"][0].id, qty=300, vehicle_no="MH12GH2201", dispatch_date=d(-5), status="Delivered", created_by=u2.id),
        Dispatch(dispatch_no="DSP-7002", branch_id=b1.id, warehouse_id=wh3.id, customer_id=c2.id, material_id=mats["FG-002"][0].id, qty=120, vehicle_no="MH14JK9087", dispatch_date=d(-1), status="In Transit", created_by=u2.id),
        Dispatch(dispatch_no="DSP-7003", branch_id=b1.id, warehouse_id=wh3.id, customer_id=c3.id, material_id=mats["FG-001"][0].id, qty=200, vehicle_no="MH12LM5543", dispatch_date=today, status="Planned", created_by=u2.id),
    ])

    inv_seq = 1000
    def add_sale(branch, cust, sku, qty, dt, status="Posted", txn_type="SALE"):
        nonlocal inv_seq
        inv_seq += 1
        m = mats[sku][0]
        amt = round(float(m.unit_rate) * qty, 2)
        inv = Invoice(invoice_no=f"INV-{inv_seq}", branch_id=branch.id, customer_id=cust.id, invoice_date=dt, status=status, total_amount=amt)
        db.add(inv)
        db.flush()
        db.add(BillingTransaction(invoice_id=inv.id, branch_id=branch.id, customer_id=cust.id, material_id=m.id, qty=qty, unit_price=float(m.unit_rate), line_total=amt, txn_date=dt, txn_type=txn_type, status="Cancelled" if status == "Cancelled" else "Valid"))

    # Scenario 1 + 4: FG-002 sustained demand increase & lead-time risk (prior 15d ~360 -> current 15d ~680 across multiple days, stock=380)
    for off in (-28, -24, -20, -17):
        add_sale(b1, c2, "FG-002", 90, d(off))
    for off in (-13, -10, -7, -4, -1):
        add_sale(b1, c2, "FG-002", 135, d(off))

    # Scenario 2: FG-001 single isolated bulk purchase (baseline ~25 per txn, one 450-unit bulk order on d(-5), rest ~25)
    for off in (-27, -23, -19, -16):
        add_sale(b1, c1, "FG-001", 25, d(off))
    for off in (-12, -8, -2):
        add_sale(b1, c1, "FG-001", 25, d(off))
    add_sale(b1, c3, "FG-001", 450, d(-5))  # single bulk purchase

    # Cancelled invoice (must be excluded by cleaner!)
    add_sale(b1, c1, "FG-001", 900, d(-3), status="Cancelled", txn_type="CANCELLATION")

    # Scenario 3: RM-002 demand increasing (12k -> 27k in 15d, 30d proj=54k), incoming PO-4588 (10k) + stock (48k) covers requirement
    for off in (-26, -21, -17):
        add_sale(b1, c1, "RM-002", 4000, d(off))
    for off in (-12, -9, -5, -2):
        add_sale(b1, c1, "RM-002", 6750, d(off))

    # Scenario 5: Seasonal peak for SP-101 in current month last year vs annual average
    last_year_same_month = today.replace(year=today.year - 1)
    for m_off in range(1, 12):
        dt_m = (last_year_same_month - timedelta(days=30 * m_off))
        add_sale(b1, c1, "SP-101", 60, dt_m)
    add_sale(b1, c1, "SP-101", 210, last_year_same_month)
    add_sale(b1, c1, "SP-101", 180, d(-4))

    # Scenario 6: Branch 1 demand for RM-004 (low at PLT-01, surplus 2500 at PLT-02)
    for off in (-12, -8, -4):
        add_sale(b1, c1, "RM-004", 250, d(off))

    # Scenario 7: Waste prevention for FG-003 (high baseline 60-90d ago, slowed sharply in last 30d, high stock 400)
    for off in (-80, -70, -60, -50, -40):
        add_sale(b1, c3, "FG-003", 120, d(off))
    add_sale(b1, c3, "FG-003", 10, d(-10))

    # Audits
    aud1 = StockAudit(audit_no="AUD-001", name="Q4 Raw Material Audit", branch_id=b1.id, warehouse_id=wh1.id, audit_date=d(-20), status="Completed", approved_by=u1.id)
    aud2 = StockAudit(audit_no="AUD-002", name="Spare Parts Cycle Count", branch_id=b1.id, warehouse_id=wh2.id, audit_date=d(-1), status="In Progress")
    db.add_all([aud1, aud2])
    db.flush()
    db.add_all([
        StockAuditLine(line_no="AL-001", audit_id=aud2.id, material_id=mats["SP-102"][0].id, system_qty=420, physical_qty=415, variance_qty=-5),
        StockAuditLine(line_no="AL-002", audit_id=aud2.id, material_id=mats["SP-101"][0].id, system_qty=1150, physical_qty=1150, variance_qty=0),
        StockAuditLine(line_no="AL-003", audit_id=aud2.id, material_id=mats["SP-103"][0].id, system_qty=40, physical_qty=38, variance_qty=-2),
    ])

    # System settings
    for k, v in [("company", "Apex Industrial Works"), ("currency", "INR (₹)"), ("lowStockPct", "100"), ("dateFormat", "DD MMM YYYY")]:
        db.add(SystemSetting(key=k, value=v))

    seed_finance(db, b1, u1, u2, s1, s2, s3, po1, po2, po3, g1, g2, mats)

    db.flush()
    run_demand_analysis(db)
    db.commit()


def seed_finance(db: Session, b1, u1, u2, s1, s2, s3, po1, po2, po3, g1, g2, mats) -> None:
    """Idempotent sample Payment & Budget data. Never overwrites existing rows."""
    from .core.payments import OPENING_CASH_KEY, apply_advances_to_invoice, set_setting
    from .core.transactions import next_code
    from .models.finance import Budget, BudgetReservation, SupplierInvoice, SupplierPayment
    from .models.procurement import PurchaseRequisition

    if db.scalar(select(Budget.id).limit(1)):
        return

    today = date.today()
    d = lambda offset: today + timedelta(days=offset)

    set_setting(db, OPENING_CASH_KEY, "2500000")
    db.add(Budget(branch_id=b1.id, period="FY2025-26", total_amount=10000000, status="Active"))

    # Reservations mirroring seeded PR states (PR-1003 is Approved)
    pr3 = db.scalar(select(PurchaseRequisition).where(PurchaseRequisition.pr_no == "PR-1003"))
    if pr3:
        db.add(BudgetReservation(
            reservation_no=next_code(db, BudgetReservation, BudgetReservation.reservation_no, "BRS-", 4),
            branch_id=b1.id, pr_id=pr3.id, estimated_amount=float(pr3.estimated_amount or 750000), status="Active",
        ))

    # Supplier invoices against RECEIVED qty only (PO-4586 fully received 500 @ 420; PO-4587 partially received 10000 @ 200)
    inv1 = SupplierInvoice(
        invoice_no=next_code(db, SupplierInvoice, SupplierInvoice.invoice_no, "PINV-", 4),
        branch_id=b1.id, supplier_id=s3.id, po_id=po1.id, grn_id=g1.id,
        invoice_date=d(-8), due_date=d(7), qty=500, amount=210000, tax_amount=0, total_amount=210000,
        paid_amount=210000, status="Paid", created_by=u2.id,
    )
    db.add(inv1)
    db.flush()
    db.add(SupplierPayment(
        payment_no=next_code(db, SupplierPayment, SupplierPayment.payment_no, "PAY-", 4),
        branch_id=b1.id, supplier_id=s3.id, supplier_invoice_id=inv1.id, po_id=po1.id,
        payment_type="Regular", amount=210000, payment_date=d(-8), mode="Bank Transfer",
        reference_no="UTR-SKF-0091", created_by=u2.id,
    ))

    inv2 = SupplierInvoice(
        invoice_no=next_code(db, SupplierInvoice, SupplierInvoice.invoice_no, "PINV-", 4),
        branch_id=b1.id, supplier_id=s1.id, po_id=po2.id, grn_id=g2.id,
        invoice_date=d(-1), due_date=d(14), qty=10000, amount=2000000, tax_amount=0, total_amount=2000000,
        paid_amount=0, status="Recorded", created_by=u2.id,
    )
    db.add(inv2)
    db.flush()

    # Overdue invoice on PO-4588 has no receipts -> use PO-4587 partial? PO-4588 received_qty=0 so cannot invoice.
    # Instead create an overdue sample against PO-4586? Already paid. Create overdue via PO-4587 second invoice not allowed (pending qty left: received 10000 - invoiced 10000 = 0).
    # For demo alerts, add one overdue invoice is impossible without receipts; rely on upcoming due (inv2 due in ~14d) and pending payments.
    # Advance payment example against open PO-4588 (explicit manual record)
    adv = SupplierPayment(
        payment_no=next_code(db, SupplierPayment, SupplierPayment.payment_no, "PAY-", 4),
        branch_id=b1.id, supplier_id=s2.id, po_id=po3.id,
        payment_type="Advance", amount=150000, payment_date=d(-2), mode="UPI",
        reference_no="UPI-HCL-2231", remarks="Advance against PO-4588 aluminium ingots", created_by=u1.id,
    )
    db.add(adv)
    db.flush()
    apply_advances_to_invoice(db, inv2)  # no-op: different supplier

    db.flush()

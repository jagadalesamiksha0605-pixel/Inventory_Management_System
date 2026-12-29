"""
Migration script for RBAC implementation.
Adds new roles, permissions, branch restrictions, and session management.
"""
from sqlalchemy import create_engine, text
from app.config import settings
from app.database import Base
from app.models.auth import User, Role, Permission, UserRole, RolePermission
from app.models.org import Branch
from sqlalchemy.orm import Session


def migrate_rbac():
    """Execute RBAC migration."""
    engine = create_engine(settings.database_url)
    
    with engine.connect() as conn:
        # Start transaction
        trans = conn.begin()
        
        try:
            # 1. Add new permissions for granular control
            new_permissions = [
                # Material Master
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
                
                # Inward & GRN
                ("inward.read", "Inward", "read", "View gate entries and GRNs"),
                ("inward.create", "Inward", "create", "Create gate entries and GRNs"),
                ("inward.edit", "Inward", "edit", "Edit gate entries and GRNs"),
                ("inward.delete", "Inward", "delete", "Delete gate entries and GRNs"),
                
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
                
                # Material Issue
                ("issue.read", "Issue", "read", "View material issues"),
                ("issue.create", "Issue", "create", "Create material issues"),
                ("issue.edit", "Issue", "edit", "Edit material issues"),
                ("issue.approve", "Issue", "approve", "Approve material issues"),
                ("issue.reject", "Issue", "reject", "Reject material issues"),
                
                # Production
                ("production.read", "Production", "read", "View production orders"),
                ("production.create", "Production", "create", "Create production orders"),
                ("production.edit", "Production", "edit", "Edit production orders"),
                ("production.delete", "Production", "delete", "Delete production orders"),
                
                # Finished Goods
                ("finished.read", "Finished", "read", "View finished goods"),
                ("finished.create", "Finished", "create", "Create finished goods receipts"),
                ("finished.edit", "Finished", "edit", "Edit finished goods"),
                
                # Dispatch
                ("dispatch.read", "Dispatch", "read", "View dispatches"),
                ("dispatch.create", "Dispatch", "create", "Create dispatches"),
                ("dispatch.edit", "Dispatch", "edit", "Edit dispatches"),
                ("dispatch.delete", "Dispatch", "delete", "Delete dispatches"),
                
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
            
            # Insert new permissions
            for code, module, action, description in new_permissions:
                conn.execute(text("""
                    INSERT INTO permissions (code, module, action, description)
                    VALUES (:code, :module, :action, :description)
                    ON CONFLICT (code) DO NOTHING
                """), {"code": code, "module": module, "action": action, "description": description})
            
            print(f"Added {len(new_permissions)} new permissions")
            
            # 2. Add new roles
            new_roles = [
                ("ROLE-04", "Branch Manager", "Branch-specific operations oversight"),
                ("ROLE-05", "Finance Officer", "Payment and budget management"),
                ("ROLE-06", "Procurement Officer", "Procurement and supplier management"),
            ]
            
            for role_code, name, description in new_roles:
                conn.execute(text("""
                    INSERT INTO roles (role_code, name, description)
                    VALUES (:role_code, :name, :description)
                    ON CONFLICT (role_code) DO NOTHING
                """), {"role_code": role_code, "name": name, "description": description})
            
            print(f"Added {len(new_roles)} new roles")
            
            # 3. Add branch restriction fields to users table
            conn.execute(text("""
                ALTER TABLE users 
                ADD COLUMN IF NOT EXISTS branch_restriction JSONB DEFAULT '{}'
            """))
            print("Added branch_restriction column to users table")
            
            # 4. Add branch scope to roles table
            conn.execute(text("""
                ALTER TABLE roles 
                ADD COLUMN IF NOT EXISTS branch_scope VARCHAR(20) DEFAULT 'all'
            """))
            print("Added branch_scope column to roles table")
            
            # 5. Create audit_logs table
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id),
                    action VARCHAR(50) NOT NULL,
                    module VARCHAR(50) NOT NULL,
                    entity_type VARCHAR(50),
                    entity_id VARCHAR(50),
                    old_values JSONB,
                    new_values JSONB,
                    ip_address VARCHAR(45),
                    user_agent TEXT,
                    created_at TIMESTAMP DEFAULT NOW()
                )
            """))
            print("Created audit_logs table")
            
            # 6. Create user_sessions table
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS user_sessions (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id),
                    token_hash VARCHAR(255) NOT NULL,
                    created_at TIMESTAMP DEFAULT NOW(),
                    expires_at TIMESTAMP NOT NULL,
                    last_activity TIMESTAMP DEFAULT NOW(),
                    ip_address VARCHAR(45),
                    user_agent TEXT,
                    is_active BOOLEAN DEFAULT true
                )
            """))
            print("Created user_sessions table")
            
            # 7. Create access_denied_logs table
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS access_denied_logs (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id),
                    attempted_module VARCHAR(50),
                    attempted_action VARCHAR(50),
                    required_permission VARCHAR(50),
                    denial_reason VARCHAR(50),
                    ip_address VARCHAR(45),
                    user_agent TEXT,
                    created_at TIMESTAMP DEFAULT NOW()
                )
            """))
            print("Created access_denied_logs table")
            
            # 8. Update existing roles with new permissions
            # Plant Manager gets all permissions
            conn.execute(text("""
                INSERT INTO role_permissions (role_id, permission_id)
                SELECT r.id, p.id
                FROM roles r, permissions p
                WHERE r.role_code = 'ROLE-01' AND p.code != '*'
                ON CONFLICT DO NOTHING
            """))
            print("Updated Plant Manager role with all permissions")
            
            # Store Keeper gets inventory-related permissions
            store_keeper_perms = [
                "inward.read", "inward.create", "inward.edit",
                "warehouse.read", "warehouse.create", "warehouse.edit", "warehouse.transfer",
                "issue.read", "issue.create", "issue.edit",
                "dispatch.read", "dispatch.create", "dispatch.edit",
                "audit.read", "audit.create", "audit.write",
                "material.read",
                "qc.read",
                "production.read",
                "finished.read",
                "reports.read",
                "ai.read",
            ]
            
            for perm_code in store_keeper_perms:
                conn.execute(text("""
                    INSERT INTO role_permissions (role_id, permission_id)
                    SELECT r.id, p.id
                    FROM roles r, permissions p
                    WHERE r.role_code = 'ROLE-02' AND p.code = :perm_code
                    ON CONFLICT DO NOTHING
                """), {"perm_code": perm_code})
            print("Updated Store Keeper role with inventory permissions")
            
            # QC Inspector gets QC-related permissions
            qc_perms = [
                "qc.read", "qc.decide",
                "inward.read",
                "material.read",
                "reports.read",
                "ai.read",
            ]
            
            for perm_code in qc_perms:
                conn.execute(text("""
                    INSERT INTO role_permissions (role_id, permission_id)
                    SELECT r.id, p.id
                    FROM roles r, permissions p
                    WHERE r.role_code = 'ROLE-03' AND p.code = :perm_code
                    ON CONFLICT DO NOTHING
                """), {"perm_code": perm_code})
            print("Updated QC Inspector role with QC permissions")
            
            # Branch Manager gets branch-specific permissions (will be restricted by branch)
            branch_manager_perms = [
                "material.read", "material.create", "material.edit",
                "procurement.read", "procurement.create", "procurement.edit", "procurement.approve",
                "inward.read", "inward.create", "inward.edit",
                "qc.read", "qc.decide",
                "warehouse.read", "warehouse.create", "warehouse.edit", "warehouse.transfer",
                "issue.read", "issue.create", "issue.edit", "issue.approve",
                "production.read", "production.create", "production.edit",
                "finished.read", "finished.create", "finished.edit",
                "dispatch.read", "dispatch.create", "dispatch.edit",
                "audit.read", "audit.create", "audit.write", "audit.approve",
                "reports.read", "reports.export",
                "payment.read",
                "budget.read",
                "supplier.read", "supplier.create", "supplier.edit",
                "quotation.read", "quotation.create", "quotation.edit",
                "admin.read",
                "ai.read", "ai.analyze",
            ]
            
            for perm_code in branch_manager_perms:
                conn.execute(text("""
                    INSERT INTO role_permissions (role_id, permission_id)
                    SELECT r.id, p.id
                    FROM roles r, permissions p
                    WHERE r.role_code = 'ROLE-04' AND p.code = :perm_code
                    ON CONFLICT DO NOTHING
                """), {"perm_code": perm_code})
            print("Updated Branch Manager role with branch permissions")
            
            # Finance Officer gets financial permissions
            finance_perms = [
                "payment.read", "payment.record", "payment.edit", "payment.reverse", "payment.approve",
                "budget.read", "budget.manage",
                "supplier.read", "supplier.create", "supplier.edit",
                "reports.read", "reports.export",
                "ai.read",
                "material.read",
                "procurement.read",
            ]
            
            for perm_code in finance_perms:
                conn.execute(text("""
                    INSERT INTO role_permissions (role_id, permission_id)
                    SELECT r.id, p.id
                    FROM roles r, permissions p
                    WHERE r.role_code = 'ROLE-05' AND p.code = :perm_code
                    ON CONFLICT DO NOTHING
                """), {"perm_code": perm_code})
            print("Updated Finance Officer role with financial permissions")
            
            # Procurement Officer gets procurement permissions
            procurement_perms = [
                "procurement.read", "procurement.create", "procurement.edit", "procurement.approve", "procurement.reject",
                "supplier.read", "supplier.create", "supplier.edit", "supplier.manage",
                "quotation.read", "quotation.create", "quotation.edit", "quotation.manage",
                "material.read",
                "inward.read",
                "reports.read",
                "ai.read",
                "payment.read",
                "budget.read",
            ]
            
            for perm_code in procurement_perms:
                conn.execute(text("""
                    INSERT INTO role_permissions (role_id, permission_id)
                    SELECT r.id, p.id
                    FROM roles r, permissions p
                    WHERE r.role_code = 'ROLE-06' AND p.code = :perm_code
                    ON CONFLICT DO NOTHING
                """), {"perm_code": perm_code})
            print("Updated Procurement Officer role with procurement permissions")
            
            # 9. Set branch scope for roles
            conn.execute(text("""
                UPDATE roles SET branch_scope = 'all' WHERE role_code IN ('ROLE-01', 'ROLE-05', 'ROLE-06')
            """))
            conn.execute(text("""
                UPDATE roles SET branch_scope = 'assigned' WHERE role_code IN ('ROLE-02', 'ROLE-03', 'ROLE-04')
            """))
            print("Set branch scope for roles")
            
            # Commit transaction
            trans.commit()
            print("\n✅ RBAC migration completed successfully!")
            
        except Exception as e:
            trans.rollback()
            print(f"❌ Migration failed: {e}")
            raise


if __name__ == "__main__":
    migrate_rbac()

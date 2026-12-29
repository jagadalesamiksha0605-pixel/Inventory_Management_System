from app.database import engine
from sqlalchemy import text

try:
    with engine.connect() as conn:
        # Check if key tables exist
        result = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name"))
        tables = [row[0] for row in result.fetchall()]
        print('Existing tables:')
        for table in tables:
            print(f'  - {table}')
        
        # Check for new RBAC tables
        rbac_tables = ['users', 'roles', 'permissions', 'role_permissions', 'user_roles', 'audit_logs', 'access_denied_logs', 'user_sessions']
        missing = [t for t in rbac_tables if t not in tables]
        if missing:
            print(f'\nMissing RBAC tables: {missing}')
        else:
            print('\nAll RBAC tables exist')
except Exception as e:
    print(f'Database error: {e}')

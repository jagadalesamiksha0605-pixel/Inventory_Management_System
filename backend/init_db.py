"""Initialize Inventory Management System PostgreSQL tables and seed sample data idempotently."""
from sqlalchemy import create_engine, text

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.seed import seed_database


def main():
    url = settings.database_url
    if url.startswith("postgresql"):
        # Ensure target database exists if user points to a new DB
        base_url, _, db_name = url.rpartition("/")
        db_name = db_name.split("?")[0]
        admin_engine = create_engine(f"{base_url}/postgres", isolation_level="AUTOCOMMIT")
        with admin_engine.connect() as conn:
            exists = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": db_name}).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{db_name}"'))
                print(f"Created database {db_name}")

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    print("Inventory Management System schema and seed data initialized successfully.")


if __name__ == "__main__":
    main()

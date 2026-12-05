from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import settings

# For SQLite, enable check_same_thread=False
connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=False
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_identity_columns():
    """Add identity columns to an existing SQLite register without rebuilding it."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if "members" not in inspector.get_table_names():
        return
    present = {column["name"] for column in inspector.get_columns("members")}
    statements = []
    for name, ddl in (
        ("gazetted_national_id", "VARCHAR(30)"),
        ("identity_verified_at", "DATETIME"),
        ("identity_verified_by", "VARCHAR(100)"),
        ("identity_verification_method", "VARCHAR(40)"),
        ("onboarding_channel", "VARCHAR(30)"),
        ("assisted_by_name", "VARCHAR(100)"),
    ):
        if name not in present:
            statements.append(f"ALTER TABLE members ADD COLUMN {name} {ddl}")
    if not statements and "ux_members_gazetted_national_id" in {index["name"] for index in inspector.get_indexes("members")}:
        return
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_members_gazetted_national_id "
            "ON members (gazetted_national_id)"
        ))

from sqlalchemy import text

from database import engine

with engine.connect() as conn:
    # Alter the fullname column to allow NULL
    conn.execute(text("ALTER TABLE users ALTER COLUMN fullname DROP NOT NULL"))
    conn.commit()
    print("✓ Migration completed: fullname column now allows NULL values")

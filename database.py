from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import sessionmaker
import dotenv
import os

dotenv.load_dotenv()

SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("database_url")
if not SQLALCHEMY_DATABASE_URL:
    raise RuntimeError(
        "Set DATABASE_URL (or legacy database_url) in .env or the process environment."
    )

try:
    database_url = make_url(SQLALCHEMY_DATABASE_URL)
except ArgumentError as exc:
    raise RuntimeError(
        "DATABASE_URL must be a valid PostgreSQL connection URL."
    ) from exc

if database_url.get_backend_name() != "postgresql":
    raise RuntimeError("DATABASE_URL must use PostgreSQL.")

if database_url.drivername == "postgresql":
    database_url = database_url.set(drivername="postgresql+psycopg2")

# Auto-detect SSL mode based on database host
# If using remote database (Neon, AWS RDS, Railway), require SSL
# If using localhost, disable SSL
ssl_mode = os.getenv("DB_SSL_MODE")
if ssl_mode is None:
    # Auto-detect: use require for remote databases, disable for localhost
    if database_url.host in ("localhost", "127.0.0.1"):
        ssl_mode = "disable"
    else:
        ssl_mode = "require"

engine = create_engine(
    database_url,
    connect_args={"sslmode": ssl_mode},
    pool_pre_ping=True,  # Verify connections before using them
    pool_recycle=3600,   # Recycle connections every hour
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

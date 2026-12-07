import sys
from pathlib import Path

# This package uses `backend/`-relative imports (`from app...`,
# `from database ...`). When Vercel loads the entrypoint
# `backend.app.application:app` from the repo root, only the repo root is on
# sys.path, so make `backend/` importable as well. Harmless when running with
# `backend/` as the working directory (e.g. Railway/Docker/locally).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.auth.router import router as auth_router
from app.chat.router import router as chat_router
from app.detection.router import router as detection_router
from database import Base, engine


def create_app() -> FastAPI:
    application = FastAPI()

    origins = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "https://frontend-three-mu-82.vercel.app",
    ]
    application.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_origin_regex=r"https://.*\.vercel\.app|https://.*\.railway\.app",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def log_requests(request: Request, call_next):
        print(f"Incoming request: {request.method} {request.url}")
        try:
            response = await call_next(request)
            print(f"Response status: {response.status_code}")
            return response
        except Exception as exc:
            print(f"Request failed: {exc}")
            raise

    application.include_router(auth_router)
    application.include_router(chat_router)
    application.include_router(detection_router)

    @application.get("/")
    async def home():
        return "App is running"

    # Table creation must not crash the import (serverless cold starts may
    # not reach the database at import time); failures are logged instead.
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as exc:
        print(f"Warning: could not initialize database tables: {exc}")
    return application


app = create_app()

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.auth.router import router as auth_router
from app.detection.router import router as detection_router
from app.storage import get_upload_directory
from database import Base, engine


def create_app() -> FastAPI:
    application = FastAPI()

    upload_dir = get_upload_directory()
    application.mount("/uploads", StaticFiles(directory=upload_dir), name="uploads")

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
    application.include_router(detection_router)

    @application.get("/")
    async def home():
        return "App is running"

    Base.metadata.create_all(bind=engine)
    return application


app = create_app()

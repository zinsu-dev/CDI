from dotenv import load_dotenv

load_dotenv()

from app.application import app

__all__ = ["app"]

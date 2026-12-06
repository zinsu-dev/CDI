import tempfile
from pathlib import Path


def get_upload_directory() -> str:
    upload_dir = Path(tempfile.gettempdir()) / "crop-disease-identifier" / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    return str(upload_dir)

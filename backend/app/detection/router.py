from fastapi import APIRouter, File, HTTPException, UploadFile

from app.detection.service import (
    ImageValidationError,
    NVIDIAConfigurationError,
    NVIDIAProviderError,
    analyze_crop_image as run_crop_analysis,
)


router = APIRouter(prefix="/detection")


@router.post("/upload")
def analyze_crop_image(image: UploadFile = File(...)):
    try:
        image_bytes = image.file.read(10 * 1024 * 1024 + 1)
        return run_crop_analysis(image_bytes, image.content_type)
    except ImageValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except NVIDIAConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except NVIDIAProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

import io
import json
from typing import TypeVar

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ValidationError

from app.integrations.nvidia_client import (
    NVIDIAConfigurationError,
    NVIDIAProviderError,
    analyze_crop_assessment,
    inspect_crop_image,
)


MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
SUPPORTED_IMAGE_TYPES = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}
ModelResult = TypeVar("ModelResult", bound=BaseModel)


class ImageValidationError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class ImageAssessment(BaseModel):
    is_crop_image: bool
    is_usable: bool
    crop: str | None = None
    disease: str = "Unknown"
    confidence: float | None = None
    observations: list[str]
    reason: str | None = None


class Diagnosis(BaseModel):
    predicted_class: str
    symptoms: list[str]
    treatment: list[str]
    prevention: list[str]
    expert_advice: str


def _get_image_mime_type(image_bytes: bytes) -> str:
    try:
        with Image.open(io.BytesIO(image_bytes)) as image:
            image_format = image.format
            width, height = image.size
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ImageValidationError(400, "The uploaded file is not a valid image") from exc

    if width * height > MAX_IMAGE_PIXELS:
        raise ImageValidationError(413, "Image dimensions exceed the allowed limit")

    mime_type = SUPPORTED_IMAGE_TYPES.get(image_format)
    if not mime_type:
        raise ImageValidationError(
            415,
            "Supported image formats are JPEG, PNG, and WebP",
        )
    return mime_type


def _parse_model_json(
    content: str,
    response_model: type[ModelResult],
) -> ModelResult:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].strip()

    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise NVIDIAProviderError("NVIDIA model returned invalid JSON") from exc

    try:
        return response_model.model_validate(value)
    except ValidationError as exc:
        raise NVIDIAProviderError("NVIDIA model returned an invalid result shape") from exc


def analyze_crop_image(
    image_bytes: bytes,
    content_type: str | None,
    user_question: str | None = None,
) -> dict:
    if content_type and not content_type.startswith("image/"):
        raise ImageValidationError(415, "File must be an image")
    if not image_bytes:
        raise ImageValidationError(400, "The uploaded image is empty")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ImageValidationError(413, "Image file exceeds the 10 MB limit")

    mime_type = _get_image_mime_type(image_bytes)
    assessment = _parse_model_json(
        inspect_crop_image(image_bytes, mime_type, user_question=user_question),
        ImageAssessment,
    )

    if not assessment.is_crop_image or not assessment.is_usable:
        detail = assessment.reason or "Upload a clear image of a crop or leaf"
        raise ImageValidationError(422, detail)

    diagnosis = _parse_model_json(
        analyze_crop_assessment(assessment.model_dump_json()),
        Diagnosis,
    )
    return diagnosis.model_dump()


__all__ = [
    "ImageValidationError",
    "NVIDIAConfigurationError",
    "NVIDIAProviderError",
    "analyze_crop_image",
]

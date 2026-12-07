import json
import os
import unittest
from io import BytesIO
from unittest.mock import Mock, patch

from PIL import Image

from app.detection.service import ImageValidationError, analyze_crop_image
from app.integrations.nvidia_client import (
    NVIDIAProviderError,
    _chat_completion,
    inspect_crop_image,
)


def make_png() -> bytes:
    image_bytes = BytesIO()
    Image.new("RGB", (16, 16), color="green").save(image_bytes, format="PNG")
    return image_bytes.getvalue()


class CropDetectionTests(unittest.TestCase):
    @patch("app.integrations.nvidia_client._chat_completion")
    def test_image_question_is_included_with_the_image(self, completion):
        question = "Can you check the brown spots near the leaf edge?"
        completion.return_value = "{}"

        inspect_crop_image(b"image bytes", "image/png", user_question=question)

        request_messages = completion.call_args.args[1]
        user_content = request_messages[1]["content"]
        question_payload = json.loads(user_content[0]["text"])
        self.assertEqual(question_payload["user_question"], question)
        self.assertTrue(user_content[1]["image_url"]["url"].startswith("data:image/png;base64,"))

    @patch("app.integrations.nvidia_client.requests.post")
    def test_gone_response_identifies_the_model(self, post):
        post.return_value = Mock(ok=False, status_code=410)
        post.return_value.json.return_value = {
            "detail": "The model reached end of life"
        }

        with patch.dict(os.environ, {"NVIDIA_API_KEY": "test-key"}):
            with self.assertRaisesRegex(
                NVIDIAProviderError,
                "test-model.*reached end of life",
            ):
                _chat_completion("test-model", [], max_tokens=10)

    @patch("app.detection.service.analyze_crop_assessment")
    @patch("app.detection.service.inspect_crop_image")
    def test_unusable_image_stops_before_diagnosis(
        self,
        inspect_crop_image,
        analyze_crop_assessment,
    ):
        inspect_crop_image.return_value = json.dumps(
            {
                "is_crop_image": False,
                "is_usable": False,
                "observations": [],
                "reason": "No plant is visible",
            }
        )

        with self.assertRaises(ImageValidationError) as error:
            analyze_crop_image(make_png(), "image/png")

        self.assertEqual(error.exception.status_code, 422)
        analyze_crop_assessment.assert_not_called()

    @patch("app.detection.service.analyze_crop_assessment")
    @patch("app.detection.service.inspect_crop_image")
    def test_user_question_is_forwarded_to_visual_assessment(
        self,
        inspect_crop_image,
        analyze_crop_assessment,
    ):
        question = "Can you check the brown spots near the leaf edge?"
        image_bytes = make_png()
        inspect_crop_image.return_value = json.dumps(
            {
                "is_crop_image": True,
                "is_usable": True,
                "crop": "tomato",
                "disease": "leaf spot",
                "confidence": 0.8,
                "observations": ["Brown spots are visible"],
            }
        )
        analyze_crop_assessment.return_value = json.dumps(
            {
                "predicted_class": "Leaf spot",
                "symptoms": ["Brown spots"],
                "treatment": ["Remove affected leaves"],
                "prevention": ["Avoid overhead watering"],
                "expert_advice": "Confirm with a local expert.",
            }
        )

        analyze_crop_image(image_bytes, "image/png", user_question=question)

        inspect_crop_image.assert_called_once_with(
            image_bytes,
            "image/png",
            user_question=question,
        )

    @patch("app.detection.service.analyze_crop_assessment")
    @patch("app.detection.service.inspect_crop_image")
    def test_usable_image_runs_second_model_and_returns_diagnosis(
        self,
        inspect_crop_image,
        analyze_crop_assessment,
    ):
        inspect_crop_image.return_value = json.dumps(
            {
                "is_crop_image": True,
                "is_usable": True,
                "crop": "tomato",
                "disease": "leaf spot",
                "confidence": 0.8,
                "observations": ["Brown spots are visible"],
            }
        )
        expected = {
            "predicted_class": "Leaf spot",
            "symptoms": ["Brown spots"],
            "treatment": ["Remove affected leaves"],
            "prevention": ["Avoid overhead watering"],
            "expert_advice": "Confirm with a local expert.",
        }
        analyze_crop_assessment.return_value = json.dumps(expected)

        result = analyze_crop_image(make_png(), "image/png")

        self.assertEqual(result, expected)
        analyze_crop_assessment.assert_called_once()


if __name__ == "__main__":
    unittest.main()

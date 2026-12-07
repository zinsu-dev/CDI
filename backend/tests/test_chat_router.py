import os
import unittest
from uuid import uuid4
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/chat_test")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.jwt_handler import signJWT
from app.chat.models import ChatSession
from app.chat.router import get_db, router
from app.chat.service import ChatReply
from app.model import User
from database import Base


class ChatRouterTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_db] = self.get_db
        self.client = TestClient(self.app)

        with self.session_factory() as db:
            db.add_all(
                [
                    User(fullname="First User", email="first@example.com", password="hashed"),
                    User(fullname="Other User", email="other@example.com", password="hashed"),
                ]
            )
            db.commit()

        self.first_user_headers = {
            "Authorization": f"Bearer {signJWT('first@example.com')['token']}"
        }
        self.other_user_headers = {
            "Authorization": f"Bearer {signJWT('other@example.com')['token']}"
        }

    def tearDown(self):
        self.client.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def get_db(self):
        with self.session_factory() as db:
            yield db

    @patch("app.chat.router.analyze_crop_image")
    @patch("app.chat.router.generate_chat_reply")
    def test_image_question_reaches_both_analysis_stages(
        self,
        generate_reply,
        analyze_image,
    ):
        question = "Can you check the brown spots near the leaf edge and tell me what to do?"
        diagnosis = {
            "predicted_class": "Tomato leaf spot",
            "symptoms": ["Brown spots"],
            "treatment": ["Remove affected leaves"],
            "prevention": ["Rotate crops"],
            "expert_advice": "Ask a local agricultural expert.",
        }
        analyze_image.return_value = diagnosis
        generate_reply.return_value = ChatReply(
            is_related=False,
            needs_clarification=False,
            response="The spots may be leaf spot; remove affected leaves.",
            summary="Asked about brown spots near the leaf edge.",
        )

        response = self.client.post(
            "/chat",
            headers=self.first_user_headers,
            data={"message": question},
            files={"image": ("leaf.png", b"test image bytes", "image/png")},
        )

        self.assertEqual(response.status_code, 200, response.text)
        analyze_image.assert_called_once_with(
            b"test image bytes",
            "image/png",
            user_question=question,
        )
        self.assertEqual(generate_reply.call_args.args[2], question)
        self.assertEqual(generate_reply.call_args.args[3], diagnosis)

    @patch("app.chat.router.analyze_crop_image")
    @patch("app.chat.router.generate_chat_reply")
    def test_follow_up_uses_saved_diagnosis_and_session_summary(
        self,
        generate_reply,
        analyze_image,
    ):
        diagnosis = {
            "predicted_class": "Tomato leaf spot",
            "symptoms": ["Brown spots"],
            "treatment": ["Remove affected leaves"],
            "prevention": ["Rotate crops"],
            "expert_advice": "Ask a local agricultural expert.",
        }
        analyze_image.return_value = diagnosis
        generate_reply.side_effect = [
            ChatReply(
                is_related=False,
                needs_clarification=False,
                response="The image suggests tomato leaf spot.",
                summary="Tomato leaf spot was identified; affected leaves and prevention were discussed.",
            ),
            ChatReply(
                is_related=True,
                needs_clarification=False,
                response="Yes, remove the affected lower leaves.",
                summary="Tomato leaf spot; remove affected lower leaves and rotate crops.",
            ),
        ]
        session_id = str(uuid4())

        first_response = self.client.post(
            "/chat",
            headers=self.first_user_headers,
            data={"session_id": session_id, "message": "What is wrong with this tomato?"},
            files={"image": ("leaf.png", b"test image bytes", "image/png")},
        )
        self.assertEqual(first_response.status_code, 200, first_response.text)

        follow_up = self.client.post(
            "/chat",
            headers=self.first_user_headers,
            json={
                "session_id": session_id,
                "message": "Should I remove the lower leaves?",
            },
        )
        self.assertEqual(follow_up.status_code, 200, follow_up.text)
        self.assertEqual(generate_reply.call_count, 2)
        self.assertIn("Tomato leaf spot", generate_reply.call_args.args[0])
        self.assertEqual(
            generate_reply.call_args.args[1][-1]["diagnosis"],
            diagnosis,
        )

        history = self.client.get("/history", headers=self.first_user_headers)
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()[0]["message_count"], 4)
        self.assertEqual(history.json()[0]["diagnosis"], diagnosis)

        conversation = self.client.get(
            f"/history/{session_id}",
            headers=self.first_user_headers,
        )
        self.assertEqual(conversation.status_code, 200)
        messages = conversation.json()["messages"]
        self.assertEqual(len(messages), 4)
        self.assertTrue(messages[0]["has_image"])
        self.assertEqual(messages[1]["diagnosis"], diagnosis)
        self.assertTrue(messages[3]["context_related"])

        forbidden = self.client.get(
            f"/history/{session_id}",
            headers=self.other_user_headers,
        )
        self.assertEqual(forbidden.status_code, 404)

    def test_chat_requires_a_valid_bearer_token(self):
        response = self.client.get("/history")
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()

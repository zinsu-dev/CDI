import json
import unittest
from unittest.mock import patch

from app.chat.service import generate_chat_reply
from app.integrations.nvidia_client import NVIDIAProviderError


class ChatMemoryServiceTests(unittest.TestCase):
    @patch("app.chat.service._chat_completion")
    def test_follow_up_uses_summary_and_only_recent_messages(self, completion):
        completion.return_value = json.dumps(
            {
                "is_related": True,
                "needs_clarification": False,
                "response": "Remove affected leaves and improve airflow.",
                "summary": "Tomato leaf spot; discussed removal and airflow.",
            }
        )
        messages = [
            {"role": "user", "content": f"Earlier message {index}"}
            for index in range(10)
        ]

        result = generate_chat_reply(
            summary="The user is treating tomato leaf spot.",
            recent_messages=messages,
            current_message="Should I prune the lower leaves?",
        )

        self.assertTrue(result.is_related)
        self.assertEqual(result.response, "Remove affected leaves and improve airflow.")
        prompt_context = json.loads(completion.call_args.args[1][1]["content"])
        self.assertEqual(prompt_context["conversation_summary"], "The user is treating tomato leaf spot.")
        self.assertEqual(
            [item["content"] for item in prompt_context["recent_messages"]],
            [f"Earlier message {index}" for index in range(2, 10)],
        )
        self.assertEqual(
            prompt_context["current_message"],
            "Should I prune the lower leaves?",
        )

    @patch("app.chat.service._chat_completion")
    def test_unrelated_message_can_be_marked_as_new_topic(self, completion):
        completion.return_value = json.dumps(
            {
                "is_related": False,
                "needs_clarification": False,
                "response": "What region are you growing in?",
                "summary": "Tomato leaf spot discussion. New topic: growing conditions.",
            }
        )

        result = generate_chat_reply(
            summary="The user is treating tomato leaf spot.",
            recent_messages=[{"role": "assistant", "content": "Use crop rotation."}],
            current_message="When should I plant corn?",
        )

        self.assertFalse(result.is_related)
        self.assertFalse(result.needs_clarification)

    @patch("app.chat.service._chat_completion")
    def test_invalid_model_output_is_not_returned_as_a_success(self, completion):
        completion.return_value = "not json"

        with self.assertRaises(NVIDIAProviderError):
            generate_chat_reply("", [], "What should I do?")


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch


# Use the real command parser without requiring the bot's private config.
with patch.dict(sys.modules, {"config.auth": SimpleNamespace(group_id=1, debug=False)}):
    from commands import ai


class TestReplyAI(unittest.TestCase):
    def send(self, text, reply=None):
        message = SimpleNamespace(
            text=text, reply_to_message=reply, message_id=42, chat_id=1,
            from_user=SimpleNamespace(id=2),
        )
        bot = Mock()
        bot.getChatMember.return_value.status = "member"
        with patch.object(ai, "ai_client") as client, patch.object(ai, "try_msg") as send:
            ai.reply_ai(SimpleNamespace(message=message), SimpleNamespace(bot=bot))
        return client, send

    def test_empty_prompt_replies_locally(self):
        for text, reply in [
            ("/gpt", None),
            ("/ai   ", None),
            ("/gpt(m=gpt)", None),
            ("/gpt", SimpleNamespace(text=None, caption=None)),
            ("/ai", SimpleNamespace(text="   ")),
        ]:
            with self.subTest(text=text, reply=reply):
                client, send = self.send(text, reply)
                client.assert_not_called()
                send.assert_called_once()
                self.assertEqual(send.call_args.kwargs["reply_to_message_id"], 42)
                self.assertTrue(send.call_args.kwargs["text"])

    def test_caption_can_supply_the_prompt(self):
        reply = SimpleNamespace(text=None, caption="Una pregunta")
        for text in ("/gpt", "/ai   "):
            with self.subTest(text=text):
                client, _ = self.send(text, reply)
                conversation = client.return_value.generate.call_args.args[0]
                self.assertEqual(conversation[0].content, reply.caption)

    def test_explicit_prompt_keeps_the_reply_as_context(self):
        reply = SimpleNamespace(text="Un mensaje")
        client, _ = self.send("/ai Resume esto", reply)
        call = client.return_value.generate.call_args
        self.assertEqual(call.args[0][0].content, "Resume esto")
        self.assertIn(reply.text, call.kwargs["system"])

"""Multi-turn conversation history."""
from __future__ import annotations
from .bedrock_client import BedrockChat
from .errors import ChatError


class Conversation:
    def __init__(self, chat: BedrockChat):
        self.chat = chat
        self.messages: list = []

    def _trimmed(self) -> list:
        limit = self.chat.config.max_history_messages
        msgs = self.messages[-limit:]
        # Converse requires the first message to be from the user.
        while msgs and msgs[0]["role"] != "user":
            msgs = msgs[1:]
        return msgs

    def send(self, text: str) -> str:
        text = text.strip()
        if not text:
            raise ChatError("Please enter a message.")
        self.messages.append({"role": "user", "content": [{"text": text}]})
        try:
            reply = self.chat.converse(self._trimmed())
        except ChatError:
            self.messages.pop()  # keep history consistent so the user can retry
            raise
        if not reply:
            self.messages.pop()
            raise ChatError("The model returned an empty response. Please try again.")
        self.messages.append({"role": "assistant", "content": [{"text": reply}]})
        return reply

    def reset(self) -> None:
        self.messages.clear()

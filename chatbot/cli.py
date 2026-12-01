"""Command-line chat interface."""
from __future__ import annotations
from .bedrock_client import BedrockChat
from .config import load_config
from .conversation import Conversation
from .errors import ChatError


def run(model: str | None = None) -> None:
    chat = BedrockChat(load_config(model))
    convo = Conversation(chat)
    print(f"Bedrock chatbot ({chat.config.region}, {chat.config.model_id}). "
          "Commands: /reset  /quit")
    while True:
        try:
            text = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if text in ("/quit", "/exit"):
            break
        if text == "/reset":
            convo.reset()
            print("(conversation cleared)")
            continue
        if not text:
            continue
        try:
            reply = convo.send(text)
            note = "" if chat.active_model == chat.config.model_id else f" [fallback: {chat.active_model}]"
            print(f"bot{note}> {reply}")
        except ChatError as e:
            print(f"[error] {e}")

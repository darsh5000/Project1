"""Thin wrapper around the Bedrock Converse API (model-agnostic)."""
from __future__ import annotations
import boto3
from botocore.config import Config

from .config import ChatConfig
from .errors import ChatError, translate


class BedrockChat:
    def __init__(self, config: ChatConfig):
        self.config = config
        session = boto3.Session(profile_name=config.profile, region_name=config.region)
        # Adaptive retry handles transient throttling before we surface an error.
        self.client = session.client(
            "bedrock-runtime",
            config=Config(retries={"max_attempts": 5, "mode": "adaptive"},
                          read_timeout=120, connect_timeout=10),
        )
        self.active_model = config.model_id

    def converse(self, messages: list) -> str:
        """Send the full message history; return assistant text.

        Falls back to configured fallback models if the primary is unavailable.
        """
        candidates = [self.config.model_id] + list(self.config.fallback_model_ids)
        last_error: ChatError | None = None
        for model_id in candidates:
            try:
                resp = self.client.converse(
                    modelId=model_id,
                    messages=messages,
                    system=[{"text": self.config.system_prompt}],
                    inferenceConfig={"maxTokens": self.config.max_tokens,
                                     "temperature": self.config.temperature},
                )
                self.active_model = model_id
                blocks = resp["output"]["message"]["content"]
                return "".join(b.get("text", "") for b in blocks).strip()
            except Exception as exc:  # noqa: BLE001 - translated below
                last_error = translate(exc, model_id)
                if not last_error.model_unavailable:
                    raise last_error from exc
        raise last_error  # type: ignore[misc]

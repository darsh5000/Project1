"""Configuration and the model registry.

To swap foundation models, either pass --model / set BEDROCK_MODEL_ID, or add an
entry to MODELS. Any model that supports the Bedrock Converse API works, since
Converse uses one request format for all providers.
"""
from __future__ import annotations
import os
from dataclasses import dataclass

REGION = os.environ.get("AWS_REGION", "us-east-2")
PROFILE = os.environ.get("AWS_PROFILE", "project-one-test")

# Friendly name -> Bedrock model / inference profile ID (us. = cross-Region profile).
MODELS = {
    "nova-micro": "us.amazon.nova-micro-v1:0",
    "nova-lite": "us.amazon.nova-lite-v1:0",
    "nova-pro": "us.amazon.nova-pro-v1:0",
}
DEFAULT_MODEL = "nova-lite"
# Tried in order if the primary model is unavailable.
FALLBACK_MODELS = ["nova-micro"]


@dataclass
class ChatConfig:
    model_id: str
    fallback_model_ids: list
    region: str = REGION
    profile: str = PROFILE
    max_tokens: int = 1024          # always set explicitly (quota reservation)
    temperature: float = 0.7
    system_prompt: str = "You are a helpful, concise assistant."
    max_history_messages: int = 40  # older turns are dropped beyond this


def resolve_model(name_or_id: str) -> str:
    """Accept a friendly name from MODELS or a raw model/inference-profile ID."""
    return MODELS.get(name_or_id, name_or_id)


def load_config(model: str | None = None) -> ChatConfig:
    chosen = model or os.environ.get("BEDROCK_MODEL_ID") or DEFAULT_MODEL
    primary = resolve_model(chosen)
    fallbacks = [m for m in (resolve_model(f) for f in FALLBACK_MODELS) if m != primary]
    return ChatConfig(model_id=primary, fallback_model_ids=fallbacks)

"""Translate Bedrock/botocore failures into friendly, typed errors."""
from __future__ import annotations
from botocore.exceptions import (BotoCoreError, ClientError, NoCredentialsError,
                                 EndpointConnectionError)


class ChatError(Exception):
    """Error safe to show to the user."""

    def __init__(self, message: str, retryable: bool = False, model_unavailable: bool = False):
        super().__init__(message)
        self.retryable = retryable
        self.model_unavailable = model_unavailable


def translate(exc: Exception, model_id: str) -> ChatError:
    if isinstance(exc, ClientError):
        code = exc.response.get("Error", {}).get("Code", "")
        detail = exc.response.get("Error", {}).get("Message", "")
        if code == "ThrottlingException":
            return ChatError("Bedrock is throttling requests. Please wait a few seconds and try again.", retryable=True)
        if code in ("ModelTimeoutException", "ServiceUnavailableException", "InternalServerException"):
            return ChatError("Bedrock is temporarily unavailable. Please try again shortly.", retryable=True)
        if code in ("ModelNotReadyException", "ModelErrorException"):
            return ChatError(f"Model {model_id} is not ready: {detail}", retryable=True, model_unavailable=True)
        if code == "ResourceNotFoundException":
            return ChatError(f"Model {model_id} was not found in this Region: {detail}", model_unavailable=True)
        if code == "AccessDeniedException":
            return ChatError(f"Access denied for {model_id}. Check bedrock:InvokeModel permission, model "
                             f"access, and that your AWS login has not expired (aws login). {detail}",
                             model_unavailable=True)
        if code == "ValidationException":
            if "model identifier" in detail.lower() or "isn't supported" in detail.lower():
                return ChatError(f"Model {model_id} is invalid or unsupported: {detail}", model_unavailable=True)
            return ChatError(f"Bedrock rejected the request: {detail}")
        if code in ("ExpiredTokenException", "UnrecognizedClientException"):
            return ChatError("AWS credentials are expired or invalid. Run: aws login --profile <profile>")
        return ChatError(f"Bedrock error {code}: {detail}")
    if isinstance(exc, NoCredentialsError):
        return ChatError("No AWS credentials found. Run: aws login --profile <profile>")
    if isinstance(exc, EndpointConnectionError):
        return ChatError("Could not reach Bedrock (network problem). Check your connection.", retryable=True)
    if isinstance(exc, BotoCoreError):
        return ChatError(f"AWS SDK error: {exc}")
    return ChatError(f"Unexpected error: {exc}")

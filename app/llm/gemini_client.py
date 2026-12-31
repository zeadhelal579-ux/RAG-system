"""Adapt Gemini calls, schemas, function replies, deadlines and transient failures."""

from contextlib import ExitStack
from math import isfinite, sqrt
from time import monotonic

import httpx2
from google import genai
from google.genai import errors, types
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_random_exponential

from app.core.config import Settings
from app.llm.client import (
    EMBEDDING_DIMENSIONS,
    ChatPrompt,
    EmbeddingTask,
    ExtractPrompt,
    FunctionCall,
    LlmUnavailable,
    ModelTurn,
    Usage,
)

RETRYABLE = {429, 500, 502, 503, 504}


class GeminiClient:
    def __init__(self, settings: Settings, *, http_options: types.HttpOptions | None = None):
        self.key = settings.gemini_api_key.get_secret_value()
        self.models = tuple(
            dict.fromkeys(filter(None, (settings.gemini_model, settings.gemini_model_fallback)))
        )
        self.timeout = settings.llm_timeout_seconds
        self.retries = settings.llm_max_retries
        self.embedding_model = settings.gemini_embedding_model
        self.resources = ExitStack()
        self.client = (
            self.resources.enter_context(genai.Client(api_key=self.key, http_options=http_options))
            if self.key
            else None
        )

    def close(self) -> None:
        self.resources.close()

    def chat(self, prompt: ChatPrompt) -> ModelTurn:
        contents = [
            types.Content(
                role="model" if role == "assistant" else "user", parts=[types.Part(text=text)]
            )
            for role, text in prompt.history
        ]
        for exchange in prompt.exchanges:
            contents.append(exchange.turn.native_content)
            parts = []
            for call, reply in zip(exchange.turn.calls, exchange.replies, strict=True):
                part = types.Part.from_function_response(name=call.name, response=reply)
                if call.id:
                    part.function_response.id = call.id
                parts.append(part)
            contents.append(types.Content(role="user", parts=parts))
        config = types.GenerateContentConfig(
            system_instruction=prompt.system,
            temperature=0,
            max_output_tokens=1024,
            automatic_continuation=False,
            tools=[types.Tool(function_declarations=prompt.declarations)]
            if prompt.declarations
            else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        return self._generate(contents, config, prompt.deadline)

    def extract(self, prompt: ExtractPrompt) -> ModelTurn:
        config = types.GenerateContentConfig(
            system_instruction=prompt.system,
            temperature=0,
            max_output_tokens=8192,
            response_mime_type="application/json",
            response_json_schema=prompt.schema,
            automatic_continuation=False,
        )
        contents = [
            types.Content(
                role="user",
                parts=[
                    types.Part(text=prompt.instruction),
                    types.Part.from_bytes(data=prompt.data, mime_type=prompt.mime_type),
                ],
            )
        ]
        return self._generate(contents, config)

    def embed(
        self, texts: list[str], task: EmbeddingTask, *, deadline: float | None = None
    ) -> list[list[float]]:
        if not self.client or not self.embedding_model:
            raise LlmUnavailable(unconfigured=True)
        config = types.EmbedContentConfig(
            task_type=task,
            output_dimensionality=EMBEDDING_DIMENSIONS,
            http_options=self._http_options(deadline),
        )
        try:
            reply = self.client.models.embed_content(
                model=self.embedding_model, contents=texts, config=config
            )
        except errors.APIError as exc:
            raise LlmUnavailable(rate_limited=exc.code == 429) from exc
        except (httpx2.TransportError, OSError) as exc:
            raise LlmUnavailable() from exc
        vectors = [normalize_vector(item.values or []) for item in reply.embeddings or []]
        if len(vectors) != len(texts):
            raise LlmUnavailable()
        return vectors

    def _generate(self, contents, config, deadline: float | None = None) -> ModelTurn:
        if not self.client:
            raise LlmUnavailable(unconfigured=True)
        last_error = LlmUnavailable()
        for model in self.models:
            attempts = Retrying(
                stop=stop_after_attempt(self.retries + 1),
                retry=retry_if_exception_type(RetryableModelError),
                wait=wait_random_exponential(multiplier=0.5, max=3),
                reraise=True,
            )
            try:
                return attempts(self._call, model, contents, config, deadline)
            except LlmUnavailable as exc:
                last_error = exc
        raise last_error

    def _call(self, model: str, contents, config, deadline: float | None) -> ModelTurn:
        config = config.model_copy(update={"http_options": self._http_options(deadline)})
        try:
            reply = self.client.models.generate_content(
                model=model, contents=contents, config=config
            )
        except errors.APIError as exc:
            failure = RetryableModelError if exc.code in RETRYABLE else LlmUnavailable
            raise failure(rate_limited=exc.code == 429) from exc
        except (httpx2.TransportError, OSError) as exc:
            raise RetryableModelError() from exc
        usage = reply.usage_metadata
        content = reply.candidates[0].content if reply.candidates else None
        parts = content.parts if content and content.parts else []
        calls = tuple(
            FunctionCall(
                part.function_call.name or "",
                dict(part.function_call.args or {}),
                part.function_call.id,
            )
            for part in parts
            if part.function_call
        )
        text = "".join(part.text or "" for part in parts if not part.thought)
        return ModelTurn(
            calls,
            text,
            content,
            Usage(
                reply.model_version or model,
                (usage.prompt_token_count or 0) if usage else 0,
                (usage.candidates_token_count or 0) if usage else 0,
            ),
        )

    def _http_options(self, deadline: float | None) -> types.HttpOptions:
        seconds = self.timeout if deadline is None else min(self.timeout, deadline - monotonic())
        if seconds <= 0:
            raise LlmUnavailable()
        return types.HttpOptions(
            timeout=max(1, int(seconds * 1000)),
            retry_options=types.HttpRetryOptions(attempts=1),
        )


class RetryableModelError(LlmUnavailable):
    pass


def normalize_vector(values: list[float]) -> list[float]:
    if len(values) != EMBEDDING_DIMENSIONS or not all(map(isfinite, values)):
        raise LlmUnavailable()
    length = sqrt(sum(value * value for value in values))
    if not length or not isfinite(length):
        raise LlmUnavailable()
    return [value / length for value in values]

import logging
from typing import Iterable

from google import genai
from google.genai import types

from app.core.config import settings

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-2.5-flash"  # used only when LLM_MODEL is empty
MAX_HISTORY_MESSAGES = 20

SYSTEM_PROMPT = (
    "You are a helpful assistant for the Universal AI Knowledge & Intelligence Platform. "
    "Answer clearly and concisely."
)


class AIResponseError(Exception):
    """Safe-to-surface error; never contains secrets or raw provider output."""

    def __init__(self, message: str, status_code: int = 503):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        if settings.llm_provider != "gemini" or settings.google_api_key is None:
            raise AIResponseError("AI provider is not configured.", 503)
        _client = genai.Client(
            api_key=settings.google_api_key.get_secret_value(),
            http_options=types.HttpOptions(timeout=settings.llm_timeout_seconds * 1000),  # ms
        )
    return _client


def _to_contents(history: Iterable[tuple[str, str]], user_message: str) -> list[types.Content]:
    """history: (role, text) pairs, oldest first, excluding the new user message."""
    contents: list[types.Content] = []
    for role, text in list(history)[-MAX_HISTORY_MESSAGES:]:
        if not text:
            continue
        g_role = "model" if role == "assistant" else "user"
        if not contents and g_role == "model":
            continue  # context should start with a user turn
        contents.append(types.Content(role=g_role, parts=[types.Part.from_text(text=text)]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))
    return contents


def generate_reply(history: Iterable[tuple[str, str]], user_message: str) -> str:
    try:
        response = _get_client().models.generate_content(
            model=settings.llm_model or DEFAULT_MODEL,
            contents=_to_contents(history, user_message),
            config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
        )
    except AIResponseError:
        raise
    except Exception as exc:
        logger.error("Gemini request failed: %s", type(exc).__name__)  # type only, no details
        name = type(exc).__name__.lower()
        if "timeout" in name or "deadline" in name:
            raise AIResponseError("The AI service timed out. Please try again.", 504)
        raise AIResponseError("The AI service is temporarily unavailable.", 503)

    text = (getattr(response, "text", None) or "").strip()
    if not text:
        logger.warning("Gemini returned an empty or blocked response")
        raise AIResponseError("The AI returned no response. Please rephrase and try again.", 502)
    return text

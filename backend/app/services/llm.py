"""Configurable LLM factory with retry and optional fallback provider support."""

import logging
from typing import Any, Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.runnables import Runnable

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

DEFAULT_MODELS: dict[str, str] = {
    "gemini": "gemini-3.5-flash-lite",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-sonnet-latest",
}


def _build_chat_model(
    provider: str,
    model_name: str,
    settings: Settings,
    temperature: float = 0.0,
) -> BaseChatModel:
    """Instantiate a LangChain chat model for the selected provider."""
    clean_provider = provider.strip().lower()
    resolved_model = model_name.strip() or DEFAULT_MODELS.get(clean_provider, "")

    if clean_provider == "gemini":
        if not settings.google_api_key.strip():
            raise ValueError("GOOGLE_API_KEY is required when LLM_PROVIDER=gemini.")
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=resolved_model,
            google_api_key=settings.google_api_key,
            temperature=temperature,
            max_retries=2,
        )

    if clean_provider == "openai":
        if not settings.openai_api_key.strip():
            raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai.")
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=resolved_model,
            api_key=settings.openai_api_key,
            temperature=temperature,
            max_retries=2,
            timeout=45.0,
        )

    if clean_provider == "anthropic":
        if not settings.anthropic_api_key.strip():
            raise ValueError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic.")
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=resolved_model,
            api_key=settings.anthropic_api_key,
            temperature=temperature,
            max_retries=2,
            timeout=45.0,
        )

    raise ValueError(f"Unsupported LLM provider '{provider}'. Use gemini, openai, or anthropic.")


def get_llm(temperature: float = 0.0, settings: Optional[Settings] = None) -> BaseChatModel:
    """Return the configured primary chat model."""
    cfg = settings or get_settings()
    return _build_chat_model(
        provider=cfg.llm_provider,
        model_name=cfg.llm_model,
        settings=cfg,
        temperature=temperature,
    )


def get_structured_llm(
    schema: type[Any],
    temperature: float = 0.0,
    settings: Optional[Settings] = None,
) -> Runnable[Any, Any]:
    """Return a structured-output runnable wrapped with bounded retries and optional fallback model."""
    cfg = settings or get_settings()
    primary = get_llm(temperature=temperature, settings=cfg)
    structured_primary = primary.with_structured_output(schema).with_retry(stop_after_attempt=2)

    fb_provider = cfg.llm_fallback_provider.strip().lower()
    if fb_provider and cfg.has_llm_credentials(fb_provider):
        try:
            fallback_model = _build_chat_model(
                provider=fb_provider,
                model_name=cfg.llm_fallback_model,
                settings=cfg,
                temperature=temperature,
            )
            structured_fallback = fallback_model.with_structured_output(schema).with_retry(
                stop_after_attempt=2
            )
            return structured_primary.with_fallbacks([structured_fallback])
        except Exception as exc:
            logger.warning("Failed to configure fallback LLM (%s): %s", fb_provider, exc)

    return structured_primary

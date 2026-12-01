"""Capa de generación LLM, proveedores, caché y verificación de citas de FinRAG."""

from finrag.generation.config import GenerationSettings, SchemaMode
from finrag.generation.errors import ErrorKind, ProviderError
from finrag.generation.providers import (
    GROQ_BASE_URL,
    OPENROUTER_BASE_URL,
    ChainResult,
    FallbackChain,
    GeminiProvider,
    LLMCacheProtocol,
    LLMProvider,
    OpenAICompatibleProvider,
    ProviderReply,
    build_provider_chain,
)

__all__ = [
    "GROQ_BASE_URL",
    "OPENROUTER_BASE_URL",
    "ChainResult",
    "ErrorKind",
    "FallbackChain",
    "GeminiProvider",
    "GenerationSettings",
    "LLMCacheProtocol",
    "LLMProvider",
    "OpenAICompatibleProvider",
    "ProviderError",
    "ProviderReply",
    "SchemaMode",
    "build_provider_chain",
]

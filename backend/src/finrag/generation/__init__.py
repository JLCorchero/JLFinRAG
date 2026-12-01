"""Capa de generación LLM, proveedores, caché y verificación de citas de FinRAG."""

from finrag.generation.cache import LLMCache
from finrag.generation.config import GenerationSettings, SchemaMode
from finrag.generation.engine import ChainProtocol, FinRAGEngine, RetrieverProtocol
from finrag.generation.errors import ErrorKind, ProviderError
from finrag.generation.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_messages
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
from finrag.generation.verifier import VerificationOutcome, verify

__all__ = [
    "GROQ_BASE_URL",
    "OPENROUTER_BASE_URL",
    "PROMPT_VERSION",
    "SYSTEM_PROMPT",
    "ChainProtocol",
    "ChainResult",
    "ErrorKind",
    "FallbackChain",
    "FinRAGEngine",
    "GeminiProvider",
    "GenerationSettings",
    "LLMCache",
    "LLMCacheProtocol",
    "LLMProvider",
    "OpenAICompatibleProvider",
    "ProviderError",
    "ProviderReply",
    "RetrieverProtocol",
    "SchemaMode",
    "VerificationOutcome",
    "build_messages",
    "build_provider_chain",
    "verify",
]

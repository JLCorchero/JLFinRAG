"""Contratos de generación: JSON estricto del LLM y respuesta pública de la API.

Dos modelos a propósito:
* ``LLMStructuredAnswer`` es la *única* forma que puede emitir el LLM (Structured Outputs).
* ``FinRAGResponse`` es lo que devuelve la API, tras ejecutar el verificador determinista.
"""

from __future__ import annotations

import copy
import re
from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from finrag.contracts.legal import NonEmptyStr, OptionalStr
from finrag.contracts.retrieval import CitationId, RetrievalTrace

_INLINE_CITATION_RE = re.compile(r"\[\s*([Cc](?:\s*\d)+)\s*\]")
_UNSUPPORTED_LLM_SCHEMA_KEYWORDS = frozenset(
    {
        "pattern",
        "minLength",
        "maxLength",
        "minItems",
        "maxItems",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "format",
    }
)

ABSTENTION_MESSAGE = (
    "No lo sé: no he encontrado respaldo suficiente en el corpus normativo para responder "
    "con garantías."
)


class AnswerStatus(StrEnum):
    ANSWERED = "answered"
    ABSTAINED = "abstained"


class AbstentionReason(StrEnum):
    LOW_RETRIEVAL_SCORE = "low_retrieval_score"  # capa 1 (pre-LLM, gate tau)
    CITATION_VERIFICATION_FAILED = "citation_verification_failed"  # capa 2 (post-LLM)
    LLM_DECLINED = "llm_declined"  # el propio LLM devolvió status=abstained
    PROVIDER_ERROR = "provider_error"  # fallaron todos los proveedores / JSON inválido


class LLMClaim(BaseModel):
    """Afirmación cruda emitida por el LLM (admite marcas ``[C#]`` y citas duplicadas)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: NonEmptyStr
    citation_ids: list[CitationId] = Field(min_length=1)


class Claim(BaseModel):
    """Afirmación atómica verificada; debe estar respaldada por >=1 fragmento recuperado."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: NonEmptyStr
    citation_ids: list[CitationId] = Field(min_length=1)

    @field_validator("text")
    @classmethod
    def _reject_inline_citations(cls, value: str) -> str:
        if _INLINE_CITATION_RE.search(value):
            raise ValueError("el texto de Claim verificado no puede contener marcas [C#]")
        return value

    @field_validator("citation_ids")
    @classmethod
    def _reject_duplicate_citation_ids(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("citation_ids no puede contener duplicados")
        return value


def _normalize_inline_citation_id(raw_id: str) -> str:
    """Normaliza un identificador capturado de marca inline a ASCII en mayúsculas."""
    compact = re.sub(r"\s+", "", raw_id).upper()
    return "".join(str(int(ch)) if ch.isdecimal() else ch for ch in compact)


def normalize_claim(raw: LLMClaim) -> Claim:
    """Convierte un ``LLMClaim`` en ``Claim`` limpiando marcas ``[C#]`` y duplicados.

    Elimina del texto las marcas ``[C#]`` declaradas en ``raw.citation_ids`` y los
    espacios sobrantes previos a puntuación, y deduplica ``citation_ids`` manteniendo
    el orden. Normaliza las marcas capturadas (mayúscula, sin espacios y dígitos a
    ASCII) antes de compararlas con ``raw.citation_ids``; si el texto incluye una
    marca cuyo identificador normalizado no está en ``raw.citation_ids``, lanza
    ``ValueError`` para que el verificador de Fase 3 lo degrade a
    ``citation_verification_failed``.
    """
    declared = set(raw.citation_ids)
    found_ids = [
        _normalize_inline_citation_id(cid) for cid in _INLINE_CITATION_RE.findall(raw.text)
    ]
    undeclared = [cid for cid in found_ids if cid not in declared]
    if undeclared:
        raise ValueError(
            "el texto contiene marcas de cita no declaradas en citation_ids: "
            f"{sorted(set(undeclared))}"
        )

    cleaned = _INLINE_CITATION_RE.sub("", raw.text)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r" ([.,;:!?)\]])", r"\1", cleaned)
    cleaned = cleaned.strip()
    if not cleaned:
        raise ValueError("el texto de la afirmación queda vacío tras eliminar las marcas de cita")

    deduped_ids = list(dict.fromkeys(raw.citation_ids))
    return Claim(text=cleaned, citation_ids=deduped_ids)


def render_answer(claims: list[Claim]) -> str:
    """Construye de forma determinista el texto de respuesta a partir de las afirmaciones."""
    return "\n".join(
        f"{claim.text} " + "".join(f"[{cid}]" for cid in claim.citation_ids) for claim in claims
    )


def _inline_schema_node(
    node: Any,
    defs: dict[str, Any],
    resolving: frozenset[str],
    *,
    strip_validation_keywords: bool = False,
) -> Any:
    """Resuelve referencias ``$ref`` y normaliza restricciones de objeto recursivamente."""
    if isinstance(node, list):
        return [
            _inline_schema_node(
                item,
                defs,
                resolving,
                strip_validation_keywords=strip_validation_keywords,
            )
            for item in node
        ]
    if not isinstance(node, dict):
        return node

    if "$ref" in node:
        ref = node["$ref"]
        ref_name = ref.removeprefix("#/$defs/")
        if ref_name in resolving:
            raise ValueError(f"Referencia circular en JSON Schema para '{ref_name}'")
        target = copy.deepcopy(defs[ref_name])
        siblings = {k: v for k, v in node.items() if k != "$ref"}
        merged = {**target, **siblings}
        return _inline_schema_node(
            merged,
            defs,
            resolving | {ref_name},
            strip_validation_keywords=strip_validation_keywords,
        )

    resolved: dict[str, Any] = {}
    for key, value in node.items():
        if strip_validation_keywords and key in _UNSUPPORTED_LLM_SCHEMA_KEYWORDS:
            continue
        if key == "properties" and isinstance(value, dict):
            resolved[key] = {
                prop_name: _inline_schema_node(
                    prop_schema,
                    defs,
                    resolving,
                    strip_validation_keywords=strip_validation_keywords,
                )
                for prop_name, prop_schema in value.items()
            }
        else:
            resolved[key] = _inline_schema_node(
                value,
                defs,
                resolving,
                strip_validation_keywords=strip_validation_keywords,
            )
    if resolved.get("type") == "object":
        if "properties" in resolved:
            resolved["additionalProperties"] = False
            resolved["required"] = list(resolved["properties"].keys())
        else:
            resolved.setdefault("additionalProperties", False)
            resolved.setdefault("required", [])
    return resolved


def strict_json_schema(
    model: type[BaseModel],
    *,
    strip_validation_keywords: bool = False,
) -> dict[str, Any]:
    """Genera un JSON Schema aplanado (sin ``$defs``/``$ref``) y estricto para LLMs.

    Cuando ``strip_validation_keywords=True``, elimina en todo el árbol palabras clave
    de validación (``pattern``, ``minLength``, ``maxLength``, ``minItems``, ``maxItems``,
    ``minimum``, ``maximum``, ``exclusiveMinimum``, ``exclusiveMaximum`` y ``format``)
    que proveedores de Structured Outputs como Google AI Studio o Groq rechazan o no
    soportan; la validación completa de esas restricciones la realiza Pydantic al recibir
    la respuesta del modelo.
    """
    raw_schema = copy.deepcopy(model.model_json_schema())
    defs = raw_schema.pop("$defs", {})
    flattened: dict[str, Any] = _inline_schema_node(
        raw_schema,
        defs,
        frozenset(),
        strip_validation_keywords=strip_validation_keywords,
    )
    return flattened


class LLMStructuredAnswer(BaseModel):
    """Esquema JSON impuesto al LLM (``temperature=0``), sin campo ``answer``.

    Solo solicita ``status`` y ``claims`` (``list[LLMClaim]`` obligatorio; vacío en
    ``abstained``). El campo ``answer`` vive únicamente en ``FinRAGResponse`` (derivado
    de forma determinista con ``render_answer`` o ``ABSTENTION_MESSAGE``), lo que ahorra
    tokens de salida y cuota gratuita; desviación de ``AGENTS.md §1.4`` aprobada por el
    usuario y recogida en ``ADR-003``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: AnswerStatus
    claims: list[LLMClaim]

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.status is AnswerStatus.ANSWERED and not self.claims:
            raise ValueError("una respuesta contestada necesita al menos una afirmación")
        if self.status is AnswerStatus.ABSTAINED and self.claims:
            raise ValueError("una abstención no puede incluir afirmaciones")
        return self


class Citation(BaseModel):
    """Cita resuelta que se envía a la UI (Inspector de Evidencia)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    citation_id: CitationId
    chunk_id: NonEmptyStr
    label: NonEmptyStr = Field(description="p. ej. 'DORA · Art. 19.4'")
    text: NonEmptyStr = Field(description="Texto literal del fragmento.")
    url_oficial: HttpUrl


class VerificationResult(BaseModel):
    """Salida del verificador determinista post-LLM."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    passed: bool
    unknown_citation_ids: list[str] = Field(default_factory=list)
    unsupported_claims: list[int] = Field(
        default_factory=list, description="Índices de afirmaciones sin cita válida."
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        has_errors = bool(self.unknown_citation_ids or self.unsupported_claims)
        if self.passed == has_errors:
            raise ValueError("passed debe ser True si y solo si no hay errores de verificación")
        return self


class ProviderOutcome(StrEnum):
    """Resultado estructurado de un intento contra un proveedor LLM (sin texto libre)."""

    OK = "ok"
    CACHE_HIT = "cache_hit"
    INVALID_JSON = "invalid_json"
    RETRYABLE_ERROR = "retryable_error"
    NON_RETRYABLE_ERROR = "non_retryable_error"
    TIMEOUT = "timeout"
    SKIPPED_NO_KEY = "skipped_no_key"


class ProviderAttempt(BaseModel):
    """Registro de un intento individual dentro de la cadena de proveedores LLM."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: NonEmptyStr
    model: NonEmptyStr
    outcome: ProviderOutcome
    latency_ms: float = Field(ge=0, allow_inf_nan=False)
    http_status: int | None = Field(default=None, ge=100, le=599)


class GenerationTrace(BaseModel):
    """Traza de generación LLM y verificación de citas (sin secretos ni texto libre)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    llm_ms: float = Field(ge=0, allow_inf_nan=False)
    verify_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    attempts: list[ProviderAttempt] = Field(default_factory=list)
    prompt_version: NonEmptyStr


class FinRAGResponse(BaseModel):
    """Respuesta pública de ``POST /api/query``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    request_id: NonEmptyStr
    query: NonEmptyStr
    status: AnswerStatus
    answer: NonEmptyStr
    claims: list[Claim] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    abstention_reason: AbstentionReason | None = None
    retrieval_trace: RetrievalTrace
    verification: VerificationResult | None = Field(
        default=None, description="None si nunca se llamó al LLM (abstención de capa 1)."
    )
    generation: GenerationTrace | None = Field(
        default=None, description="None si nunca se llamó al LLM (abstención de capa 1)."
    )
    llm_provider: OptionalStr = None
    llm_model: OptionalStr = None
    latency_ms: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _check_invariants(self) -> Self:
        if self.query != self.retrieval_trace.query:
            raise ValueError("query debe coincidir exactamente con retrieval_trace.query")

        if self.status is AnswerStatus.ANSWERED:
            if self.abstention_reason is not None:
                raise ValueError("una respuesta contestada no puede tener abstention_reason")
            if not self.claims:
                raise ValueError("una respuesta contestada necesita al menos una afirmación")
            if self.verification is None or not self.verification.passed:
                raise ValueError("una respuesta contestada requiere verificación superada")
            if not self.retrieval_trace.gate_passed:
                raise ValueError("no se puede contestar si el gate de recuperación no se superó")
            if self.llm_provider is None or self.llm_model is None:
                raise ValueError("una respuesta contestada requiere llm_provider y llm_model")
            if self.generation is None:
                raise ValueError("una respuesta contestada requiere generation")
            if self.generation.verify_ms is None:
                raise ValueError("una respuesta contestada requiere generation.verify_ms")

            citation_ids = [c.citation_id for c in self.citations]
            if len(citation_ids) != len(set(citation_ids)):
                raise ValueError("los citation_id en citations deben ser únicos")

            cited = {cid for claim in self.claims for cid in claim.citation_ids}
            resolved = set(citation_ids)
            retrieved_map = self.retrieval_trace.by_citation_id()
            retrieved = set(retrieved_map)
            if not cited <= resolved:
                raise ValueError(f"citation_ids sin resolver: {sorted(cited - resolved)}")
            if not resolved <= retrieved:
                missing = sorted(resolved - retrieved)
                raise ValueError(f"citas que no están entre los fragmentos recuperados: {missing}")

            for citation in self.citations:
                chunk = retrieved_map[citation.citation_id].chunk
                if (
                    citation.chunk_id != chunk.chunk_id
                    or citation.text != chunk.text
                    or citation.url_oficial != chunk.url_oficial
                    or citation.label != chunk.citation_label
                ):
                    raise ValueError(
                        f"la cita '{citation.citation_id}' no coincide con el fragmento recuperado"
                    )

            if self.answer != render_answer(self.claims):
                raise ValueError("answer debe coincidir exactamente con render_answer(claims)")
        else:
            if self.abstention_reason is None:
                raise ValueError("una abstención necesita abstention_reason")
            if self.claims or self.citations:
                raise ValueError("una abstención no puede llevar afirmaciones ni citas")
            if self.answer != ABSTENTION_MESSAGE:
                raise ValueError("una abstención debe usar ABSTENTION_MESSAGE como answer")

            if self.abstention_reason is AbstentionReason.LOW_RETRIEVAL_SCORE:
                if self.retrieval_trace.gate_passed:
                    raise ValueError(
                        "la abstención de capa 1 requiere retrieval_trace.gate_passed=False"
                    )
                if self.verification is not None:
                    raise ValueError("la abstención de capa 1 no llama al LLM (verification=None)")
                if self.llm_provider is not None or self.llm_model is not None:
                    raise ValueError(
                        "la abstención de capa 1 no debe informar llm_provider ni llm_model"
                    )
                if self.generation is not None:
                    raise ValueError("la abstención de capa 1 no llama al LLM (generation=None)")
            else:
                if not self.retrieval_trace.gate_passed:
                    raise ValueError(
                        "las abstenciones posteriores al gate requieren gate_passed=True"
                    )
                if self.generation is None:
                    raise ValueError(f"{self.abstention_reason.value} requiere generation")
                if self.abstention_reason in (
                    AbstentionReason.LLM_DECLINED,
                    AbstentionReason.PROVIDER_ERROR,
                ):
                    if self.verification is not None:
                        raise ValueError(
                            f"{self.abstention_reason.value} requiere verification=None"
                        )
                    if self.generation.verify_ms is not None:
                        raise ValueError(
                            f"{self.abstention_reason.value} requiere generation.verify_ms=None"
                        )
                    if self.abstention_reason is AbstentionReason.PROVIDER_ERROR:
                        if self.llm_provider is not None or self.llm_model is not None:
                            raise ValueError(
                                "provider_error no debe informar llm_provider ni llm_model"
                            )
                    elif self.llm_provider is None or self.llm_model is None:
                        raise ValueError(
                            f"{self.abstention_reason.value} requiere llm_provider y llm_model"
                        )
                elif self.abstention_reason is AbstentionReason.CITATION_VERIFICATION_FAILED:
                    if self.verification is None or self.verification.passed:
                        raise ValueError(
                            "citation_verification_failed requiere una verificación fallida"
                        )
                    if self.generation.verify_ms is None:
                        raise ValueError(
                            "citation_verification_failed requiere generation.verify_ms"
                        )
                    if self.llm_provider is None or self.llm_model is None:
                        raise ValueError(
                            f"{self.abstention_reason.value} requiere llm_provider y llm_model"
                        )
        return self

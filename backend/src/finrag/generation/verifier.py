"""Verificador determinista de citas post-LLM (ADR-003 §3, D4)."""

from __future__ import annotations

from dataclasses import dataclass

from finrag.contracts.generation import (
    AnswerStatus,
    Citation,
    Claim,
    LLMStructuredAnswer,
    VerificationResult,
    normalize_claim,
)
from finrag.contracts.retrieval import LegalChunk, RetrievalTrace


@dataclass(frozen=True, slots=True)
class VerificationOutcome:
    """Resultado de la verificación determinista de citas.

    Si ``result.passed`` es ``False`` (abstención total, D4), ``claims`` y
    ``citations`` se devuelven vacíos y los diagnósticos quedan en ``result``.
    """

    claims: list[Claim]
    citations: list[Citation]
    result: VerificationResult


def _build_verified_citation(citation_id: str, chunk: LegalChunk) -> Citation:
    """Construye una ``Citation`` desde ``LegalChunk`` y comprueba coincidencia exacta."""
    citation = Citation(
        citation_id=citation_id,
        chunk_id=chunk.chunk_id,
        label=chunk.citation_label,
        text=chunk.text,
        url_oficial=chunk.url_oficial,
    )
    if (
        citation.chunk_id != chunk.chunk_id
        or citation.text != chunk.text
        or citation.url_oficial != chunk.url_oficial
        or citation.label != chunk.citation_label
    ):
        raise ValueError(f"la cita '{citation_id}' no coincide con el fragmento recuperado")
    return citation


def verify(answer: LLMStructuredAnswer, trace: RetrievalTrace) -> VerificationOutcome:
    """Verifica de forma pura y determinista las citas de ``LLMStructuredAnswer``.

    Aplica en orden las comprobaciones 2-5 de ADR-003 §3 sobre ``answer.claims``
    frente a ``trace.final`` (``trace.by_citation_id()``):
    2. ``normalize_claim`` sobre cada afirmación (rechaza marcas ``[C#]`` no listadas
       y texto vacío tras limpiar).
    3. Todo ``citation_id`` declarado existe en ``trace.final``.
    4. Ninguna afirmación queda sin citas válidas.
    5. Las ``Citation`` resueltas se construyen exclusivamente desde el chunk
       recuperado y coinciden exactamente con él.

    Por D4 (abstención total), si falla cualquier afirmación se devuelven
    ``claims=[]``, ``citations=[]`` y ``result.passed=False``. Nunca debe llamarse
    con ``answer.status == AnswerStatus.ABSTAINED`` (lanza ``ValueError``).
    """
    if answer.status is AnswerStatus.ABSTAINED:
        raise ValueError(
            "verify no debe invocarse con status='abstained'; "
            "el motor debe gestionar llm_declined antes."
        )
    if not answer.claims:
        raise ValueError("una respuesta contestada requiere al menos una afirmación")

    final_by_id = trace.by_citation_id()

    normalized_claims: list[Claim] = []
    unknown_ids: list[str] = []
    seen_unknown: set[str] = set()
    unsupported_indices: list[int] = []

    for idx, raw_claim in enumerate(answer.claims):
        claim_failed = False

        # Comprobación 2: normalización, limpieza de marcas declaradas y texto no vacío.
        normalized: Claim | None = None
        try:
            normalized = normalize_claim(raw_claim)
            candidate_cids = normalized.citation_ids
        except ValueError:
            claim_failed = True
            unsupported_indices.append(idx)
            candidate_cids = list(dict.fromkeys(raw_claim.citation_ids))

        # Comprobación 3: existencia en trace.final (candidates fuera de final deben fallar).
        valid_cids = 0
        for cid in candidate_cids:
            if cid not in final_by_id:
                claim_failed = True
                if cid not in seen_unknown:
                    seen_unknown.add(cid)
                    unknown_ids.append(cid)
            else:
                valid_cids += 1

        # Comprobación 4: ninguna afirmación sin citas válidas.
        if valid_cids == 0 and idx not in unsupported_indices:
            claim_failed = True
            unsupported_indices.append(idx)

        if not claim_failed and normalized is not None:
            normalized_claims.append(normalized)

    if unknown_ids or unsupported_indices:
        return VerificationOutcome(
            claims=[],
            citations=[],
            result=VerificationResult(
                passed=False,
                unknown_citation_ids=unknown_ids,
                unsupported_claims=unsupported_indices,
            ),
        )

    # Comprobación 5: resolución de Citation exclusivamente desde trace.final,
    # ordenada por primera aparición entre afirmaciones y sin duplicados.
    citations: list[Citation] = []
    seen_citations: set[str] = set()
    mismatched_claims: list[int] = []
    for idx, claim in enumerate(normalized_claims):
        for cid in claim.citation_ids:
            if cid in seen_citations:
                continue
            seen_citations.add(cid)
            try:
                citations.append(_build_verified_citation(cid, final_by_id[cid].chunk))
            except ValueError:
                if idx not in mismatched_claims:
                    mismatched_claims.append(idx)

    if mismatched_claims:
        return VerificationOutcome(
            claims=[],
            citations=[],
            result=VerificationResult(
                passed=False,
                unknown_citation_ids=[],
                unsupported_claims=mismatched_claims,
            ),
        )

    return VerificationOutcome(
        claims=normalized_claims,
        citations=citations,
        result=VerificationResult(passed=True),
    )

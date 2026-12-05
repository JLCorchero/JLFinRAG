"""Detección de fuga de datos (anti-leakage) y reglas contra sesgo del redactor (D3, T4.1)."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import yaml

from finrag.contracts.eval import EvalCase, EvalCategory
from finrag.contracts.legal import LegalChunk, Norma

# Umbrales fijados de antemano en D3 (docs/phases/FASE_4_PLAN_TICKETS.md)
NGRAM_SIZE = 5
MAX_NGRAM_OVERLAP = 0.10
MAX_SMOKE_E2E_JACCARD = 0.40
MAX_SMOKE_E2E_COSINE = 0.80
MAX_INTERNAL_DUPLICATE_COSINE = 0.85
MIN_NO_NORMA_MENTION_RATIO = 0.40

DEFAULT_SMOKE_QUERIES_PATH = Path("backend/tests/retrieval/smoke_queries.yaml")
DEFAULT_E2E_QUERIES_PATH = Path("backend/tests/generation/e2e_queries.yaml")
DEFAULT_CHUNKS_PATH = Path("data/processed/chunks.jsonl")

# Alias normalizados (sin tildes, minúsculas) por cada Norma del catálogo.
NORMA_ALIASES: dict[Norma, tuple[str, ...]] = {
    Norma.AI_ACT: (
        "ai act",
        "reglamento de ia",
        "reglamento ia",
        "reglamento de inteligencia artificial",
        "ria",
        "2024/1689",
        "32024r1689",
    ),
    Norma.DORA: (
        "dora",
        "2022/2554",
        "32022r2554",
    ),
    Norma.MICA: (
        "mica",
        "2023/1114",
        "32023r1114",
    ),
    Norma.DORA_RTS_ICT_RISK: (
        "rts dora 2024/1774",
        "2024/1774",
        "32024r1774",
    ),
    Norma.DORA_RTS_INCIDENTS: (
        "rts dora 2024/1772",
        "2024/1772",
        "32024r1772",
    ),
    Norma.DORA_RTS_ICT_CONTRACTS: (
        "rts dora 2024/1773",
        "2024/1773",
        "32024r1773",
    ),
    Norma.MICA_RTS_CASP_AUTH: (
        "rts mica 2025/305",
        "2025/305",
        "32025r0305",
    ),
    Norma.BDE_CIRCULAR_2_2016: (
        "circular 2/2016",
        "cbe 2/2016",
        "boe-a-2016-1238",
    ),
    Norma.BDE_CIRCULAR_5_2012: (
        "circular 5/2012",
        "cbe 5/2012",
        "boe-a-2012-9058",
    ),
    Norma.BDE_CIRCULAR_1_2026: (
        "circular 1/2026",
        "cbe 1/2026",
        "boe-a-2026-22720",
    ),
}

_NORMA_ALIAS_PATTERNS: dict[Norma, re.Pattern[str]] = {
    norma: re.compile(
        "|".join(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])" for alias in aliases)
    )
    for norma, aliases in NORMA_ALIASES.items()
}

_AML_KEYWORDS_RE = re.compile(
    r"(?<![a-z0-9])(?:blanqueo(?:\s+de\s+capitales)?|aml|lavado\s+de\s+(?:dinero|activos)|"
    r"financiacion\s+del\s+terrorismo)(?![a-z0-9])"
)
_MICA_CONTEXT_RE = re.compile(
    r"(?<![a-z0-9])(?:mica|criptoactivos?|casp|2023/1114|2025/305)(?![a-z0-9])"
)
_FORBIDDEN_MICA_AML_ARTICLES = frozenset({"MICA:art-62", "MICA_RTS_CASP_AUTH:art-6"})


class SimilarityBackend(Protocol):
    """Interfaz opcional para similitud semántica por embeddings (bge-m3 en contenedor, D10)."""

    def encode(self, texts: Sequence[str]) -> list[tuple[float, ...]]: ...


class BgeM3SimilarityBackend:
    """Implementación perezosa sobre ``BgeM3Embedder`` (no carga modelos al importar)."""

    def __init__(self, device: str = "auto", use_fp16: bool = False, batch_size: int = 8) -> None:
        self._device = device
        self._use_fp16 = use_fp16
        self._batch_size = batch_size
        self._embedder = None

    def _get_embedder(self):
        if self._embedder is None:
            from finrag.retrieval.embedder import BgeM3Embedder  # importación perezosa (D10)

            self._embedder = BgeM3Embedder(
                device=self._device,
                use_fp16=self._use_fp16,
                batch_size=self._batch_size,
            )
        return self._embedder

    def encode(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        if not texts:
            return []
        embedder = self._get_embedder()
        return [embedder.encode_query(text).dense for text in texts]


@dataclass(frozen=True)
class LeakageViolation:
    """Una infracción detectada por las comprobaciones anti-leakage."""

    rule: str
    case_id: str
    detail: str
    score: float | None = None
    threshold: float | None = None
    other_id: str | None = None


@dataclass(frozen=True)
class LeakageReport:
    """Resultado agregado de las comprobaciones D3 sobre un conjunto de casos."""

    passed: bool
    violations: list[LeakageViolation]
    no_norma_mention_ratio: float
    embeddings_checked: bool


def normalize_text(text: str) -> str:
    """Normaliza a minúsculas sin tildes y colapsando espacios."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    without_marks = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", without_marks).strip()


def tokenize(text: str) -> list[str]:
    """Tokeniza texto normalizado en palabras alfanuméricas."""
    return re.findall(r"[a-z0-9]+", normalize_text(text))


def word_ngrams(tokens: Sequence[str], n: int = NGRAM_SIZE) -> set[tuple[str, ...]]:
    """Devuelve el conjunto de n-gramas de palabras."""
    if n < 1:
        raise ValueError("n debe ser >= 1")
    if len(tokens) < n:
        return set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def ngram_overlap(question: str, reference_text: str, n: int = NGRAM_SIZE) -> float:
    """Fracción de n-gramas de ``question`` presentes en ``reference_text`` (contención)."""
    q_ngrams = word_ngrams(tokenize(question), n=n)
    if not q_ngrams:
        return 0.0
    ref_ngrams = word_ngrams(tokenize(reference_text), n=n)
    return len(q_ngrams & ref_ngrams) / len(q_ngrams)


def token_jaccard(text_a: str, text_b: str) -> float:
    """Similitud de Jaccard sobre conjuntos de tokens normalizados."""
    tokens_a = set(tokenize(text_a))
    tokens_b = set(tokenize(text_b))
    union = tokens_a | tokens_b
    if not union:
        return 0.0
    return len(tokens_a & tokens_b) / len(union)


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Similitud coseno entre dos vectores."""
    if len(vec_a) != len(vec_b):
        raise ValueError("los vectores deben tener la misma dimensión")
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def detect_norma_mentions(question: str) -> list[Norma]:
    """Detecta qué normas del catálogo se nombran explícitamente por alias en la pregunta."""
    normalized = normalize_text(question)
    return [norma for norma, pattern in _NORMA_ALIAS_PATTERNS.items() if pattern.search(normalized)]


def mentions_norma(question: str) -> bool:
    """Indica si la pregunta nombra explícitamente alguna norma del catálogo."""
    return bool(detect_norma_mentions(question))


def is_mica_aml_case(case: EvalCase) -> bool:
    """Detecta casos prohibidos sobre blanqueo de capitales en MiCA (D3 / smoke-7)."""
    if any(gid in _FORBIDDEN_MICA_AML_ARTICLES for gid in case.gold_article_ids):
        return True
    normalized = normalize_text(case.question)
    if not _AML_KEYWORDS_RE.search(normalized):
        return False
    mica_normas = {Norma.MICA, Norma.MICA_RTS_CASP_AUTH}
    involves_mica = bool(set(case.normas_involved) & mica_normas) or any(
        gid.startswith(("MICA:", "MICA_RTS_CASP_AUTH:")) for gid in case.gold_article_ids
    )
    return involves_mica or bool(_MICA_CONTEXT_RE.search(normalized))


def load_smoke_queries(path: str | Path = DEFAULT_SMOKE_QUERIES_PATH) -> list[str]:
    """Carga las preguntas de ``smoke_queries.yaml``."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"formato inesperado en {path}: se esperaba una lista")
    return [str(item["query"]) for item in data]


def load_e2e_queries(path: str | Path = DEFAULT_E2E_QUERIES_PATH) -> list[str]:
    """Carga las preguntas de ``e2e_queries.yaml``."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"formato inesperado en {path}: se esperaba una lista")
    return [str(item["query"]) for item in data]


def load_article_texts(chunks_path: str | Path = DEFAULT_CHUNKS_PATH) -> dict[str, str]:
    """Carga ``chunks.jsonl`` y concatena los sub-chunks de cada ``article_id`` en orden."""
    file_path = Path(chunks_path)
    if not file_path.is_file():
        raise FileNotFoundError(f"no existe el fichero de chunks: {file_path}")

    grouped: dict[str, list[tuple[int, str]]] = defaultdict(list)
    with file_path.open("r", encoding="utf-8") as fh:
        for raw_line in fh:
            stripped = raw_line.strip()
            if not stripped:
                continue
            chunk = LegalChunk.model_validate_json(stripped)
            grouped[chunk.article_id].append((chunk.sub_chunk_index, chunk.text))

    return {
        article_id: "\n".join(text for _, text in sorted(parts, key=lambda item: item[0]))
        for article_id, parts in grouped.items()
    }


def check_leakage(
    cases: Sequence[EvalCase],
    *,
    article_texts: Mapping[str, str],
    reference_queries: Sequence[str],
    similarity_backend: SimilarityBackend | None = None,
) -> LeakageReport:
    """Ejecuta todas las comprobaciones anti-leakage y anti-sesgo de D3."""
    violations: list[LeakageViolation] = []

    for case in cases:
        if is_mica_aml_case(case):
            violations.append(
                LeakageViolation(
                    rule="mica_aml_exclusion",
                    case_id=case.case_id,
                    detail="caso sobre blanqueo de capitales en MiCA excluido por D3",
                )
            )

        if case.gold_article_ids:
            combined_gold = "\n".join(
                article_texts[gid] for gid in case.gold_article_ids if gid in article_texts
            )
            missing = [gid for gid in case.gold_article_ids if gid not in article_texts]
            if missing:
                violations.append(
                    LeakageViolation(
                        rule="missing_gold_article",
                        case_id=case.case_id,
                        detail=f"artículos gold ausentes en chunks.jsonl: {', '.join(missing)}",
                    )
                )
            if combined_gold:
                overlap = ngram_overlap(case.question, combined_gold, n=NGRAM_SIZE)
                if overlap > MAX_NGRAM_OVERLAP:
                    violations.append(
                        LeakageViolation(
                            rule="ngram_overlap",
                            case_id=case.case_id,
                            detail=f"solape de {NGRAM_SIZE}-gramas con gold = {overlap:.3f}",
                            score=overlap,
                            threshold=MAX_NGRAM_OVERLAP,
                        )
                    )

        for ref_idx, ref_query in enumerate(reference_queries):
            jacc = token_jaccard(case.question, ref_query)
            if jacc > MAX_SMOKE_E2E_JACCARD:
                violations.append(
                    LeakageViolation(
                        rule="smoke_e2e_jaccard",
                        case_id=case.case_id,
                        other_id=f"ref-{ref_idx}",
                        detail=f"Jaccard con consulta smoke/e2e = {jacc:.3f}",
                        score=jacc,
                        threshold=MAX_SMOKE_E2E_JACCARD,
                    )
                )

    embeddings_checked = similarity_backend is not None and bool(cases)
    if similarity_backend is not None and cases:
        case_questions = [case.question for case in cases]
        case_vecs = similarity_backend.encode(case_questions)
        ref_vecs = similarity_backend.encode(list(reference_queries)) if reference_queries else []

        for idx, case in enumerate(cases):
            for ref_idx, ref_vec in enumerate(ref_vecs):
                cos = cosine_similarity(case_vecs[idx], ref_vec)
                if cos > MAX_SMOKE_E2E_COSINE:
                    violations.append(
                        LeakageViolation(
                            rule="smoke_e2e_cosine",
                            case_id=case.case_id,
                            other_id=f"ref-{ref_idx}",
                            detail=f"coseno con consulta smoke/e2e = {cos:.3f}",
                            score=cos,
                            threshold=MAX_SMOKE_E2E_COSINE,
                        )
                    )

        for i in range(len(cases)):
            for j in range(i + 1, len(cases)):
                cos = cosine_similarity(case_vecs[i], case_vecs[j])
                if cos > MAX_INTERNAL_DUPLICATE_COSINE:
                    violations.append(
                        LeakageViolation(
                            rule="internal_duplicate_cosine",
                            case_id=cases[i].case_id,
                            other_id=cases[j].case_id,
                            detail=f"casi-duplicado interno con {cases[j].case_id} ({cos:.3f})",
                            score=cos,
                            threshold=MAX_INTERNAL_DUPLICATE_COSINE,
                        )
                    )

    target_cases = [
        case for case in cases if case.category in {EvalCategory.LOOKUP, EvalCategory.MULTI_NORMA}
    ]
    if target_cases:
        without_norma = sum(1 for case in target_cases if not mentions_norma(case.question))
        no_norma_ratio = without_norma / len(target_cases)
        if no_norma_ratio < MIN_NO_NORMA_MENTION_RATIO:
            violations.append(
                LeakageViolation(
                    rule="no_norma_mention_ratio",
                    case_id="DATASET",
                    detail=(
                        f"solo {no_norma_ratio:.1%} de lookup/multi_norma omiten el nombre "
                        f"de la norma (mínimo {MIN_NO_NORMA_MENTION_RATIO:.0%})"
                    ),
                    score=no_norma_ratio,
                    threshold=MIN_NO_NORMA_MENTION_RATIO,
                )
            )
    else:
        no_norma_ratio = 1.0

    return LeakageReport(
        passed=not violations,
        violations=violations,
        no_norma_mention_ratio=no_norma_ratio,
        embeddings_checked=embeddings_checked,
    )

"""Utilidades de redacción, revisión humana y anti-leakage de borradores (Fase 4, T4.2)."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    model_validator,
)

from eval.leakage import (
    DEFAULT_CHUNKS_PATH,
    DEFAULT_E2E_QUERIES_PATH,
    DEFAULT_SMOKE_QUERIES_PATH,
    NGRAM_SIZE,
    BgeM3SimilarityBackend,
    LeakageReport,
    SimilarityBackend,
    check_leakage,
    cosine_similarity,
    is_mica_aml_case,
    load_article_texts,
    load_e2e_queries,
    load_smoke_queries,
    mentions_norma,
    ngram_overlap,
    token_jaccard,
)
from finrag.contracts.eval import (
    CASE_ID_PATTERN,
    CaseId,
    EvalCase,
    EvalCategory,
    ExpectedBehavior,
)
from finrag.contracts.legal import NonEmptyStr, OptionalStr

MAX_EXCERPT_CHARS = 600
DEFAULT_DRAFTS_PATH = Path("eval/drafts/golden_v1_draft.jsonl")
DEFAULT_DRAFTS_DIR = Path("eval/drafts")

_CASE_HEADER_RE = re.compile(r"^###\s+([A-Z0-9_-]+)\s+·\s+([a-z_]+)\s+·\s+(answer|abstain)\s*$")
_CASE_ID_RE = re.compile(CASE_ID_PATTERN)
_DECISION_LINE_RE = re.compile(r"^DECISIÓN:\s*(.*)$")
_EDITABLE_EVAL_FIELDS = frozenset(
    {
        "question",
        "category",
        "expected_behavior",
        "split",
        "gold_article_ids",
        "normas_involved",
        "reference_answer",
        "notes",
    }
)


class DraftLeakageResult(BaseModel):
    """Resultado individual de las comprobaciones anti-leakage D3 sobre un borrador."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ngram_overlap: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)
    max_smoke_e2e_jaccard: float = Field(default=0.0, ge=0.0, le=1.0, allow_inf_nan=False)
    max_smoke_e2e_cosine: float | None = Field(default=None, ge=-1.0, le=1.0, allow_inf_nan=False)
    max_internal_cosine: float | None = Field(default=None, ge=-1.0, le=1.0, allow_inf_nan=False)
    mentions_norma: bool = False
    is_mica_aml: bool = False
    passed: bool = True


class DraftCase(EvalCase):
    """Borrador de caso dorado con contexto oficial para la revisión del usuario."""

    gold_labels: list[NonEmptyStr] = Field(default_factory=list)
    source_excerpt: (
        Annotated[
            str,
            StringConstraints(min_length=1, max_length=MAX_EXCERPT_CHARS, strip_whitespace=True),
        ]
        | None
    ) = None
    url_oficial: HttpUrl | None = None
    rationale: NonEmptyStr
    leakage: DraftLeakageResult = Field(default_factory=DraftLeakageResult)

    @model_validator(mode="after")
    def _check_draft_context(self) -> Self:
        if self.expected_behavior is ExpectedBehavior.ANSWER:
            if not self.source_excerpt:
                raise ValueError("los borradores contestables requieren source_excerpt")
            if self.url_oficial is None:
                raise ValueError("los borradores contestables requieren url_oficial")
        else:
            if self.source_excerpt is not None:
                raise ValueError("los borradores de abstención no deben incluir source_excerpt")
            if self.url_oficial is not None:
                raise ValueError("los borradores de abstención no deben incluir url_oficial")
            if self.gold_labels:
                raise ValueError("los borradores de abstención no deben incluir gold_labels")
        return self

    def to_eval_case(self) -> EvalCase:
        """Convierte el borrador en un ``EvalCase`` limpio sin campos de revisión."""
        payload = {field_name: getattr(self, field_name) for field_name in EvalCase.model_fields}
        return EvalCase.model_validate(payload)


class ReviewAction(StrEnum):
    OK = "OK"
    EDITAR = "EDITAR"
    DESCARTAR = "DESCARTAR"


class ReviewDecision(BaseModel):
    """Decisión del revisor humano sobre un borrador concreto."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: CaseId
    action: ReviewAction
    updates: dict[str, Any] = Field(default_factory=dict)
    reason: OptionalStr = None

    @model_validator(mode="after")
    def _check_decision(self) -> Self:
        if self.action is ReviewAction.EDITAR:
            if not self.updates:
                raise ValueError("EDITAR requiere al menos una asignación campo=valor")
            unknown = sorted(set(self.updates) - _EDITABLE_EVAL_FIELDS)
            if unknown:
                raise ValueError(f"campos no editables en EDITAR: {', '.join(unknown)}")
        elif self.updates:
            raise ValueError(f"la acción {self.action.value} no admite updates")
        return self


def load_drafts(path: str | Path = DEFAULT_DRAFTS_PATH) -> list[DraftCase]:
    """Carga borradores JSONL validando cada línea con ``DraftCase``."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"no existe el fichero de borradores: {file_path}")

    drafts: list[DraftCase] = []
    with file_path.open("r", encoding="utf-8") as fh:
        for line_no, raw_line in enumerate(fh, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                drafts.append(DraftCase.model_validate_json(stripped))
            except Exception as exc:
                raise ValueError(f"error validando línea {line_no} de {file_path}: {exc}") from exc

    if not drafts:
        raise ValueError(f"el fichero de borradores está vacío: {file_path}")

    counts = Counter(draft.case_id for draft in drafts)
    dups = sorted(cid for cid, count in counts.items() if count > 1)
    if dups:
        raise ValueError(f"case_id duplicados en borradores: {', '.join(dups)}")
    return drafts


def save_drafts(drafts: Sequence[DraftCase], path: str | Path = DEFAULT_DRAFTS_PATH) -> None:
    """Guarda borradores en formato JSONL determinista."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [draft.model_dump_json() for draft in drafts]
    file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class _CachingSimilarityBackend:
    """Evita recodificar textos idénticos entre ``check_leakage`` y el detalle por caso."""

    def __init__(self, inner: SimilarityBackend) -> None:
        self._inner = inner
        self._cache: dict[str, tuple[float, ...]] = {}

    def encode(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        missing = [t for t in dict.fromkeys(texts) if t not in self._cache]
        if missing:
            for text, vec in zip(missing, self._inner.encode(missing), strict=True):
                self._cache[text] = vec
        return [self._cache[t] for t in texts]


def evaluate_drafts_leakage(
    drafts: Sequence[DraftCase],
    *,
    article_texts: Mapping[str, str],
    reference_queries: Sequence[str],
    similarity_backend: SimilarityBackend | None = None,
) -> tuple[list[DraftCase], LeakageReport]:
    """Ejecuta anti-leakage D3 y actualiza el campo ``leakage`` de cada borrador."""
    cached_backend = (
        _CachingSimilarityBackend(similarity_backend) if similarity_backend is not None else None
    )
    eval_cases = [draft.to_eval_case() for draft in drafts]
    report = check_leakage(
        eval_cases,
        article_texts=article_texts,
        reference_queries=reference_queries,
        similarity_backend=cached_backend,
    )

    violations_by_case: dict[str, list[str]] = {}
    for violation in report.violations:
        if violation.case_id != "DATASET":
            violations_by_case.setdefault(violation.case_id, []).append(violation.rule)

    case_vecs: list[tuple[float, ...]] = []
    ref_vecs: list[tuple[float, ...]] = []
    if cached_backend is not None and drafts:
        case_vecs = cached_backend.encode([draft.question for draft in drafts])
        if reference_queries:
            ref_vecs = cached_backend.encode(list(reference_queries))

    updated: list[DraftCase] = []
    for idx, draft in enumerate(drafts):
        overlap: float | None = None
        if draft.gold_article_ids:
            combined_gold = "\n".join(
                article_texts[gid] for gid in draft.gold_article_ids if gid in article_texts
            )
            if combined_gold:
                overlap = round(ngram_overlap(draft.question, combined_gold, n=NGRAM_SIZE), 4)

        max_jacc = 0.0
        if reference_queries:
            max_jacc = round(
                max(token_jaccard(draft.question, ref_q) for ref_q in reference_queries),
                4,
            )

        max_ref_cos: float | None = None
        max_int_cos: float | None = None
        if case_vecs:
            if ref_vecs:
                max_ref_cos = round(
                    max(cosine_similarity(case_vecs[idx], ref_v) for ref_v in ref_vecs),
                    4,
                )
            other_cosines = [
                cosine_similarity(case_vecs[idx], case_vecs[j])
                for j in range(len(drafts))
                if j != idx
            ]
            max_int_cos = round(max(other_cosines), 4) if other_cosines else 0.0

        case_passed = draft.case_id not in violations_by_case
        leakage_result = DraftLeakageResult(
            ngram_overlap=overlap,
            max_smoke_e2e_jaccard=max_jacc,
            max_smoke_e2e_cosine=max_ref_cos,
            max_internal_cosine=max_int_cos,
            mentions_norma=mentions_norma(draft.question),
            is_mica_aml=is_mica_aml_case(eval_cases[idx]),
            passed=case_passed,
        )
        updated.append(draft.model_copy(update={"leakage": leakage_result}))

    return updated, report


def _format_leakage_line(leakage: DraftLeakageResult) -> str:
    ngram_txt = f"{leakage.ngram_overlap:.3f}" if leakage.ngram_overlap is not None else "n/a"
    ref_cos_txt = (
        f"{leakage.max_smoke_e2e_cosine:.3f}"
        if leakage.max_smoke_e2e_cosine is not None
        else "pendiente-contenedor"
    )
    int_cos_txt = (
        f"{leakage.max_internal_cosine:.3f}"
        if leakage.max_internal_cosine is not None
        else "pendiente-contenedor"
    )
    norma_txt = "sí" if leakage.mentions_norma else "no"
    aml_txt = "sí" if leakage.is_mica_aml else "no"
    status_txt = "OK" if leakage.passed else "REVISAR"
    return (
        f"5-gramas={ngram_txt} | Jaccard smoke/e2e={leakage.max_smoke_e2e_jaccard:.3f} | "
        f"Coseno smoke/e2e={ref_cos_txt} | Coseno interno={int_cos_txt} | "
        f"Nombra norma={norma_txt} | Blanqueo MiCA={aml_txt} | Estado={status_txt}"
    )


def _format_gold_display(draft: DraftCase) -> str:
    if not draft.gold_article_ids:
        return "— (abstención esperada)"
    if draft.gold_labels and len(draft.gold_labels) == len(draft.gold_article_ids):
        pairs = [
            f"{label} (`{aid}`)"
            for label, aid in zip(draft.gold_labels, draft.gold_article_ids, strict=True)
        ]
        return "; ".join(pairs)
    return "; ".join(f"`{aid}`" for aid in draft.gold_article_ids)


def _render_sheet_header(sheet_idx: int, total_sheets: int, case_count: int) -> str:
    editable_list = ", ".join(sorted(_EDITABLE_EVAL_FIELDS))
    return "\n".join(
        [
            (
                f"# Hoja de revisión {sheet_idx:02d}/{total_sheets:02d}"
                f" — Dataset dorado FinRAG ({case_count} casos)"
            ),
            "",
            "## Instrucciones para la revisión",
            "",
            (
                "Rellena la línea `DECISIÓN: ` al final de cada caso con una de estas"
                " tres opciones (sin dejarla vacía):"
            ),
            "",
            "- `DECISIÓN: OK` — Aprueba el caso tal cual está.",
            "- `DECISIÓN: DESCARTAR` (o `DECISIÓN: DESCARTAR: motivo`) — Descarta el borrador.",
            (
                "- `DECISIÓN: EDITAR: campo=valor; campo2=valor2`"
                " — Modifica uno o varios campos antes de aprobar."
            ),
            "",
            f"Campos editables: `{editable_list}`.",
            "",
            "**Ejemplos:**",
            "- `DECISIÓN: OK`",
            "- `DECISIÓN: DESCARTAR: pregunta demasiado ambigua`",
            (
                "- `DECISIÓN: EDITAR: question=¿Qué plazo tienen las entidades"
                " para notificar un incidente grave?`"
            ),
            (
                '- `DECISIÓN: EDITAR: gold_article_ids=["DORA:art-19", "DORA_RTS_INCIDENTS:art-3"];'
                " reference_answer=Nueva síntesis verificada.`"
            ),
            "",
            "---",
            "",
        ]
    )


def _render_case_block(draft: DraftCase) -> str:
    lines = [
        f"### {draft.case_id} · {draft.category.value} · {draft.expected_behavior.value}",
        "",
        f"- **Pregunta:** {draft.question}",
        f"- **Gold:** {_format_gold_display(draft)}",
    ]
    if draft.source_excerpt is not None:
        lines.append("- **Extracto literal (≤ 600 car.):**")
        for excerpt_line in draft.source_excerpt.splitlines() or [draft.source_excerpt]:
            lines.append(f"  > {excerpt_line}")
    else:
        lines.append("- **Extracto literal (≤ 600 car.):** —")

    url_text = str(draft.url_oficial) if draft.url_oficial is not None else "—"
    ref_text = draft.reference_answer if draft.reference_answer is not None else "—"
    lines.extend(
        [
            f"- **URL oficial:** {url_text}",
            f"- **Reference answer:** {ref_text}",
            f"- **Justificación:** {draft.rationale}",
            f"- **Anti-leakage:** {_format_leakage_line(draft.leakage)}",
            "",
            "DECISIÓN: ",
            "",
            "---",
            "",
        ]
    )
    return "\n".join(lines)


def render_review_sheets(
    drafts: Sequence[DraftCase],
    out_dir: str | Path = DEFAULT_DRAFTS_DIR,
    per_sheet: int = 12,
) -> list[Path]:
    """Genera hojas Markdown de revisión (`review_01.md`...) en ``out_dir``."""
    if not drafts:
        raise ValueError("no se pueden renderizar hojas de revisión sin borradores")
    if per_sheet < 1:
        raise ValueError("per_sheet debe ser >= 1")

    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    chunks = [drafts[i : i + per_sheet] for i in range(0, len(drafts), per_sheet)]
    total_sheets = len(chunks)
    written_paths: list[Path] = []

    for idx, batch in enumerate(chunks, start=1):
        sheet_path = target_dir / f"review_{idx:02d}.md"
        parts = [_render_sheet_header(idx, total_sheets, len(batch))]
        parts.extend(_render_case_block(draft) for draft in batch)
        sheet_path.write_text("\n".join(parts), encoding="utf-8")
        written_paths.append(sheet_path)

    return written_paths


def _split_assignments(raw: str) -> list[str]:
    """Divide asignaciones separadas por ``;`` respetando comillas y corchetes."""
    items: list[str] = []
    current: list[str] = []
    quote_char: str | None = None
    bracket_depth = 0
    escaped = False

    for ch in raw:
        if escaped:
            current.append(ch)
            escaped = False
            continue
        if ch == "\\" and quote_char is not None:
            current.append(ch)
            escaped = True
            continue
        if ch in ('"', "'"):
            if quote_char is None:
                quote_char = ch
            elif quote_char == ch:
                quote_char = None
            current.append(ch)
            continue
        if quote_char is None:
            if ch == "[":
                bracket_depth += 1
            elif ch == "]":
                bracket_depth = max(0, bracket_depth - 1)
            elif ch == ";" and bracket_depth == 0:
                piece = "".join(current).strip()
                if piece:
                    items.append(piece)
                current = []
                continue
        current.append(ch)

    if quote_char is not None or bracket_depth != 0:
        raise ValueError(f"delimitadores sin cerrar en EDITAR: {raw!r}")

    tail = "".join(current).strip()
    if tail:
        items.append(tail)
    return items


def _strip_matching_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value


def _parse_list_value(raw_val: str) -> list[str]:
    stripped = raw_val.strip()
    if not stripped:
        return []
    if stripped.startswith("["):
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise ValueError(f"lista JSON inválida: {raw_val!r}") from exc
        if not isinstance(parsed, list) or not all(isinstance(x, str) for x in parsed):
            raise ValueError(f"se esperaba una lista de cadenas en: {raw_val!r}")
        return [item.strip() for item in parsed if item.strip()]
    return [item.strip() for item in stripped.split(",") if item.strip()]


def _parse_edit_assignments(raw_body: str, context: str) -> dict[str, Any]:
    body = raw_body.strip()
    if not body:
        raise ValueError(f"{context}: EDITAR requiere al menos un par campo=valor")

    assignments = _split_assignments(body)
    if not assignments:
        raise ValueError(f"{context}: no se encontraron pares campo=valor en EDITAR")

    updates: dict[str, Any] = {}
    for assignment in assignments:
        if "=" not in assignment:
            raise ValueError(f"{context}: falta '=' en la asignación {assignment!r}")
        field_name, raw_val = assignment.split("=", 1)
        field_name = field_name.strip()
        raw_val = raw_val.strip()

        if field_name not in _EDITABLE_EVAL_FIELDS:
            raise ValueError(f"{context}: campo no editable '{field_name}'")
        if field_name in updates:
            raise ValueError(f"{context}: campo duplicado '{field_name}' en EDITAR")

        if field_name in {"gold_article_ids", "normas_involved"}:
            updates[field_name] = _parse_list_value(raw_val)
        elif field_name in {"reference_answer", "notes"}:
            cleaned = _strip_matching_quotes(raw_val)
            updates[field_name] = None if cleaned.casefold() in {"none", "null", ""} else cleaned
        else:
            cleaned = _strip_matching_quotes(raw_val)
            if not cleaned:
                raise ValueError(f"{context}: valor vacío para el campo '{field_name}'")
            updates[field_name] = cleaned

    return updates


def _parse_decision_payload(payload: str, *, case_id: str, context: str) -> ReviewDecision:
    stripped = payload.strip()
    if not stripped:
        raise ValueError(
            f"{context}: DECISIÓN vacía para '{case_id}'; use OK, EDITAR: ... o DESCARTAR"
        )

    upper = stripped.upper()
    if upper == "OK":
        return ReviewDecision(case_id=case_id, action=ReviewAction.OK)

    if upper == "DESCARTAR":
        return ReviewDecision(case_id=case_id, action=ReviewAction.DESCARTAR)
    if upper.startswith("DESCARTAR:"):
        reason_text = stripped.split(":", 1)[1].strip()
        if not reason_text:
            raise ValueError(f"{context}: 'DESCARTAR:' requiere un motivo tras los dos puntos")
        return ReviewDecision(case_id=case_id, action=ReviewAction.DESCARTAR, reason=reason_text)

    if upper.startswith("EDITAR:"):
        raw_body = stripped.split(":", 1)[1]
        updates = _parse_edit_assignments(raw_body, context)
        return ReviewDecision(case_id=case_id, action=ReviewAction.EDITAR, updates=updates)

    raise ValueError(
        f"{context}: acción de DECISIÓN desconocida para '{case_id}': {stripped!r} "
        "(se esperaba OK, EDITAR: ... o DESCARTAR)"
    )


def parse_review_sheet(path: str | Path) -> list[ReviewDecision]:
    """Parsea una hoja de revisión Markdown y rechaza formatos inválidos con error claro."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"no existe la hoja de revisión: {file_path}")

    lines = file_path.read_text(encoding="utf-8").splitlines()
    decisions: list[ReviewDecision] = []
    seen_ids: set[str] = set()

    current_case_id: str | None = None
    current_has_decision = False

    for line_no, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if stripped.startswith("### "):
            header_match = _CASE_HEADER_RE.match(stripped)
            if not header_match:
                raise ValueError(
                    f"{file_path}:{line_no}: cabecera de caso mal formada: {stripped!r}"
                )
            case_id, cat_raw, behavior_raw = header_match.groups()
            if not _CASE_ID_RE.fullmatch(case_id):
                raise ValueError(f"{file_path}:{line_no}: case_id inválido '{case_id}'")
            try:
                EvalCategory(cat_raw)
                ExpectedBehavior(behavior_raw)
            except ValueError as exc:
                raise ValueError(
                    f"{file_path}:{line_no}: categoría o comportamiento inválido en cabecera: {exc}"
                ) from exc

            if current_case_id is not None and not current_has_decision:
                raise ValueError(
                    f"{file_path}:{line_no}: falta la línea 'DECISIÓN:' para '{current_case_id}'"
                )
            if case_id in seen_ids:
                raise ValueError(f"{file_path}:{line_no}: case_id duplicado '{case_id}'")

            seen_ids.add(case_id)
            current_case_id = case_id
            current_has_decision = False
            continue

        decision_match = _DECISION_LINE_RE.match(stripped)
        if decision_match:
            if current_case_id is None:
                raise ValueError(
                    f"{file_path}:{line_no}: línea 'DECISIÓN:' fuera de un bloque de caso"
                )
            if current_has_decision:
                raise ValueError(
                    f"{file_path}:{line_no}: línea 'DECISIÓN:' duplicada para '{current_case_id}'"
                )
            payload = decision_match.group(1)
            decision = _parse_decision_payload(
                payload,
                case_id=current_case_id,
                context=f"{file_path}:{line_no}",
            )
            decisions.append(decision)
            current_has_decision = True

    if current_case_id is not None and not current_has_decision:
        raise ValueError(f"{file_path}: falta la línea 'DECISIÓN:' para '{current_case_id}'")
    if not decisions:
        raise ValueError(f"{file_path}: la hoja de revisión no contiene ningún caso")

    return decisions


def parse_review_sheets(paths: Sequence[str | Path]) -> list[ReviewDecision]:
    """Parsea varias hojas de revisión comprobando unicidad global de ``case_id``."""
    all_decisions: list[ReviewDecision] = []
    seen: set[str] = set()
    for path in paths:
        for decision in parse_review_sheet(path):
            if decision.case_id in seen:
                raise ValueError(
                    f"case_id '{decision.case_id}' repetido entre hojas de revisión ({path})"
                )
            seen.add(decision.case_id)
            all_decisions.append(decision)
    return all_decisions


def apply_review(
    drafts: Sequence[DraftCase],
    decisions: Sequence[ReviewDecision] | Mapping[str, ReviewDecision],
) -> list[EvalCase]:
    """Aplica las decisiones ``OK`` / ``EDITAR`` / ``DESCARTAR`` sobre los borradores."""
    if not drafts:
        raise ValueError("la lista de borradores no puede estar vacía")

    draft_by_id: dict[str, DraftCase] = {}
    for draft in drafts:
        if draft.case_id in draft_by_id:
            raise ValueError(f"case_id duplicado en borradores: '{draft.case_id}'")
        draft_by_id[draft.case_id] = draft

    if isinstance(decisions, Mapping):
        decision_map = dict(decisions)
    else:
        decision_map = {}
        for decision in decisions:
            if decision.case_id in decision_map:
                raise ValueError(f"decisión duplicada para '{decision.case_id}'")
            decision_map[decision.case_id] = decision

    missing = sorted(set(draft_by_id) - set(decision_map))
    if missing:
        raise ValueError(f"faltan decisiones para los borradores: {', '.join(missing)}")

    unknown = sorted(set(decision_map) - set(draft_by_id))
    if unknown:
        raise ValueError(f"decisiones para case_id inexistentes: {', '.join(unknown)}")

    approved: list[EvalCase] = []
    for draft in drafts:
        decision = decision_map[draft.case_id]
        if decision.action is ReviewAction.DESCARTAR:
            continue
        base_case = draft.to_eval_case()
        if decision.action is ReviewAction.OK:
            approved.append(base_case)
            continue

        merged = base_case.model_dump()
        merged.update(decision.updates)
        try:
            approved.append(EvalCase.model_validate(merged))
        except Exception as exc:
            raise ValueError(
                f"la edición de '{draft.case_id}' produce un EvalCase inválido: {exc}"
            ) from exc

    return approved


def _build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Valida borradores, calcula anti-leakage y renderiza hojas de revisión."
    )
    parser.add_argument("--drafts", type=Path, default=DEFAULT_DRAFTS_PATH)
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS_PATH)
    parser.add_argument("--smoke", type=Path, default=DEFAULT_SMOKE_QUERIES_PATH)
    parser.add_argument("--e2e", type=Path, default=DEFAULT_E2E_QUERIES_PATH)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_DRAFTS_DIR)
    parser.add_argument("--per-sheet", type=int, default=12)
    parser.add_argument(
        "--with-embeddings",
        action="store_true",
        help="Calcula también el coseno con BAAI/bge-m3 (solo dentro del contenedor ml).",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Actualiza el JSONL de borradores y regenera las hojas review_XX.md.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_cli().parse_args(argv)
    drafts = load_drafts(args.drafts)
    article_texts = load_article_texts(args.chunks)
    ref_queries = [*load_smoke_queries(args.smoke), *load_e2e_queries(args.e2e)]
    backend = BgeM3SimilarityBackend() if args.with_embeddings else None

    updated, report = evaluate_drafts_leakage(
        drafts,
        article_texts=article_texts,
        reference_queries=ref_queries,
        similarity_backend=backend,
    )
    if args.write:
        save_drafts(updated, args.drafts)
        render_review_sheets(updated, args.out_dir, per_sheet=args.per_sheet)

    max_ngram = max(
        (d.leakage.ngram_overlap for d in updated if d.leakage.ngram_overlap is not None),
        default=0.0,
    )
    max_jacc = max((d.leakage.max_smoke_e2e_jaccard for d in updated), default=0.0)
    cos_vals = [
        d.leakage.max_smoke_e2e_cosine
        for d in updated
        if d.leakage.max_smoke_e2e_cosine is not None
    ]
    int_vals = [
        d.leakage.max_internal_cosine for d in updated if d.leakage.max_internal_cosine is not None
    ]
    print(
        f"Borradores={len(updated)} | passed={report.passed} | "
        f"sin_norma={report.no_norma_mention_ratio:.1%} | max_5gram={max_ngram:.4f} | "
        f"max_jaccard={max_jacc:.4f}"
        + (f" | max_ref_cos={max(cos_vals):.4f}" if cos_vals else "")
        + (f" | max_int_cos={max(int_vals):.4f}" if int_vals else "")
    )
    if report.violations:
        for violation in report.violations:
            print(f"  - [{violation.rule}] {violation.case_id}: {violation.detail}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

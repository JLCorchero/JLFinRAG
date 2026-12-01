# Auditoría de Cierre — Fase 3: Generación, Citas y Gate "No lo sé"

- **Auditor:** Gemini 4 Neon (Staff AI Engineer, banca regulada)
- **Fecha:** 2026-12-01
- **Alcance:** `git diff main..fase-3-generation` (53 ficheros, +9 220 / −84), `docs/phases/FASE_3_ENTREGABLE.md`, `docs/phases/FASE_3_PLAN_TICKETS.md`, `ADR-001` (§Revisión Fase 3), `ADR-003`, `ADR-004`, `AGENTS.md`, `MEMORY.md` y verificación en vivo de `make check` (**491 passed, 12 deselected**, `ruff` limpio) + APIs de `google-genai` y `openai` con Context7.

---

## Veredicto: **`APROBADO CON CONDICIONES`**

La arquitectura de la Fase 3 es sólida y cumple los invariantes de banca regulada y coste 0 €: el verificador determinista (`verifier.py`) y `FinRAGEngine` cierran correctamente los canales de alucinación y citas inventadas (incluyendo marcas inline anómalas y fragmentos de `candidates` fuera de `final`), los SDK oficiales (`google-genai` y `openai`) están configurados sin reintentos ocultos (`HttpRetryOptions(attempts=1)` y `max_retries=0`, verificados con Context7 y con test de 1 petición HTTP ante 429) y la gestión de secretos (`SecretStr`, logs, `diagnose_provider.py`) es limpia. No hay bloqueantes (`P0`), pero quedan **8 `P1`** (6 `aplicable-directo` para el bucle con Hydrogen y 2 `escalar` para Opus 5.5 / usuario) antes de cerrar la fase.

---

## `P0` (Bloqueantes)

- **Ninguno.**

---

## `P1` (Alto impacto 2027)

### `P1-1` [`aplicable-directo`] — Caché efímera del LLM commiteada en Git y `data/cache/` ausente de `.gitignore`
- **Ubicación:** `.gitignore:22-27` y `data/cache/llm/*.json` (4 ficheros versionados en la rama).
- **Problema:** `data/cache/llm/` guarda respuestas de ejecuciones locales (`make ask` / `test_e2e_real.py`). Aunque los 4 ficheros actuales no contienen secretos, versionar la caché contamina el repositorio, puede distorsionar futuras evaluaciones reproducibles y abre el riesgo de subir consultas reales por accidente.
- **Acción concreta:** añadir `data/cache/` a `.gitignore` y retirar los 4 `.json` de Git (`git rm` de `data/cache/llm/*.json`).

### `P1-2` [`aplicable-directo`] — `PROVIDER_ORDER=""` revierte silenciosamente al orden antiguo (Gemini primero)
- **Ubicación:** `backend/src/finrag/generation/config.py:43` y `backend/src/finrag/generation/config.py:72-79`.
- **Problema:** el orden por defecto pasó a `["groq", "gemini", "openrouter"]` (revisión de ADR-001), pero `_parse_provider_order` devuelve `["gemini", "groq", "openrouter"]` si `PROVIDER_ORDER` está vacío o solo tiene espacios en `.env`.
- **Acción concreta:** extraer `_DEFAULT_PROVIDER_ORDER = ("groq", "gemini", "openrouter")` y usarlo tanto en `default_factory` como en el fallback de `_parse_provider_order`; añadir test unitario con `PROVIDER_ORDER=""`.

### `P1-3` [`aplicable-directo`] — Reproducibilidad incompleta de `LLMCache` (`schema_name`, `extra_body` y `served_model`)
- **Ubicación:** `backend/src/finrag/generation/cache.py:28-48, 53-88` y `backend/src/finrag/generation/providers.py:448-482, 538-540`.
- **Problema:**
  1. `make_key()` hashea solo la cadena `schema_name` (`"LLMStructuredAnswer"`), no el JSON Schema real ni `extra_body` (p. ej. `{"reasoning": {"enabled": False}}`). Un cambio en el esquema o en `extra_body` devolvería entradas obsoletas silenciosamente.
  2. En `CACHE_HIT` se devuelve `model=provider.model` en vez del `served_model` real devuelto por el proveedor (p. ej. `gemini-3.8-flash-001`).
- **Acción concreta:** incluir el hash del esquema serializado (y `extra_body` si aplica) en `make_key()`, persistir `served_model` en el JSON de caché (con fallback retrocompatible a `provider.model`) y cubrir ambos casos en `test_cache.py`.

### `P1-4` [`aplicable-directo`] — Bordes de respuesta sin cubrir en `GeminiProvider` (`response.text` / `SAFETY` / `MAX_TOKENS`)
- **Ubicación:** `backend/src/finrag/generation/providers.py:228-240` y `backend/tests/generation/test_providers.py:396-425`.
- **Problema:** en `google-genai`, acceder a `response.text` cuando el candidato se bloquea por filtro (`SAFETY`/`RECITATION`) o no tiene partes de texto puede lanzar `ValueError`, que escaparía del `try/except` de `complete()` y saltaría directamente a `PROVIDER_ERROR` en `FinRAGEngine` sin intentar el fallback (rompiendo D3). Además, los tests de respuestas límite solo cubren `OpenAICompatibleProvider`, no `GeminiProvider`.
- **Acción concreta:** proteger la lectura de `response.text` (capturando `ValueError` y devolviendo `text=""`) y añadir tests parametrizados para `GeminiProvider` con `candidates=[]`, `finish_reason="MAX_TOKENS"` y `finish_reason="SAFETY"`.

### `P1-5` [`aplicable-directo`] — El turno de corrección de D3 genera dos mensajes `user` consecutivos
- **Ubicación:** `backend/src/finrag/generation/providers.py:521-526`.
- **Problema:** al reintentar tras JSON inválido, `FallbackChain` añade `{"role": "user", "content": _build_correction_turn(exc)}` tras un historial que ya termina en `role="user"`. Plantillas chat estrictas en OpenRouter/Groq rechazan dos turnos `user` seguidos con HTTP 400, inutilizando el reintento.
- **Acción concreta:** anexar el aviso de corrección al último mensaje `user` (o intercalar un turno `assistant` neutro `"{}"` sin reinyectar la salida inválida) y comprobar la alternancia de roles en `test_providers.py`.

### `P1-6` [`escalar`] — Endurecer invariantes de `llm_provider`/`llm_model` en `FinRAGResponse`
- **Ubicación:** `backend/src/finrag/contracts/generation.py:414-434` *(ruta protegida: `contracts/`)*.
- **Problema:** `FinRAGEngine` rellena bien estos campos, pero el contrato permite construir un `PROVIDER_ERROR` con `llm_provider` no nulo o un `LLM_DECLINED` / `CITATION_VERIFICATION_FAILED` con `llm_provider=None`.
- **Acción concreta:** exigir `llm_provider is None and llm_model is None` en `PROVIDER_ERROR`, y ambos no nulos en `LLM_DECLINED` y `CITATION_VERIFICATION_FAILED`, con sus tests en `backend/tests/contracts/test_generation.py`.

### `P1-7` [`aplicable-directo`] — Hueco de cobertura en el `except` de `verify()` en `FinRAGEngine`
- **Ubicación:** `backend/src/finrag/generation/engine.py:200-210` y `backend/tests/generation/test_engine.py`.
- **Problema:** el camino defensivo en el que `verify()` lanza una excepción inesperada y se degrada a `PROVIDER_ERROR` (sin propagar la excepción ni filtrar datos en el log) no está cubierto explícitamente, ni tampoco el comportamiento cuando `FinRAGEngine(tau=None)` recibe un `QueryRequest(mode=HYBRID_RERANK)`.
- **Acción concreta:** añadir ambos tests en `test_engine.py` verificando el contrato `FinRAGResponse` y el saneado de logs.

### `P1-8` [`escalar`] — `MEMORY.md` desactualizado en §3, §4 y §6
- **Ubicación:** `MEMORY.md:17-20, 37, 51-52, 68, 79` *(ruta protegida: `MEMORY.md`)*.
- **Problema:** sigue listando `bge-reranker-v2-m3` como reranker activo en §3/§4, Gemini primero en §4, Fase 3 como `PENDIENTE` en §5 y `P1-9` como pendiente en §6.
- **Acción concreta:** actualizar `MEMORY.md` al cerrar la Fase 3 (Opus 5.5, AGENTS.md §3.7).

---

## `P2` (Polish)

- **`P2-1` [`aplicable-directo`]** (`backend/src/finrag/generation/providers.py:133-134, 268-269`): alinear los valores por defecto de los constructores (`timeout_s=20.0`, `max_output_tokens=1024`) con `GenerationSettings` (`10.0` y `2048`).
- **`P2-2` [`aplicable-directo`]** (`.env.example:16-17`): eliminar `LLM_FALLBACK=groq`, variable huérfana sustituida por `PROVIDER_ORDER`.
- **`P2-3` [`aplicable-directo`]** (`backend/scripts/diagnose_provider.py:141`): evitar llamar al método privado `OpenAICompatibleProvider._build_response_format` exponiendo `build_response_format` como helper público.
- **`P2-4` [`escalar`]** (`docs/adr/ADR-001-stack-rag-coste-cero.md:128`, `backend/src/finrag/generation/config.py:42`): corregir la fecha `2026-12-02` frente a `2026-12-01` para coherencia documental.

---

## Preguntas de desafío para Opus 5.5

1. **Juez RAGAS en la Fase 4 tras invertir `PROVIDER_ORDER`:** [ADR-003 §5](file:///Users/wesk/FinRAG/docs/adr/ADR-003-citas-abstencion-y-evaluacion.md#L104-L110) fija `judge_provider ≠ generator_provider` y `MEMORY.md` §4 asume *juez Groq ≠ generador Gemini*. Al pasar **Groq** a ser el generador primario (porque Gemini Free dio 503/504), ¿quién hará de juez RAGAS en la Fase 4 si Gemini Free sigue inestable (`OpenRouter` con `ernie-5.5-flash-preview:free` o volver a evaluar Gemini)? Conviene anticiparlo antes de abrir el plan de la Fase 4.
2. **Estabilidad del 2.º fallback (`baidu/ernie-5.5-flash-preview:free`):** es un modelo *preview* con `reasoning.enabled=False` inyectado de forma fija para **todo** OpenRouter (`providers.py:600`). Si mañana el usuario cambia `OPENROUTER_MODEL` a un modelo que no soporte el parámetro `reasoning` y OpenRouter devuelve HTTP 400, ¿no debería ser `openrouter_disable_reasoning: bool = True` configurable en `GenerationSettings`?
3. **Resolución de `P1-6` y caché de `verify()`:** en `engine.py:204`, un fallo interno inesperado de `verify()` devuelve `AbstentionReason.PROVIDER_ERROR` aunque el proveedor haya respondido `OK`. En las métricas de Fase 4/5, ¿aceptas mezclar bugs internos del verificador bajo `provider_error` o prefieres registrar un campo/evento de observabilidad separado en Arize Phoenix (Fase 5)?

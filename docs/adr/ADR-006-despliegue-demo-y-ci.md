# ADR-006 — Despliegue: demo pública en HF PRO (≤ 15 €/mes), ejecución local a 0 € y CI

- **Estado:** Aceptado (2026-12-07). v2: demo estática (Neon ronda 1 `BLOQUEADO`, ronda 2 `APROBADO CON CONDICIONES`).
  v3: demo en vivo con HF PRO y tope ≤ 15 €/mes (decisión del usuario; pre-revisión de Neon `APROBADO CON CONDICIONES`, 0 P0)
- **Implementación:** Fase 6 (`docs/phases/FASE_6_PLAN_TICKETS.md`)
- **Sustituye:** la sección "Despliegue" de ADR-002 (un contenedor en Hugging Face Spaces).

## Contexto
ADR-002 preveía backend + frontend en un Space Docker de Hugging Face (CPU basic, 16 GB) y Qdrant Cloud Free. En la
pre-revisión de la Fase 6, Neon comprobó (y Opus lo verificó en la documentación oficial de HF) que **crear un Space
Docker o Gradio exige ahora un plan de pago (PRO)**; solo los Static Spaces son gratuitos. El backend necesita ~6–7 GB
de RAM (bge-m3 + reranker bge int8) y los hostings gratuitos sin tarjeta ofrecen 512 MB. Las opciones con más RAM
(Oracle Always Free) exigen verificar una tarjeta. AGENTS.md §1 exige coste 0 € sin tarjeta.

## Revisión v3 (2026-12-07): demo en vivo con presupuesto acotado
Tras la v2 (demo estática), el usuario amplió el presupuesto de la **demo pública** a **≤ 15 €/mes con IVA**, a
propuesta conjunta de Opus y Neon, para mostrar el sistema real en vivo. **El producto en local sigue a 0 €** y esa vía
se mantiene como invariante de reproducibilidad. Las secciones D0, D2 y CI de abajo sustituyen a las de la v2.

## Decisión
### D0 · Demo pública en HF PRO + ejecución local a 0 €
- **Demo:** Space Docker de Hugging Face con **HF PRO (9 $/mes)** en `cpu-basic` (2 vCPU, 16 GB; sin cargos de
  cómputo), imagen única con API + UI y modelos horneados en build; índice en **Qdrant Cloud Free**.
- **Tarifas verificadas el 2026-12-07:** Hetzner subió en junio de 2026 (CPX31/CCX13 ≈ 43–63 €/mes; CX43 ≈ 20 € con
  IVA y de disponibilidad dudosa); VPS de 16 GB por debajo de 15 € solo con vCPU compartidas y precios de promoción.
  HF PRO cabe en el tope sin administrar un servidor.
- **Qdrant Cloud Free** no pide tarjeta, pero suspende el clúster tras 1 semana sin uso y lo borra a las 4 semanas (no
  despierta con tráfico). Mitigación: ping semanal programado en GitHub Actions y protocolo de reactivación documentado
  (`make index-cloud` reconstruye el índice si se borra).
- **LLM de pago con tope duro** (≤ 2 €/mes): créditos prepagados o límite de gasto que corte el servicio, con política
  de datos sin entrenamiento; las alertas de presupuesto no cuentan como tope. Al agotarse, abstención `provider_error`.
  Si D1 adopta Gemini y Google AI Studio no ofrece tope prepagado, se sirve vía OpenRouter con créditos.
- **Local a 0 €:** `docker compose up` (Qdrant + app) con los proveedores LLM gratuitos.
- **Respaldo:** el grabador de la v2 (`python -m finrag.demo`) se conserva; si el tope deja de cumplirse, la demo vuelve
  a ser estática con respuestas grabadas.

### D1 · LLM primario: regla prerregistrada
Nivel B en `test` con `provider_order=gemini,groq,openrouter`. Se adopta Gemini como primario si, frente a la fila
servida B4, cumple **todo**: Citation Recall ≥ 0,800, Citation Precision ≥ 0,800, Faithfulness ≥ 0,860, Abstention F1
e2e ≥ 0,835 y menos `llm_declined` en casos contestables. Si no, se mantiene Groq y se documenta la limitación. Se
ejecuta después de D3 para no repetir el nivel B.

**Resultado (2026-12-07, decisión del usuario):** se mantiene **Groq** `openai/gpt-oss-20b` como generador de la demo.
D1 no se pudo medir: la capa gratuita de Gemini (`gemini-3.8-flash`) devolvió 429 (cuota agotada) en todas las
llamadas de la ejecución de nivel B, con el generador fijado a Gemini sin fallback (`eval.run --generator gemini`,
T6.6a). Groq ya cumple el SLO de D3 y cuesta 0 €, así que la demo no necesita un LLM de pago: el gasto mensual queda
en HF PRO. Si en el futuro se quiere evaluar Gemini, la vía es OpenRouter con créditos prepagados (tope duro de D8).

### D2 · Límite por IP y tope diario
4 consultas/min por IP y 150/día en total (configurables). Se comprueba antes del lock de consultas, poda las IPs
caducadas y toma la IP de `X-Forwarded-For` según una profundidad de proxies configurable. Respuesta 429 con
`Retry-After` (cambio de la API pública aprobado por el usuario).

### D3 · Latencia
Ver la revisión de la Fase 6 en ADR-004; la medición se hace en el propio Space (`cpu-basic`, 2 vCPU).

### D4 · Repo público
Antes de cambiar la visibilidad: gitleaks (imagen Docker, sin dependencias nuevas) sobre todo el historial, revisión de
lo publicado e informe al usuario, que cambia la visibilidad.

### CI
- Workflow `check` en push y PR: `make check` (Python + Node) y build de la imagen sin modelos (`BAKE_MODELS=0`), sin
  secretos.
- Despliegue del Space manual y documentado en la v1 (secretos solo en la configuración del Space).
- El smoke de capa 1 (modelos + índice) queda fuera del CI automático: se ejecuta en local (`make test-smoke`) y al
  medir latencia. `test_config_consistency.py` sí corre en CI dentro de `make check`.

## Alternativas descartadas
- **VPS (Hetzner, Contabo):** por encima del tope con IVA o con vCPU compartidas, promociones y administración propia.
- **Reranker por API de pago:** envía consultas y fragmentos a un tercero y cambia la configuración evaluada.
- **Oracle Cloud Always Free:** exige verificar una tarjeta; además, administración de VM y TLS.
- **Gradio Space con ZeroGPU:** gratuito, pero obliga a reestructurar el pipeline alrededor de `@spaces.GPU` y a cuotas
  de GPU por visitante; riesgo alto para el valor que aporta.
- **Embeddings y rerank vía API gratuita** para caber en 512 MB: rompe el invariante de reranker local (§1.3) y cambia
  la configuración evaluada.

## Consecuencias
- La demo pública admite preguntas libres, protegida por el rate limit y el tope del LLM; su coste real se documenta
  en el README.
- El SLO se mide en el Space (ADR-004, revisión de la Fase 6).
- La v2 (demo estática) queda como plan de contingencia, no como despliegue.
- Si Qdrant Cloud se suspende entre pings, la demo responde 503 hasta reactivarlo (riesgo aceptado y documentado).

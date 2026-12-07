# ADR-006 — Despliegue 0 €: demo estática con respuestas grabadas, ejecución local y CI

- **Estado:** Aceptado (2026-12-07, decisiones del usuario D0–D4 tras la pre-revisión de Neon: ronda 1 `BLOQUEADO`
  por P0-1, ronda 2 `APROBADO CON CONDICIONES`, 0 P0)
- **Implementación:** Fase 6 (`docs/phases/FASE_6_PLAN_TICKETS.md`)
- **Sustituye:** la sección "Despliegue" de ADR-002 (un contenedor en Hugging Face Spaces).

## Contexto
ADR-002 preveía backend + frontend en un Space Docker de Hugging Face (CPU basic, 16 GB) y Qdrant Cloud Free. En la
pre-revisión de la Fase 6, Neon comprobó (y Opus lo verificó en la documentación oficial de HF) que **crear un Space
Docker o Gradio exige ahora un plan de pago (PRO)**; solo los Static Spaces son gratuitos. El backend necesita ~6–7 GB
de RAM (bge-m3 + reranker bge int8) y los hostings gratuitos sin tarjeta ofrecen 512 MB. Las opciones con más RAM
(Oracle Always Free) exigen verificar una tarjeta. AGENTS.md §1 exige coste 0 € sin tarjeta.

## Decisión
### D0 · Demo estática + sistema completo en local
- **Demo pública:** el build de React en *modo demo* (`VITE_DEMO_MODE=1`) en **GitHub Pages** (gratis en repos públicos;
  alternativa equivalente: HF Static Space). Reproduce **respuestas reales grabadas** del sistema servido (citas, traza
  frente a τ, abstenciones) y una instantánea de `/api/eval/summary`, con un aviso visible de fecha y `git_sha`. La
  entrada libre se desactiva y remite a la ejecución local.
- **Grabación:** un comando ejecuta el motor real sobre una lista fija de prompts (`frontend/src/demo/prompts.json`,
  fuente única para UI y grabador) y escribe JSON validados con los modelos Pydantic reales. Una caída del proveedor
  (`provider_error`) aborta la grabación.
- **Sistema completo:** `docker compose up` con Qdrant y una imagen `app` (multi-stage, no-root UID 1000,
  `--workers 1`, frontend servido con `app.frontend()`), modelos montados desde `data/models` (no horneados).
- **Qdrant Cloud** deja de ser necesario (sigue soportado por configuración).

### D1 · LLM primario: regla prerregistrada
Nivel B en `test` con `provider_order=gemini,groq,openrouter`. Se adopta Gemini como primario si, frente a la fila
servida B4, cumple **todo**: Citation Recall ≥ 0,800, Citation Precision ≥ 0,800, Faithfulness ≥ 0,860, Abstention F1
e2e ≥ 0,835 y menos `llm_declined` en casos contestables. Si no, se mantiene Groq y se documenta la limitación. Se
ejecuta después de D3 para no repetir el nivel B.

### D2 · Límite por IP y tope diario: retirado
Sin backend público, la demo no consume cuotas de los proveedores. Si en el futuro se publica el backend, se recupera el
diseño de la v1 del plan (comprobación antes del lock de consultas, poda de IPs y profundidad de proxies configurable).

### D3 · Latencia
Ver la revisión de la Fase 6 en ADR-004 (hardware de referencia: runner de GitHub de 2 vCPU).

### D4 · Repo público
Antes de cambiar la visibilidad: gitleaks (imagen Docker, sin dependencias nuevas) sobre todo el historial, revisión de
lo publicado e informe al usuario, que cambia la visibilidad.

### CI
- Workflow `check` en push y PR: `make check` (Python + Node), sin secretos, sin modelos ni Qdrant.
- Workflow de Pages: manual hasta que el repo sea público; después, en push a `main`. `base` de Vite configurable
  (`VITE_BASE_PATH`) para servir bajo `/<repo>/`.
- El smoke de capa 1 (modelos + índice) queda fuera del CI automático: se ejecuta en local (`make test-smoke`) y al
  medir latencia. `test_config_consistency.py` sí corre en CI dentro de `make check`.

## Alternativas descartadas
- **HF PRO (~9 $/mes):** rompe el invariante de coste 0 € del producto.
- **Oracle Cloud Always Free:** exige verificar una tarjeta; además, administración de VM y TLS.
- **Gradio Space con ZeroGPU:** gratuito, pero obliga a reestructurar el pipeline alrededor de `@spaces.GPU` y a cuotas
  de GPU por visitante; riesgo alto para el valor que aporta.
- **Embeddings y rerank vía API gratuita** para caber en 512 MB: rompe el invariante de reranker local (§1.3) y cambia
  la configuración evaluada.

## Consecuencias
- La demo pública no admite preguntas libres; el README lo explica y documenta la ejecución local en un comando.
- Las respuestas grabadas deben corresponder a la configuración servida y publicada (misma fila del ablation); se
  regraban cuando cambia.
- El SLO de la demo pasa a medirse en el runner de referencia (ADR-004, revisión de la Fase 6).

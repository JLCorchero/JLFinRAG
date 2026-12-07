# Despliegue de la demo (Hugging Face Spaces + Qdrant Cloud)

Guía del despliegue descrito en [ADR-006](adr/ADR-006-despliegue-demo-y-ci.md). La ejecución local a 0 € está en el
[README](../README.md#ejecución-local-0-).

## Piezas

| Pieza | Servicio | Notas |
|---|---|---|
| App (API + UI) | HF Space Docker `cpu-basic` (requiere HF PRO) | Imagen única de [`docker/app.Dockerfile`](../docker/app.Dockerfile), puerto 7860, modelos horneados |
| Índice | Qdrant Cloud Free (1 GB, región UE) | Alias `finrag_chunks`, 1.523 puntos |
| Reranker | Repo de modelo público [`JLCorchero/bge-reranker-v2-m3-onnx-int8`](https://huggingface.co/JLCorchero/bge-reranker-v2-m3-onnx-int8) | El repo de un Space admite 1 GB; el build lo descarga con revisión fijada y verifica el sha256 calibrado de τ |
| LLM | Groq (capa gratuita) | `PROVIDER_ORDER=groq,openrouter` |
| Keepalive | GitHub Actions [`qdrant-keepalive.yml`](../.github/workflows/qdrant-keepalive.yml) | Ping semanal: Qdrant Free suspende el clúster tras 1 semana sin uso |

## Variables y secretos

Las claves van en `.env` (local) y en *Settings → Secrets* del Space; nunca en el repo ni en el chat.

| Dónde | Nombre | Uso |
|---|---|---|
| `.env` local | `HF_TOKEN` | Subir el Space (token con escritura) |
| `.env` local | `QDRANT_URL`, `QDRANT_API_KEY` | `make index-cloud` |
| Secretos del Space | `QDRANT_URL`, `QDRANT_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` | Ejecución |
| Variable del Space | `PROVIDER_ORDER=groq,openrouter` | Cadena de proveedores |
| Secretos de GitHub | `QDRANT_URL`, `QDRANT_API_KEY` | Ping semanal |

Con `QDRANT_URL` definida en `.env`, el contenedor `ml` local apunta a Qdrant Cloud; coméntala para volver al Qdrant
local.

## Pasos

1. **Indexar en Qdrant Cloud** (reutiliza la caché de embeddings si existe):
   ```bash
   make index-cloud
   ```
2. **Validar la imagen en local** (opcional): `make space-build` ensambla el contexto del Space y construye la imagen.
3. **Subir el Space:**
   ```bash
   make deploy-space SPACE=JLCorchero/finrag
   ```
   [`scripts/deploy_space.sh`](../scripts/deploy_space.sh) ensambla el contexto desde un commit con `git archive`
   (nunca entran ficheros sin versionar como `.env`), fija `BAKE_MODELS=1` y el repo del ONNX, escribe el `README.md`
   del Space (`sdk: docker`, `app_port: 7860`) y aborta si encuentra algo con forma de clave. Exige un árbol limpio.
4. **Comprobar:** `GET /api/health` con `status: ok` y 1.523 puntos, `GET /api/eval/summary` sin filas incompletas,
   una pregunta fuera de corpus abstenida y una de DORA con cita.
5. **Latencia** (opcional):
   ```bash
   uv run python scripts/measure_space_latency.py --base-url https://jlcorchero-finrag.hf.space \
       --out eval/reports/latency_space_<fecha>.json
   ```

## Operación

- **Qdrant suspendido o borrado:** reactivar el clúster en la consola de Qdrant Cloud; si se borró, `make index-cloud`.
- **Límites de la demo:** `RATE_LIMIT_PER_MINUTE` (4) y `RATE_LIMIT_PER_DAY` (150) como variables del Space; detrás del
  proxy de HF, `RATE_LIMIT_TRUSTED_PROXIES=1` (comprobado: un `X-Forwarded-For` falso no evita el 429).
- **Keepalive caducado:** GitHub desactiva los workflows programados tras 60 días sin commits en el repo. Antes de un
  periodo largo sin cambios, revisa en *Actions* que `qdrant-keepalive.yml` sigue activo (o lánzalo a mano).
- **`/api/health`:** `llm_primary` muestra el modelo de Gemini configurado por defecto aunque la cadena del Space empiece
  por Groq; el proveedor que responde de verdad está en `llm_active_provider`.
- **Caché del LLM:** la API guarda las respuestas en `data/cache/llm` dentro del contenedor; se pierde al reiniciar el
  Space. Una pregunta repetida sale de caché (útil para los ejemplos de la UI, a tener en cuenta al medir latencia).
- **Respaldo a 0 €:** si el gasto deja de cumplir el tope, `python -m finrag.demo` regenera la demo grabada.

"""Mide la latencia de la demo desplegada con los casos de ``test`` del dataset dorado (D3, Fase 6).

Envía las preguntas en serie a ``POST /api/query`` (una consulta en curso cada vez, como en la
demo), respeta ``Retry-After`` si llega un 429 y escribe un informe JSON con p50/p95 de la latencia
total, de la capa 1 (recuperación + rerank + gate: total menos LLM y verificador) y del LLM. La
primera consulta es de calentamiento y no cuenta. La API cachea las respuestas del LLM en disco:
una pregunta repetida en el mismo arranque del Space sale de caché (``llm_ms`` casi 0). El informe
no guarda preguntas ni respuestas, solo ``case_id`` y tiempos.

Uso:
    uv run python scripts/measure_space_latency.py --base-url https://usuario-space.hf.space \
        --out eval/reports/latency_space_<fecha>.json [--limit N]

Si el Space es privado, ``HF_TOKEN`` (entorno) se envía como ``Authorization: Bearer``.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

DATASET = Path("eval/datasets/golden_v1.jsonl")
WARMUP_QUERY = "¿Qué es un incidente grave relacionado con las TIC según DORA?"


def _percentile(values: list[float], q: float) -> float:
    """Percentil con interpolación lineal (mismo criterio que ``numpy.percentile`` por defecto)."""
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def _summary(values: list[float]) -> dict[str, float | int]:
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "p50_ms": round(_percentile(values, 0.50), 1),
        "p95_ms": round(_percentile(values, 0.95), 1),
        "mean_ms": round(statistics.fmean(values), 1),
        "max_ms": round(max(values), 1),
    }


def _post(client: httpx.Client, url: str, query: str) -> tuple[httpx.Response, float]:
    """Devuelve la respuesta y el tiempo del último intento, sin las esperas por 429."""
    while True:
        t0 = time.perf_counter()
        resp = client.post(url, json={"query": query})
        wall_ms = (time.perf_counter() - t0) * 1000
        if resp.status_code != 429:
            return resp, wall_ms
        time.sleep(int(resp.headers.get("Retry-After", "15")) + 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    cases = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line]
    cases = [c for c in cases if c["split"] == "test"][: args.limit]

    headers = {}
    if token := os.environ.get("HF_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    url = args.base_url.rstrip("/") + "/api/query"

    rows: list[dict[str, object]] = []
    with httpx.Client(headers=headers, timeout=300.0) as client:
        _post(client, url, WARMUP_QUERY)
        for case in cases:
            resp, wall_ms = _post(client, url, case["question"])
            row: dict[str, object] = {
                "case_id": case["case_id"],
                "http": resp.status_code,
                "wall_ms": wall_ms,
            }
            if resp.status_code == 200:
                body = resp.json()
                gen = body.get("generation") or {}
                llm_ms = float(gen.get("llm_ms") or 0.0)
                verify_ms = float(gen.get("verify_ms") or 0.0)
                row |= {
                    "status": body["status"],
                    "abstention_reason": body.get("abstention_reason"),
                    "llm_provider": body.get("llm_provider"),
                    "latency_ms": body["latency_ms"],
                    "llm_ms": llm_ms,
                    "layer1_ms": body["latency_ms"] - llm_ms - verify_ms,
                }
            rows.append(row)
            outcome = row.get("status", row["http"])
            print(f"{case['case_id']}: {outcome} {wall_ms / 1000:.1f}s", flush=True)

    ok = [r for r in rows if r["http"] == 200]
    llm_rows = [r for r in ok if r["llm_ms"]]
    report = {
        "created_at": datetime.now(UTC).isoformat(),
        "git_sha": subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False
        ).stdout.strip(),
        "base_url": args.base_url,
        "split": "test",
        "n_cases": len(rows),
        "n_ok": len(ok),
        "total": _summary([r["latency_ms"] for r in ok]),
        "wall": _summary([r["wall_ms"] for r in ok]),
        "layer1": _summary([r["layer1_ms"] for r in ok]),
        "llm": _summary([r["llm_ms"] for r in llm_rows]),
        "rows": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("n_ok", "total", "layer1", "llm")}, indent=2))


if __name__ == "__main__":
    main()

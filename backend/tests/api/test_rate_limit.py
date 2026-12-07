"""Pruebas del límite por IP y del tope diario (T6.2, Entrega 1)."""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from pydantic import ValidationError

from finrag.api.app import create_app
from finrag.api.deps import ApiDeps
from finrag.api.rate_limit import RateDecision, RateLimiter, client_ip
from finrag.contracts.api import RateLimitedResponse

REPO_ROOT = Path(__file__).resolve().parents[3]
QUERY = "Consulta privada para probar el límite 7192"
RATE_LIMIT_DETAIL = (
    "Has alcanzado el límite de consultas de la demo. Inténtalo de nuevo en unos segundos."
)
START = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


class MutableClock:
    """Reloj controlable para probar ventanas sin esperas reales."""

    def __init__(self, value: datetime = START) -> None:
        self.value = value

    def __call__(self) -> datetime:
        return self.value

    def advance(self, delta: timedelta) -> None:
        self.value += delta


class AlwaysDenyLimiter:
    """Doble que simula un limitador agotado para probar rutas que deben omitirlo."""

    def check(self, ip: str) -> RateDecision:
        return RateDecision(allowed=False, retry_after_s=9)


def make_limiter(
    clock: MutableClock,
    *,
    per_minute: int = 4,
    per_day: int = 150,
    max_ips: int = 10_000,
) -> RateLimiter:
    return RateLimiter(
        per_minute=per_minute,
        per_day=per_day,
        max_ips=max_ips,
        clock=clock,
    )


def deps_with_limiter(fake_deps: ApiDeps, limiter: RateLimiter) -> ApiDeps:
    return replace(fake_deps, rate_limiter=limiter, trusted_proxies=1)


def make_request(forwarded_for: str | None = None) -> Request:
    headers = []
    if forwarded_for is not None:
        headers.append((b"x-forwarded-for", forwarded_for.encode("latin-1")))
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/query",
            "raw_path": b"/api/query",
            "query_string": b"",
            "headers": headers,
            "client": ("198.51.100.24", 1234),
            "server": ("testserver", 80),
        }
    )


def test_frontera_por_ip_429_retorna_retry_after_y_no_afecta_otra_ip(
    fake_deps: ApiDeps,
) -> None:
    clock = MutableClock()
    deps = deps_with_limiter(fake_deps, make_limiter(clock, per_minute=4))

    with TestClient(create_app(deps)) as client:
        first_four = [
            client.post(
                "/api/query",
                json={"query": QUERY},
                headers={"X-Forwarded-For": "203.0.113.7"},
            )
            for _ in range(4)
        ]
        fifth = client.post(
            "/api/query",
            json={"query": QUERY},
            headers={"X-Forwarded-For": "203.0.113.7"},
        )
        other_ip = client.post(
            "/api/query",
            json={"query": QUERY},
            headers={"X-Forwarded-For": "203.0.113.8"},
        )

    assert [response.status_code for response in first_four] == [200, 200, 200, 200]
    assert fifth.status_code == 429
    body = RateLimitedResponse.model_validate(fifth.json())
    assert int(fifth.headers["Retry-After"]) >= 1
    assert int(fifth.headers["Retry-After"]) == body.retry_after_s
    assert other_ip.status_code == 200


def test_ventana_deslizante_expira_en_60_segundos_y_no_antes() -> None:
    clock = MutableClock()
    limiter = make_limiter(clock, per_minute=1)

    assert limiter.check("203.0.113.1").allowed is True
    clock.advance(timedelta(seconds=59))
    still_limited = limiter.check("203.0.113.1")
    assert still_limited.allowed is False
    assert still_limited.retry_after_s == 1
    clock.advance(timedelta(seconds=1))
    assert limiter.check("203.0.113.1").allowed is True


def test_tope_diario_utc_se_reinicia_a_medianoche() -> None:
    clock = MutableClock(datetime(2026, 12, 7, 23, 59, 58, tzinfo=UTC))
    limiter = make_limiter(clock, per_day=3)

    for ip in ("192.0.2.1", "192.0.2.2", "192.0.2.3"):
        assert limiter.check(ip).allowed is True
    denied = limiter.check("192.0.2.4")
    assert denied == RateDecision(allowed=False, retry_after_s=2)

    clock.advance(timedelta(seconds=2))
    assert clock.value == datetime(2026, 12, 8, 0, 0, tzinfo=UTC)
    assert limiter.check("192.0.2.4").allowed is True


def test_denegada_por_ip_no_consume_cupo() -> None:
    clock = MutableClock()
    limiter = make_limiter(clock, per_minute=4)
    for second in (0, 10, 20, 30):
        clock.value = START + timedelta(seconds=second)
        assert limiter.check("198.51.100.8").allowed is True

    clock.value = START + timedelta(seconds=59)
    assert limiter.check("198.51.100.8").allowed is False
    clock.advance(timedelta(seconds=1))

    # La marca inicial ya caducó; si el rechazo se hubiera contado, seguiría habiendo cuatro.
    assert limiter.check("198.51.100.8").allowed is True


def test_validacion_422_no_consume_cupo_y_las_cuatro_validas_pasan(
    fake_deps: ApiDeps, fake_engine
) -> None:
    clock = MutableClock()
    deps = deps_with_limiter(fake_deps, make_limiter(clock, per_minute=4))

    with TestClient(create_app(deps)) as client:
        invalid = [client.post("/api/query", json={"query": ""}) for _ in range(4)]
        valid = [client.post("/api/query", json={"query": QUERY}) for _ in range(4)]
        fifth_valid = client.post("/api/query", json={"query": QUERY})

    assert [response.status_code for response in invalid] == [422, 422, 422, 422]
    assert [response.status_code for response in valid] == [200, 200, 200, 200]
    assert fifth_valid.status_code == 429
    assert len(fake_engine.requests) == 4


def test_rechazo_se_comprueba_antes_de_adquirir_query_lock(fake_deps: ApiDeps) -> None:
    deps = replace(fake_deps, rate_limiter=AlwaysDenyLimiter())  # type: ignore[arg-type]
    client = TestClient(create_app(deps))
    client.__enter__()
    lock = client.app.state.query_lock
    lock.acquire()
    result: list[int] = []
    worker = threading.Thread(
        target=lambda: result.append(client.post("/api/query", json={"query": QUERY}).status_code),
        daemon=True,
    )
    try:
        worker.start()
        worker.join(timeout=2)
        returned_without_lock = not worker.is_alive()
    finally:
        lock.release()
        worker.join(timeout=2)
        client.__exit__(None, None, None)

    assert returned_without_lock is True
    assert result == [429]


def test_health_y_eval_summary_ignoran_el_limitador_agotado(fake_deps: ApiDeps) -> None:
    deps = replace(
        fake_deps,
        manifest_path=REPO_ROOT / "eval/config/ablation_manifest.yaml",
        reports_dir=REPO_ROOT / "eval/reports",
        rate_limiter=AlwaysDenyLimiter(),  # type: ignore[arg-type]
    )
    with TestClient(create_app(deps)) as client:
        health = client.get("/api/health", headers={"X-Forwarded-For": "203.0.113.7"})
        summary = client.get("/api/eval/summary", headers={"X-Forwarded-For": "203.0.113.7"})

    assert health.status_code == 200
    assert summary.status_code == 200


@pytest.mark.parametrize(
    ("forwarded_for", "trusted_proxies", "expected"),
    [
        (None, 1, "198.51.100.24"),
        ("a", 1, "a"),
        ("a, b, c", 1, "c"),
        ("a, b, c", 2, "b"),
        ("a", 2, "a"),
        ("a, b", 0, "198.51.100.24"),
        (" a , b ", 1, "b"),
    ],
    ids=["sin-cabecera", "una-n1", "tres-n1", "tres-n2", "menos-de-n", "n-cero", "espacios"],
)
def test_client_ip_respeta_cabecera_y_profundidad_de_proxies(
    forwarded_for: str | None, trusted_proxies: int, expected: str
) -> None:
    assert client_ip(make_request(forwarded_for), trusted_proxies) == expected


def test_poda_lru_y_elimina_ips_caducadas() -> None:
    clock = MutableClock()
    limiter = make_limiter(clock, per_minute=1, max_ips=3)
    for index in range(4):
        clock.value = START + timedelta(seconds=index)
        assert limiter.check(f"198.51.100.{index + 1}").allowed is True

    assert limiter.tracked_ips() == 3
    clock.value = START + timedelta(seconds=4)
    assert limiter.check("198.51.100.2").allowed is False
    assert limiter.check("198.51.100.1").allowed is True
    assert limiter.tracked_ips() == 3

    clock.advance(timedelta(seconds=61))
    limiter.check("203.0.113.99")
    assert limiter.tracked_ips() == 1


def test_429_valida_contrato_y_logs_no_exponen_ip_ni_consulta(
    fake_deps: ApiDeps, caplog: pytest.LogCaptureFixture
) -> None:
    deps = replace(fake_deps, rate_limiter=AlwaysDenyLimiter())  # type: ignore[arg-type]
    caplog.set_level(logging.WARNING)

    with TestClient(create_app(deps)) as client:
        response = client.post(
            "/api/query",
            json={"query": QUERY},
            headers={"X-Forwarded-For": "203.0.113.7"},
        )

    assert response.status_code == 429
    body = RateLimitedResponse.model_validate(response.json())
    assert body.detail == RATE_LIMIT_DETAIL
    assert "203.0.113.7" not in caplog.text
    assert QUERY not in caplog.text
    assert "203.0.113.7" not in response.text
    assert QUERY not in response.text


def test_rate_limited_response_rechaza_valores_invalidos_y_campos_extra() -> None:
    valid = RateLimitedResponse(detail="Límite alcanzado", retry_after_s=1)
    assert valid.model_dump() == {"detail": "Límite alcanzado", "retry_after_s": 1}
    with pytest.raises(ValidationError):
        RateLimitedResponse(detail="Límite alcanzado", retry_after_s=0)
    with pytest.raises(ValidationError):
        RateLimitedResponse(detail="Límite alcanzado", retry_after_s=1, extra="no")
    with pytest.raises(ValidationError):
        valid.retry_after_s = 2


def test_concurrencia_no_supera_cuatro_permisos_por_ip() -> None:
    limiter = make_limiter(MutableClock(), per_minute=4)
    with ThreadPoolExecutor(max_workers=20) as pool:
        decisions = list(pool.map(limiter.check, ["203.0.113.20"] * 20))

    assert sum(decision.allowed for decision in decisions) == 4
    assert all(decision.retry_after_s == 0 for decision in decisions if decision.allowed)


def test_rate_limiter_none_conserva_compatibilidad_sin_limite(fake_deps: ApiDeps) -> None:
    assert fake_deps.rate_limiter is None
    with TestClient(create_app(fake_deps)) as client:
        responses = [client.post("/api/query", json={"query": QUERY}) for _ in range(10)]
    assert [response.status_code for response in responses] == [200] * 10


def test_openapi_documenta_429_con_el_modelo_rate_limited_response(
    fake_deps: ApiDeps,
) -> None:
    operation = create_app(fake_deps).openapi()["paths"]["/api/query"]["post"]
    response_429 = operation["responses"].get("429")

    assert response_429 is not None
    assert response_429["content"]["application/json"]["schema"]["$ref"] == (
        "#/components/schemas/RateLimitedResponse"
    )


def test_tope_diario_agotado_prevalece_sobre_el_limite_por_minuto() -> None:
    """P2-1 (Fase 6): con ambos cupos agotados, Retry-After apunta a medianoche UTC, no a ≤ 60 s."""
    clock = MutableClock(datetime(2026, 12, 7, 12, 0, 0, tzinfo=UTC))
    limiter = make_limiter(clock, per_minute=2, per_day=2)

    assert limiter.check("192.0.2.1").allowed is True
    assert limiter.check("192.0.2.1").allowed is True
    denied = limiter.check("192.0.2.1")
    assert denied == RateDecision(allowed=False, retry_after_s=12 * 3600)

"""Humo de RRF en modo local de qdrant-client (sin servidor, sin marcadores).

Comprueba que `Rrf(k=...)` se respeta en `QdrantClient(":memory:")` y que coincide
con la implementación de referencia `reciprocal_rank_fusion`. Si el modo local
ignorara `k`, estas aserciones fallarían.
"""

from qdrant_client import QdrantClient, models
from qdrant_client.hybrid.fusion import reciprocal_rank_fusion

# Denso: A > B > C > D > E > F. Disperso: F > A > B > C > D > E.
# Con k=60 y k=2 el orden fusionado difiere (verificado en el probe del Orquestador).
DENSE_VALUE = {"A": 6.0, "B": 5.0, "C": 4.0, "D": 3.0, "E": 2.0, "F": 1.0}
SPARSE_VALUE = {"F": 6.0, "A": 5.0, "B": 4.0, "C": 3.0, "D": 2.0, "E": 1.0}
NAMES = ["A", "B", "C", "D", "E", "F"]


def _client() -> QdrantClient:
    client = QdrantClient(":memory:")
    client.create_collection(
        "rrf",
        vectors_config={"dense": models.VectorParams(size=2, distance=models.Distance.DOT)},
        sparse_vectors_config={"sparse": models.SparseVectorParams()},
    )
    client.upsert(
        "rrf",
        [
            models.PointStruct(
                id=i,
                vector={
                    "dense": [DENSE_VALUE[name], 0.0],
                    "sparse": models.SparseVector(indices=[0], values=[SPARSE_VALUE[name]]),
                },
            )
            for i, name in enumerate(NAMES)
        ],
    )
    return client


def _fused_native(client: QdrantClient, k: int) -> list[str]:
    result = client.query_points(
        "rrf",
        prefetch=[
            models.Prefetch(query=[1.0, 0.0], using="dense", limit=6),
            models.Prefetch(
                query=models.SparseVector(indices=[0], values=[1.0]), using="sparse", limit=6
            ),
        ],
        query=models.RrfQuery(rrf=models.Rrf(k=k)),
        limit=6,
    )
    return [NAMES[p.id] for p in result.points]


def test_rrf_k_se_respeta_en_modo_local_y_coincide_con_referencia() -> None:
    client = _client()

    orden_k60 = _fused_native(client, k=60)
    orden_k2 = _fused_native(client, k=2)

    # 1) El modo local respeta k: los órdenes son distintos.
    assert orden_k60 != orden_k2, f"El modo local ignora k: k=60 y k=2 dan {orden_k60}"
    assert orden_k60 == ["A", "B", "F", "C", "D", "E"]
    assert orden_k2 == ["A", "F", "B", "C", "D", "E"]

    # 2) El orden de k=60 coincide con la fusión de referencia de qdrant-client.
    dense = client.query_points("rrf", query=[1.0, 0.0], using="dense", limit=6).points
    sparse = client.query_points(
        "rrf", query=models.SparseVector(indices=[0], values=[1.0]), using="sparse", limit=6
    ).points
    referencia = reciprocal_rank_fusion([dense, sparse], limit=6, ranking_constant_k=60)
    assert [NAMES[p.id] for p in referencia] == orden_k60

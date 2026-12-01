"""Tests de la caché de embeddings del corpus (``save_embeddings``/``load_embeddings``)."""

from __future__ import annotations

from pathlib import Path

import pytest

from finrag.retrieval.embedder import EmbeddedText
from finrag.retrieval.embedding_cache import load_embeddings, save_embeddings
from tests.retrieval.fakes import FakeEmbedder


def _assert_embeddings_iguales(cargados: list[EmbeddedText], esperados: list[EmbeddedText]) -> None:
    """Compara embeddings tolerando la pérdida de precisión float32 del ``.npz``."""
    assert len(cargados) == len(esperados)
    for cargado, esperado in zip(cargados, esperados, strict=True):
        assert cargado.dense == pytest.approx(esperado.dense, abs=1e-6)
        assert cargado.sparse_indices == esperado.sparse_indices
        assert cargado.sparse_values == pytest.approx(esperado.sparse_values, abs=1e-6)


def _fixture_embeddings() -> tuple[list[str], list[EmbeddedText]]:
    """Tres embeddings: uno disperso, otro disperso vacío y otro de una sola dimensión."""
    chunk_ids = ["c1", "c2", "c3"]
    embeddings = [
        EmbeddedText(
            dense=(0.5, 0.5, 0.0, 0.0),
            sparse_indices=(1, 3),
            sparse_values=(0.5, 0.5),
        ),
        EmbeddedText(dense=(1.0, 0.0, 0.0, 0.0), sparse_indices=(), sparse_values=()),
        EmbeddedText(
            dense=(0.0, 0.0, 1.0, 0.0),
            sparse_indices=(7,),
            sparse_values=(1.0,),
        ),
    ]
    return chunk_ids, embeddings


def test_save_load_round_trip(tmp_path: Path) -> None:
    """Ida y vuelta ``save → load`` idéntica, incluido un disperso vacío."""
    chunk_ids, embeddings = _fixture_embeddings()
    ruta = tmp_path / "embeddings.npz"

    save_embeddings(ruta, chunk_ids, embeddings)
    cargados = load_embeddings(ruta, chunk_ids)

    _assert_embeddings_iguales(cargados, embeddings)


def test_load_rechaza_ids_desordenados(tmp_path: Path) -> None:
    """``load`` lanza ``ValueError`` si los ids guardados no coinciden en orden."""
    chunk_ids, embeddings = _fixture_embeddings()
    ruta = tmp_path / "embeddings.npz"
    save_embeddings(ruta, chunk_ids, embeddings)

    with pytest.raises(ValueError, match="chunk_ids guardados"):
        load_embeddings(ruta, ["c1", "c3", "c2"])


def test_load_rechaza_ids_distintos(tmp_path: Path) -> None:
    """``load`` lanza ``ValueError`` si los ids guardados difieren en valor."""
    chunk_ids, embeddings = _fixture_embeddings()
    ruta = tmp_path / "embeddings.npz"
    save_embeddings(ruta, chunk_ids, embeddings)

    with pytest.raises(ValueError, match="chunk_ids guardados"):
        load_embeddings(ruta, ["c1", "c2", "otro"])


def test_save_no_deja_fichero_temporal(tmp_path: Path) -> None:
    """Tras ``save`` no queda ningún fichero temporal junto al ``.npz``."""
    chunk_ids, embeddings = _fixture_embeddings()
    ruta = tmp_path / "subdir" / "embeddings.npz"

    save_embeddings(ruta, chunk_ids, embeddings)

    directorio = ruta.parent
    assert ruta.exists()
    assert [p.name for p in directorio.iterdir()] == ["embeddings.npz"]


def test_save_rechaza_longitudes_distintas(tmp_path: Path) -> None:
    """``save`` falla si ``chunk_ids`` y ``embeddings`` no tienen la misma longitud."""
    chunk_ids, embeddings = _fixture_embeddings()
    with pytest.raises(ValueError, match="misma longitud"):
        save_embeddings(tmp_path / "x.npz", chunk_ids[:2], embeddings)


def test_save_round_trip_con_fake_embedder(tmp_path: Path) -> None:
    """Round-trip de un ``FakeEmbedder`` real (denso y disperso con varias longitudes)."""
    embedder = FakeEmbedder(dim=8)
    textos = ["notificación de incidentes graves", "copias de seguridad", "???"]
    chunk_ids = ["a", "b", "c"]
    embeddings = embedder.encode_documents(textos)

    ruta = tmp_path / "fake.npz"
    save_embeddings(ruta, chunk_ids, embeddings)
    _assert_embeddings_iguales(load_embeddings(ruta, chunk_ids), embeddings)


def test_save_es_legible_con_allow_pickle_false(tmp_path: Path) -> None:
    """El fichero guardado se puede leer con ``np.load(..., allow_pickle=False)``.

    Regresión de seguridad: una caché manipulada no debe poder ejecutar código,
    por lo que ``chunk_ids`` se guarda como unicode (no como object/pickle).
    """
    import numpy as np

    chunk_ids, embeddings = _fixture_embeddings()
    ruta = tmp_path / "seguro.npz"
    save_embeddings(ruta, chunk_ids, embeddings)

    with np.load(ruta, allow_pickle=False) as datos:
        assert [str(c) for c in datos["chunk_ids"]] == chunk_ids
        assert datos["dense"].shape[0] == len(chunk_ids)


def test_load_rechaza_dense_truncado(tmp_path: Path) -> None:
    """P1-7: ``dense`` con menos filas que ``chunk_ids`` lanza ``ValueError``."""
    import numpy as np

    ruta = tmp_path / "truncado.npz"
    np.savez(
        ruta,
        chunk_ids=np.asarray(["c1", "c2"], dtype=np.str_),
        dense=np.asarray([[1.0, 0.0]], dtype=np.float32),
        offsets=np.asarray([0, 0, 0], dtype=np.int64),
        indices=np.asarray([], dtype=np.int64),
        values=np.asarray([], dtype=np.float32),
    )
    with pytest.raises(ValueError, match="dense"):
        load_embeddings(ruta, ["c1", "c2"])


def test_load_rechaza_offsets_invalido(tmp_path: Path) -> None:
    """P1-7: ``offsets`` no monótono o con longitud incorrecta lanza ``ValueError``."""
    import numpy as np

    ruta = tmp_path / "offsets.npz"
    np.savez(
        ruta,
        chunk_ids=np.asarray(["c1", "c2"], dtype=np.str_),
        dense=np.asarray([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32),
        offsets=np.asarray([0, 2, 1], dtype=np.int64),
        indices=np.asarray([1], dtype=np.int64),
        values=np.asarray([0.5], dtype=np.float32),
    )
    with pytest.raises(ValueError, match="offsets"):
        load_embeddings(ruta, ["c1", "c2"])


def test_load_rechaza_nan_y_valores_no_positivos(tmp_path: Path) -> None:
    """P1-7: ``NaN`` en ``dense`` o ``values <= 0`` lanzan ``ValueError``."""
    import numpy as np

    ruta_nan = tmp_path / "nan.npz"
    np.savez(
        ruta_nan,
        chunk_ids=np.asarray(["c1"], dtype=np.str_),
        dense=np.asarray([[float("nan"), 0.0]], dtype=np.float32),
        offsets=np.asarray([0, 0], dtype=np.int64),
        indices=np.asarray([], dtype=np.int64),
        values=np.asarray([], dtype=np.float32),
    )
    with pytest.raises(ValueError, match="no finitos"):
        load_embeddings(ruta_nan, ["c1"])

    ruta_neg = tmp_path / "neg.npz"
    np.savez(
        ruta_neg,
        chunk_ids=np.asarray(["c1"], dtype=np.str_),
        dense=np.asarray([[1.0, 0.0]], dtype=np.float32),
        offsets=np.asarray([0, 1], dtype=np.int64),
        indices=np.asarray([0], dtype=np.int64),
        values=np.asarray([0.0], dtype=np.float32),
    )
    with pytest.raises(ValueError, match="estrictamente positivos"):
        load_embeddings(ruta_neg, ["c1"])


def test_load_rechaza_fichero_corrupto_y_pickle(tmp_path: Path) -> None:
    """P1-7: un ``.npz`` corrupto o con array ``object`` (pickle) lanza ``ValueError``."""
    import numpy as np

    corrupto = tmp_path / "corrupto.npz"
    corrupto.write_bytes(b"no-es-un-zip-valido")
    with pytest.raises(ValueError, match="caché de embeddings inválida"):
        load_embeddings(corrupto, ["c1"])

    con_pickle = tmp_path / "pickle.npz"
    np.savez(
        con_pickle,
        chunk_ids=np.asarray(["c1"], dtype=object),
        dense=np.asarray([[1.0, 0.0]], dtype=np.float32),
        offsets=np.asarray([0, 0], dtype=np.int64),
        indices=np.asarray([], dtype=np.int64),
        values=np.asarray([], dtype=np.float32),
    )
    with pytest.raises(ValueError, match="caché de embeddings inválida"):
        load_embeddings(con_pickle, ["c1"])

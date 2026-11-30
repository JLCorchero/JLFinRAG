"""Test end-to-end de la CLI de ingesta (T1.7) sobre el corpus mínimo offline. Sin red."""

from __future__ import annotations

import json

import pytest

from finrag.contracts import LegalChunk
from finrag.ingest import __main__ as cli
from finrag.ingest.stats import sha256_of
from tests.ingest.conftest import MiniCorpus, WordTokenCounter


def _cli_args(corpus: MiniCorpus, comando: str) -> list[str]:
    return [
        comando,
        "--catalog",
        str(corpus.catalog),
        "--raw-dir",
        str(corpus.raw_dir),
        "--lock-file",
        str(corpus.lock),
        "--processed-dir",
        str(corpus.processed),
        "--stats-path",
        str(corpus.stats),
    ]


def _run_parse(corpus: MiniCorpus) -> int:
    return cli.main(_cli_args(corpus, "parse"), counter_factory=WordTokenCounter)


def test_parse_genera_los_tres_ficheros_y_el_stats(mini_corpus: MiniCorpus, capsys) -> None:
    assert _run_parse(mini_corpus) == 0

    chunks_path = mini_corpus.processed / "chunks.jsonl"
    skipped_path = mini_corpus.processed / "skipped.jsonl"
    summary_path = mini_corpus.processed / "ingest_summary.json"
    assert chunks_path.exists()
    assert skipped_path.exists()
    assert summary_path.exists()
    assert mini_corpus.stats.exists()

    lines = chunks_path.read_text(encoding="utf-8").splitlines()
    assert lines, "chunks.jsonl vacío"
    chunks = [LegalChunk.model_validate_json(line) for line in lines]
    assert {c.doc_id for c in chunks} == {"32022R2554", "BOE-A-2016-1238"}

    for line in skipped_path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        assert set(record) == {"doc_id", "unit_id", "reason"}

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["chunks_sha256"] == sha256_of(chunks_path)
    assert summary["chunks_total"] == len(chunks)
    assert [d["doc_id"] for d in summary["documentos"]] == ["32022R2554", "BOE-A-2016-1238"]

    stats_md = mini_corpus.stats.read_text(encoding="utf-8")
    assert "# Estadísticas del corpus FinRAG" in stats_md
    assert summary["chunks_sha256"] in stats_md

    assert "chunks.jsonl sha256=" in capsys.readouterr().out


def test_parse_es_determinista_byte_a_byte(mini_corpus: MiniCorpus) -> None:
    assert _run_parse(mini_corpus) == 0
    primero = (mini_corpus.processed / "chunks.jsonl").read_bytes()
    assert _run_parse(mini_corpus) == 0
    segundo = (mini_corpus.processed / "chunks.jsonl").read_bytes()
    assert primero == segundo


def test_chunks_siguen_el_orden_del_catalogo(mini_corpus: MiniCorpus) -> None:
    assert _run_parse(mini_corpus) == 0
    texto = (mini_corpus.processed / "chunks.jsonl").read_text(encoding="utf-8")
    chunks = [LegalChunk.model_validate_json(line) for line in texto.splitlines()]
    doc_ids = [c.doc_id for c in chunks]
    primero_boe = doc_ids.index("BOE-A-2016-1238")
    assert all(d == "32022R2554" for d in doc_ids[:primero_boe])
    assert all(d == "BOE-A-2016-1238" for d in doc_ids[primero_boe:])
    orden_unidades = [(c.unit_id, c.sub_chunk_index) for c in chunks]
    assert len(orden_unidades) == len(set(orden_unidades)), "chunk_id no estable por unidad"


def test_parse_sin_raw_falla_y_sugiere_download(
    mini_corpus: MiniCorpus, capsys: pytest.CaptureFixture[str]
) -> None:
    (mini_corpus.raw_dir / "32022R2554.html").unlink()

    assert _run_parse(mini_corpus) == 1

    err = capsys.readouterr().err
    assert "ERROR" in err
    assert "download" in err
    assert not (mini_corpus.processed / "chunks.jsonl").exists()


def test_parse_con_raw_alterado_falla_contra_el_lock(
    mini_corpus: MiniCorpus, capsys: pytest.CaptureFixture[str]
) -> None:
    (mini_corpus.raw_dir / "BOE-A-2016-1238.xml").write_bytes(b"<alterado/>")

    assert _run_parse(mini_corpus) == 1

    assert "sha256" in capsys.readouterr().err


def test_all_ejecuta_download_y_luego_parse(
    mini_corpus: MiniCorpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    llamadas: list[dict[str, object]] = []

    def fake_download(**kwargs: object) -> int:
        llamadas.append(dict(kwargs))
        return 0

    monkeypatch.setattr(cli, "run_download", fake_download)

    assert cli.main(_cli_args(mini_corpus, "all"), counter_factory=WordTokenCounter) == 0

    assert len(llamadas) == 1
    assert llamadas[0]["force"] is False
    assert (mini_corpus.processed / "chunks.jsonl").exists()


def test_all_no_parsea_si_download_falla(
    mini_corpus: MiniCorpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "run_download", lambda **_: 1)

    assert cli.main(_cli_args(mini_corpus, "all"), counter_factory=WordTokenCounter) == 1

    assert not (mini_corpus.processed / "chunks.jsonl").exists()


def test_download_reenvia_flags_a_la_descarga(
    mini_corpus: MiniCorpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    capturadas: dict[str, object] = {}

    def fake_download(**kwargs: object) -> int:
        capturadas.update(kwargs)
        return 0

    monkeypatch.setattr(cli, "run_download", fake_download)

    args = [*_cli_args(mini_corpus, "download"), "--force", "--update-lock"]
    assert cli.main(args, counter_factory=WordTokenCounter) == 0

    assert capturadas["force"] is True
    assert capturadas["update_lock"] is True
    assert capturadas["lock_path"] == mini_corpus.lock
    assert not (mini_corpus.processed / "chunks.jsonl").exists(), "download no debe parsear"


def test_comando_desconocido_es_error_de_argparse() -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["reindexar"])
    assert exc.value.code == 2

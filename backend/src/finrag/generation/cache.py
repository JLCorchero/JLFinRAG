"""Caché en disco para respuestas LLM validadas, sin ``pickle`` y con escritura atómica (D7)."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from finrag.generation.config import SchemaMode

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CacheEntry:
    """Entrada recuperada de ``LLMCache`` con el modelo real que sirvió la respuesta."""

    text: str
    served_model: str | None = None


class LLMCache:
    """Caché en disco ``data/cache/llm/{sha256}.json`` por proveedor y modelo."""

    def __init__(self, cache_dir: Path) -> None:
        self._cache_dir = Path(cache_dir)

    @property
    def cache_dir(self) -> Path:
        return self._cache_dir

    def make_key(
        self,
        *,
        provider: str,
        model: str,
        prompt_version: str,
        messages: Sequence[Mapping[str, str]],
        schema_name: str,
        schema_mode: SchemaMode,
        schema_json: Mapping[str, Any] | None = None,
        extra_body: Mapping[str, Any] | None = None,
    ) -> str:
        """Calcula la clave SHA-256 determinista según D7."""
        payload: dict[str, Any] = {
            "provider": provider,
            "model": model,
            "prompt_version": prompt_version,
            "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
            "schema_name": schema_name,
            "schema_mode": schema_mode.value,
        }
        if schema_json is not None:
            canonical_schema = json.dumps(
                schema_json, sort_keys=True, ensure_ascii=False, separators=(",", ":")
            )
            payload["schema_hash"] = hashlib.sha256(canonical_schema.encode("utf-8")).hexdigest()
        if extra_body is not None:
            payload["extra_body"] = extra_body
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _entry_path(self, key: str) -> Path:
        return self._cache_dir / f"{key}.json"

    def get_entry(self, key: str) -> CacheEntry | None:
        """Devuelve la entrada cacheada (texto y ``served_model``) o ``None`` si falta/corrupta."""
        path = self._entry_path(key)
        if not path.is_file():
            return None
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Entrada de caché corrupta en %s; se ignora.", path)
            return None
        if not isinstance(data, dict) or not isinstance(data.get("text"), str):
            logger.warning("Formato inválido en entrada de caché %s; se ignora.", path)
            return None
        raw_served = data.get("served_model")
        served_model = raw_served if isinstance(raw_served, str) and raw_served.strip() else None
        return CacheEntry(text=data["text"], served_model=served_model)

    def get(self, key: str) -> str | None:
        """Devuelve el JSON cacheado o ``None`` si no existe o está corrupto."""
        entry = self.get_entry(key)
        return entry.text if entry is not None else None

    def put(self, key: str, value: str, *, served_model: str | None = None) -> None:
        """Persiste ``value`` (y ``served_model`` opcional) mediante escritura atómica."""
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        target = self._entry_path(key)
        entry_payload: dict[str, Any] = {"text": value}
        if served_model is not None:
            entry_payload["served_model"] = served_model
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._cache_dir,
                prefix=f".{key}.",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp_path = Path(tmp.name)
                json.dump(entry_payload, tmp, ensure_ascii=False)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp_path, target)
            tmp_path = None
        finally:
            if tmp_path is not None and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

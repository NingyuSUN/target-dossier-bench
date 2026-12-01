"""Deterministic disk-cached HTTP & GraphQL fetcher storing raw responses outside git."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import requests

USER_AGENT = "TargetDossierBench/0.1 (Academic BioAI Benchmark; deterministic provenance)"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_sha256(obj: Any) -> str:
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return sha256_bytes(blob)


class CachedHttpClient:
    """Caches raw JSON responses under `cache_dir` keyed by request SHA-256."""

    def __init__(self, cache_dir: Path, timeout: int = 30, max_retries: int = 4) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    def _cache_path(self, namespace: str, key_payload: dict[str, Any]) -> Path:
        ns_dir = self.cache_dir / namespace
        ns_dir.mkdir(parents=True, exist_ok=True)
        digest = canonical_sha256(key_payload)[:24]
        return ns_dir / f"{digest}.json"

    def get_json(
        self,
        namespace: str,
        url: str,
        params: dict[str, Any] | None = None,
    ) -> tuple[Any, str]:
        key = {"method": "GET", "url": url, "params": params or {}}
        cpath = self._cache_path(namespace, key)
        if cpath.is_file():
            raw = cpath.read_bytes()
            return json.loads(raw.decode("utf-8")), sha256_bytes(raw)

        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout)
                if resp.status_code == 404:
                    payload: Any = {}
                else:
                    resp.raise_for_status()
                    payload = resp.json()
                serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
                cpath.write_bytes(serialized)
                return payload, sha256_bytes(serialized)
            except Exception as err:  # noqa: BLE001
                last_err = err
                if attempt < self.max_retries:
                    time.sleep(1.5 * attempt)
        raise RuntimeError(f"GET {url} failed after {self.max_retries} attempts: {last_err}")

    def post_graphql(
        self,
        namespace: str,
        url: str,
        query: str,
        variables: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], str]:
        key = {"method": "POST_GQL", "url": url, "query": " ".join(query.split()), "variables": variables or {}}
        cpath = self._cache_path(namespace, key)
        if cpath.is_file():
            raw = cpath.read_bytes()
            return json.loads(raw.decode("utf-8")), sha256_bytes(raw)

        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.post(
                    url,
                    json={"query": query, "variables": variables or {}},
                    timeout=self.timeout,
                )
                resp.raise_for_status()
                payload = resp.json()
                if payload.get("errors"):
                    raise RuntimeError(f"GraphQL errors from {url}: {payload['errors'][:2]}")
                serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
                cpath.write_bytes(serialized)
                return payload, sha256_bytes(serialized)
            except Exception as err:  # noqa: BLE001
                last_err = err
                if attempt < self.max_retries:
                    time.sleep(1.5 * attempt)
        raise RuntimeError(f"GraphQL {url} failed after {self.max_retries} attempts: {last_err}")

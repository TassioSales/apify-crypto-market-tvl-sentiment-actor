"""Unit and live smoke tests for Crypto Fear & Greed & DeFi TVL Actor."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from src.main import (
    fetch_crypto_market_snapshot,
    normalize_chains_tvl,
    normalize_fng_items,
)

ROOT = Path(__file__).resolve().parents[1]


def test_actor_schemas_are_valid_json() -> None:
    actor_cfg = json.loads((ROOT / ".actor" / "actor.json").read_text(encoding="utf-8"))
    out_cfg = json.loads((ROOT / ".actor" / "output_schema.json").read_text(encoding="utf-8"))
    inp_cfg = json.loads((ROOT / ".actor" / "input_schema.json").read_text(encoding="utf-8"))
    ds_cfg = json.loads((ROOT / ".actor" / "dataset_schema.json").read_text(encoding="utf-8"))

    assert actor_cfg["actorSpecification"] == 1
    assert out_cfg["actorOutputSchemaVersion"] == 1
    assert inp_cfg["schemaVersion"] == 1
    assert "overview" in ds_cfg["views"]


def test_normalize_fng_and_chains_tvl() -> None:
    fng = normalize_fng_items(
        [
            {"value": "68", "value_classification": "Greed", "timestamp": "1764979200"},
            {"value": "61", "value_classification": "Greed", "timestamp": "1764892800"},
        ],
        "https://api.alternative.me/fng/",
        "2026-12-06T00:00:00Z",
    )
    assert len(fng) == 2
    assert fng[0]["value"] == 68
    assert fng[0]["delta_vs_prev_day"] == 7

    chains = normalize_chains_tvl(
        [
            {"name": "Solana", "tokenSymbol": "SOL", "tvl": 200.0},
            {"name": "Ethereum", "tokenSymbol": "ETH", "tvl": 800.0},
            {"name": "Empty", "tokenSymbol": "ZERO", "tvl": 0.0},
        ],
        top_chains=5,
        source_url="https://api.llama.fi/v2/chains",
        fetched_at="2026-12-06T00:00:00Z",
    )
    assert len(chains) == 2
    assert chains[0]["name"] == "Ethereum"
    assert chains[0]["rank"] == 1
    assert chains[0]["tvl_share_pct"] == 80.0
    assert chains[1]["tvl_share_pct"] == 20.0


@pytest.mark.asyncio
async def test_fetch_crypto_market_snapshot_mocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "alternative.me" in url:
            return httpx.Response(200, json={"data": [{"value": "55", "value_classification": "Neutral", "timestamp": "1764979200"}]})
        if "coinpaprika.com" in url:
            return httpx.Response(200, json={"market_cap_usd": 3100000000000, "volume_24h_usd": 120000000000, "bitcoin_dominance_percentage": 56.2})
        if "llama.fi" in url:
            return httpx.Response(200, json=[{"name": "Solana", "tokenSymbol": "SOL", "tvl": 9500000000}])
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        rows = await fetch_crypto_market_snapshot(fng_days=1, top_chains=10, client=client)

    assert [r["record_type"] for r in rows] == ["fear_greed_index", "global_market", "defi_chain_tvl"]
    assert rows[1]["bitcoin_dominance_pct"] == 56.2
    assert rows[2]["name"] == "Solana"


@pytest.mark.asyncio
async def test_live_crypto_snapshot_smoke() -> None:
    rows = await fetch_crypto_market_snapshot(fng_days=2, top_chains=5)
    types = {r["record_type"] for r in rows}
    assert "fear_greed_index" in types
    assert "global_market" in types
    assert "defi_chain_tvl" in types

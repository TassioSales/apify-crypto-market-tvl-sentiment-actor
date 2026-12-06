"""Crypto Fear & Greed, Global Market & DeFi Chains TVL Scraper Actor."""

from __future__ import annotations

import logging
import sys
from datetime import UTC, datetime
from typing import Any

import httpx

try:
    from apify import Actor
except ImportError:  # pragma: no cover
    Actor = None

FNG_API = "https://api.alternative.me/fng/"
GLOBAL_API = "https://api.coinpaprika.com/v1/global"
CHAINS_TVL_API = "https://api.llama.fi/v2/chains"


def normalize_fng_items(
    raw_items: list[dict[str, Any]], source_url: str, fetched_at: str
) -> list[dict[str, Any]]:
    """Normalize Alternative.me Fear & Greed entries into structured records."""
    parsed: list[dict[str, Any]] = []
    for entry in raw_items:
        try:
            score = int(entry.get("value"))
        except (TypeError, ValueError):
            continue
        ts_raw = entry.get("timestamp")
        date_iso = ""
        try:
            date_iso = datetime.fromtimestamp(int(ts_raw), tz=UTC).strftime("%Y-%m-%d")
        except (TypeError, ValueError, OSError):
            date_iso = str(ts_raw or "")
        parsed.append({
            "record_type": "fear_greed_index",
            "name": f"Crypto Fear & Greed ({date_iso})",
            "symbol": "FNG",
            "date": date_iso,
            "value": score,
            "classification": str(entry.get("value_classification") or "").strip(),
            "tvl_usd": None,
            "tvl_share_pct": None,
            "source_url": source_url,
            "fetched_at_utc": fetched_at,
        })

    if len(parsed) >= 2:
        parsed[0]["delta_vs_prev_day"] = parsed[0]["value"] - parsed[1]["value"]
    return parsed


def normalize_chains_tvl(
    raw_chains: list[dict[str, Any]],
    top_chains: int,
    source_url: str,
    fetched_at: str,
) -> list[dict[str, Any]]:
    """Rank blockchains by DeFi TVL USD and compute TVL share percentages."""
    valid: list[dict[str, Any]] = []
    for ch in raw_chains:
        if not isinstance(ch, dict):
            continue
        try:
            tvl = float(ch.get("tvl") or 0.0)
        except (TypeError, ValueError):
            continue
        if tvl <= 0:
            continue
        valid.append({
            "name": str(ch.get("name") or "").strip(),
            "symbol": str(ch.get("tokenSymbol") or "").strip(),
            "gecko_id": ch.get("gecko_id"),
            "chain_id": ch.get("chainId"),
            "tvl_usd": round(tvl, 2),
        })

    valid.sort(key=lambda x: x["tvl_usd"], reverse=True)
    total_tvl = sum(x["tvl_usd"] for x in valid) or 1.0
    limit = max(1, min(100, int(top_chains)))

    ranked: list[dict[str, Any]] = []
    for idx, item in enumerate(valid[:limit], 1):
        ranked.append({
            "record_type": "defi_chain_tvl",
            "rank": idx,
            "name": item["name"],
            "symbol": item["symbol"],
            "value": item["tvl_usd"],
            "classification": f"Rank #{idx}",
            "tvl_usd": item["tvl_usd"],
            "tvl_share_pct": round((item["tvl_usd"] / total_tvl) * 100.0, 4),
            "chain_id": item["chain_id"],
            "gecko_id": item["gecko_id"],
            "source_url": source_url,
            "fetched_at_utc": fetched_at,
        })
    return ranked


async def fetch_crypto_market_snapshot(
    fng_days: int = 7,
    top_chains: int = 20,
    include_global_market: bool = True,
    logger: logging.Logger | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    """Fetch Fear & Greed history, global crypto stats, and top DeFi chains TVL."""
    log = logger or logging.getLogger("CryptoMarketTvlActor")
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; CryptoMarketTvlActor/1.0)",
        "Accept": "application/json",
    }
    owns_client = client is None
    http = client or httpx.AsyncClient(headers=headers, timeout=20.0)
    records: list[dict[str, Any]] = []
    fetched_at = datetime.now(UTC).isoformat()

    try:
        days = max(1, min(90, int(fng_days)))
        fng_url = f"{FNG_API}?limit={days}"
        try:
            resp = await http.get(fng_url)
            if resp.status_code == 200:
                payload = resp.json()
                data = payload.get("data") if isinstance(payload, dict) else None
                if isinstance(data, list):
                    records.extend(normalize_fng_items(data, fng_url, fetched_at))
            else:
                log.warning("Fear & Greed HTTP %s", resp.status_code)
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("Fear & Greed fetch failed: %s", exc)

        if include_global_market:
            try:
                resp = await http.get(GLOBAL_API)
                if resp.status_code == 200:
                    g = resp.json()
                    if isinstance(g, dict):
                        records.append({
                            "record_type": "global_market",
                            "name": "Global Crypto Market Cap",
                            "symbol": "TOTAL",
                            "value": g.get("market_cap_usd"),
                            "classification": f"BTC Dominance {g.get('bitcoin_dominance_percentage')}%",
                            "market_cap_usd": g.get("market_cap_usd"),
                            "volume_24h_usd": g.get("volume_24h_usd"),
                            "bitcoin_dominance_pct": g.get("bitcoin_dominance_percentage"),
                            "market_cap_change_24h_pct": g.get("market_cap_change_24h"),
                            "cryptocurrencies_number": g.get("cryptocurrencies_number"),
                            "tvl_usd": None,
                            "tvl_share_pct": None,
                            "source_url": GLOBAL_API,
                            "fetched_at_utc": fetched_at,
                        })
                else:
                    log.warning("Global market HTTP %s", resp.status_code)
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("Global market fetch failed: %s", exc)

        try:
            resp = await http.get(CHAINS_TVL_API)
            if resp.status_code == 200 and isinstance(resp.json(), list):
                records.extend(
                    normalize_chains_tvl(resp.json(), top_chains, CHAINS_TVL_API, fetched_at)
                )
            else:
                log.warning("DeFiLlama chains HTTP %s", resp.status_code)
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("DeFiLlama chains fetch failed: %s", exc)
    finally:
        if owns_client:
            await http.aclose()

    return records


async def main() -> None:
    """Actor entrypoint supporting Apify runtime and --dry-run local smoke testing."""
    if Actor is None or "--dry-run" in sys.argv:
        logging.basicConfig(level=logging.INFO)
        rows = await fetch_crypto_market_snapshot(fng_days=3, top_chains=5)
        print(f"Dry-run fetched {len(rows)} crypto market & TVL records.")
        for item in rows[:10]:
            print(f"  - [{item['record_type']}] {item['name']}: {item['value']} ({item['classification']})")
        return

    async with Actor:
        inp = await Actor.get_input() or {}
        Actor.log.info("Starting Crypto Market & DeFi TVL Scraper with input: %s", inp)
        fng_days = int(inp.get("fngDays", 7))
        top_chains = int(inp.get("topChains", 20))
        include_global = bool(inp.get("includeGlobalMarket", True))

        records = await fetch_crypto_market_snapshot(
            fng_days=fng_days,
            top_chains=top_chains,
            include_global_market=include_global,
            logger=Actor.log,
        )
        if records:
            await Actor.push_data(records)
        Actor.log.info("Done! Pushed %d total record(s).", len(records))

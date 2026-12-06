# Crypto Fear & Greed, Global Market & DeFi Chains TVL Scraper

Zero-dependency, zero-API-key Apify Python Actor (`apify>=4.0.0`) that captures live macro crypto intelligence in one structured run:

- **Crypto Fear & Greed Index:** Multi-day sentiment history (`0–100`), classification (`Extreme Fear` to `Extreme Greed`), and day-over-day delta via Alternative.me.
- **Global Crypto Market Snapshot:** Total Market Cap USD, 24h Volume USD, Bitcoin Dominance %, and 24h market cap percentage change via CoinPaprika.
- **Top DeFi Chains Ranked by TVL:** Top blockchains ranked by Total Value Locked (`tvl_usd` + global `tvl_share_pct`) across Ethereum, Solana, Tron, Base, Arbitrum, and more via DeFiLlama.

## Ideal Use Cases
- Trading bots, sentiment dashboards, and AI agent market context (**n8n**, **Make**, **LangChain**, Python).
- Multi-chain DeFi capital rotation and TVL dominance monitoring.

## Local Quickstart & Tests
```bash
pip install -r requirements.txt
python -m src --dry-run
pytest -q
```

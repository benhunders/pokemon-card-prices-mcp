# Pokémon card prices

A small MCP server for Cardmarket Pokémon prices, plus graded comps when you have a key.

Official Cardmarket is not accepting new API applications, and existing credentials must not be shared. This server does not pretend to use that API.

## What is real with no key

Cardmarket publishes a daily price guide and product catalogue. The server downloads those files, caches them for about 20 hours, and searches them locally.

You get, in EUR:

- trend
- low
- average sell
- 7-day and 30-day averages
- the same figures for reverse / holo when Cardmarket publishes them

That is the daily guide, not live seller stock and not seller ratings.

## What needs a key

| Data | Env var | Provider |
| --- | --- | --- |
| PSA 10, ACE 10, BGS, CGC | `POKETRACE_API_KEY` | [PokeTrace](https://www.poketrace.com). Pro for graded and EU. Free is US raw only. |
| Live offers and seller ratings | `CARDMARKET_API_KEY` | [cardmarketapi.com](https://www.cardmarketapi.com) |
| Same, pay as you go | `APISH_API_KEY` | [API.SH Cardmarket](https://api.sh/cardmarket-api). 1,000 free credits a month. |

If a key is missing or the plan does not include the data, the tool says so. It does not fill in a price.

## Install

Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` if you have keys. Blank values are fine. Do not commit `.env`.

## Run

```bash
python server.py                          # stdio
python server.py --http                   # streamable HTTP on 0.0.0.0:8000, path /mcp
python server.py --http --host 127.0.0.1 --port 9000
```

`--http` binds to all interfaces by default. Pass `--host 127.0.0.1` to keep it local.

## Tools

| Tool | Arguments | Needs |
| --- | --- | --- |
| `search_cards` | `query`, `kind` = `all` \| `single` \| `sealed`, `limit` (1–20, default 8) | nothing |
| `get_card_price` | `card_name`, `set_name`, `grade` (default `raw`) | nothing for `raw`; any other grade goes to `compare_graded` |
| `compare_graded` | `card_name`, `grades` (comma-separated, default `PSA_10,ACE_10,BGS_10`) | `POKETRACE_API_KEY` |
| `get_listings` | `card_name`, `product_id`, `language`, `condition`, `limit` (1–20, default 8) | `CARDMARKET_API_KEY` or `APISH_API_KEY`; without one it returns the closest guide prices and says why |

`product_id` is the Cardmarket product id that `search_cards` prints. When both listing keys are set, `CARDMARKET_API_KEY` wins.

## Client config

Claude Desktop (`claude_desktop_config.json`), stdio:

```json
{
  "mcpServers": {
    "pokemon-card-prices": {
      "command": "/absolute/path/to/pokemon-card-prices-mcp/.venv/bin/python",
      "args": ["/absolute/path/to/pokemon-card-prices-mcp/server.py"],
      "env": {
        "POKETRACE_API_KEY": ""
      }
    }
  }
}
```

The `env` block is optional. Leave out any key you do not have.

Claude Code:

```bash
claude mcp add pokemon-card-prices -- /absolute/path/to/.venv/bin/python /absolute/path/to/server.py
```

Remote connectors (Claude web, for example) need a public HTTPS URL. Host `python server.py --http` behind HTTPS and add `https://<your-host>/mcp` as a custom connector. ChatGPT Free cannot add a custom MCP server.

## Cache

Files land in `~/.cache/pokemon-card-prices/` unless `PRICE_CACHE_DIR` is set. `CACHE_TTL_SECONDS` sets how long they count as fresh (default 72000, 20 hours). The first search downloads about 30 MB.

## Limitations

- Guide prices are Cardmarket's daily aggregate in EUR. No live stock, sellers, or ratings without a listings key.
- Search is a local token match over product names and the set name the server infers from sealed products. Some singles have no set name in the public catalogue and show "set not named".
- A guide `low` far above `trend` is treated as a bad listing and shown as n/a. Prices of 0 or ≥ 99,999 are dropped.
- The first call after the cache expires blocks while about 30 MB downloads.
- PokeTrace, cardmarketapi.com and API.SH responses are parsed defensively, but their payload shapes are not pinned. A provider change can show up as "no price" or "no seller rows" rather than an error.
- `language` / `condition` filters on `get_listings` fall back to all rows when nothing matches.

## Development

```bash
pip install -r requirements-dev.txt
pytest
```

Tests are offline. The Cardmarket files come from fixtures in a temp dir, and every HTTP call is mocked with [respx](https://lundberg.github.io/respx/). No keys are needed. `ci/tests.yml` is a GitHub Actions workflow that runs the same on each push and pull request. Move it to `.github/workflows/tests.yml` to turn it on.

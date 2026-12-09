"""Price guide search, served from fixture files in a temp cache dir."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

import server

from .conftest import GUIDE, NONSINGLES, SINGLES

REPO = Path(__file__).resolve().parent.parent


def test_load_index_reads_cache_without_downloading(guide_cache):
    index = server._load_index()
    assert index["updated"] == GUIDE["createdAt"]
    assert index["catalogUpdated"] == SINGLES["createdAt"]
    by_id = {card["id"]: card for card in index["cards"]}
    assert len(by_id) == len(SINGLES["products"]) + len(NONSINGLES["products"])

    sir = by_id[101]
    assert sir["title"] == "Charizard ex"
    assert sir["printing"] == "Special Illustration Rare"
    assert sir["expansion"] == "Obsidian Flames"
    assert sir["kind"] == "single"
    assert sir["trend"] == 85.12
    assert sir["holoTrend"] is None

    assert by_id[102]["expansion"] == "Base Set"
    assert by_id[201]["kind"] == "sealed"
    assert by_id[205]["kind"] == "other"
    # low of 9000 against a trend of 1.10 is treated as a bad listing
    assert by_id[103]["low"] is None
    assert by_id[103]["trend"] == 1.1
    # no guide row at all
    assert by_id[104]["trend"] is None


def test_load_index_is_memoised(guide_cache):
    first = server._load_index()
    (guide_cache / "price_guide.json").unlink()
    assert server._load_index() is first


def test_ensure_downloads_when_cache_is_stale(monkeypatch, tmp_path):
    target = server.CACHE_DIR / "singles.json"
    target.parent.mkdir(parents=True)
    target.write_text("old")
    old = time.time() - server.MAX_AGE - 10
    os.utime(target, (old, old))

    calls = []

    def fake_urlopen(req, timeout):
        calls.append((req.full_url, req.get_header("User-agent"), timeout))
        return io.BytesIO(b'{"products": []}')

    monkeypatch.setattr(server, "urlopen", fake_urlopen)
    path = server._ensure("singles.json", "https://example.invalid/singles.json")
    assert path == target
    assert target.read_text() == '{"products": []}'
    assert not target.with_suffix(".json.part").exists()
    assert calls == [("https://example.invalid/singles.json", "pokemon-card-prices-mcp", 180)]


def test_ensure_keeps_fresh_cache(guide_cache):
    # urlopen is patched to fail in conftest, so this would raise if it downloaded
    assert server._ensure("singles.json", server.SINGLES_URL).read_text() == json.dumps(SINGLES)


async def test_search_cards_formats_guide_prices(guide_cache):
    text = await server.search_cards("charizard ex")
    assert text.startswith(f"Guide updated {GUIDE['createdAt']}.")
    assert "Charizard ex [Special Illustration Rare]" in text
    assert "single · Obsidian Flames · product 101" in text
    assert "trend €85.12 · low €70.00 · avg €80.50" in text
    assert "7-day €82.00 · 30-day €90.00" in text
    assert "Source: Cardmarket public price guide" in text


async def test_search_ranks_exact_title_first(guide_cache):
    hits = server._search("charizard", "all", 5)
    assert [hit["id"] for hit in hits[:2]] == [102, 101]
    assert "hay" not in hits[0]
    assert hits[0]["score"] > hits[1]["score"]


async def test_search_cards_holo_line(guide_cache):
    text = await server.search_cards("charizard base set", kind="single", limit=1)
    assert "product 102" in text
    assert "holo trend €1,500.00 · holo low €1,200.00" in text


async def test_search_cards_kind_filter(guide_cache):
    text = await server.search_cards("obsidian flames", kind="sealed", limit=20)
    assert "product 201" in text
    assert "product 101" not in text
    assert "sealed" in text


async def test_search_cards_bad_kind_falls_back_to_all(guide_cache):
    hits_all = await server.search_cards("pikachu", kind="all", limit=20)
    hits_bad = await server.search_cards("pikachu", kind="banana", limit=20)
    assert hits_bad == hits_all
    assert "product 205" in hits_all


@pytest.mark.parametrize(("limit", "expected"), [(0, 1), (-5, 1), (2, 2), (500, 8)])
async def test_search_cards_clamps_limit(guide_cache, limit, expected):
    text = await server.search_cards("o", limit=limit)
    assert text.count("Source: Cardmarket public price guide") == expected


async def test_search_cards_caps_limit_at_twenty(guide_cache, monkeypatch):
    seen = []
    real = server._search

    def spy(query, kind, limit):
        seen.append(limit)
        return real(query, kind, limit)

    monkeypatch.setattr(server, "_search", spy)
    await server.search_cards("charizard", limit=500)
    assert seen == [20]


async def test_search_cards_accent_insensitive(guide_cache):
    assert "product 104" in await server.search_cards("flabebe")


async def test_search_cards_no_match(guide_cache):
    assert await server.search_cards("mewtwo") == "No Cardmarket guide match for 'mewtwo'."
    assert await server.search_cards("!!!") == "No Cardmarket guide match for '!!!'."


async def test_get_card_price_raw(guide_cache):
    text = await server.get_card_price("charizard", set_name="base set")
    assert text.startswith("Charizard\n")
    assert "product 102" in text
    assert "trend €420.00" in text


async def test_get_card_price_no_match(guide_cache):
    assert await server.get_card_price("mewtwo", set_name="jungle") == "No Cardmarket guide price for 'mewtwo jungle'."


async def test_get_card_price_graded_without_key_routes_to_compare_graded():
    text = await server.get_card_price("charizard", grade="PSA 10")
    assert text.startswith("No graded price. Set POKETRACE_API_KEY.")


def test_blank_env_values_fall_back_to_defaults(tmp_path):
    """Copying .env.example verbatim leaves PRICE_CACHE_DIR= blank.

    That must not put the 30 MB cache in the working directory or crash on an
    empty TTL.
    """
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in ("PRICE_CACHE_DIR", "CACHE_TTL_SECONDS")
    }
    env["PRICE_CACHE_DIR"] = ""
    env["CACHE_TTL_SECONDS"] = ""
    env["HOME"] = str(tmp_path)
    out = subprocess.run(
        [sys.executable, "-c", "import server; print(server.CACHE_DIR); print(server.MAX_AGE)"],
        cwd=tmp_path,
        env=env | {"PYTHONPATH": str(REPO)},
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert out == [str(tmp_path / ".cache" / "pokemon-card-prices"), "72000"]

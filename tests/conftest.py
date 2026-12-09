"""Shared fixtures. Every test runs offline.

The Cardmarket files are written into a temp cache dir with a fresh mtime, so
`_ensure` never downloads. `urlopen` is replaced with a function that fails the
test if anything still tries to reach the network. httpx calls go through respx
and unmatched requests raise.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import respx

import server

KEY_VARS = ("POKETRACE_API_KEY", "CARDMARKET_API_KEY", "APISH_API_KEY")

SINGLES = {
    "version": 1,
    "createdAt": "2026-12-08T02:00:00+0100",
    "products": [
        {"idProduct": 101, "name": "Charizard ex [Special Illustration Rare]", "idExpansion": 10, "categoryName": "Pokémon Single"},
        {"idProduct": 102, "name": "Charizard", "idExpansion": 20, "categoryName": "Pokémon Single"},
        {"idProduct": 103, "name": "Pikachu", "idExpansion": 10, "categoryName": "Pokémon Single"},
        {"idProduct": 104, "name": "Flabébé", "idExpansion": 10, "categoryName": "Pokémon Single"},
    ],
}

NONSINGLES = {
    "version": 1,
    "createdAt": "2026-12-08T02:00:00+0100",
    "products": [
        {"idProduct": 201, "name": "Obsidian Flames Booster Box", "idExpansion": 10, "categoryName": "Pokémon Booster Boxes"},
        {"idProduct": 202, "name": "Obsidian Flames Booster", "idExpansion": 10, "categoryName": "Pokémon Boosters"},
        {"idProduct": 203, "name": "Obsidian Flames Elite Trainer Box", "idExpansion": 10, "categoryName": "Pokémon Elite Trainer Boxes"},
        {"idProduct": 204, "name": "Base Set Booster", "idExpansion": 20, "categoryName": "Pokémon Boosters"},
        {"idProduct": 205, "name": "Pikachu Playmat", "idExpansion": 10, "categoryName": "Pokémon Playmats"},
    ],
}

GUIDE = {
    "version": 1,
    "createdAt": "2026-12-08T03:00:00+0100",
    "priceGuides": [
        {"idProduct": 101, "avg": 80.5, "low": 70, "trend": 85.123, "avg7": 82, "avg30": 90, "trend-holo": 0, "low-holo": None},
        {"idProduct": 102, "avg": 400, "low": 250, "trend": 420, "avg7": 410, "avg30": 430, "trend-holo": 1500, "low-holo": 1200},
        # low is absurd relative to trend, so the index drops it
        {"idProduct": 103, "avg": 1.2, "low": 9000, "trend": 1.1, "avg7": 1.0, "avg30": 1.3},
        {"idProduct": 201, "avg": 150, "low": 140, "trend": 155, "avg7": 150, "avg30": 160},
        {"idProduct": 999, "avg": 0, "low": -1, "trend": None},
    ],
}


def _no_network(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("test tried to open a real network connection via urlopen")


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    for var in KEY_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(server, "urlopen", _no_network)
    monkeypatch.setattr(server, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(server, "_INDEX", None)
    with respx.mock(assert_all_called=False) as router:
        yield router


@pytest.fixture
def guide_cache() -> Path:
    """Write fresh catalogue + guide files into the temp cache dir."""
    cache = server.CACHE_DIR
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "singles.json").write_text(json.dumps(SINGLES))
    (cache / "nonsingles.json").write_text(json.dumps(NONSINGLES))
    (cache / "price_guide.json").write_text(json.dumps(GUIDE))
    return cache

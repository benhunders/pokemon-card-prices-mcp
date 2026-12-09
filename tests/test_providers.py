"""PokeTrace and live-listing calls, with httpx mocked by respx."""

from __future__ import annotations

import httpx
import pytest
from respx.models import AllMockedAssertionError

import server

POKETRACE_CARDS = f"{server.POKETRACE_BASE}/cards"
CM_SEARCH = f"{server.CARDMARKET_API_BASE}/search"


# --- compare_graded ---------------------------------------------------------


async def test_compare_graded_without_key_makes_no_request(offline):
    text = await server.compare_graded("Charizard")
    assert text.startswith("No graded price. Set POKETRACE_API_KEY.")
    assert offline.calls.call_count == 0


@pytest.mark.parametrize("status", [401, 403])
async def test_compare_graded_rejected_key(offline, monkeypatch, status):
    monkeypatch.setenv("POKETRACE_API_KEY", "test-key")
    offline.get(POKETRACE_CARDS).mock(return_value=httpx.Response(status))
    text = await server.compare_graded("Charizard")
    assert text == "PokeTrace rejected POKETRACE_API_KEY, or this plan cannot read graded / EU prices."


async def test_compare_graded_server_error(offline, monkeypatch):
    monkeypatch.setenv("POKETRACE_API_KEY", "test-key")
    offline.get(POKETRACE_CARDS).mock(return_value=httpx.Response(502))
    assert await server.compare_graded("Charizard") == "PokeTrace returned 502. No graded price shown."


async def test_compare_graded_lists_requested_grades(offline, monkeypatch):
    monkeypatch.setenv("POKETRACE_API_KEY", "test-key")
    payload = {
        "data": [
            {
                "name": "Charizard ex",
                "prices": {
                    "PSA_10": {"US": {"ebay": {"avg": 1000, "low": 900}}, "EU": {"cardmarket": {"avg": 950, "low": None}}},
                    "PSA_9": {"US": {"ebay": {"avg": 300, "low": 250}}},
                    "ACE_10": {"EU": {"cardmarket": {"avg": None, "low": None}}},
                    "BGS_10": "not a dict",
                },
            },
            {"name": "Some other Charizard", "prices": {}},
        ]
    }
    route = offline.get(POKETRACE_CARDS).mock(return_value=httpx.Response(200, json=payload))
    text = await server.compare_graded("Charizard ex", grades="psa 10, ACE_10")

    request = route.calls.last.request
    assert request.headers["X-API-Key"] == "test-key"
    assert dict(request.url.params) == {"search": "Charizard ex", "limit": "8", "game": "pokemon"}
    assert text.splitlines() == [
        "Graded prices for Charizard ex from PokeTrace:",
        "PSA_10 · US · ebay: avg 1000 · low 900",
        "PSA_10 · EU · cardmarket: avg 950 · low None",
    ]


async def test_compare_graded_no_card(offline, monkeypatch):
    monkeypatch.setenv("POKETRACE_API_KEY", "test-key")
    offline.get(POKETRACE_CARDS).mock(return_value=httpx.Response(200, json={"data": []}))
    assert await server.compare_graded("Missingno") == "PokeTrace had no card named 'Missingno'."


async def test_compare_graded_card_without_wanted_grades(offline, monkeypatch):
    monkeypatch.setenv("POKETRACE_API_KEY", "test-key")
    payload = {"cards": [{"name": "Pikachu", "prices": {"NEAR_MINT": {"US": {"tcgplayer": {"avg": 2, "low": 1}}}}}]}
    offline.get(POKETRACE_CARDS).mock(return_value=httpx.Response(200, json=payload))
    text = await server.compare_graded("Pikachu", grades="PSA_10")
    assert text.startswith("PokeTrace returned Pikachu, but none of PSA_10 had a price.")


async def test_get_card_price_graded_uses_poketrace(offline, monkeypatch):
    monkeypatch.setenv("POKETRACE_API_KEY", "test-key")
    payload = [{"name": "Umbreon VMAX", "prices": {"PSA_10": {"US": {"ebay": {"avg": 2000, "low": 1800}}}}}]
    offline.get(POKETRACE_CARDS).mock(return_value=httpx.Response(200, json=payload))
    text = await server.get_card_price("Umbreon VMAX", grade="PSA 10")
    assert "PSA_10 · US · ebay: avg 2000 · low 1800" in text


# --- get_listings -----------------------------------------------------------


async def test_get_listings_without_keys_falls_back_to_guide(offline, guide_cache):
    text = await server.get_listings("charizard")
    assert text.startswith("No live listings. Official Cardmarket is not issuing new API apps.")
    assert "Closest guide prices:" in text
    assert "product 102" in text
    assert offline.calls.call_count == 0


async def test_get_listings_without_keys_or_guide_match(guide_cache):
    text = await server.get_listings("mewtwo")
    assert text.startswith("No live listings.")
    assert "Closest guide prices" not in text


async def test_get_listings_cardmarketapi_by_product_id(offline, monkeypatch):
    monkeypatch.setenv("CARDMARKET_API_KEY", "cm-key")
    monkeypatch.setenv("APISH_API_KEY", "apish-key")  # cardmarketapi.com wins when both are set
    payload = {
        "listings": [
            {"price": 12.5, "seller": {"username": "alice", "rating": 4.8}, "condition": "NM", "language": "English", "country": "DE"},
            {"price": 1499.0, "seller_name": "bob", "condition": "EX"},
        ]
    }
    route = offline.get(f"{server.CARDMARKET_API_BASE}/card/101").mock(return_value=httpx.Response(200, json=payload))
    text = await server.get_listings("Charizard ex", product_id=101)

    assert route.calls.last.request.headers["X-API-Key"] == "cm-key"
    assert text.splitlines() == [
        "Live offers for Charizard ex via cardmarketapi.com:",
        "€12.50 · alice · rating 4.8 · NM · English · DE",
        "€1,499.00 · bob · rating not in payload · EX",
    ]


async def test_get_listings_cardmarketapi_searches_when_no_product_id(offline, monkeypatch):
    monkeypatch.setenv("CARDMARKET_API_KEY", "cm-key")
    search = offline.get(CM_SEARCH).mock(
        return_value=httpx.Response(200, json={"results": [{"id": 55, "name": "Pikachu"}]})
    )
    offline.get(f"{server.CARDMARKET_API_BASE}/card/55").mock(
        return_value=httpx.Response(200, json={"offers": [{"price": 0.5, "seller": "carol"}]})
    )
    text = await server.get_listings("Pikachu")
    assert dict(search.calls.last.request.url.params) == {"q": "Pikachu", "game": "pokemon", "limit": "5"}
    assert "€0.50 · carol · rating not in payload" in text


async def test_get_listings_cardmarketapi_search_rejected(offline, monkeypatch):
    monkeypatch.setenv("CARDMARKET_API_KEY", "cm-key")
    offline.get(CM_SEARCH).mock(return_value=httpx.Response(401))
    assert await server.get_listings("Pikachu") == "cardmarketapi.com rejected CARDMARKET_API_KEY."


async def test_get_listings_cardmarketapi_search_empty(offline, monkeypatch):
    monkeypatch.setenv("CARDMARKET_API_KEY", "cm-key")
    offline.get(CM_SEARCH).mock(return_value=httpx.Response(200, json={"results": []}))
    assert await server.get_listings("Pikachu") == "cardmarketapi.com had no match for 'Pikachu'."


async def test_get_listings_apish_by_product_id(offline, monkeypatch):
    monkeypatch.setenv("APISH_API_KEY", "apish-key")
    route = offline.get(f"{server.APISH_BASE}/offers").mock(
        return_value=httpx.Response(200, json={"data": {"articles": [{"price": "3.20", "seller": "dave"}]}})
    )
    text = await server.get_listings("Pikachu", product_id=103)
    request = route.calls.last.request
    assert request.headers["x-api-key"] == "apish-key"
    assert dict(request.url.params) == {"game": "pokemon", "idProduct": "103"}
    assert text.splitlines() == ["Live offers for Pikachu via API.SH:", "€3.20 · dave · rating not in payload"]


async def test_get_listings_apish_search(offline, monkeypatch):
    monkeypatch.setenv("APISH_API_KEY", "apish-key")
    route = offline.get(f"{server.APISH_BASE}/marketplace-search").mock(
        return_value=httpx.Response(200, json=[{"price": 4, "seller": "erin"}])
    )
    await server.get_listings("Pikachu")
    assert dict(route.calls.last.request.url.params) == {"game": "pokemon", "q": "Pikachu"}


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, "API.SH rejected the API key."),
        (403, "API.SH rejected the API key."),
        (500, "API.SH returned 500. No listings shown."),
    ],
)
async def test_get_listings_apish_errors(offline, monkeypatch, status, expected):
    monkeypatch.setenv("APISH_API_KEY", "apish-key")
    offline.get(f"{server.APISH_BASE}/marketplace-search").mock(return_value=httpx.Response(status))
    assert await server.get_listings("Pikachu") == expected


async def test_get_listings_empty_payload(offline, monkeypatch):
    monkeypatch.setenv("APISH_API_KEY", "apish-key")
    offline.get(f"{server.APISH_BASE}/marketplace-search").mock(return_value=httpx.Response(200, json={"listings": []}))
    assert await server.get_listings("Pikachu") == "API.SH answered for 'Pikachu', but the payload had no seller rows."


async def test_get_listings_filters_language_and_condition(offline, monkeypatch):
    monkeypatch.setenv("APISH_API_KEY", "apish-key")
    rows = [
        {"price": 1, "seller": "a", "language": "English", "condition": "NM"},
        {"price": 2, "seller": "b", "language": "German", "condition": "NM"},
        {"price": 3, "seller": "c", "language": "English", "condition": "PO"},
    ]
    offline.get(f"{server.APISH_BASE}/marketplace-search").mock(return_value=httpx.Response(200, json=rows))
    text = await server.get_listings("Pikachu", language="english", condition="nm")
    assert text.splitlines()[1:] == ["€1.00 · a · rating not in payload · NM · English"]


async def test_get_listings_filter_with_no_match_keeps_all_rows(offline, monkeypatch):
    monkeypatch.setenv("APISH_API_KEY", "apish-key")
    rows = [{"price": 1, "seller": "a", "language": "English"}, {"price": 2, "seller": "b", "language": "German"}]
    offline.get(f"{server.APISH_BASE}/marketplace-search").mock(return_value=httpx.Response(200, json=rows))
    text = await server.get_listings("Pikachu", language="japanese")
    assert len(text.splitlines()) == 3


async def test_get_listings_respects_limit(offline, monkeypatch):
    monkeypatch.setenv("APISH_API_KEY", "apish-key")
    rows = [{"price": n, "seller": f"s{n}"} for n in range(1, 10)]
    offline.get(f"{server.APISH_BASE}/marketplace-search").mock(return_value=httpx.Response(200, json=rows))
    text = await server.get_listings("Pikachu", limit=2)
    assert len(text.splitlines()) == 3


async def test_unmocked_http_is_refused(offline, monkeypatch):
    """Guard rail: respx refuses any request a test did not mock."""
    monkeypatch.setenv("POKETRACE_API_KEY", "test-key")
    with pytest.raises(AllMockedAssertionError):
        await server.compare_graded("Charizard")

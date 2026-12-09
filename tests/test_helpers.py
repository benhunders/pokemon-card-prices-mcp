from __future__ import annotations

import pytest

import server


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ("", None),
        ("abc", None),
        (0, None),
        (-3, None),
        (99999, None),
        (12.345, 12.35),
        ("4.5", 4.5),
    ],
)
def test_clean_price(raw, expected):
    assert server._clean_price(raw) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Obsidian Flames Booster Box", "Obsidian Flames"),
        ("Obsidian Flames Booster Box Case", "Obsidian Flames"),
        ("Obsidian Flames Elite Trainer Box", "Obsidian Flames"),
        ("151 Booster Bundle", "151"),
        ("Base Set Booster (German)", "Base Set"),
        ("Pikachu Playmat", "Pikachu Playmat"),
    ],
)
def test_strip_set(name, expected):
    assert server._strip_set(name) == expected


def test_norm_strips_accents_and_punctuation():
    assert server._norm("Flabébé") == "flabebe"
    assert server._norm("Lillie's Clefairy ex") == "lillie s clefairy ex"
    assert server._norm("Build & Battle") == "build and battle"
    assert server._norm("  ---  ") == ""


def test_split_name():
    assert server._split_name("Charizard ex [Special Illustration Rare]") == ("Charizard ex", "Special Illustration Rare")
    assert server._split_name("Charizard") == ("Charizard", None)
    assert server._split_name("Odd []") == ("Odd", None)


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        ("Pokémon Single", "single"),
        ("Pokémon Booster Boxes", "sealed"),
        ("Pokémon Elite Trainer Boxes", "sealed"),
        ("Pokémon Tins", "sealed"),
        ("Pokémon Playmats", "other"),
        ("", "other"),
    ],
)
def test_kind(category, expected):
    assert server._kind(category) == expected


def test_eur():
    assert server._eur(None) == "n/a"
    assert server._eur(1234.5) == "€1,234.50"


@pytest.mark.parametrize(
    ("payload", "names"),
    [
        ([{"name": "A"}, "junk", {"name": "B"}], ["A", "B"]),
        ({"data": [{"name": "A"}]}, ["A"]),
        ({"cards": [{"name": "A"}]}, ["A"]),
        ({"data": {"results": [{"name": "A"}]}}, ["A"]),
        ({"name": "Solo", "prices": {}}, ["Solo"]),
        ({"unrelated": 1}, []),
        ("nope", []),
        (None, []),
    ],
)
def test_extract_cards(payload, names):
    assert [card["name"] for card in server._extract_cards(payload)] == names


def test_offers_normalises_seller_shapes():
    payload = {
        "listings": [
            {"price": "1.50", "seller": "alice", "seller_rating": 4.9, "condition": "NM", "language": "English", "country": "DE"},
            {"price_eur": 2, "seller": {"username": "bob", "rating": "excellent"}, "seller_country": "FR"},
            {"price": "n/a", "seller": "skipped"},
            "not a row",
            {"price": 3, "seller_name": "carol"},
        ]
    }
    offers = server._offers(payload)
    assert [offer["seller"] for offer in offers] == ["alice", "bob", "carol"]
    assert offers[0] == {"price": 1.5, "seller": "alice", "rating": 4.9, "condition": "NM", "language": "English", "country": "DE"}
    assert offers[1]["rating"] == "excellent"
    assert offers[1]["country"] == "FR"
    assert offers[2]["rating"] is None


def test_offers_unwraps_data_and_caps_at_twelve():
    payload = {"data": {"offers": [{"price": n} for n in range(1, 20)]}}
    offers = server._offers(payload)
    assert len(offers) == 12
    assert offers[0]["price"] == 1.0


def test_offers_accepts_bare_list_and_rejects_other_types():
    assert server._offers([{"price": 5}])[0]["price"] == 5.0
    assert server._offers("nope") == []
    assert server._offers({"listings": "nope"}) == []

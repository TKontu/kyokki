"""Unit tests for recipe import parsers (HowToCook Format 1 JSON & schema.org JSON-LD)."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from app.services.recipe_import import (
    RecipeImportInvalidError,
    parse_howtocook_format1,
    parse_json_ld,
)

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "recipes"


def _load_fixture(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


class TestHowToCookFormat1Parser:
    def test_scrambled_eggs_with_tomatoes(self) -> None:
        payload = _load_fixture("scrambled-eggs-with-tomatoes.json")
        parsed = parse_howtocook_format1(payload)

        assert parsed.source_id == "scrambled-eggs-with-tomatoes"
        assert parsed.name == "Scrambled Eggs with Tomatoes"
        assert parsed.servings == Decimal("1")
        assert parsed.difficulty == "2"
        assert parsed.tags == ["vegetable_dish", "howtocook"]
        assert parsed.language == "en"
        assert parsed.source_hash
        assert parsed.description is not None
        assert "Notes:" in parsed.description

        by_name = {ing.name: ing for ing in parsed.ingredients}
        assert len(parsed.ingredients) == 6

        # Primary amount used, `also` (1 piece) NOT double-counted
        assert by_name["tomato"].amount == Decimal("180.00")
        assert by_name["tomato"].unit == "g"
        assert by_name["tomato"].note == "about"

        # 1.5 eggs with round="up" -> 2 pcs
        assert by_name["egg"].amount == Decimal("2.00")
        assert by_name["egg"].unit == "pcs"

        # 4 ml cooking oil per egg -> 4 * 2 = 8 ml -> 0.08 dl
        assert by_name["cooking oil"].amount == Decimal("0.08")
        assert by_name["cooking oil"].unit == "dl"

        # Range 1.5-2 g keeps lower bound and records range in note
        assert by_name["salt"].amount == Decimal("1.50")
        assert by_name["salt"].unit == "g"
        assert by_name["salt"].note == "1.5-2 g"

        # 0-2 g optional sugar & 0-10 g optional scallion
        assert by_name["sugar"].optional is True
        assert by_name["sugar"].amount is None
        assert by_name["sugar"].note == "0-2 g"

        assert by_name["scallion"].optional is True
        assert by_name["scallion"].amount is None
        assert by_name["scallion"].note == "chopped; 0-10 g"

        # Steps: 11 steps, step 8 has 20s timer, step 2 has details appended
        assert len(parsed.steps) == 11
        step_by_order = {s.order: s for s in parsed.steps}
        assert step_by_order[8].timer_min_seconds == 20
        assert step_by_order[8].timer_max_seconds == 20
        assert "Scald the skin" in step_by_order[2].text

    def test_clear_daikon_soup(self) -> None:
        payload = _load_fixture("clear-daikon-soup.json")
        parsed = parse_howtocook_format1(payload)

        assert parsed.source_id == "clear-daikon-soup"
        assert parsed.servings == Decimal("2.00")
        assert parsed.tags == ["soup", "howtocook"]

        by_name = {ing.name: ing for ing in parsed.ingredients}
        assert by_name["daikon"].amount == Decimal("200.00")
        assert by_name["daikon"].unit == "g"
        assert by_name["water"].amount == Decimal("8.00")
        assert by_name["water"].unit == "dl"
        assert by_name["lard"].amount == Decimal("3.00")
        assert by_name["lard"].unit == "g"
        assert by_name["lard"].note == "or 3 g sesame oil"

        # Alternatives must not be emitted as separate ingredients
        assert "sesame oil" not in by_name

        step_by_order = {s.order: s for s in parsed.steps}
        assert step_by_order[5].timer_min_seconds == 300
        assert step_by_order[5].timer_max_seconds == 300

    def test_korean_bibimbap(self) -> None:
        payload = _load_fixture("korean-bibimbap.json")
        parsed = parse_howtocook_format1(payload)

        assert parsed.source_id == "korean-bibimbap"
        assert parsed.servings == Decimal("1.00")
        assert parsed.difficulty == "3"
        assert parsed.tags == ["staple", "howtocook"]

        by_name = {ing.name: ing for ing in parsed.ingredients}
        assert len(parsed.ingredients) == 12
        assert by_name["cooked rice"].amount == Decimal("400.00")
        assert by_name["cooked rice"].unit == "g"
        assert by_name["carrot"].amount == Decimal("0.25")
        assert by_name["carrot"].unit == "pcs"
        assert by_name["gochujang"].amount == Decimal("0.25")
        assert by_name["gochujang"].unit == "dl"
        assert by_name["lemon-lime soda"].amount == Decimal("0.20")
        assert by_name["lemon-lime soda"].unit == "dl"

        step_by_order = {s.order: s for s in parsed.steps}
        assert step_by_order[2].timer_min_seconds == 180
        assert "10 ml gochujang" in step_by_order[6].text

    def test_plain_non_dec1_unit_does_not_crash(self) -> None:
        payload = {
            "format": 1,
            "id": "rice-bowl-test",
            "name": "Rice Bowl",
            "ingredients": [
                {
                    "key": "rice",
                    "name": "cooked rice",
                    "amount": 1,
                    "unit": "bowl",
                    "optional": False,
                }
            ],
            "steps": [{"number": 1, "text": "Serve warm."}],
        }
        parsed = parse_howtocook_format1(json.dumps(payload))
        assert parsed.ingredients[0].amount == Decimal("1.00")
        assert parsed.ingredients[0].unit is None
        assert parsed.ingredients[0].note == "1 bowl"
        assert any("bowl" in w for w in parsed.warnings)

    @pytest.mark.parametrize(
        "bad_payload",
        [
            "not json {",
            {"format": 2, "id": "x", "name": "X", "ingredients": [], "steps": []},
            {"format": True, "id": "x", "name": "X", "ingredients": [], "steps": []},
            {"format": 1, "name": "Missing ID", "ingredients": [], "steps": []},
            {"format": 1, "id": "x", "ingredients": [], "steps": []},
            {"format": 1, "id": "x", "name": "X", "steps": []},
            {"format": 1, "id": "x", "name": "X", "ingredients": []},
        ],
    )
    def test_malformed_howtocook_raises_invalid(self, bad_payload: object) -> None:
        with pytest.raises(RecipeImportInvalidError):
            parse_howtocook_format1(bad_payload)  # type: ignore[arg-type]


class TestJsonLdParser:
    def test_flat_json_ld_recipe(self) -> None:
        payload = _load_fixture("json_ld_simple.json")
        parsed = parse_json_ld(payload)

        assert parsed.name == "Classic Tomato Pasta"
        assert parsed.servings == Decimal("4.00")
        assert parsed.total_time_minutes == 30
        assert parsed.active_time_minutes == 10
        assert parsed.source_url == "https://example.org/recipes/classic-tomato-pasta"
        assert parsed.source_id == "https://example.org/recipes/classic-tomato-pasta"
        assert parsed.language == "en"
        assert "Dinner" in parsed.tags
        assert "Italian" in parsed.tags
        assert "pasta" in parsed.tags
        assert len(parsed.steps) == 3

        by_name = {ing.name: ing for ing in parsed.ingredients}
        assert by_name["spaghetti"].amount == Decimal("400.00")
        assert by_name["spaghetti"].unit == "g"

        assert by_name["tomato passata"].amount == Decimal("5.00")
        assert by_name["tomato passata"].unit == "dl"

        assert by_name["olive oil"].amount == Decimal("2.00")
        assert by_name["olive oil"].unit == "tbsp"

        assert by_name["salt"].amount == Decimal("1.00")
        assert by_name["salt"].unit == "tsp"
        assert by_name["salt"].note == "1-2 tsp"

        assert by_name["garlic"].amount == Decimal("2.00")
        assert by_name["garlic"].unit is None
        assert by_name["garlic"].note == "2 cloves; minced"

        assert by_name["Fresh basil to taste"].amount is None
        assert by_name["Fresh basil to taste"].unit is None

    def test_graph_sections_and_finnish_units(self) -> None:
        payload = _load_fixture("json_ld_graph_sections.json")
        parsed = parse_json_ld(json.dumps(payload))

        assert parsed.name == "Perinteinen lohikeitto"
        assert parsed.language == "fi"
        assert parsed.servings == Decimal("4.00")
        assert parsed.total_time_minutes == 40
        assert parsed.active_time_minutes == 15
        assert [s.name for s in parsed.sections] == ["Pohja", "Viimeistely"]
        assert len(parsed.steps) == 4
        assert [s.section_order for s in parsed.steps] == [0, 0, 1, 1]

        by_name = {ing.name: ing for ing in parsed.ingredients}
        assert by_name["lohifileetä"].amount == Decimal("500.00")
        assert by_name["lohifileetä"].unit == "g"
        assert by_name["kuohukermaa"].amount == Decimal("2.00")
        assert by_name["kuohukermaa"].unit == "dl"
        assert by_name["voita"].amount == Decimal("1.00")
        assert by_name["voita"].unit == "tbsp"
        assert by_name["suolaa"].amount == Decimal("1.00")
        assert by_name["suolaa"].unit == "tsp"
        assert by_name["perunaa"].amount == Decimal("4.00")
        assert by_name["perunaa"].unit == "pcs"
        assert by_name["tilliä"].amount == Decimal("0.50")
        assert by_name["tilliä"].unit == "dl"
        assert by_name["tilliä"].note == "hienonnettuna"

    @pytest.mark.parametrize(
        "bad_payload",
        [
            "",
            "{invalid json",
            {"@context": "https://schema.org", "@type": "WebPage", "name": "Nope"},
            {"@context": "https://schema.org", "@type": "Recipe"},
        ],
    )
    def test_malformed_json_ld_raises_invalid(self, bad_payload: object) -> None:
        with pytest.raises(RecipeImportInvalidError):
            parse_json_ld(bad_payload)  # type: ignore[arg-type]

"""Recipe commands and `shopping generate --from recipe:...`."""

import io
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import PRODUCT_ID, RECIPE_ID, FakeApi, Runner

RECIPES_PATH = "/api/recipes"
RECIPE_PATH = f"/api/recipes/{RECIPE_ID}"
COOKABLE_PATH = "/api/recipes/cookable"
COOK_PATH = f"/api/recipes/{RECIPE_ID}/cook"
GENERATE_PATH = "/api/shopping/generate"
RESOLVE_PATH = "/api/products/resolve"

RECIPE_ID_2 = "b2c3d4e5-f6a7-4b8c-9d0e-1f2a3b4c5d6e"

STIR_FRY: dict[str, Any] = {
    "id": RECIPE_ID,
    "name": "Tomato Egg Stir-Fry",
    "description": "Quick weeknight classic",
    "servings": 2,
    "scaled_servings": None,
    "total_time_minutes": 15,
    "active_time_minutes": 10,
    "difficulty": "easy",
    "tags": ["quick", "chinese"],
    "source": "manual",
    "language": "en",
    "sections": [],
    "steps": [
        {"id": "s1", "order": 1, "text": "Beat the eggs."},
        {"id": "s2", "order": 2, "text": "Stir-fry tomatoes and eggs."},
    ],
    "ingredients": [
        {
            "id": "i1",
            "order": 1,
            "name": "eggs",
            "amount": 4,
            "unit": "pcs",
            "note": "beaten",
            "optional": False,
            "product_id": PRODUCT_ID,
            "product_name": "Eggs",
        },
        {
            "id": "i2",
            "order": 2,
            "name": "spring onion",
            "amount": 1,
            "unit": "pcs",
            "note": None,
            "optional": True,
            "product_id": None,
            "product_name": None,
        },
    ],
}

TOMATO_SOUP: dict[str, Any] = {
    "id": RECIPE_ID_2,
    "name": "Tomato Soup",
    "servings": 4,
    "total_time_minutes": 30,
    "tags": ["soup"],
    "sections": [],
    "steps": [],
    "ingredients": [],
}

AVAILABILITY: list[dict[str, Any]] = [
    {
        "recipe_id": RECIPE_ID,
        "recipe_name": "Tomato Egg Stir-Fry",
        "servings": 2,
        "scaled_servings": None,
        "cookable": True,
        "available_ratio": 1.0,
        "required_count": 2,
        "available_count": 2,
        "partial_count": 0,
        "missing_count": 0,
        "unlinked_count": 0,
        "expiring_score": 8.5,
        "ingredients": [],
    },
    {
        "recipe_id": RECIPE_ID_2,
        "recipe_name": "Tomato Soup",
        "servings": 4,
        "scaled_servings": None,
        "cookable": False,
        "available_ratio": 0.5,
        "required_count": 4,
        "available_count": 2,
        "partial_count": 1,
        "missing_count": 1,
        "unlinked_count": 1,
        "expiring_score": 0.0,
        "ingredients": [],
    },
]

COOK_RESULT: dict[str, Any] = {
    "session_id": "c3d4e5f6-a7b8-4c9d-0e1f-2a3b4c5d6e7f",
    "recipe_id": RECIPE_ID,
    "recipe_name": "Tomato Egg Stir-Fry",
    "servings": 2,
    "dry_run": False,
    "batch_id": "d4e5f6a7-b8c9-4d0e-1f2a-3b4c5d6e7f8a",
    "deductions": [
        {
            "recipe_ingredient_id": "i1",
            "ingredient_name": "eggs",
            "inventory_item_id": "inv-1",
            "product_id": PRODUCT_ID,
            "product_name": "Eggs",
            "amount": 4,
            "unit": "pcs",
            "remaining": 8,
            "status": "active",
            "swapped": False,
        }
    ],
    "shortages": [],
    "swaps": [],
    "cooked_at": "2026-12-21T18:00:00Z",
}


def _times_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("timed out", request=request)


# --- recipe search ------------------------------------------------------------


def test_recipe_search_no_args(api: FakeApi, run: Runner) -> None:
    api.on("GET", RECIPES_PATH, body=[STIR_FRY, TOMATO_SOUP])
    result = run("recipe", "search")
    assert result.code == 0
    assert dict(api.last.url.params) == {}
    assert result.json() == [STIR_FRY, TOMATO_SOUP]


def test_recipe_search_query_and_product_uuid(api: FakeApi, run: Runner) -> None:
    api.on("GET", RECIPES_PATH, body=[STIR_FRY])
    result = run("recipe", "search", "tomato", "--product", PRODUCT_ID)
    assert result.code == 0
    assert dict(api.last.url.params) == {"q": "tomato", "product_id": PRODUCT_ID}
    assert len(api.requests) == 1


def test_recipe_search_product_by_name(api: FakeApi, run: Runner) -> None:
    api.on(
        "GET",
        RESOLVE_PATH,
        body={"match": {"product_id": PRODUCT_ID, "name": "Eggs", "source": "name"}},
    )
    api.on("GET", RECIPES_PATH, body=[STIR_FRY])
    result = run("recipe", "search", "--product", "eggs")
    assert result.code == 0
    assert len(api.requests) == 2
    assert dict(api.last.url.params) == {"product_id": PRODUCT_ID}


def test_recipe_search_product_ambiguous_and_not_found(
    api: FakeApi, run: Runner
) -> None:
    api.on(
        "GET",
        RESOLVE_PATH,
        body={
            "match": None,
            "candidates": [
                {
                    "product_id": PRODUCT_ID,
                    "name": "Eggs",
                    "score": 0.8,
                    "source": "name",
                }
            ],
        },
    )
    res = run("recipe", "search", "--product", "egg")
    assert res.code == 4
    assert res.json()["code"] == "ambiguous"

    api.on("GET", RESOLVE_PATH, body={"match": None, "candidates": []})
    res = run("recipe", "search", "--product", "unobtainium")
    assert res.code == 3
    assert res.json()["code"] == "not_found"


def test_recipe_search_human(api: FakeApi, run: Runner, tty: None) -> None:
    api.on("GET", RECIPES_PATH, body=[STIR_FRY])
    res = run("recipe", "search", "tomato")
    assert res.code == 0
    assert "Tomato Egg Stir-Fry" in res.out
    assert "15m" in res.out
    assert "quick, chinese" in res.out

    api.on("GET", RECIPES_PATH, body=[])
    empty = run("recipe", "search", "nothing")
    assert empty.code == 0
    assert "No recipes found." in empty.out


# --- recipe show & resolution -------------------------------------------------


def test_recipe_show_by_uuid_and_servings(api: FakeApi, run: Runner) -> None:
    api.on("GET", RECIPE_PATH, body={**STIR_FRY, "scaled_servings": 4})
    result = run("recipe", "show", RECIPE_ID, "--servings", "4")
    assert result.code == 0
    assert len(api.requests) == 1
    assert api.last.url.path == RECIPE_PATH
    assert dict(api.last.url.params) == {"servings": "4"}
    assert result.json()["scaled_servings"] == 4


def test_recipe_show_by_unique_name(api: FakeApi, run: Runner) -> None:
    api.on("GET", RECIPES_PATH, body=[STIR_FRY])
    api.on("GET", RECIPE_PATH, body=STIR_FRY)
    result = run("recipe", "show", "Tomato Egg Stir-Fry")
    assert result.code == 0
    assert len(api.requests) == 2
    assert dict(api.requests[0].url.params) == {"q": "Tomato Egg Stir-Fry"}
    assert api.requests[1].url.path == RECIPE_PATH


def test_recipe_show_picks_unique_exact_name_over_substrings(
    api: FakeApi, run: Runner
) -> None:
    api.on(
        "GET",
        RECIPES_PATH,
        body=[
            TOMATO_SOUP,
            {"id": RECIPE_ID, "name": "Roasted Tomato Soup", "servings": 4},
        ],
    )
    api.on("GET", f"/api/recipes/{RECIPE_ID_2}", body=TOMATO_SOUP)
    result = run("recipe", "show", "tomato soup")
    assert result.code == 0
    assert api.last.url.path == f"/api/recipes/{RECIPE_ID_2}"


def test_recipe_show_ambiguous_name_exit_4(
    api: FakeApi, run: Runner, tty: None
) -> None:
    api.on("GET", RECIPES_PATH, body=[STIR_FRY, TOMATO_SOUP])
    result = run("recipe", "show", "tomato")
    assert result.code == 4
    assert RECIPE_ID in result.out
    assert "Tomato Egg Stir-Fry" in result.out
    assert "Tomato Soup" in result.out
    assert "multiple recipes match" in result.err


def test_recipe_show_ambiguous_name_json(api: FakeApi, run: Runner) -> None:
    api.on("GET", RECIPES_PATH, body=[STIR_FRY, TOMATO_SOUP])
    result = run("recipe", "show", "tomato")
    assert result.code == 4
    body = result.json()
    assert body["code"] == "ambiguous"
    assert len(body["candidates"]) == 2
    assert body["candidates"][0]["recipe_id"] == RECIPE_ID


def test_recipe_show_not_found_name_exit_3(api: FakeApi, run: Runner) -> None:
    api.on("GET", RECIPES_PATH, body=[])
    result = run("recipe", "show", "mystery stew")
    assert result.code == 3
    assert result.json()["code"] == "not_found"


def test_recipe_show_404_uuid_exit_3(api: FakeApi, run: Runner) -> None:
    api.error("GET", RECIPE_PATH, 404, f"Recipe '{RECIPE_ID}' not found")
    result = run("recipe", "show", RECIPE_ID)
    assert result.code == 3


def test_recipe_show_human(api: FakeApi, run: Runner, tty: None) -> None:
    api.on("GET", RECIPE_PATH, body={**STIR_FRY, "scaled_servings": 4})
    result = run("recipe", "show", RECIPE_ID, "--servings", "4")
    assert result.code == 0
    assert "Tomato Egg Stir-Fry (4 servings (base 2), 15m, easy)" in result.out
    assert "4 pcs eggs (beaten) -> Eggs" in result.out
    assert "1 pcs spring onion [optional] (unlinked)" in result.out
    assert "1. Beat the eggs." in result.out


# --- recipe can-cook ----------------------------------------------------------


def test_recipe_can_cook_default_and_expiring(api: FakeApi, run: Runner) -> None:
    api.on("GET", COOKABLE_PATH, body=AVAILABILITY)
    res = run("recipe", "can-cook")
    assert res.code == 0
    assert dict(api.last.url.params) == {"strategy": "all"}
    assert res.json() == AVAILABILITY

    res2 = run("recipe", "can-cook", "--expiring", "--servings", "2")
    assert res2.code == 0
    assert dict(api.last.url.params) == {"strategy": "expiring", "servings": "2"}


def test_recipe_can_cook_human(api: FakeApi, run: Runner, tty: None) -> None:
    api.on("GET", COOKABLE_PATH, body=AVAILABILITY)
    res = run("recipe", "can-cook", "--expiring")
    assert res.code == 0
    assert "EXPIRING" in res.out
    assert "Tomato Egg Stir-Fry" in res.out
    assert "8.5" in res.out
    assert "2/2" in res.out

    api.on("GET", COOKABLE_PATH, body=[])
    assert "No recipes found." in run("recipe", "can-cook").out


# --- recipe cook --------------------------------------------------------------


def test_recipe_cook_dry_run_sends_no_idempotency_key(
    api: FakeApi, run: Runner, tty: None
) -> None:
    dry = {
        **COOK_RESULT,
        "dry_run": True,
        "session_id": None,
        "batch_id": None,
        "cooked_at": None,
    }
    api.on("POST", COOK_PATH, body=dry)
    res = run("recipe", "cook", RECIPE_ID, "--servings", "2", "--dry-run")
    assert res.code == 0
    assert "Idempotency-Key" not in api.last.headers
    assert api.last_json() == {"dry_run": True, "allow_partial": False, "servings": 2}
    assert "Would cook Tomato Egg Stir-Fry (2 servings)" in res.out
    assert "Eggs" in res.out


def test_recipe_cook_real_sends_idempotency_key_and_replayed(
    api: FakeApi, run: Runner
) -> None:
    api.on("POST", COOK_PATH, body=COOK_RESULT)
    res = run("recipe", "cook", RECIPE_ID, "--servings", "2", "--allow-partial")
    assert res.code == 0
    assert len(api.last.headers["Idempotency-Key"]) == 64
    assert api.last_json() == {"dry_run": False, "allow_partial": True, "servings": 2}
    assert res.json() == {**COOK_RESULT, "replayed": False}

    api.on("POST", COOK_PATH, body=COOK_RESULT, headers={"Idempotent-Replayed": "true"})
    res2 = run("recipe", "cook", RECIPE_ID, "--idempotency-key", "cook-k1")
    assert res2.code == 0
    assert api.last.headers["Idempotency-Key"] == "cook-k1"
    assert res2.json()["replayed"] is True
    assert "replayed" in res2.err


def test_recipe_cook_by_name(api: FakeApi, run: Runner) -> None:
    api.on("GET", RECIPES_PATH, body=[STIR_FRY])
    api.on("POST", COOK_PATH, body=COOK_RESULT)
    res = run("recipe", "cook", "Tomato Egg Stir-Fry")
    assert res.code == 0
    assert len(api.requests) == 2
    assert api.last.url.path == COOK_PATH


def test_recipe_cook_shortage_conflict_exit_6(
    api: FakeApi, run: Runner, tty: None
) -> None:
    detail = {
        "code": "conflict",
        "message": "Cannot cook recipe due to shortages",
        "shortages": [
            {
                "recipe_ingredient_id": "i1",
                "ingredient_name": "eggs",
                "optional": False,
                "reason": "partial",
                "required_amount": 4,
                "available_amount": 2,
                "shortage_amount": 2,
                "unit": "pcs",
            }
        ],
    }
    api.error("POST", COOK_PATH, 409, detail)
    res = run("recipe", "cook", RECIPE_ID)
    assert res.code == 6
    assert "eggs: partial (need 4 pcs, have 2 pcs)" in res.err


def test_recipe_cook_shortage_conflict_json(api: FakeApi, run: Runner) -> None:
    detail = {
        "code": "conflict",
        "message": "Cannot cook recipe due to shortages",
        "shortages": [{"ingredient_name": "eggs", "reason": "missing"}],
    }
    api.error("POST", COOK_PATH, 409, detail)
    res = run("recipe", "cook", RECIPE_ID)
    assert res.code == 6
    assert res.json() == detail


def test_recipe_cook_timeout_real_vs_dry_run(api: FakeApi, run: Runner) -> None:
    api.routes[("POST", COOK_PATH)] = _times_out
    real = run("recipe", "cook", RECIPE_ID)
    assert real.code == 1
    assert real.json()["code"] == "unknown_outcome"
    assert "--idempotency-key" in real.json()["retry"]

    dry = run("recipe", "cook", RECIPE_ID, "--dry-run")
    assert dry.code == 1
    assert dry.json()["code"] == "connection"


# --- shopping generate --from recipe:... / runout / repeatable ----------------


def test_shopping_generate_from_recipe_uuid_and_servings(
    api: FakeApi, run: Runner
) -> None:
    api.on(
        "POST",
        GENERATE_PATH,
        body={
            "added": [],
            "updated": [],
            "unchanged": [],
            "skipped": [],
            "dry_run": False,
        },
    )
    res = run("shopping", "generate", "--from", f"recipe:{RECIPE_ID}:4")
    assert res.code == 0
    assert len(api.requests) == 1
    assert api.last_json() == {
        "sources": [{"recipe": {"id": RECIPE_ID, "servings": 4}}],
        "dry_run": False,
    }


def test_shopping_generate_from_recipe_uuid_default_servings(
    api: FakeApi, run: Runner
) -> None:
    api.on(
        "POST",
        GENERATE_PATH,
        body={
            "added": [],
            "updated": [],
            "unchanged": [],
            "skipped": [],
            "dry_run": True,
        },
    )
    res = run("shopping", "generate", "--from", f"recipe:{RECIPE_ID}", "--dry-run")
    assert res.code == 0
    assert api.last_json() == {
        "sources": [{"recipe": {"id": RECIPE_ID}}],
        "dry_run": True,
    }
    assert "Idempotency-Key" not in api.last.headers


def test_shopping_generate_from_recipe_name_and_combined_sources(
    api: FakeApi, run: Runner
) -> None:
    api.on("GET", RECIPES_PATH, body=[STIR_FRY])
    api.on(
        "POST",
        GENERATE_PATH,
        body={
            "added": [],
            "updated": [],
            "unchanged": [],
            "skipped": [],
            "dry_run": False,
        },
    )
    res = run(
        "shopping",
        "generate",
        "--from",
        "low-stock",
        "--from",
        "runout",
        "--from",
        "recipe:Tomato Egg Stir-Fry:2.5",
    )
    assert res.code == 0
    assert len(api.requests) == 2
    assert dict(api.requests[0].url.params) == {"q": "Tomato Egg Stir-Fry"}
    assert json.loads(api.requests[1].content) == {
        "sources": [
            "low_stock",
            "runout",
            {"recipe": {"id": RECIPE_ID, "servings": 2.5}},
        ],
        "dry_run": False,
    }


def test_shopping_generate_from_low_stock_underscore_and_runout(
    api: FakeApi, run: Runner
) -> None:
    api.on(
        "POST",
        GENERATE_PATH,
        body={
            "added": [],
            "updated": [],
            "unchanged": [],
            "skipped": [],
            "dry_run": False,
        },
    )
    res = run("shopping", "generate", "--from", "low_stock", "--from", "runout")
    assert res.code == 0
    assert api.last_json() == {"sources": ["low_stock", "runout"], "dry_run": False}


@pytest.mark.parametrize(
    "bad_source",
    [
        "recipe:",
        "recipe:   ",
        "recipe::2",
        "recipe:Pasta:0",
        "recipe:Pasta:-2",
        "recipe:Pasta:abc",
        "recipe",
        "recipes",
    ],
)
def test_shopping_generate_rejects_bad_from_source(
    api: FakeApi, run: Runner, bad_source: str
) -> None:
    res = run("shopping", "generate", "--from", bad_source)
    assert res.code == 2
    assert api.requests == []


def test_shopping_generate_recipe_not_found_and_ambiguous(
    api: FakeApi, run: Runner
) -> None:
    api.on("GET", RECIPES_PATH, body=[])
    res = run("shopping", "generate", "--from", "recipe:NoSuchRecipe")
    assert res.code == 3
    assert len(api.requests) == 1

    api.requests.clear()
    api.on("GET", RECIPES_PATH, body=[STIR_FRY, TOMATO_SOUP])
    res2 = run("shopping", "generate", "--from", "recipe:Tomato")
    assert res2.code == 4
    assert len(api.requests) == 1
    assert res2.json()["code"] == "ambiguous"


def test_shopping_generate_unlinked_recipe_line_human(
    api: FakeApi, run: Runner, tty: None
) -> None:
    api.on(
        "POST",
        GENERATE_PATH,
        body={
            "added": [
                {
                    "product_id": None,
                    "name": "spring onion",
                    "need": 2,
                    "unit": "pcs",
                    "on_hand": None,
                    "min_stock": 0,
                    "item_id": "item-1",
                    "reason": "recipe: Tomato Egg Stir-Fry",
                }
            ],
            "updated": [],
            "unchanged": [],
            "skipped": [],
            "dry_run": False,
        },
    )
    res = run("shopping", "generate", "--from", f"recipe:{RECIPE_ID}")
    assert res.code == 0
    assert "spring onion 2 pcs: recipe: Tomato Egg Stir-Fry" in res.out
    assert "on hand" not in res.out


# --- recipe swaps / swap-confirm / swap-forget / cook --swap ------------------

ING_ID_1 = "11111111-2222-4333-8444-555555555551"
ING_ID_2 = "11111111-2222-4333-8444-555555555552"
PRODUCT_ID_2 = "22222222-3333-4444-8555-666666666662"
SWAP_ID = "66666666-7777-4888-8999-aaaaaaaaaaaa"
SWAPS_PATH = f"/api/recipes/{RECIPE_ID}/ingredients/{ING_ID_1}/swaps"
SWAP_DELETE_PATH = f"{SWAPS_PATH}/{SWAP_ID}"

RECIPE_WITH_UUID_INGS: dict[str, Any] = {
    **STIR_FRY,
    "ingredients": [
        {
            "id": ING_ID_1,
            "order": 1,
            "name": "sour cream",
            "amount": 2,
            "unit": "dl",
            "note": None,
            "optional": False,
            "product_id": PRODUCT_ID,
            "product_name": "Sour cream",
        },
        {
            "id": ING_ID_2,
            "order": 2,
            "name": "heavy cream",
            "amount": 1,
            "unit": "dl",
            "note": None,
            "optional": False,
            "product_id": None,
            "product_name": None,
        },
    ],
}

SWAP_LIST_BODY: dict[str, Any] = {
    "recipe_id": RECIPE_ID,
    "ingredient_id": ING_ID_1,
    "ingredient_name": "sour cream",
    "candidates": [
        {
            "product_id": PRODUCT_ID_2,
            "product_name": "Kermaviili",
            "product_name_fi": "Kermaviili",
            "category_name": "Dairy",
            "source": "neighbour",
            "swap_id": None,
            "ratio": 1,
            "in_stock": True,
            "earliest_expiry_date": "2026-12-25",
            "reason": None,
        },
        {
            "product_id": PRODUCT_ID,
            "product_name": "Greek yoghurt",
            "product_name_fi": "Kreikkalainen jogurtti",
            "category_name": "Dairy",
            "source": "confirmed",
            "swap_id": SWAP_ID,
            "ratio": 1.2,
            "in_stock": True,
            "earliest_expiry_date": "2026-12-23",
            "reason": None,
        },
    ],
}

SWAP_CONFIRMED_BODY: dict[str, Any] = {
    "id": SWAP_ID,
    "recipe_ingredient_id": ING_ID_1,
    "product_id": PRODUCT_ID_2,
    "product_name": "Greek yoghurt",
    "product_name_fi": "Kreikkalainen jogurtti",
    "ratio": 1.2,
    "confirmed_at": "2026-12-21T18:00:00Z",
}


def test_recipe_swaps_default_and_suggest_json(api: FakeApi, run: Runner) -> None:
    api.on("GET", SWAPS_PATH, body=SWAP_LIST_BODY)
    res = run("recipe", "swaps", RECIPE_ID, ING_ID_1)
    assert res.code == 0
    assert len(api.requests) == 1
    assert api.last.url.path == SWAPS_PATH
    assert dict(api.last.url.params) == {"suggest": "false"}
    assert res.json() == SWAP_LIST_BODY

    res2 = run("recipe", "swaps", RECIPE_ID, ING_ID_1, "--suggest")
    assert res2.code == 0
    assert dict(api.last.url.params) == {"suggest": "true"}


def test_recipe_swaps_by_names_and_human_orders_confirmed_first(
    api: FakeApi, run: Runner, tty: None
) -> None:
    api.on("GET", RECIPES_PATH, body=[RECIPE_WITH_UUID_INGS])
    api.on("GET", RECIPE_PATH, body=RECIPE_WITH_UUID_INGS)
    api.on("GET", SWAPS_PATH, body=SWAP_LIST_BODY)
    res = run("recipe", "swaps", "Tomato Egg Stir-Fry", "Sour Cream")
    assert res.code == 0
    assert "Swaps for sour cream:" in res.out
    assert "Greek yoghurt" in res.out
    assert "Kermaviili" in res.out
    assert "2026-12-23" in res.out
    # Confirmed swap appears before neighbour in the human table
    assert res.out.index("Greek yoghurt") < res.out.index("Kermaviili")
    assert SWAP_ID in res.out

    empty_body = {**SWAP_LIST_BODY, "candidates": []}
    api.on("GET", SWAPS_PATH, body=empty_body)
    res_empty = run("recipe", "swaps", RECIPE_ID, ING_ID_1)
    assert res_empty.code == 0
    assert "No swap candidates for sour cream." in res_empty.out


def test_recipe_swaps_ingredient_not_found_and_ambiguous(
    api: FakeApi, run: Runner, tty: None
) -> None:
    api.on("GET", RECIPE_PATH, body=RECIPE_WITH_UUID_INGS)
    res_missing = run("recipe", "swaps", RECIPE_ID, "butter")
    assert res_missing.code == 3
    assert "no ingredient matches" in res_missing.err

    res_ambig = run("recipe", "swaps", RECIPE_ID, "cream")
    assert res_ambig.code == 4
    assert ING_ID_1 in res_ambig.out
    assert ING_ID_2 in res_ambig.out
    assert "sour cream" in res_ambig.out
    assert "heavy cream" in res_ambig.out
    assert "multiple ingredients match" in res_ambig.err


def test_recipe_swaps_ingredient_ambiguous_json(api: FakeApi, run: Runner) -> None:
    api.on("GET", RECIPE_PATH, body=RECIPE_WITH_UUID_INGS)
    res = run("recipe", "swaps", RECIPE_ID, "cream")
    assert res.code == 4
    body = res.json()
    assert body["code"] == "ambiguous"
    assert len(body["candidates"]) == 2
    assert body["candidates"][0]["ingredient_id"] == ING_ID_1


def test_recipe_swap_confirm_by_names_and_ratio(
    api: FakeApi, run: Runner, tty: None
) -> None:
    api.on("GET", RECIPES_PATH, body=[RECIPE_WITH_UUID_INGS])
    api.on("GET", RECIPE_PATH, body=RECIPE_WITH_UUID_INGS)
    api.on(
        "GET",
        RESOLVE_PATH,
        body={
            "match": {
                "product_id": PRODUCT_ID_2,
                "name": "Greek yoghurt",
                "source": "name",
            }
        },
    )
    api.on("POST", SWAPS_PATH, status=201, body=SWAP_CONFIRMED_BODY)
    res = run(
        "recipe",
        "swap-confirm",
        "Tomato Egg Stir-Fry",
        "sour cream",
        "Greek yoghurt",
        "--ratio",
        "1.2",
    )
    assert res.code == 0
    assert api.last.url.path == SWAPS_PATH
    assert api.last_json() == {"product_id": PRODUCT_ID_2, "ratio": 1.2}
    assert "Confirmed swap: Greek yoghurt (ratio 1.2)" in res.out
    assert SWAP_ID in res.out


def test_recipe_swap_confirm_uuids_no_ratio_json(api: FakeApi, run: Runner) -> None:
    api.on("POST", SWAPS_PATH, status=201, body={**SWAP_CONFIRMED_BODY, "ratio": 1})
    res = run("recipe", "swap-confirm", RECIPE_ID, ING_ID_1, PRODUCT_ID_2)
    assert res.code == 0
    assert len(api.requests) == 1
    assert api.last_json() == {"product_id": PRODUCT_ID_2}
    assert res.json()["id"] == SWAP_ID


@pytest.mark.parametrize("bad_ratio", ["0", "-1", "abc"])
def test_recipe_swap_confirm_rejects_bad_ratio(
    api: FakeApi, run: Runner, bad_ratio: str
) -> None:
    res = run(
        "recipe",
        "swap-confirm",
        RECIPE_ID,
        ING_ID_1,
        PRODUCT_ID_2,
        "--ratio",
        bad_ratio,
    )
    assert res.code == 2
    assert api.requests == []


def test_recipe_swap_confirm_product_ambiguous_and_not_found(
    api: FakeApi, run: Runner
) -> None:
    api.on(
        "GET",
        RESOLVE_PATH,
        body={
            "match": None,
            "candidates": [
                {
                    "product_id": PRODUCT_ID_2,
                    "name": "Greek yoghurt",
                    "score": 0.85,
                    "source": "name",
                }
            ],
        },
    )
    res = run("recipe", "swap-confirm", RECIPE_ID, ING_ID_1, "yoghurt")
    assert res.code == 4
    assert res.json()["code"] == "ambiguous"

    api.on("GET", RESOLVE_PATH, body={"match": None, "candidates": []})
    res2 = run("recipe", "swap-confirm", RECIPE_ID, ING_ID_1, "unobtainium")
    assert res2.code == 3
    assert res2.json()["code"] == "not_found"


def test_recipe_swap_forget_json_and_human(api: FakeApi, run: Runner) -> None:
    api.on("DELETE", SWAP_DELETE_PATH, status=204)
    res = run("recipe", "swap-forget", RECIPE_ID, ING_ID_1, SWAP_ID)
    assert res.code == 0
    assert api.last.method == "DELETE"
    assert api.last.url.path == SWAP_DELETE_PATH
    assert res.json() == {
        "id": SWAP_ID,
        "recipe_id": RECIPE_ID,
        "ingredient_id": ING_ID_1,
        "forgotten": True,
    }


def test_recipe_swap_forget_human_and_errors(
    api: FakeApi, run: Runner, tty: None
) -> None:
    api.on("GET", RECIPES_PATH, body=[RECIPE_WITH_UUID_INGS])
    api.on("GET", RECIPE_PATH, body=RECIPE_WITH_UUID_INGS)
    api.on("DELETE", SWAP_DELETE_PATH, status=204)
    res = run("recipe", "swap-forget", "Tomato Egg Stir-Fry", "sour cream", SWAP_ID)
    assert res.code == 0
    assert f"Forgot swap {SWAP_ID}" in res.out

    bad = run("recipe", "swap-forget", RECIPE_ID, ING_ID_1, "not-a-uuid")
    assert bad.code == 2

    api.error("DELETE", SWAP_DELETE_PATH, 404, f"Recipe swap '{SWAP_ID}' not found")
    missing = run("recipe", "swap-forget", RECIPE_ID, ING_ID_1, SWAP_ID)
    assert missing.code == 3


def test_recipe_cook_with_repeatable_swaps(
    api: FakeApi, run: Runner, tty: None
) -> None:
    api.on("GET", RECIPE_PATH, body=RECIPE_WITH_UUID_INGS)
    api.on(
        "GET",
        RESOLVE_PATH,
        body={
            "match": {
                "product_id": PRODUCT_ID_2,
                "name": "Greek yoghurt",
                "source": "name",
            }
        },
    )
    swapped_cook = {
        **COOK_RESULT,
        "dry_run": True,
        "deductions": [
            {
                **COOK_RESULT["deductions"][0],
                "recipe_ingredient_id": ING_ID_1,
                "product_id": PRODUCT_ID_2,
                "product_name": "Greek yoghurt",
                "swapped": True,
            }
        ],
        "swaps": [
            {"recipe_ingredient_id": ING_ID_1, "product_id": PRODUCT_ID_2, "ratio": 1},
            {"recipe_ingredient_id": ING_ID_2, "product_id": PRODUCT_ID, "ratio": 1},
        ],
    }
    api.on("POST", COOK_PATH, body=swapped_cook)
    res = run(
        "recipe",
        "cook",
        RECIPE_ID,
        "--swap",
        "sour cream=Greek yoghurt",
        "--swap",
        f"{ING_ID_2}={PRODUCT_ID}",
        "--dry-run",
    )
    assert res.code == 0
    assert api.last_json() == {
        "dry_run": True,
        "allow_partial": False,
        "swaps": [
            {"recipe_ingredient_id": ING_ID_1, "product_id": PRODUCT_ID_2},
            {"recipe_ingredient_id": ING_ID_2, "product_id": PRODUCT_ID},
        ],
    }
    assert "Greek yoghurt (swap)" in res.out


@pytest.mark.parametrize("bad_swap", ["noequals", "=milk", "cream=", " = "])
def test_recipe_cook_rejects_bad_swap_syntax(
    api: FakeApi, run: Runner, bad_swap: str
) -> None:
    res = run("recipe", "cook", RECIPE_ID, "--swap", bad_swap)
    assert res.code == 2
    assert api.requests == []


def test_recipe_cook_rejects_duplicate_swap_ingredient(
    api: FakeApi, run: Runner
) -> None:
    res = run(
        "recipe",
        "cook",
        RECIPE_ID,
        "--swap",
        f"{ING_ID_1}={PRODUCT_ID}",
        "--swap",
        f"{ING_ID_1}={PRODUCT_ID_2}",
    )
    assert res.code == 2
    assert api.requests == []


def test_recipe_can_cook_surfaces_cookable_with_swaps(
    api: FakeApi, run: Runner, tty: None
) -> None:
    rows = [
        {
            **AVAILABILITY[0],
            "cookable_with_swaps": True,
            "swaps_needed_count": 0,
        },
        {
            **AVAILABILITY[1],
            "cookable": False,
            "cookable_with_swaps": True,
            "swaps_needed_count": 1,
        },
    ]
    api.on("GET", COOKABLE_PATH, body=rows)
    res = run("recipe", "can-cook")
    assert res.code == 0
    assert "WITH SWAPS" in res.out
    # Exact COOKABLE status stays 'no' for Tomato Soup while WITH SWAPS shows 'yes (1 swap)'
    soup_line = next(line for line in res.out.splitlines() if "Tomato Soup" in line)
    assert "no" in soup_line
    assert "yes (1 swap)" in soup_line


# --- recipe import ------------------------------------------------------------

IMPORT_PATH = "/api/recipes/import"

JSON_LD_SAMPLE: dict[str, Any] = {
    "@context": "https://schema.org",
    "@type": "Recipe",
    "name": "Tomato Egg Stir-Fry",
    "recipeYield": "2 servings",
    "recipeIngredient": ["4 eggs", "2 tomatoes"],
    "recipeInstructions": ["Beat the eggs.", "Stir-fry tomatoes and eggs."],
}

HOWTOCOOK_SAMPLE: dict[str, Any] = {
    "format": 1,
    "name": "Tomato Egg Stir-Fry",
    "servings": 2,
    "ingredients": [{"name": "eggs", "amount": 4, "unit": "pcs"}],
    "steps": [{"text": "Beat the eggs."}],
}

IMPORT_PREVIEW: dict[str, Any] = {
    "name": "Tomato Egg Stir-Fry",
    "description": None,
    "servings": 2,
    "total_time_minutes": 15,
    "active_time_minutes": None,
    "difficulty": None,
    "tags": ["quick"],
    "source_url": "https://example.com/recipe",
    "source_id": "https://example.com/recipe",
    "source_hash": "abc123",
    "language": "en",
    "sections": [],
    "steps": [
        {"order": 1, "section_order": None, "text": "Beat the eggs."},
        {"order": 2, "section_order": None, "text": "Stir-fry tomatoes and eggs."},
    ],
    "ingredients": [
        {
            "order": 1,
            "section_order": None,
            "name": "eggs",
            "amount": 4,
            "unit": "pcs",
            "note": None,
            "optional": False,
            "product_master_id": PRODUCT_ID,
            "product_name": "Eggs",
            "link_source": "exact",
        },
        {
            "order": 2,
            "section_order": None,
            "name": "spring onion",
            "amount": 1,
            "unit": "pcs",
            "note": None,
            "optional": False,
            "product_master_id": None,
            "product_name": None,
            "link_source": None,
        },
    ],
}

IMPORT_CREATED_RESPONSE: dict[str, Any] = {
    "action": "create",
    "dry_run": False,
    "recipe": STIR_FRY,
    "preview": IMPORT_PREVIEW,
    "unlinked_ingredients": ["spring onion"],
    "warnings": ["Non-DEC-1 unit 'pinch' kept as note"],
}


def test_recipe_import_auto_detects_json_ld_and_howtocook(
    api: FakeApi, run: Runner, tmp_path: Path
) -> None:
    json_ld_file = tmp_path / "ld.json"
    json_ld_file.write_text(json.dumps(JSON_LD_SAMPLE), encoding="utf-8")
    api.on("POST", IMPORT_PATH, body=IMPORT_CREATED_RESPONSE)

    res = run(
        "recipe",
        "import",
        str(json_ld_file),
        "--source-url",
        "https://example.com/recipe",
        "--source-hash",
        "h1",
    )
    assert res.code == 0
    assert api.last.url.path == IMPORT_PATH
    assert len(api.last.headers["Idempotency-Key"]) == 64
    assert api.last_json() == {
        "format": "json_ld",
        "payload": JSON_LD_SAMPLE,
        "dry_run": False,
        "force": False,
        "source_url": "https://example.com/recipe",
        "source_hash": "h1",
    }
    assert res.json() == {**IMPORT_CREATED_RESPONSE, "replayed": False}

    htc_file = tmp_path / "htc.json"
    htc_file.write_text(json.dumps(HOWTOCOOK_SAMPLE), encoding="utf-8")
    res2 = run("recipe", "import", str(htc_file))
    assert res2.code == 0
    assert api.last_json() == {
        "format": "howtocook",
        "payload": HOWTOCOOK_SAMPLE,
        "dry_run": False,
        "force": False,
    }


def test_recipe_import_stdin_and_explicit_format(
    api: FakeApi, run: Runner, monkeypatch: pytest.MonkeyPatch
) -> None:
    api.on("POST", IMPORT_PATH, body={**IMPORT_CREATED_RESPONSE, "dry_run": True})
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"name": "Plain"})))

    res = run("recipe", "import", "-", "--format", "howtocook", "--dry-run")
    assert res.code == 0
    assert "Idempotency-Key" not in api.last.headers
    assert api.last_json() == {
        "format": "howtocook",
        "payload": {"name": "Plain"},
        "dry_run": True,
        "force": False,
    }


def test_recipe_import_json_ld_array_auto_detected(
    api: FakeApi, run: Runner, tmp_path: Path
) -> None:
    raw = json.dumps([JSON_LD_SAMPLE])
    path = tmp_path / "ld_array.json"
    path.write_text(raw, encoding="utf-8")
    api.on("POST", IMPORT_PATH, body={**IMPORT_CREATED_RESPONSE, "dry_run": True})

    res = run("recipe", "import", str(path), "--dry-run")
    assert res.code == 0
    assert api.last_json() == {
        "format": "json_ld",
        "payload": raw,
        "dry_run": True,
        "force": False,
    }


def test_recipe_import_force_and_idempotency_key_replay(
    api: FakeApi, run: Runner, tmp_path: Path
) -> None:
    path = tmp_path / "ld.json"
    path.write_text(json.dumps(JSON_LD_SAMPLE), encoding="utf-8")
    updated = {**IMPORT_CREATED_RESPONSE, "action": "update"}
    api.on("POST", IMPORT_PATH, body=updated, headers={"Idempotent-Replayed": "true"})

    res = run(
        "recipe",
        "import",
        str(path),
        "--force",
        "--idempotency-key",
        "imp-key-1",
    )
    assert res.code == 0
    assert api.last.headers["Idempotency-Key"] == "imp-key-1"
    assert api.last_json()["force"] is True
    assert res.json()["replayed"] is True
    assert "replayed" in res.err


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "Mystery"},
        {"format": True, "ingredients": []},
        {"format": 2, "ingredients": []},
        {"format": 1, "ingredients": [], "@context": "https://schema.org"},
        [1, 2, 3],
    ],
    ids=["plain", "bool-format", "wrong-format-ver", "ambiguous-both", "non-ld-list"],
)
def test_recipe_import_auto_format_ambiguous_exits_2(
    api: FakeApi, run: Runner, tmp_path: Path, payload: Any
) -> None:
    path = tmp_path / "ambig.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    res = run("recipe", "import", str(path))
    assert res.code == 2
    assert api.requests == []
    msg = res.json()["message"]
    assert "--format json_ld" in msg
    assert "--format howtocook" in msg


def test_recipe_import_missing_file_and_invalid_json_exit_2(
    api: FakeApi, run: Runner, tmp_path: Path
) -> None:
    missing = run("recipe", "import", str(tmp_path / "nope.json"))
    assert missing.code == 2
    assert api.requests == []

    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    invalid = run("recipe", "import", str(bad))
    assert invalid.code == 2
    assert api.requests == []


def test_recipe_import_error_status_mapping(
    api: FakeApi, run: Runner, tmp_path: Path
) -> None:
    path = tmp_path / "ld.json"
    path.write_text(json.dumps(JSON_LD_SAMPLE), encoding="utf-8")

    api.error("POST", IMPORT_PATH, 400, {"code": "invalid", "message": "Missing name"})
    assert run("recipe", "import", str(path)).code == 2

    api.error(
        "POST",
        IMPORT_PATH,
        409,
        {"code": "conflict", "message": "Recipe was edited in Kyokki"},
    )
    assert run("recipe", "import", str(path)).code == 6

    api.error("POST", IMPORT_PATH, 401, {"code": "auth", "message": "Unauthorized"})
    assert run("recipe", "import", str(path)).code == 7

    api.error("POST", IMPORT_PATH, 403, {"code": "auth", "message": "Read-only token"})
    assert run("recipe", "import", str(path)).code == 7


def test_recipe_import_timeout_real_vs_dry_run(
    api: FakeApi, run: Runner, tmp_path: Path
) -> None:
    path = tmp_path / "ld.json"
    path.write_text(json.dumps(JSON_LD_SAMPLE), encoding="utf-8")
    api.routes[("POST", IMPORT_PATH)] = _times_out

    real = run("recipe", "import", str(path))
    assert real.code == 1
    assert real.json()["code"] == "unknown_outcome"
    assert "--idempotency-key" in real.json()["retry"]

    dry = run("recipe", "import", str(path), "--dry-run")
    assert dry.code == 1
    assert dry.json()["code"] == "connection"


def test_recipe_import_human_output_create_and_dry_run_conflict(
    api: FakeApi, run: Runner, tmp_path: Path, tty: None
) -> None:
    path = tmp_path / "ld.json"
    path.write_text(json.dumps(JSON_LD_SAMPLE), encoding="utf-8")

    api.on("POST", IMPORT_PATH, body=IMPORT_CREATED_RESPONSE)
    res = run("recipe", "import", str(path))
    assert res.code == 0
    assert "Imported (create): Tomato Egg Stir-Fry" in res.out
    assert f"id: {RECIPE_ID}" in res.out
    assert "2 servings, 2 ingredients, 2 steps" in res.out
    assert "unlinked ingredients (1): spring onion" in res.out
    assert "Non-DEC-1 unit 'pinch' kept as note" in res.out

    conflict_dry = {
        "action": "conflict_edited",
        "dry_run": True,
        "recipe": None,
        "preview": IMPORT_PREVIEW,
        "unlinked_ingredients": [],
        "warnings": [],
    }
    api.on("POST", IMPORT_PATH, body=conflict_dry)
    res2 = run("recipe", "import", str(path), "--dry-run")
    assert res2.code == 0
    assert "Would import (conflict_edited): Tomato Egg Stir-Fry" in res2.out
    assert "id:" not in res2.out
    assert "--force" in res2.out

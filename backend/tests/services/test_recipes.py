"""Service-layer tests for recipes (RC1)."""

from decimal import Decimal
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.product_name import learn_product_name
from app.db.seed_categories import seed_categories
from app.models.product_master import ProductMaster
from app.models.recipe import Ingredient, IngredientName, LinkSource
from app.schemas.recipe import (
    IngredientProductLinkRequest,
    RecipeCreate,
    RecipeIngredientIn,
    RecipeSectionIn,
    RecipeStepIn,
    RecipeUpdate,
)
from app.services import recipes as recipe_service
from app.services.product_split import NewProduct, split_items


async def _make_product(
    db: AsyncSession, name: str, *, category: str = "pantry"
) -> ProductMaster:
    await seed_categories(db)
    product = ProductMaster(
        canonical_name=name,
        category=category,
        storage_type="pantry",
        default_shelf_life_days=30,
        unit_type="weight",
        default_unit="g",
        default_quantity=Decimal("500"),
    )
    db.add(product)
    await db.flush()
    await learn_product_name(db, product, name, source="canonical")
    await db.commit()
    await db.refresh(product)
    return product


class TestExactKeyLinking:
    async def test_exact_key_links_canonical_and_cook_names_not_model_names(
        self, db_session: AsyncSession
    ) -> None:
        soy = await _make_product(db_session, "Light soy sauce")
        await learn_product_name(db_session, soy, "soy sauce", source="cook")
        await learn_product_name(db_session, soy, "dark liquid", source="model")
        await db_session.commit()

        assert (
            await recipe_service.resolve_exact_product_for_names(
                db_session, ["Light soy sauce"]
            )
        ).id == soy.id
        assert (
            await recipe_service.resolve_exact_product_for_names(
                db_session, ["SOY SAUCE"]
            )
        ).id == soy.id
        # Model-taught names are never trusted for auto-linking
        assert (
            await recipe_service.resolve_exact_product_for_names(
                db_session, ["dark liquid"]
            )
            is None
        )

    async def test_karelian_rule_stew_never_links_to_pie(
        self, db_session: AsyncSession
    ) -> None:
        await _make_product(db_session, "Karelian pie", category="ready_meals")

        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            created = await recipe_service.create_recipe(
                db_session,
                RecipeCreate(
                    name="Sunday Stew",
                    servings=Decimal("4"),
                    ingredients=[
                        RecipeIngredientIn(
                            name="Karelian stew",
                            amount=Decimal("500"),
                            unit="g",
                        )
                    ],
                ),
            )

        assert len(created.ingredients) == 1
        assert created.ingredients[0].product_id is None
        assert created.ingredients[0].link_source is None
        assert created.ingredients[0].name == "Karelian stew"

    async def test_multi_name_conflict_links_neither(
        self, db_session: AsyncSession
    ) -> None:
        p1 = await _make_product(db_session, "Light soy sauce")
        p2 = await _make_product(db_session, "Dark soy sauce")
        assert p1.id != p2.id

        # Two names hitting different products -> link neither
        resolved = await recipe_service.resolve_exact_product_for_names(
            db_session, ["Light soy sauce", "Dark soy sauce"]
        )
        assert resolved is None

        # Multiple names hitting the SAME product (plus an unknown name) -> link it
        await learn_product_name(db_session, p1, "生抽", source="cook")
        await db_session.commit()
        resolved_same = await recipe_service.resolve_exact_product_for_names(
            db_session, ["Light soy sauce", "生抽", "unknown alias"]
        )
        assert resolved_same is not None
        assert resolved_same.id == p1.id

    async def test_shared_ingredient_effective_link_and_per_recipe_override(
        self, db_session: AsyncSession
    ) -> None:
        soy = await _make_product(db_session, "Light soy sauce")
        tamari = await _make_product(db_session, "Tamari")

        shared = Ingredient(
            source="howtocook",
            source_key="light_soy_sauce",
            preferred_name="Light soy sauce",
            product_master_id=soy.id,
            link_source=LinkSource.COOK,
        )
        shared.names.append(IngredientName(name="生抽", language="zh"))
        db_session.add(shared)
        await db_session.commit()

        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            recipe = await recipe_service.create_recipe(
                db_session,
                RecipeCreate(
                    name="Fried Rice",
                    servings=Decimal("2"),
                    ingredients=[
                        RecipeIngredientIn(
                            name="生抽",
                            amount=Decimal("2"),
                            unit="tbsp",
                            ingredient_id=shared.id,
                        )
                    ],
                ),
            )

        ing = recipe.ingredients[0]
        assert ing.ingredient_id == shared.id
        assert ing.product_id == soy.id
        assert ing.product_name == "Light soy sauce"
        assert ing.link_source == LinkSource.COOK

        # Override on this recipe line only -> effective link switches to Tamari
        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            updated_ing = await recipe_service.link_ingredient_product(
                db_session,
                recipe.id,
                ing.id,
                IngredientProductLinkRequest(
                    product_id=tamari.id, scope="recipe_ingredient"
                ),
            )
        assert updated_ing.product_id == tamari.id
        assert updated_ing.product_name == "Tamari"
        assert updated_ing.link_source == LinkSource.COOK

        # Shared ingredient still points at soy
        await db_session.refresh(shared)
        assert shared.product_master_id == soy.id


class TestRecipeServiceCrudAndScaling:
    async def test_servings_scaling_does_not_mutate_stored_amounts(
        self, db_session: AsyncSession
    ) -> None:
        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            created = await recipe_service.create_recipe(
                db_session,
                RecipeCreate(
                    name="Pancakes",
                    servings=Decimal("4"),
                    sections=[RecipeSectionIn(name="Batter", order=0)],
                    steps=[
                        RecipeStepIn(
                            text="Mix everything",
                            order=0,
                            section_index=0,
                            timer_min_seconds=120,
                            timer_max_seconds=180,
                            completion_criterion="Smooth batter",
                        )
                    ],
                    ingredients=[
                        RecipeIngredientIn(
                            name="Milk",
                            amount=Decimal("0.5"),
                            unit="l",
                            section_index=0,
                            step_index=0,
                        ),
                        RecipeIngredientIn(name="Salt", note="to taste"),
                    ],
                ),
            )

        # 0.5 l converted to 5.00 dl on write
        assert created.ingredients[0].amount == Decimal("5.00")
        assert created.ingredients[0].unit == "dl"
        assert created.ingredients[1].amount is None
        assert created.ingredients[1].unit is None

        scaled = await recipe_service.get_recipe(
            db_session, created.id, servings=Decimal("6")
        )
        assert scaled.servings == Decimal("4.00")
        assert scaled.scaled_servings == Decimal("6.00")
        assert scaled.ingredients[0].amount == Decimal("7.50")
        assert scaled.ingredients[1].amount is None

        # Unscaled read still shows original 5.00 dl
        unscaled = await recipe_service.get_recipe(db_session, created.id)
        assert unscaled.scaled_servings is None
        assert unscaled.ingredients[0].amount == Decimal("5.00")

    async def test_patch_preserves_cook_links_and_autolinks_new_ingredients(
        self, db_session: AsyncSession
    ) -> None:
        soy = await _make_product(db_session, "Light soy sauce")
        garlic = await _make_product(db_session, "Garlic")

        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            created = await recipe_service.create_recipe(
                db_session,
                RecipeCreate(
                    name="Stir-fry",
                    servings=Decimal("2"),
                    ingredients=[
                        RecipeIngredientIn(
                            name="house sauce", amount=Decimal("2"), unit="tbsp"
                        )
                    ],
                ),
            )
            assert created.ingredients[0].product_id is None

            await recipe_service.link_ingredient_product(
                db_session,
                created.id,
                created.ingredients[0].id,
                IngredientProductLinkRequest(product_id=soy.id),
            )

            updated = await recipe_service.update_recipe(
                db_session,
                created.id,
                RecipeUpdate(
                    ingredients=[
                        RecipeIngredientIn(
                            name="house sauce", amount=Decimal("3"), unit="tbsp"
                        ),
                        RecipeIngredientIn(
                            name="Garlic", amount=Decimal("2"), unit="pcs"
                        ),
                    ]
                ),
            )

        by_name = {ing.name: ing for ing in updated.ingredients}
        assert by_name["house sauce"].product_id == soy.id
        assert by_name["house sauce"].link_source == LinkSource.COOK
        assert by_name["Garlic"].product_id == garlic.id
        assert by_name["Garlic"].link_source == LinkSource.EXACT_KEY

    async def test_product_rename_and_split_preserve_recipe_links(
        self, db_session: AsyncSession
    ) -> None:
        from datetime import date

        from app.models.inventory_item import InventoryItem

        product = await _make_product(
            db_session, "Karelian pie", category="ready_meals"
        )
        item = InventoryItem(
            product_master_id=product.id,
            initial_quantity=Decimal("1"),
            current_quantity=Decimal("1"),
            unit="pcs",
            status="sealed",
            expiry_date=date(2026, 12, 30),
            location="main_fridge",
        )
        db_session.add(item)
        await db_session.commit()

        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            recipe = await recipe_service.create_recipe(
                db_session,
                RecipeCreate(
                    name="Brunch",
                    servings=Decimal("2"),
                    ingredients=[
                        RecipeIngredientIn(
                            name="Karelian pie", amount=Decimal("4"), unit="pcs"
                        )
                    ],
                ),
            )
        assert recipe.ingredients[0].product_id == product.id

        # Rename product -> link follows product_id and reflects new name
        product.canonical_name = "Rice pie"
        await db_session.commit()

        reloaded = await recipe_service.get_recipe(db_session, recipe.id)
        assert reloaded.ingredients[0].product_id == product.id
        assert reloaded.ingredients[0].product_name == "Rice pie"

        # CL8 split off an item -> link stays with source product
        with (
            patch(
                "app.services.product_split.broadcast_inventory_update",
                new_callable=AsyncMock,
            ),
            patch(
                "app.services.product_split.broadcast_product_update",
                new_callable=AsyncMock,
            ),
        ):
            await split_items(
                db_session,
                product.id,
                item_ids=[item.id],
                new=NewProduct(name="Karelian stew", category="ready_meals"),
            )

        after_split = await recipe_service.get_recipe(db_session, recipe.id)
        assert after_split.ingredients[0].product_id == product.id

    async def test_sub_recipe_self_reference_and_missing_rejected(
        self, db_session: AsyncSession
    ) -> None:
        with patch(
            "app.services.recipes.broadcast_recipe_update", new_callable=AsyncMock
        ):
            recipe = await recipe_service.create_recipe(
                db_session,
                RecipeCreate(name="Pasta", servings=Decimal("2")),
            )

            with pytest.raises(recipe_service.InvalidRecipeError):
                await recipe_service.update_recipe(
                    db_session,
                    recipe.id,
                    RecipeUpdate(
                        ingredients=[
                            RecipeIngredientIn(name="Pasta", sub_recipe_id=recipe.id)
                        ]
                    ),
                )

            with pytest.raises(recipe_service.RecipeNotFoundError):
                await recipe_service.create_recipe(
                    db_session,
                    RecipeCreate(
                        name="Bad",
                        servings=Decimal("2"),
                        ingredients=[
                            RecipeIngredientIn(
                                name="Ghost sauce", sub_recipe_id=uuid4()
                            )
                        ],
                    ),
                )

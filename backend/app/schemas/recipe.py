"""Pydantic schemas for Recipe API (RC1)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.units import canonical_factor, to_canonical_decimal
from app.models.recipe import LinkSource, RecipeSource
from app.schemas.types import JsonDecimal


class RecipeSectionIn(BaseModel):
    """Input schema for a recipe section."""

    name: str = Field(..., min_length=1)
    order: int | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Section name must not be empty")
        return stripped


class RecipeStepIn(BaseModel):
    """Input schema for a recipe step."""

    text: str = Field(..., min_length=1)
    order: int | None = None
    section_index: int | None = Field(default=None, ge=0)
    section_order: int | None = None
    section_id: UUID | None = None
    timer_min_seconds: int | None = Field(default=None, ge=0)
    timer_max_seconds: int | None = Field(default=None, ge=0)
    completion_criterion: str | None = None

    @field_validator("text")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Step text must not be empty")
        return stripped

    @model_validator(mode="after")
    def _validate_timer_range(self) -> "RecipeStepIn":
        if (
            self.timer_min_seconds is not None
            and self.timer_max_seconds is not None
            and self.timer_max_seconds < self.timer_min_seconds
        ):
            raise ValueError("timer_max_seconds must be >= timer_min_seconds")
        return self


class RecipeIngredientIn(BaseModel):
    """Input schema for a recipe ingredient line with DEC-1 unit canonicalization."""

    id: UUID | None = None
    name: str = Field(..., min_length=1)
    order: int | None = None
    amount: JsonDecimal | None = None
    unit: str | None = None
    note: str | None = None
    optional: bool = False
    section_index: int | None = Field(default=None, ge=0)
    section_order: int | None = None
    section_id: UUID | None = None
    step_index: int | None = Field(default=None, ge=0)
    step_order: int | None = None
    step_id: UUID | None = None
    ingredient_id: UUID | None = None
    product_id: UUID | None = None
    sub_recipe_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Ingredient name must not be empty")
        return stripped

    @model_validator(mode="after")
    def _validate_and_canonicalize_unit(self) -> "RecipeIngredientIn":
        if self.amount is not None:
            if self.amount <= 0:
                raise ValueError("amount must be greater than 0")
            if self.unit is None or not self.unit.strip():
                raise ValueError("unit is required when amount is set")

        if self.unit is not None:
            unit_text = self.unit.strip()
            if not unit_text:
                self.unit = None
            else:
                _, canonical = canonical_factor(unit_text)
                if self.amount is not None:
                    converted = to_canonical_decimal(self.amount, unit_text)
                    if converted is None or converted <= 0:
                        raise ValueError(
                            "amount must be greater than 0 after unit conversion"
                        )
                    self.amount = converted
                self.unit = canonical

        return self


class RecipeCreate(BaseModel):
    """Request schema for creating a recipe."""

    name: str = Field(..., min_length=1)
    description: str | None = None
    servings: JsonDecimal = Field(default=Decimal("1"), gt=0)
    total_time_minutes: int | None = Field(default=None, ge=0)
    active_time_minutes: int | None = Field(default=None, ge=0)
    difficulty: str | None = None
    tags: list[str] = Field(default_factory=list)
    source: RecipeSource = RecipeSource.MANUAL
    source_url: str | None = None
    source_id: str | None = None
    source_hash: str | None = None
    language: str = Field(default="en", min_length=1)
    sections: list[RecipeSectionIn] = Field(default_factory=list)
    steps: list[RecipeStepIn] = Field(default_factory=list)
    ingredients: list[RecipeIngredientIn] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Recipe name must not be empty")
        return stripped


class RecipeUpdate(BaseModel):
    """Request schema for updating a recipe (metadata and/or nested children)."""

    name: str | None = None
    description: str | None = None
    servings: JsonDecimal | None = Field(default=None, gt=0)
    total_time_minutes: int | None = Field(default=None, ge=0)
    active_time_minutes: int | None = Field(default=None, ge=0)
    difficulty: str | None = None
    tags: list[str] | None = None
    source: RecipeSource | None = None
    source_url: str | None = None
    source_id: str | None = None
    source_hash: str | None = None
    language: str | None = None
    sections: list[RecipeSectionIn] | None = None
    steps: list[RecipeStepIn] | None = None
    ingredients: list[RecipeIngredientIn] | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Recipe name must not be empty")
        return stripped


class IngredientProductLinkRequest(BaseModel):
    """Request body for PUT /api/recipes/{id}/ingredients/{iid}/product."""

    product_id: UUID | None = None
    scope: Literal["recipe_ingredient", "ingredient"] = "recipe_ingredient"


class RecipeSectionResponse(BaseModel):
    """Response schema for a recipe section."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    order: int
    name: str


class RecipeStepResponse(BaseModel):
    """Response schema for a recipe step."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    section_id: UUID | None = None
    order: int
    text: str
    timer_min_seconds: int | None = None
    timer_max_seconds: int | None = None
    completion_criterion: str | None = None


class RecipeIngredientResponse(BaseModel):
    """Response schema for a recipe ingredient including effective product link."""

    id: UUID
    section_id: UUID | None = None
    step_id: UUID | None = None
    order: int
    name: str
    amount: JsonDecimal | None = None
    unit: str | None = None
    note: str | None = None
    optional: bool = False
    ingredient_id: UUID | None = None
    product_id: UUID | None = None
    product_name: str | None = None
    link_source: LinkSource | None = None
    sub_recipe_id: UUID | None = None


class RecipeResponse(BaseModel):
    """Response schema for a recipe with sections, steps, and ingredients."""

    id: UUID
    name: str
    description: str | None = None
    servings: JsonDecimal
    scaled_servings: JsonDecimal | None = None
    total_time_minutes: int | None = None
    active_time_minutes: int | None = None
    difficulty: str | None = None
    tags: list[str] = Field(default_factory=list)
    source: RecipeSource
    source_url: str | None = None
    source_id: str | None = None
    source_hash: str | None = None
    language: str
    created_at: datetime
    updated_at: datetime
    sections: list[RecipeSectionResponse] = Field(default_factory=list)
    steps: list[RecipeStepResponse] = Field(default_factory=list)
    ingredients: list[RecipeIngredientResponse] = Field(default_factory=list)


IngredientAvailabilityStatus = Literal["available", "partial", "missing", "unlinked"]
CookableStrategy = Literal["all", "expiring"]
RecipeSwapSource = Literal["confirmed", "neighbour", "same_category", "model"]


class ConfirmedSwapAvailability(BaseModel):
    """Confirmed swap status reported alongside exact-link availability (RC6)."""

    swap_id: UUID
    product_id: UUID
    product_name: str
    product_name_fi: str | None = None
    ratio: JsonDecimal = Decimal("1")
    in_stock: bool = False
    available_amount: JsonDecimal | None = None
    unit: str | None = None
    covers_requirement: bool = False
    earliest_expiry_date: date | None = None


class IngredientAvailabilityResponse(BaseModel):
    """Availability status for a single recipe ingredient (RC3, RC6)."""

    ingredient_id: UUID
    name: str
    optional: bool = False
    status: IngredientAvailabilityStatus
    required_amount: JsonDecimal | None = None
    unit: str | None = None
    available_amount: JsonDecimal | None = None
    shortage_amount: JsonDecimal | None = None
    unit_mismatch: bool = False
    product_id: UUID | None = None
    product_name: str | None = None
    link_source: LinkSource | None = None
    earliest_expiry: date | None = None
    confirmed_swaps: list[ConfirmedSwapAvailability] = Field(default_factory=list)


class RecipeAvailabilityResponse(BaseModel):
    """Cookability and per-ingredient stock availability for a recipe (RC3, RC6)."""

    recipe_id: UUID
    recipe_name: str
    servings: JsonDecimal
    scaled_servings: JsonDecimal | None = None
    cookable: bool
    available_ratio: float
    required_count: int
    available_count: int
    partial_count: int
    missing_count: int
    unlinked_count: int
    expiring_score: float = 0.0
    cookable_with_swaps: bool = False
    swaps_needed_count: int = 0
    ingredients: list[IngredientAvailabilityResponse] = Field(default_factory=list)


CookShortageReason = Literal["unlinked", "missing", "partial", "unit_mismatch"]


class RecipeCookSwapIn(BaseModel):
    """Per-ingredient product swap for a single cook (never modifies the recipe link)."""

    recipe_ingredient_id: UUID
    product_id: UUID
    ratio: JsonDecimal = Field(default=Decimal("1"), gt=0)


class RecipeCookRequest(BaseModel):
    """Request schema for POST /api/recipes/{recipe_id}/cook (RC4)."""

    servings: JsonDecimal | None = Field(default=None, gt=0)
    dry_run: bool = False
    swaps: list[RecipeCookSwapIn] = Field(default_factory=list)
    allow_partial: bool = False

    @model_validator(mode="after")
    def _validate_unique_swap_ingredients(self) -> "RecipeCookRequest":
        seen: set[UUID] = set()
        for swap in self.swaps:
            if swap.recipe_ingredient_id in seen:
                raise ValueError(
                    f"Duplicate swap for recipe_ingredient_id '{swap.recipe_ingredient_id}'"
                )
            seen.add(swap.recipe_ingredient_id)
        return self


class RecipeCookDeduction(BaseModel):
    """One planned or executed inventory deduction from cooking a recipe."""

    recipe_ingredient_id: UUID
    ingredient_name: str
    inventory_item_id: UUID
    product_id: UUID
    product_name: str
    amount: JsonDecimal
    unit: str
    remaining: JsonDecimal
    status: str
    swapped: bool = False


class RecipeCookShortage(BaseModel):
    """One ingredient shortage found while planning or executing a cook."""

    recipe_ingredient_id: UUID
    ingredient_name: str
    optional: bool = False
    reason: CookShortageReason
    required_amount: JsonDecimal | None = None
    available_amount: JsonDecimal | None = None
    shortage_amount: JsonDecimal | None = None
    unit: str | None = None
    product_id: UUID | None = None
    product_name: str | None = None


class RecipeCookResponse(BaseModel):
    """Response schema for POST /api/recipes/{recipe_id}/cook (RC4)."""

    session_id: UUID | None = None
    recipe_id: UUID
    recipe_name: str
    servings: JsonDecimal
    dry_run: bool
    batch_id: UUID | None = None
    deductions: list[RecipeCookDeduction] = Field(default_factory=list)
    shortages: list[RecipeCookShortage] = Field(default_factory=list)
    swaps: list[RecipeCookSwapIn] = Field(default_factory=list)
    cooked_at: datetime | None = None


class RecipeSwapIn(BaseModel):
    """Request schema for confirming/upserting a recipe ingredient swap (RC6)."""

    product_id: UUID
    ratio: JsonDecimal = Field(default=Decimal("1"), gt=0)


class RecipeSwapOut(BaseModel):
    """Response schema for a persisted confirmed swap (RC6)."""

    id: UUID
    recipe_ingredient_id: UUID
    product_id: UUID
    product_name: str
    product_name_fi: str | None = None
    ratio: JsonDecimal
    confirmed_at: datetime


class RecipeSwapCandidateOut(BaseModel):
    """One ranked swap candidate for a recipe ingredient (RC6)."""

    product_id: UUID
    product_name: str
    product_name_fi: str | None = None
    category_name: str | None = None
    source: RecipeSwapSource
    swap_id: UUID | None = None
    ratio: JsonDecimal = Decimal("1")
    in_stock: bool
    earliest_expiry_date: date | None = None
    reason: str | None = None


class RecipeSwapListResponse(BaseModel):
    """Response schema for GET /api/recipes/{id}/ingredients/{iid}/swaps (RC6)."""

    recipe_id: UUID
    ingredient_id: UUID
    ingredient_name: str
    candidates: list[RecipeSwapCandidateOut] = Field(default_factory=list)


RecipeImportFormat = Literal["json_ld", "howtocook"]
RecipeImportAction = Literal["create", "update", "unchanged", "conflict_edited"]


class RecipeImportRequest(BaseModel):
    """Request schema for POST /api/recipes/import (RC2)."""

    format: RecipeImportFormat
    payload: dict[str, Any] | str
    dry_run: bool = False
    source_url: str | None = None
    source_hash: str | None = None
    force: bool = False


class RecipeImportSectionPreview(BaseModel):
    """Parsed section in a recipe import preview."""

    order: int
    name: str


class RecipeImportStepPreview(BaseModel):
    """Parsed step in a recipe import preview."""

    order: int
    section_order: int | None = None
    text: str
    timer_min_seconds: int | None = None
    timer_max_seconds: int | None = None
    completion_criterion: str | None = None


class RecipeImportIngredientPreview(BaseModel):
    """Parsed ingredient with exact-key (or preserved cook) product link in a preview."""

    order: int
    section_order: int | None = None
    name: str
    amount: JsonDecimal | None = None
    unit: str | None = None
    note: str | None = None
    optional: bool = False
    product_master_id: UUID | None = None
    product_name: str | None = None
    link_source: LinkSource | None = None


class RecipeImportPreview(BaseModel):
    """Parsed recipe representation returned for both dry-run and real imports."""

    name: str
    description: str | None = None
    servings: JsonDecimal
    total_time_minutes: int | None = None
    active_time_minutes: int | None = None
    difficulty: str | None = None
    tags: list[str] = Field(default_factory=list)
    source_url: str | None = None
    source_id: str | None = None
    source_hash: str | None = None
    language: str = "en"
    sections: list[RecipeImportSectionPreview] = Field(default_factory=list)
    steps: list[RecipeImportStepPreview] = Field(default_factory=list)
    ingredients: list[RecipeImportIngredientPreview] = Field(default_factory=list)


class RecipeImportResponse(BaseModel):
    """Response schema for POST /api/recipes/import (RC2)."""

    action: RecipeImportAction
    dry_run: bool
    recipe: RecipeResponse | None = None
    preview: RecipeImportPreview
    unlinked_ingredients: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

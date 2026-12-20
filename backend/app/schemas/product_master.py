from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.domain.units import unit_type_for
from app.models.product_master import EmojiMatch, IconStatus, ShelfLifeSource
from app.schemas.types import JsonDecimal, canonicalize_units


class ProductMasterBase(BaseModel):
    """Base product master schema with common fields."""

    canonical_name: str = Field(..., description="Canonical product name")
    category: str = Field(..., description="Product category ID")
    storage_type: str = Field(
        ..., description="Storage type: refrigerator, freezer, pantry"
    )
    default_shelf_life_days: int = Field(
        ..., gt=0, description="Default shelf life (unopened)"
    )
    avg_piece_grams: JsonDecimal | None = Field(
        None,
        gt=0,
        description="Roughly what one piece weighs, so weighed produce can be counted (Q2)",
    )
    pack_grams: JsonDecimal | None = Field(
        None,
        gt=0,
        description="Roughly what one pack weighs, so a counted line can be weighed (Q8)",
    )
    opened_shelf_life_days: int | None = Field(
        None, gt=0, description="Shelf life after opening"
    )
    frozen_shelf_life_days: int | None = Field(
        None,
        gt=0,
        description="Days it keeps once frozen; null falls back to the category (H52)",
    )
    unit_type: str = Field(
        ...,
        description="Unit type: volume, weight, count (derived from default_unit on write)",
    )
    default_unit: str = Field(
        ..., description="Default unit: dl, tsp, tbsp, g, pcs (others convert on write)"
    )
    default_quantity: JsonDecimal | None = Field(
        None, gt=0, description="Default quantity"
    )
    min_stock_quantity: JsonDecimal | None = Field(
        None, ge=0, description="Minimum stock threshold"
    )
    reorder_quantity: JsonDecimal | None = Field(
        None, gt=0, description="Reorder quantity"
    )
    off_product_id: str | None = Field(None, description="Open Food Facts product ID")


class ProductMasterCreate(ProductMasterBase):
    """Schema for creating a new product."""

    @model_validator(mode="after")
    def canonical_units(self) -> "ProductMasterCreate":
        unit = canonicalize_units(
            self,
            "default_unit",
            ["default_quantity", "min_stock_quantity", "reorder_quantity"],
        )
        if unit:
            self.unit_type = unit_type_for(unit)
        return self


class ProductMasterUpdate(BaseModel):
    """Schema for updating a product."""

    canonical_name: str | None = None
    category: str | None = None
    storage_type: str | None = None
    default_shelf_life_days: int | None = Field(None, gt=0)
    pack_grams: JsonDecimal | None = Field(
        None, gt=0, description="Grams in one pack, when the product is weighed (Q8)"
    )
    avg_piece_grams: JsonDecimal | None = Field(None, gt=0)
    opened_shelf_life_days: int | None = Field(None, gt=0)
    frozen_shelf_life_days: int | None = Field(None, gt=0)
    unit_type: str | None = None
    default_unit: str | None = None
    default_quantity: JsonDecimal | None = Field(None, gt=0)
    min_stock_quantity: JsonDecimal | None = Field(None, ge=0)
    reorder_quantity: JsonDecimal | None = Field(None, gt=0)
    off_product_id: str | None = None
    display_names: dict[str, str] | None = Field(
        None,
        description=(
            "The cook's own name per language, e.g. {'fi': 'Maito'} (Post-MVP frontier "
            "item 13); written as `source: cook`, which a later model proposal never "
            "overwrites. Only the languages included are touched - this is a partial "
            "update of the map, not a replacement of it."
        ),
    )
    keep_old_name: bool | None = Field(
        None,
        description=(
            "Read only when `canonical_name` changes (CL8 ruling 3). True or omitted: the "
            "old name stays a cook synonym and still finds this product. False: the old "
            "name is forgotten. Not a column"
        ),
    )

    @model_validator(mode="after")
    def known_languages(self) -> "ProductMasterUpdate":
        """Every key of `display_names` must be one `GET /products` can ever answer with.

        Imported here, not at module level, for the same reason `_generation_enabled`
        (below) imports `app.core.config` late: a schema module should not need the
        services package built just to be imported.
        """
        if self.display_names:
            from app.services.display_names import SUPPORTED_LANGUAGES

            unknown = sorted(set(self.display_names) - set(SUPPORTED_LANGUAGES))
            if unknown:
                raise ValueError(
                    f"Unsupported language code(s): {', '.join(unknown)}; "
                    f"supported: {', '.join(SUPPORTED_LANGUAGES)}"
                )
        return self

    @model_validator(mode="after")
    def canonical_units(self) -> "ProductMasterUpdate":
        unit = canonicalize_units(
            self,
            "default_unit",
            ["default_quantity", "min_stock_quantity", "reorder_quantity"],
        )
        if unit:
            self.unit_type = unit_type_for(unit)
        return self


class ProductMasterResponse(ProductMasterBase):
    """Schema for product API responses."""

    id: UUID
    # Read-only on purpose: provenance is derived from what the writer did, never
    # claimed by the caller. PATCHing a shelf life is what makes it `cook` (Q11).
    shelf_life_source: ShelfLifeSource = Field(
        ShelfLifeSource.CATEGORY,
        description="Where the shelf life came from: the category, the model, or the cook",
    )
    off_data: dict | None = Field(None, description="Cached Open Food Facts data")
    icon_status: IconStatus | None = Field(
        None,
        description=(
            "The generated icon (Q18-G2): pending, ready, failed (any earlier image kept) or "
            "cleared (the cook chose the category emoji); null: never generated"
        ),
    )
    icon_version: int | None = Field(
        None,
        description=(
            "Version for /products/{id}/icon.png?v=; null: no generated image, show the emoji"
        ),
    )
    icon_seed: int | None = Field(
        None,
        description=(
            "The seed ComfyUI used for the current image; null before generation, after "
            "the cook clears it, or when the icon came from the repo's icon library "
            "(operator ask 2026-10-03) rather than a render - no migration marks that, "
            "this is it. Read-only."
        ),
    )
    icon_canonical_at: datetime | None = Field(
        None,
        description=(
            "When the cook marked this product's icon canonical (icon curation, operator "
            "ask 2026-10-03), ready to submit to the repo's icon library; null: not "
            "marked. A fresh generated image or a clear drops the mark. Read-only."
        ),
    )
    generation_enabled: bool = Field(
        False,
        description=(
            "Whether ComfyUI generation is configured on this server (COMFYUI_BASE_URL set); "
            "when false the product sheet shows a plain note instead of Regenerate"
        ),
    )
    emoji: str | None = Field(
        None,
        description=(
            "The exact Apple emoji (Q18 build), one from GET /products/emoji/reference; "
            "shown on the tile only when emoji_match is exact or cook"
        ),
    )
    emoji_match: EmojiMatch | None = Field(
        None,
        description=(
            "exact (the curated table, or a confirmed proposal), proposed (the model's "
            "answer, not yet confirmed - never shown), none (the gap list, or rejected), "
            "cook (set by hand) or cleared (the cook chose no emoji); null: never looked up"
        ),
    )
    display_names: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "The product's name by language code (Post-MVP frontier item 13), e.g. "
            "{'fi': 'Maito'}; a language with no entry falls back to canonical_name "
            "(English). Never a resolution key - matching a receipt line is unaffected."
        ),
    )
    display_name_sources: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Whose word each display_names entry is - 'cook' or 'model' - by the same "
            "language code; the product sheet marks a 'model' name as proposed."
        ),
    )
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def _generation_enabled(self) -> "ProductMasterResponse":
        """Always the server's own setting, never whatever the ORM row happened to carry.

        Imported here, not at module level: a schema module importing `app.core.config`
        at import time makes `Settings()` build eagerly for anything that merely imports
        this schema (`scripts/check_vocabularies.py` does, with no DB env vars set) -
        unrelated code should not need a database configured just to import a type.
        """
        from app.core.config import settings

        self.generation_enabled = bool(settings.COMFYUI_BASE_URL)
        return self


class ProductEmojiRequest(BaseModel):
    """The cook's own choice for a product's emoji (Q18 build)."""

    emoji: str | None = Field(
        None, description="One from GET /products/emoji/reference; null clears it"
    )


class EmojiReferenceEntry(BaseModel):
    """One pickable emoji, for the product edit sheet."""

    emoji: str
    name: str


class IconRedrawRequest(BaseModel):
    """Regenerate a product's icon (Q18-G2), optionally with a word from the cook."""

    hint: str | None = Field(
        None,
        max_length=200,
        description='What it looks like, e.g. "oval rye pastry with rice filling"',
    )


class CatalogEstimateChange(BaseModel):
    """One product a catalog refresh would change, and what to (Q11)."""

    id: UUID
    canonical_name: str
    product_display_names: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "The product's name by language code, e.g. {'fi': 'Maito'}; a language with "
            "no entry falls back to `canonical_name` (FI3)."
        ),
    )
    category: str
    current_days: int = Field(..., description="The shelf life stored today")
    proposed_days: int = Field(..., description="What the model says it should be")
    current_opened: int | None = None
    proposed_opened: int | None = None

    model_config = {"from_attributes": True}


class CatalogEstimateResponse(BaseModel):
    """What a refresh found. `applied` says whether any of it was written."""

    considered: int = Field(
        ..., description="Products whose shelf life is still a category placeholder"
    )
    answered: int = Field(
        ..., description="Of those, how many the model gave a usable number for"
    )
    applied: bool = Field(..., description="False for a dry run, which is the default")
    items_redated: int = Field(
        0, description="Stock whose expiry moved with the new shelf lives (Q12)"
    )
    changes: list[CatalogEstimateChange]


class ProductMergeRequest(BaseModel):
    """Which product the one in the path is folded into."""

    target_id: UUID = Field(..., description="The product that survives the merge")


class ProductMergeResponse(BaseModel):
    """What the merge did, so the cook can see the duplicate was not just deleted."""

    source_id: UUID = Field(..., description="The product that was merged away")
    source_name: str = Field(
        ..., description="Its canonical name, now a synonym of the target"
    )
    target: ProductMasterResponse = Field(..., description="The surviving product")
    moved: dict[str, int] = Field(
        ..., description="Rows re-pointed at the target, by table"
    )
    dropped: dict[str, int] = Field(
        ...,
        description="Duplicate rows dropped because the target already had them, by table",
    )

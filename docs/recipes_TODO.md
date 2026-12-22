# Recipes — Development TODO

Planned 2026-10-18. Post-MVP frontier, item 15 of `docs/TODO.md` ("a recipes view inside the
fridge view", asked 2026-09-24) grows into this file.

## Rulings (operator, 2026-10-18)
- **Recipes are their own feature, not part of the agent track.** A backend and an iPad
  implementation in Kyokki. The agent uses the same HTTP API as the iPad does (AG1 tokens, AG2
  error shapes, idempotency keys); the `kyokki recipe` CLI commands and the skill text stay in
  `docs/agent_TODO.md` as a consumer of this API.
- **Recipes are stored natively in Kyokki** (Postgres, own tables, own screens). No Mealie or
  Tandoor: AG0 is dropped, AG5 is replaced by this file, and the recipe parts of
  `mealie_integration_TODO.md` are superseded.
- **Substitutions are a separate layer, never identity** (rules under RC6).

## Goal
From what is in storage, the kitchen can:
1. see which recipes it can cook now, and which use food that is about to expire;
2. see what a recipe is missing, and put exactly that on the shopping list;
3. when an ingredient is missing, get a sensible swap from what is in stock, confirm it, and
   have Kyokki remember it for that recipe;
4. cook a recipe and have the stock go down by what was used, with undo.

## Design principles
- **One behaviour, every surface.** The rules live in `app/services/recipes*.py`; the iPad, the
  agent (HTTP and CLI) and Home Assistant call the same endpoints. Layering as in `CLAUDE.md`.
- **An ingredient links to a generic product by an exact key only** (CL8,
  `docs/PRODUCT_IDENTITY_SPEC.md` "The rule", K1-K4). No similarity score, no model "is X the
  same as Y". An ingredient with no exact key stays *unlinked* and is shown as such; the cook
  links it explicitly. Candidates may be offered as **unticked suggestions** (CL8 ruling), and a
  link records its source like a join does, so it can be undone.
- **Recipe text is kept as written.** The ingredient's own name, amount and note are stored as
  imported; the product link sits next to them and never rewrites them.
- **Units follow DEC-1** (`dl | tsp | tbsp | g | pcs`), converted on write as stock is. `pcs`
  does not convert to weight (open question below).
- **Cooking is consumption.** A cook deducts through the existing consume service, so status,
  the opened clock, the consumption log, broadcasts, the min-stock check and the general undo
  all apply unchanged.
- **Mutations broadcast** over the WebSocket like inventory does (`recipe_update`).
- **No model work after a manual edit** (ruling 2026-10-09): the LLM is used only on an
  explicit request (import parsing, "suggest a swap"), never after the cook edits a recipe.

## Increments

### RC1 — Recipe model and API (backend, migration) — merged (#245)
- Merged in #245 (`c1a9f3e82b47_recipes.py`, `models/recipe.py`, `schemas/recipe.py`, `crud/recipe.py`, `services/recipes.py`, `api/endpoints/recipes.py`); not yet seen on the homelab.
- Tables:
  - `recipe`: name, description, servings, total/active time, difficulty, tags, source
    (`manual | import`, source URL or project id), language, timestamps.
  - `recipe_section` (optional grouping, e.g. "Sauce") and `recipe_step`: order, text, timer as a
    range (min/max seconds), completion criterion (HowToCook "until the edges brown").
  - `recipe_ingredient`: recipe, optional step and section, order, name as written, amount,
    unit (DEC-1), note, `optional` flag, `product_master_id` (nullable), `link_source`
    (`exact_key | cook`), and `sub_recipe_id` (nullable) for a sauce or base that is its own
    recipe.
- CRUD: `GET/POST /api/recipes`, `GET/PATCH/DELETE /api/recipes/{id}`, servings scaling on read
  (`?servings=N`). Search by name and by product (`?q=`, `?product_id=`).
- Linking: `PUT /api/recipes/{id}/ingredients/{iid}/product {product_id | null}`; on create and
  import, exact keys link automatically (`link_source=exact_key`). A rename or a CL8 split of a
  product carries its links (they point at the product id), and a split asks nothing: links
  stay with the source product.
- Tests: the Karelian rule holds here too ("Karelian stew" never links to "Karelian pie"), a
  `tests/db/` only-head hand-off for the migration lane.

### RC2 — Import (backend) — merged (#260)
- Merged in #260 (`services/recipe_import.py`, `schemas/recipe.py`, `crud/recipe.py`, `api/endpoints/recipes.py`, unit/API tests and fixtures); not yet seen on the homelab.
- `POST /api/recipes/import {format, payload, dry_run, source_url, source_hash, force}`: schema.org `Recipe` JSON-LD (`json_ld`) and translated HowToCook Format 1 JSON (`howtocook`, verified against three real fixtures: stir-fry, soup, and bibimbap with sauce). Amounts from HowToCook's calculations are kept exactly.
- Dry run returns the parsed recipe preview, unlinked ingredients, warnings, and re-import action (`create | update | unchanged | conflict_edited`). Re-import matches `(source='import', source_id)` + `source_hash` and refuses edited recipes (`409 conflict`) unless `force=true`. Import never creates products.
- URL scraping is later, not here.

### RC3 — Availability: what can be cooked, what is missing (backend) — merged (#248)
- Merged in #248 (`services/recipe_availability.py`, `schemas/recipe.py`, `api/endpoints/recipes.py`); not yet seen on the homelab.
- `GET /api/recipes/cookable?servings=&strategy=all|expiring` and `GET /api/recipes/{id}/availability?servings=`: per recipe the share of
  ingredients in stock, and per ingredient `available | partial | missing | unlinked`, with the
  amount short. Optional ingredients do not count against it. `expiring` ranks recipes by how
  much soon-expiring stock they use, weighted by days left (the run-out and expiry data that
  already exist).
- "Cookable" counts **exact links only**. A swap (RC6) is reported beside it, never folded in:
  "90 %, or 100 % with one swap".

### RC4 — Cook (backend) — merged (#252)
- Merged in #252 (`d4f8a2c91e63_cooking_session.py`, `models/recipe.py`, `schemas/recipe.py`, `services/recipe_cook.py`, `api/endpoints/recipes.py`, `crud/inventory_item.py`); not yet seen on the homelab.
- `POST /api/recipes/{id}/cook {servings, dry_run, swaps, allow_partial}`: a dry run lists the
  deductions per inventory item (earliest expiry first) and the shortages; a real cook needs no
  shortage or `allow_partial`, runs in one transaction through the consume service, writes a
  `cooking_session` (recipe, servings, deductions, swaps used), broadcasts, and is undoable as
  one step through the general undo.
- `Idempotency-Key` honoured (agent retries).

### RC5 — Gaps to the shopping list (backend) — merged (#251)
- Merged in #251 (`services/shopping_generate.py`, `schemas/shopping_list_item.py`, `api/endpoints/shopping.py`); not yet seen on the homelab.
- `POST /api/shopping/generate` accepts `{"recipe": {"id", "servings"}}` objects alongside `"low_stock"` and `"runout"` strings (several allowed; 400 `invalid` on malformed shapes, 404 `not_found` on unknown recipe IDs). Need per product minus stock on hand, merged into open rows with a source note, alongside `low_stock` and `runout`. Unlinked ingredients go on as free text.
- Meal plans (`meal_plan:{from,to}`) stay post-MVP backlog.

### RC6 — Substitutions (backend) — merged (#256)
- Merged in #256 (`e7b2c4d89a15_recipe_swap.py`, `models/recipe.py`, `schemas/recipe.py`, `services/recipe_swaps.py`, `services/recipe_availability.py`, `api/endpoints/recipes.py`); not yet seen on the homelab.
Rules (operator, 2026-10-18):
- **Never a product link.** A swap is "for this recipe's ingredient, use that product". It does
  not join products, does not create an alias or a learned name, and never touches
  `recipe_ingredient.product_master_id`.
- **Only when asked**: when a recipe is short, or when the cook asks "what can I use instead?"
  (`GET /api/recipes/{id}/ingredients/{iid}/swaps`). Order: swaps the cook confirmed before for
  this ingredient; then products in stock in the same category or a curated neighbour group
  (e.g. sour cream ↔ crème fraîche ↔ quark ↔ Greek yoghurt), preferring soon-expiring stock; then,
  on an explicit tap, a model proposal through the gateway (`settings`, no hardcoded model),
  which may only name products that are in stock.
- **The cook confirms; Kyokki remembers.** A confirmed swap is stored per recipe ingredient
  (`recipe_swap`: ingredient, product, amount ratio, confirmed at) and offered first next time.
  It can be forgotten. A cook (RC4) and a dry run deduct the swap's product.
- **Availability stays honest**: RC3 reports swaps separately.

### RC7 — iPad screens (frontend, owns `lib/i18n`) — merged (#247, #250, #255, #259, #263)
- Initial screens merged in #247 (`/recipes`, `/recipes/[id]`, `Reseptit` tab in `AppShell`, servings stepper, sections/steps/timers, explicit ingredient product linking, manual create/edit/delete, `recipe_update` live invalidation, Finnish/English i18n); availability badges and "Can cook now" / "Uses what's expiring" filters merged in #250; Cook dry-run sheet with Undo (`RC4`) and "Add missing to shopping" (`RC5`) merged in #255; swaps UI (`SwapIngredientSheet`, honest swap reporting, `CookRecipeSheet` swaps) and fridge-to-recipes entry merged in #259; file/paste recipe import (`ImportRecipeSheet`, `json_ld` + `howtocook` auto-detect, dry-run preview, `conflict_edited` overwrite guard) merged in #263; not yet seen on the iPad.

### Agent surface
The endpoints above are the agent's endpoints: AG1 scopes (`recipes:read`, `recipes:write`),
AG2's error shape, dry run, idempotency. The CLI commands
(`kyokki recipe search | show | can-cook [--expiring] | cook [--servings N] [--dry-run]`,
`shopping generate --from recipe`) and the skill text are an agent-track increment after RC4/RC5
(`docs/agent_TODO.md`, AG8).

## Order
```
RC1 model + API ─┬─> RC2 import
                 ├─> RC3 availability ─┬─> RC5 gaps to shopping
                 │                     └─> RC6 substitutions
                 └─> RC4 cook
RC7 iPad: starts after RC1's contract; grows with RC3-RC6
AG8 CLI + skill: after RC4 and RC5
```
Needs **CL8 L1** (exact keys) merged first: RC1's automatic linking uses the same key function.

## Open questions (decide in the named increment)
- ~~RC1: `pcs` ingredients against weight stock~~ — settled in R7 (#245): `product_master.avg_piece_grams` already exists and covers `pcs`-vs-weight; RC1 stores canonical DEC-1 units (`dl | tsp | tbsp | g | pcs`).
- ~~RC1/RC2: where an ingredient's product link is stored~~ — settled in R7 (#245): adopted shared `ingredient` + `ingredient_name` tables alongside `recipe_ingredient.product_master_id` per-recipe override; exact-key multi-name conflict links neither; `recipe` includes `source_url`, `source_id`, and `source_hash` for RC2 re-import.
- ~~RC2: the HowToCook file format from the translation project.~~ — settled in R11 (#260): Format 1 JSON (`/work/howtocook-i18n/docs/format-1/`); re-import matches `(source='import', source_id)` + `source_hash`, preserves `link_source='cook'` links on unedited updates, and refuses edited recipes (`409 conflict`) unless `force=true`.
- ~~RC6: who curates the neighbour groups (shipped defaults vs this household's), and the ratio default (1:1 unless stated).~~ — settled in R10 (#256): curated Finnish/English kitchen neighbour groups ship as code defaults (`services/recipe_swaps.py`) with default `ratio = 1.0` unless stated; swaps never touch `recipe_ingredient.product_master_id`.
- ~~RC7: Recipes as its own tab, or entered from the fridge only.~~ — settled in R8 (#247): Recipes has its own top-level navigation tab (`/recipes`, `Reseptit`/`Recipes`) in `AppShell.tsx`; fridge-to-recipes entry stays part of later RC7 increments.

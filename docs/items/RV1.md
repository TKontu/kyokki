# RV1: every line gets its best match, and a same name joins by itself

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Target references:** `docs/PRODUCT_IDENTITY_SPEC.md`, "Rulings (2026-12-14)" and "The rule".
- **Objective:** (1) confirm never answers 409 `name_exists`: a new-product name that is already a
  product's name joins it; (2) confirm tells an untouched uncertain match from one the cook chose, and
  learns accordingly; (3) product search finds a product by any of its names.
- **Premises (check before coding):**
  - `_Confirmation.clashes` in `backend/app/services/receipt_confirm.py` raises `NameExists` for a
    receipt-line item (with `index` or `line_id`) whose name `decide_name` resolves; an item on no line joins;
  - `_provenance` there marks every `accepted_suggestion` as verified (`cook_accepted`);
  - `get_products` in `backend/app/crud/product_master.py` matches `canonical_name` only.
- **Contract for RV2 (fix it first, in the schema):** `ExtractedItem` keeps `product_id` for a certain match
  and `suggestion` for the uncertain one the iPad pre-selects. `ConfirmedItemCreate` gains
  `untouched_suggestion: bool = false`, sent with `product_id` when the cook left that match alone. A cook's
  own pick sends `product_id` alone. `accepted_suggestion` keeps working for older clients.
- **Acceptance:**
  - A line's new name equal to another product's canonical or cook name: 200, stocked on that product, none
    created, `join_source` `name`. A name only the model taught still creates a new product.
  - Two lines in one confirm with the same new name give one product and two items.
  - A same-name join from a served generic name the cook did not edit teaches the printed name as
    unverified; a name the cook typed teaches it as verified.
  - An untouched uncertain match is stocked, with `join_source` `accepted_suggestion`, and its alias stays
    unverified; confirmed untouched again on a later receipt to the same product, it becomes verified.
    A cook's pick is verified at once.
  - KARJALANPAISTI: when selection rejects "Karelian pie", no product is served for the line, neither as
    `product_id` nor as `suggestion`, and its corrected name creates a new product.
  - `GET /api/products?search=` matches canonical names, learned names and display names, ignoring case,
    each product once. "maito" finds Milk when its Finnish name is Maito.
  - A repeat confirm still answers 409 `Receipt already confirmed`. Quick add, the CLI and the bot behave as
    before.
- **In scope:** the files above, `product_identity.py`, `schemas/receipt.py`, the receipts endpoint, their
  tests, and `docs/ARCHITECTURE.md` where it describes the 409. Tests that assert the old 409 change because
  the operator changed the rule: list them in the PR.
- **Non-goals:** the iPad (RV2), tuning selection (RV4), the split sheet's own `name_exists` (CL8-S1). No
  migration expected: every `join_source` used exists.
- **Scale:** search stays one query; confirm adds at most one name lookup per item.
- **Verification:** failing tests first; `bash scripts/gate.sh backend cli`.
- **Seen:** a receipt with an existing name is confirmed on the homelab without an error, after deploy.

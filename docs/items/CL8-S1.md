# CL8-S1: splitting under one of the source's old names moves that name

Status and dependencies live in `docs/TODO.md` (round 2026-10-06-3, "CL8 split"), not here.

- **Target references:** `docs/PRODUCT_IDENTITY_SPEC.md`, "Undoing a wrong join: split" and "Rulings".
- **Objective:** a split to a *new* product whose name is a non-canonical name of the source succeeds,
  and that name then belongs to the new product. Today it answers 409 `name_exists`, so a product
  renamed from "Karelian pie" to "Karelian stew" cannot have its pies split back out as "Karelian pie".
- **Premises (check before coding):**
  - `split_items` refuses on any `product_for_name(..., trust_model=True)` hit, the source included
    (`backend/app/services/product_split.py`, `if existing_target is None`).
  - `_restore_keys` in the same file skips a recorded name that is still taken when a split is undone.
- **In scope:** `backend/app/services/product_split.py`, the split endpoint's docstring in
  `backend/app/api/endpoints/products.py`, and their tests. Crud helpers only if the move needs one.
- **Non-goals:** the confirm 409 (Q43, a different endpoint, awaiting a ruling), un-merge, the iPad,
  any migration.
- **Acceptance:**
  - The new name is a non-canonical name of the source (cook, canonical-history or model row): 200, a
    new product, the name resolves to it, and the source keeps its canonical name and its other names.
  - The new name is the source's current canonical name, or any name of a third product: still 409
    `name_exists`, nothing written.
  - The name moves even with `move_keys=false`, because it is the new product's own name.
  - Undo puts the name back on the source with its previous `source`, and removes the created product
    as it does today.
  - `test_a_model_taught_name_counts_as_existing` asserts the old behaviour for a name on the source.
    Change it to the new rule, and keep a case for a model name on a third product. Say so in the PR.
- **Connections / scale:** no new public symbol expected; one name row per split.
- **Verification:** failing tests first in `backend/tests/services/test_product_split.py`, one endpoint
  test in `backend/tests/api/test_product_split.py`, then `bash scripts/gate.sh backend`.
- **Seen:** a split on the homelab under an old name, after deploy (operator).
- **Evidence / residuals:** none yet.

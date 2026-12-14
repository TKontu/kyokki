# RV2: the review screen shows the matches, and one Confirm takes them all

Status and dependencies live in `docs/TODO.md`, "Current frontier". Needs RV1's contract merged.

- **Target references:** `docs/PRODUCT_IDENTITY_SPEC.md`, "Rulings (2026-12-14)"; RV1's contract.
- **Objective:** a receipt opens with the best match selected on every line, uncertain lines stand out, and
  one tap on Confirm puts everything in as shown.
- **Premises (check before coding):**
  - `chosenProductId` in `frontend/components/receipts/ReceiptItemRow.tsx` ignores `item.suggestion` until
    the cook taps Accept;
  - `ProductSearch` lists nothing until something is typed, and compares only `canonical_name` when it
    decides whether to offer "new".
- **Acceptance:**
  - A line with a suggestion starts with that product selected and the row highlighted, not by colour alone,
    with the printed line and the reason in plain words. Accept, "Accept all" and the `name_exists` prompt
    are gone.
  - Uncertain lines come first, then new products, then certain matches as compact one-line rows. Rows do
    not move while the cook is editing.
  - A line matched to nothing shows "New: <name>" and its category. A line that cannot go in yet (no name or
    category) says so and is left out visibly, as today.
  - Tapping a row opens its controls: change product, rename, category, re-analyse, "not this: new product".
  - The picker lists every product before anything is typed, grouped by category, with the line's own
    category first, and finds by any name. It offers "new" only when no product has that name in either
    language.
  - Confirm sends `untouched_suggestion: true` for a highlighted match left alone, and `product_id` alone
    for one the cook picked, including the same product picked again.
  - Skipped, household and missed-item behaviour is unchanged. Touch targets stay at 44 px or more.
- **In scope:** `frontend/app/receipt/[id]/page.tsx`, `components/receipts/ReceiptItemRow.tsx`,
  `components/products/ProductSearch.tsx`, `types/receipt.ts`, the i18n keys for new text in both languages,
  and tests. Quick Add uses the same picker: check it still works.
- **Non-goals:** translating category and product names (FI1), one add flow (RV3).
- **Shared resources:** this lane owns `frontend/lib/i18n` for the round.
- **Verification:** failing tests first; `bash scripts/gate.sh frontend`.
- **Seen:** the operator confirms one real receipt on the iPad after deploy; count the taps.

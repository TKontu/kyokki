# FI1: category and product names in Finnish

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Target references:** `docs/TODO.md`, Post-MVP item 13 (display language); `frontend/lib/displayName.ts`.
- **Objective:** with the display language set to Finnish, no category or product name on the review, Quick
  Add, products, split and Gone screens is shown in English when a Finnish one exists.
- **Premises (check before coding):**
  - `Category` carries one English `display_name` (`frontend/types/category.ts`), shown as is in
    `ReceiptItemRow`, `app/receipt/[id]/page.tsx`, `QuickAddSheet`, `ProductEditSheet`, `SplitSheet`,
    `app/products/page.tsx` and `app/gone/page.tsx`;
  - `ReceiptItemRow` shows `product_name` / `suggestion.product_name`, the canonical English names, and
    the receipt schemas carry no display names.
- **In scope:**
  - one frontend helper that gives a category's name by id in the chosen language, falling back to
    `display_name` for an unknown id, used on every screen above;
  - display names for the matched product, the suggestion and the `name_exists` product in the receipt
    responses, read at response time and not stored on the line;
  - the review row and its messages, the receipt audit view, the fridge area's spoken item names, and
    the product-saved toast show display names.
- **Non-goals:** error messages and toasts in general (FI2), a category migration, translating the name
  of a product that does not exist yet, receipt text. Display names never become matching keys.
- **Acceptance:** rendered in Finnish, tests show Finnish category names on each screen and the Finnish
  product name on matched, suggested and clashing rows; a product with no Finnish name falls back to its
  canonical name; picking or accepting a product still sends the same request as today; loading display
  names adds a fixed number of queries per receipt.
- **Shared resources:** this lane owns `frontend/lib/i18n` for the round.
- **Verification:** failing tests first; `bash scripts/gate.sh`.
- **Seen:** the operator opens one receipt and Quick Add on the iPad in Finnish, after deploy.

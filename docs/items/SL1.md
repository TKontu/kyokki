# SL1: an item added straight to the freezer gets a freezer date

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Problem:** without a typed date, every new item was dated with the product's ordinary shelf life,
  whatever shelf it went to. Produce put straight into the freezer got 10 days, not 240.
- **Contract (#229):**
  - No typed date, the item goes to the freezer and the product does not live there: expiry is the
    purchase date plus the product's frozen figure, else its category's. `expiry_source` is `frozen`, so
    a later estimate or shelf-life change leaves it alone.
  - With no frozen figure anywhere, or for a product that lives in the freezer, the ordinary shelf life
    applies. A typed date is kept as typed.
  - A later move into the freezer still counts from the day of the move. One function picks the figure
    for both: `frozen_shelf_life` in `crud/inventory_item.py`.
  - `AddItemSheet` shows the date the server will store, until the cook changes it.
- **Evidence:** 19 backend and 5 frontend tests failed before the fix. A receipt confirm adds at most one
  query, however many lines go to the freezer. The estimate was tested with a stubbed model answer.
- **Residuals:**
  - SL2 in the frontier: leaving the freezer does not re-date an item.
  - Items already in the freezer were not re-dated.
  - A product set to freezer storage through the API but filed under another category, such as meat, keeps
    that category's fridge figure. No screen can set this.
  - Until the categories load, the sheet can show the ordinary date for a product without a frozen figure
    of its own. A name typed as new that joins a product with its own figure shows the category's date. In
    both cases the server stores the right one. A cleared date stays blank in the sheet.
  - `POST /api/inventory` (not used for adding in the app) stores a freezer item with a date but no source
    as `calculated`, so a shelf-life change can re-date it.
- **Seen (owed):** on the iPad, add a fresh food straight to the freezer and check that its date is months
  away.

# FI3: the English that FI2 left, and a test against new untranslated text

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Objective:** in Finnish, no app text or known product or category name is in English, and new
  untranslated text fails the frontend tests.
- **Contract (#234):**
  - `frontend/lib/i18n/__tests__/untranslated.test.ts` walks `app/` and `components/`. It fails on literal
    text the cook would read and on a `t('key')` that `en.ts` lacks. Exceptions are listed with a reason.
    Its header lists what it cannot see; `lib/` and `hooks/` are not walked.
  - Undo steps, list generator lines and estimate proposals carry an optional `product_display_names`.
  - Units read kpl, tl and rkl on the shopping screens; the API still gets `pcs`, `tsp` and `tbsp`.
  - The 404 page is the app's own, in the chosen language.
- **Evidence:** the test failed on the tree before the fixes with 16 findings (listed in #234). The 404 page
  was opened in Chromium; the other screens were checked by component tests only.
- **Residuals:**
  - FI4 in the frontier: "Unknown store" and "date not read" in the item sheet, and the chain names
    "S-group" and "K-group".
  - The 166 emoji names have no Finnish source, so the picker shows only the emoji in Finnish.
  - The browser tab's title and the install prompt stay English: the server writes them.
  - The test can fail on harmless code, such as a list of unit codes mapped to options.
- **Wording pass (operator):** [`reviews/FI3-finnish-wording.md`](../reviews/FI3-finnish-wording.md), 124 texts
  by screen, 13 marked "?" with an alternative. It replaces the older "Wording pass" lists.
- **Seen (owed):** on the iPad in Finnish: Undo, an item's sheet, the products page and "Luo ostoslista".

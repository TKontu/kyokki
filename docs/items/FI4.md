# FI4: shops and missing dates in Finnish, then the wording answers

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Objective:** with Finnish chosen, every screen that names a receipt's shop or date does so in Finnish,
  and the operator's answers to the wording list are in the app.
- **First part, contract (#236):**
  - `storeName` in `frontend/lib/receipts.ts` gives "S-ryhmä" and "K-ryhmä" in Finnish. English, Lidl, Tokmanni
    and unknown shops are unchanged, and so are the keys stored and sent to the API.
  - The item sheet names the shop and the date in the chosen language. A product's printed names show the
    shop's name instead of its key (`s-group`), in English too.
  - The text helpers in `frontend/lib` (receipts, dates, stock, gone, undo, staleness, fridge) require the
    language. A caller that forgets it fails `tsc`; the test of FI3 does not walk `lib/` and could not see it.
- **Evidence:** six new tests fail on the old sources and pass on the new ones; a caller without the language
  fails `tsc`. Only the item sheet omitted it in production code. Checked by component tests, not in a browser.
- **Residuals:**
  - "Kuitti Tuntematon kauppa, päivää ei luettu" has a capital letter in mid-sentence; it is in the wording list.
  - `ExpiryBadge` still defaults to English; only a demo page uses it.
- **Second part (open):** put the operator's answers to
  [`reviews/FI3-finnish-wording.md`](../reviews/FI3-finnish-wording.md) into `frontend/lib/i18n/fi.ts` and the
  files that list names. Ready when the answers are in.
- **Seen (owed):** on the iPad in Finnish: the sheet of an item that came from a receipt, and a product's
  printed names.

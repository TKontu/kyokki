# FI2: errors, toasts and status messages in Finnish

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Objective:** in Finnish, an error, toast or status message is never the server's or the browser's
  English. In English the cook reads at least as much as before.
- **Contract (#231):**
  - The backend keeps `detail` as it is, because the CLI and the bot read it. An error whose reason
    changes what the cook does also carries a stable code in the `X-Kyokki-Error-Code` header. The codes
    are `ErrorCode` in `backend/app/api/errors.py`; raise them with `coded_error()`.
  - `useErrorText()` in `frontend/lib/errorText.ts` is the only place that decides what an error reads
    as. Finnish: the text under `errors` in `lib/i18n` for a known code, else the caller's fallback.
    English: the server's message for a refusal, else the fallback. As before, the scan page and reading a
    line again also show a 5xx message in English, and the fridge and area pages any error's message.
    No screen shows `error.message` itself, except the crash screen's one technical line.
  - A mutation's `meta.label` is a translation key, translated where the banner shows it.
- **Evidence:** every call site is tested in Finnish against its codes, an uncoded refusal, a 5xx and a
  network failure. The header was seen to pass the production Next.js proxy on a GET and an upload. The
  list of every error a screen can receive is in #231.
- **Residuals:**
  - Was still English in Finnish; closed by FI3 (#234): the product name in the header's Undo, the category name in the item
    sheet, product names in the products page's proposal and emoji lists and in the list generator, emoji
    names, and the default 404 page.
  - A refused split gives only "Siirto epäonnistui", also when the items changed meanwhile: its `invalid`
    code covers several reasons.
  - Confirming a receipt, among others, has no label of its own in the failed-action banner ("Toiminto
    epäonnistui").
  - With icon curation switched off, the icon mark's refusal reads as "no longer here". The button is hidden
    then.
  - A toast already on screen keeps its language when the setting changes.
  - "Open it again to see why" can fail for up to 30 s: with live updates down and the receipt being read
    again from another device, the reopened page can still show the old review.
- **Wording pass:** the new Finnish strings are listed in #231; FI3 collects them.
- **Seen (owed):** on the iPad in Finnish, switch Wi-Fi off, try to use up an item and read the messages;
  then upload the same receipt file twice.

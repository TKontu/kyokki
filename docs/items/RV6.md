# RV6: a receipt photo that OCR returns as a table is read line by line

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Objective:** a photo whose text MinerU returns as an HTML table gets the same line numbers, prices and
  completeness check as any other receipt, and no header line becomes a product.
- **Found (2026-12-20, live runs of GQ1, round 5):** the K-market sample photo, read twice with MinerU and
  `muse-glimmer`. MinerU returned 10 lines; one of them is a `<table>` of 87 rows without a line break.
  - `number_receipt_lines` splits on line breaks only, so all 87 rows have one number. The model cannot cite a product's
    line, and a product it leaves out cannot be noticed. The two reads gave 12 and 9 products; both said nothing is missing.
  - No line ends in a price with two decimals, so `amount_style` picks `whole` (a currency without decimals). The shop's
    street address and its business ID end in bare numbers and became two rows to decide, priced 12,610.00 and 2,094,957.00.
    The model's total, 37.04, was known and has two decimals, but `amount_style` uses the total only for three-decimal
    currencies.
- **Not caused by GQ1:** that code was not changed. Not measured: how often the homelab's photos come back as a table.
  No receipt fixture in `backend/tests/fixtures/receipts/` contains one.
- **Acceptance:**
  - Table rows become receipt lines before numbering: cells joined in order, tags gone. The stored raw text stays as it is.
    It works for any country's receipt, with no format of one shop in the code.
  - With a total that has two decimals, a bare number at the end of a line is not a price. Currencies without decimals
    (the existing tests) still work.
  - A synthetic table fixture with a header like the one above: every priced row is cited, listed or recovered, and no
    header line becomes a product. Never commit the sample's own text: it names a person.
  - The sample photo read again live under a lease: the items add up to 37.04, or the receipt says what is missing.
- **Seen (owed):** the same on the homelab, with a receipt photo from the iPad or Telegram.

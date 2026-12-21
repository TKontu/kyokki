# RV6: a receipt photo that OCR returns as a table is read line by line

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Objective:** a photo whose text MinerU returns as an HTML table gets the same line numbers, prices and
  completeness check as any other receipt, and no header line becomes a product.
- **Found (2026-12-20, live runs of GQ1, round 5):** the K-market sample photo, read twice with MinerU and
  `muse-glimmer`. MinerU returned 10 lines; one of them is a `<table>` of 87 rows without a line break.
  - `number_receipt_lines` (`services/llm_extractor.py`) splits on line breaks only, so all 87 rows have one number. The
    model cannot cite a product's line, so a product it leaves out is not named or re-read; only the sum check can show that
    money is missing. The two reads gave 12 and 9 products, both with 0 unaccounted lines.
  - No line ends in a price with two decimals, so `amount_style` (`parsers/amounts.py`) picks `whole` (a currency without
    decimals). The shop's street address and its business ID end in numbers and became two rows to decide, priced in the
    thousands and in the millions. The model's total was known and has cents, but `amount_style` uses the total only for
    three-decimal currencies.
  - Both reads did warn that the sums miss the total, but the two header rows put the difference in the millions, which hid
    the real gap (9.00 in the second read).
- **Not caused by GQ1:** that code was not changed. Not measured: how often the homelab's photos come back as a table.
  No receipt fixture in `backend/tests/fixtures/receipts/` contains one.
- **Acceptance:**
  - Table rows become receipt lines before numbering: cells joined in order, tags gone. The stored raw text stays as it is.
    It works for any country's receipt, with no format of one shop in the code.
  - With a total that has cents, a number without decimals at the end of a line, also with a short marker after it, is not a
    price. The total arrives as a float, so 37.00 cannot be told from a whole one; then the lines decide. The existing tests
    for currencies without decimals and with three (a total of 3.150 arrives as 3.15) still pass.
  - A synthetic table fixture with a header like the one above: every priced row is cited, listed or recovered, and no
    header line becomes a product. Never commit the sample's own text or numbers: it names a person.
  - The sample photo (`/work/kyokki_2/samples/kesko_receipt.jpg` on the dev server, not in the repo) read again live under a
    lease: the items add up to the printed total, or the receipt names what is missing.
- **Outcome (2026-12-21, round 6, PR #242, merge `1a49363d`):**
  - Added locale-neutral HTML table unpacking (`backend/app/parsers/text_lines.py`) before line numbering in
    `services/llm_extractor.py` and heuristic fallback (`parsers/heuristic.py`), leaving stored `ocr_raw_text` untouched.
  - Updated `amount_style` (`parsers/amounts.py`) to choose `cents` when the receipt total has a non-integer fractional part
    (while keeping `whole` for integer-valued totals when lines have no cents, and `mills` for three-decimal currencies).
  - Verified with synthetic table-receipt unit/integration tests and a live run of `/work/kyokki_2/samples/kesko_receipt.jpg`
    at reviewed head `7b351018` under `gpuqueue` lease `ed15a5b92c` (`mineru` + `llm=muse-glimmer`, 104 s total, 3.9 s wait,
    0 leases left): raw `<table>` preserved in `ocr_raw_text`, unpacked from 19 raw lines to 45 numbered lines,
    `amount_style` = `cents`, 0 header lines became products, 11 products extracted with line citations, completeness retry ran
    on unaccounted priced lines, and `fallback_reason` cleanly reported the real sum gap (`28.33` vs `37.04`) instead of
    millions.
- **Seen (owed):** the same on the homelab, with a receipt photo from the iPad or Telegram.

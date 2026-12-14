# RV0: measure review effort and matching on the real receipts

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Target references:** `docs/PRODUCT_IDENTITY_SPEC.md`, "The rule" and "Rulings".
- **Objective:** a read-only script, `python -m scripts.report_review_effort`, that says per receipt and
  in total how many lines asked the cook for something, and how often the proposal was right.
- **Premises (check before coding):**
  - the stored line keeps its resolution after confirm (`receipt.ocr_structured`, written in
    `backend/app/services/receipt_processing.py`);
  - a stocked item points at its line by `receipt_id` and `receipt_line_index` and records how it joined
    (`join_source`, written in `backend/app/services/receipt_confirm.py`). `receipt_line_id` exists on
    the model but nothing under `backend/app` writes it (2026-12-13): do not rely on it.
  If a premise fails, return a blocked result naming what is missing.
- **Report, per receipt and in total:** food lines by proposal (exact key, each suggestion reason, none);
  for confirmed ones the outcome (kept, accepted, changed to another product, made new, skipped); likely
  duplicates (a new product created on a line that had a suggestion); lines that needed a tap. Then the 20
  printed names that most often asked or were corrected, with the proposed and the final product.
- **Basis:** receipts confirmed before CL8 L1 (#207) stored different fields. Count them separately, and
  print what could not be classified.
- **In scope:** `backend/scripts/report_review_effort.py` and its test. **Non-goals:** any change to
  matching, the API or the iPad; any write to the database.
- **Acceptance:** tests over built receipts cover every outcome above, an old-format receipt and a deleted
  item; the script issues no writes; it reads receipts in bounded batches.
- **Verification:** `bash scripts/gate.sh backend`.
- **Seen:** the operator runs it on the homelab after deploy. The totals go into RV4. Printed
  receipt names are household data: keep the full output out of the repo and the PR.
- **Run it (homelab, deploy directory):**

  ```bash
  docker compose --env-file stack.env -f docker-compose.prod.yml run --rm kyokki-api \
    python -m scripts.report_review_effort
  ```

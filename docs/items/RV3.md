# RV3: one way to add an item

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Objective:** Quick Add and a missed receipt item open the same sheet with the same steps, and an
  existing food takes two taps: pick it, Add.
- **Contract (#225):** `components/inventory/AddItemSheet.tsx` asks; its caller decides what Add does.
  - Quick Add stocks the item at once. On a receipt it joins the review list, and only Confirm stocks it.
  - No amount is asked for: the product's usual amount, or one piece for a new product.
  - Location and expiry are filled in. Expiry is sent only when the cook changed it. Location too,
    except that Quick Add always sends an existing product's shelf. On a receipt the expiry counts
    from the purchase date.
  - The receipt's Confirm ignores taps for 500 ms after the sheet closes, because it lies under Add.
- **Evidence:** Chromium at 810x1080 with touch, in Finnish. At 87845428: both flows. At the merged
  768f5f92: double taps at 80 to 450 ms confirm nothing, a later single tap on Confirm works, and a
  chosen freezer is kept.
- **Residuals:**
  - UI1 and SL1 in the frontier.
  - On a receipt, a name typed as new that joins an existing product is stocked as 1 `pcs`, not the
    product's usual amount (backend).
  - If the receipt is read again meanwhile, the open sheet disappears and comes back empty.
  - A date typed on the receipt teaches no shelf life, while Quick Add's does.
  - On the review page the line checkboxes (24x24) and the back link (110x20) are under 44 px, and the
    checkboxes' spoken labels use English product names (older than RV3).
- **Seen:** the operator adds one item with Quick Add and one missed item on a receipt on the iPad, in
  Finnish, after deploy.

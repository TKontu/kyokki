# UI1: a tap just after a sheet closes reaches nothing behind it

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Problem:** a sheet's buttons lie over the page and the sheet goes at the first tap, so the second half
  of a double tap hit what was under it. Only the receipt's Confirm was guarded.
- **Contract (#230):** one guard in `components/ui/BottomSheet.tsx`, for every sheet. For 500 ms after a
  sheet closes, taps on the page do nothing. A tap inside an open sheet, the tap that closes the sheet,
  and keyboard or scripted clicks work at once. A tap counts by when it was made, not by when a busy page
  handles it. A screen needs no guard of its own.
- **Evidence (Chromium, touch, 810x1080, production build of 476d4d82):** 0 of 60 double taps at 80 to
  450 ms reached Confirm, the household "Show", "Read again with the model", a link or a checkbox, and 15
  of 15 single taps at 600 ms worked. With the CPU slowed 6x, 0 of 36 got through. Before, every target
  except Confirm took the second tap.
- **Residuals:**
  - The guard stops clicks, not focus: a second tap on a text field or select behind the sheet still
    focuses it, which may open the iPad keyboard. Nothing is changed by that, and it did so before.
  - A quick deliberate tap within 500 ms of closing a sheet is ignored too, also on a toast's button.
  - A browser that sent a zero time stamp for real taps would ignore them for up to 2.5 s after a sheet
    closes. No target browser is known to.
  - Safari was not run. If it stamps a tap when it is handled, a tap that a busy page handles late can
    still get through.
- **Seen (owed):** on the iPad, double tap Add for a missed receipt item and the dark area beside a sheet;
  nothing behind it reacts.

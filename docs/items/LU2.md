# LU2: leftovers of LU1

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Objective:** no screen left open shows something untrue, or a warning when nothing is wrong.
- **Contract (#233; the two load messages in #234):**
  - "Last updated" goes by the lists on screen that poll, each judged by itself; the oldest late one
    decides and gives the time. Allowed age: 6 minutes with a healthy stream. Without one, about 90 s from
    the last answer or the drop, whichever is later; over 6 minutes is always late. A page opened on an old
    cached copy gives its first request 90 s; a copy still fresh enough not to ask counts from the opening.
    A page where nothing polls, such as Settings, never shows it.
  - The area page works out its one-day window at each read, under one query key
    (`consumedWithinMs` in `useInventoryList`), so the tiles never blank.
  - The Undo preview polls like every list.
  - Category changes send `category_update`. Icon marks and product create, delete and enrich send
    `product_update`. One message after the commit, none when refused or when nothing changed.
    `useLiveUpdates` picks what to refresh from the action.
  - Gone says it could not load instead of "nothing"; the products page keeps its list when a background
    poll fails.
- **Evidence:** tests with simulated clocks and a simulated stream, on the real area page with the stream up
  and down. Review found that a stuck stock list was hidden while Undo still answered; fixed before merge.
- **Residuals:**
  - No browser run against a live server.
  - Each page opening can hide the line for up to 90 s, even if it showed on the page before.
  - A Redis that hangs, rather than refuses, could stall a request that broadcasts: the client sets no
    timeout. Older than LU2, and shared by every broadcasting endpoint. Read in the code, not reproduced.
  - During an outage with no data, Gone alternates between its error and the loading skeleton.
- **Seen (owed):** the iPad, left idle for an hour on an area page, shows no "last updated" line.

# LU2: leftovers of LU1

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Target references:** `docs/items/LU1.md` (poll intervals, `useToday`, the live stream).
- **Objective:** no screen left open shows something untrue, or a warning when nothing is wrong.
- **Premises (check before coding):**
  - `useUndoPreview` has no `refetchInterval`, so without the live stream it only follows this device's
    own changes;
  - `useBackendStatus` calls data stale after 90 s, but lists poll every 5 minutes while the stream is
    healthy, so an idle page can show "last updated" with nothing wrong;
  - `app/area/[id]/page.tsx` computes `consumed_since` once, when the page opens;
  - category changes, icon marks, and product create, delete and enrich send no broadcast of their own. A
    new product's background icon, emoji or name job may send `product_update` later.
- **In scope:**
  - the Undo preview polls with `useListPollInterval`;
  - "last updated" appears only when data is older than the interval in force allows, so never while the
    stream is healthy and polls succeed, and still within about 90 s when it is not;
  - the area page moves its one-day window on while it is open, without blanking the tiles;
  - Gone says it could not load when it has no data because of an error, instead of "nothing";
  - a failed background poll on the products page keeps the list and shows no load error above it;
  - the missing broadcasts, after commit, and the query keys they refresh in `useLiveUpdates`.
- **Non-goals:** new polling intervals, Telegram, the backend shutdown and Redis test gaps listed in LU1.
- **Acceptance:** one failing test first per point; the broadcast tests check that nothing is sent when the
  change is refused.
- **Shared resources:** one or two new texts in `frontend/lib/i18n`. Touches the error displays FI2 changed,
  so it starts from a `main` that has FI2.
- **Verification:** `bash scripts/gate.sh`.
- **Seen:** the iPad, left idle for an hour on an area page, shows no "last updated" line.

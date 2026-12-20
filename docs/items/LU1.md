# LU1: an open page keeps itself current

Status and dependencies live in `docs/TODO.md`, "Current frontier".

- **Report (operator, 2026-12-20):** the home screen "only updates e.g. when I click to remove a stale
  product. then lot more new stale products appear".
- **Cause:** the fridge view was computed from the stock list alone. After midnight it kept yesterday's
  strip and dots until an item changed.
- **Also found and fixed (#227):**
  - With Redis down, a page still counted as connected and polled only every 5 minutes. Changes made
    in the gap were lost, with nothing to tell the page to catch up.
  - Shopping never loaded its list on a production build (a redirect the browser blocks), and history
    requested its data without end, about 35 times a second.
  - Shopping, history and product lists never refreshed on an untouched page.
- **Contract:**
  - `hooks/useToday.ts` gives the local day as a value; a screen that shows ages depends on it.
  - The stream's `ping` carries `live`. Lists poll every 30 s without a healthy stream and every 5
    minutes with one (`hooks/useListPollInterval.ts`). One `resync` follows each loss.
  - A page compares its own build ID with `/version` every 3 minutes and reloads when idle (#226).
    Unfinished work outside a sheet or field must be marked `data-unsaved`. See `docs/DEPLOY.md`.
- **Evidence (#227, local production build, Chromium, untouched pages):** strip, dots and area page turn
  over at 00:01 and after an 8 h clock jump. A change elsewhere shows in under 1 s; about 3 s after a
  Redis restart; 21 to 26 s with Redis stopped or hung. Before, these took over 75 s or never came.
- **Not verified:** Safari, a really sleeping iPad, the Docker image.
- **Residuals:** LU2 in the frontier. Smaller, backend: shutting down while Redis is down skips closing
  the Redis client (older than LU1), and no test would notice a leaked Redis connection or a missing
  backoff reset in `redis_listener`. A page that crashed into `global-error.tsx` does not check for a
  new version.
- **Seen:** the iPad, left untouched overnight after deploy, shows the right items next morning. Each
  device needs one manual reload first; later versions arrive by themselves.

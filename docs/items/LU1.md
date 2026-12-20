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
  - Shopping, history and product lists had no fallback poll.
- **Contract:**
  - `hooks/useToday.ts` gives the local day as a value; a screen that shows ages depends on it.
  - The stream's `ping` carries `live`. Lists poll every 30 s without a healthy stream and every 5
    minutes with one (`hooks/useListPollInterval.ts`). One `resync` follows each loss.
  - A page compares its own build ID with `/version` every 3 minutes and reloads when idle (#226).
    Unfinished work outside a sheet or field must be marked `data-unsaved`. See `docs/DEPLOY.md`.
- **Evidence (#227, local production build, Chromium, untouched pages):** with a controlled browser
  clock, strip, dots and area page turn over at 00:01 and after an 8 h jump. A change elsewhere shows in
  under 1 s, about 3 s after a Redis restart, and 21 to 26 s with Redis stopped or hung. Before, all five
  screens took over 75 s (the cap) with Redis restarted, stopped or hung, as did shopping and history
  even when healthy.
- **Evidence (#226, two builds, Chromium, real timers, at 56404dc5):** an idle page moved to the new build
  at its first check; a page with an open sheet waited. Not repeated after the last fix (20194ad0).
- **Not verified:** Safari, a really sleeping iPad, the Docker image, an update arriving on the iPad.
- **Residuals:** LU2 in the frontier. Smaller, backend: shutting down while Redis is down skips closing
  the Redis client (older than LU1), and no test would notice a leaked Redis connection or a missing
  backoff reset in `redis_listener`. A page that crashed into `global-error.tsx` does not check for a
  new version. A server that alternated between two builds would reload an idle page repeatedly
  (production runs one frontend container). `useStockActions.refresh.test.tsx` failed once on #227's
  branch, which lacked #224's fix for that assertion.
- **Seen (both owed):** the iPad, reloaded once by hand after the deploy and then left untouched overnight,
  shows the right items next morning; and after the next frontend deploy the idle iPad loads it without a
  manual reload.

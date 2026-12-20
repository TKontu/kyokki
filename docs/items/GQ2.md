# GQ2: a receipt that waits for the GPU says so

Status and dependencies live in `docs/TODO.md`, "Current frontier". The display half of [`GQ1`](GQ1.md).

- **Objective:** while a queued receipt waits for a shared GPU, the iPad and the Telegram bot say so, with the
  expected start, instead of looking stuck.
- **Contract (#238):** the receipt worker writes the Redis key `kyokki:gpu_wait:receipts`:
  `{"state": "waiting" | "refused", "since": <UTC>, "predicted_start": <UTC> | null}`, with a TTL of 120 s, and deletes it
  when the wait ends. `services/gpu_wait.py` reads it and the receipt GET endpoints attach it to queued receipts as
  `gpu_wait`. A missing or unreadable value means "not waiting", so nothing changes with the queue off.
- **Evidence:** component, API and bot tests; independent review ready at `2c84d75c`
  ([comment](https://github.com/TKontu/kyokki/pull/238#issuecomment-7889099608)). Not checked in a browser.
- **Residuals:**
  - The Telegram message keeps an expected start that has already passed.
  - The bot edits waiting messages one after the other, so a slow Telegram answer can delay a reply.
  - Every failed Redis read logs a warning.
  - No test has one chat's edit fail beside another's good one, and one test writes the production key name.
  - The home banner still says "Reading a receipt..." while the receipt only waits.
- **Seen (owed):** a receipt sent while the GPUs are busy, on the iPad and in Telegram (needs GQ1 turned on).

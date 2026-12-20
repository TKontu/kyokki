# GQ1: Kyokki takes its turn on the shared GPUs

Status and dependencies live in `docs/TODO.md`, "Current frontier". The display half is [`GQ2`](GQ2.md).

- **Objective (operator, 2026-12-20):** "Make kyokki and its timeouts respect gpuqueue; but make it configurable so that
  it doesnt have to use gpuqueue."
- **Contract (#239):**
  - `GPUQUEUE_URL` empty (the default): GPU calls go out as before. Set: MinerU, the language model and ComfyUI are called only
    under a granted lease. `services/gpuqueue.py` is the only module that knows the broker.
  - A receipt stays `queued` until its lease is granted, so no timeout and no stale window counts the waiting. The stale
    window grows by `GPUQUEUE_LOAD_ALLOWANCE` (10 min) for a model that has to load first.
  - "Read again" and "Re-estimate all" wait 20 s, then answer that the GPU is busy. Background jobs and scripts wait
    without limit.
  - Only the receipt worker and calls from a screen send `holder.service` and so get gpuqueue's live level. Background
    jobs and scripts queue at the normal level.
  - Broker unreachable: the work runs without a lease. Claim refused: the receipt stays queued and says so.
  - Turning it on and off: `docs/DEPLOY.md`, "GPU queue".
  - Two changes apply with the queue off too: a request gives its database connection back before its background jobs run,
    and the production API cancels background jobs 5 s into a shutdown (before, Docker killed them at 10 s).
- **Evidence:** tests against a fake broker and fake GPU services. Two independent reviews of `0797b56a` found two defects (a worse
  reading when the second model call met a busy queue; a database connection held while a job waits); both are fixed, and a
  third reviewer found `7a0d06a0` ready ([comment](https://github.com/TKontu/kyokki/pull/239#issuecomment-7890089028)).
  Live on 2026-12-20, with the real worker, broker, MinerU and model and a throwaway database: the same receipt photo waited
  1024 s (before the fixes) and 713 s (at `7a0d06a0`, on the live level). Both times it stayed `queued` with its expected
  start shown, was then read in about 135 s, and left no lease behind. Those reads also showed [`RV6`](RV6.md).
- **Residuals:**
  - The broker may create a lease whose answer is lost; it then blocks others for up to 300 s.
  - A PDF is parsed before its receipt is claimed. One that kills the worker would be tried again at every restart.
  - The CLI's wait limit (`cli/kyokki/commands.py`, 2400 s) counts queueing and is, with the queue on, shorter than the
    45-minute stale window.
  - httpx logs one INFO line per wait call, about 360 an hour while a receipt waits.
  - A short database error while a receipt waits costs the worker its place in the GPU queue.
  - A gateway that keeps answering 403 on a valid lease makes the worker read the same receipt again about once a minute.
  - The live level gives Kyokki one card at a time and 30 card-minutes an hour, shared by all its services. A photo counts
    as two cards.
- **Seen (owed):** on the homelab: turn it on, send a receipt while the GPUs are busy, and see it wait and then be read. An icon drawn and
  "Read again" pressed under a real lease have not been run either.

/**
 * Shared, non-React pieces of the live-updates stream (A5): the message shape that mirrors
 * the backend's broadcast (`backend/app/services/broadcast_helpers.py` via
 * `GET /api/events`, `backend/app/api/endpoints/events.py`), the reconnect backoff schedule,
 * and a small store other hooks read to know whether the stream is currently connected.
 *
 * `hooks/useListPollInterval.ts` reads `getLiveStatus`/`subscribeLiveStatus` to relax every
 * list's poll while the stream is carrying updates. The connection itself lives in
 * `useLiveUpdates.ts`, which is the only thing that calls `setLiveStatus`.
 */

/**
 * How often a list is read again while no live stream is carrying updates. The iPad is an
 * always-on display nobody focuses or reloads, so every list has to refresh itself (MVP-P2, LU1).
 */
export const FALLBACK_POLL_MS = 30_000
/** While the stream is healthy a broadcast refreshes the lists already; this is the backstop
 *  for a message that was somehow missed (A5). */
export const LIVE_POLL_MS = 5 * 60_000

/** Same origin as every other `/api/*` call, so it passes through `middleware.ts` and the
 *  Next.js rewrite like any GET — the token never has to reach the browser (AG1). */
export const EVENTS_PATH = '/api/events'

/** Delay before the first reconnect attempt, and the step a repeated failure doubles from. */
export const INITIAL_BACKOFF_MS = 1_000
/** Delay never grows past this. */
export const MAX_BACKOFF_MS = 30_000

/** Exponential backoff, capped. */
export function nextBackoffMs(current: number): number {
  return Math.min(current * 2, MAX_BACKOFF_MS)
}

/** The shape every broadcast message has (`_build_message` in `broadcast_helpers.py`), plus
 *  the synthetic `resync` event a client gets in place of one it fell too far behind to receive. */
export interface LiveMessage {
  type: string
  timestamp: string
  entity_id: string | null
  data: Record<string, unknown>
}

/** Parses one SSE `data:` payload. `null` for anything that is not a JSON object with a `type`
 *  (defensive only — the backend never sends anything else on this channel). */
export function parseLiveMessage(raw: string): LiveMessage | null {
  let parsed: unknown
  try {
    parsed = JSON.parse(raw)
  } catch {
    return null
  }
  if (
    parsed !== null &&
    typeof parsed === 'object' &&
    typeof (parsed as Record<string, unknown>).type === 'string'
  ) {
    return parsed as LiveMessage
  }
  return null
}

/** What a heartbeat says about the server's own feed (LU1): `false` only when it says outright
 *  that updates cannot arrive. An older server's empty heartbeat counts as healthy. */
export function heartbeatIsLive(raw: string): boolean {
  try {
    return (JSON.parse(raw) as { live?: unknown } | null)?.live !== false
  } catch {
    return true
  }
}

/** `'disconnected'` also covers a stream that is open but whose server has lost its own feed
 *  (LU1): what matters to a reader is whether updates can arrive.
 *
 *  `'failing'` (F8): connecting has failed `FAILURE_THRESHOLD` times in a row without
 *  ever succeeding once. Every reader that only cares about "is it carrying updates
 *  right now" (e.g. `useListPollInterval.ts`) should treat it exactly like
 *  `'disconnected'` - it exists only so something can be surfaced for a connection that
 *  is not just briefly down but stuck. */
export type LiveStatus = 'connected' | 'disconnected' | 'failing'

let liveStatus: LiveStatus = 'disconnected'
let liveLostAt: number | null = null
const listeners = new Set<() => void>()

/** The stream's current status. Starts (and falls back to) `'disconnected'`, which is what
 *  every reader wants when the stream has never connected — the existing 30 s poll. */
export function getLiveStatus(): LiveStatus {
  return liveStatus
}

/** When the stream last stopped carrying updates, or null if it never has. The lists go back to
 *  the faster poll at that moment, so `useBackendStatus.ts` counts its patience from here. */
export function getLiveLostAt(): number | null {
  return liveLostAt
}

/** Only `useLiveUpdates.ts` calls this. */
export function setLiveStatus(status: LiveStatus): void {
  if (status === liveStatus) return
  if (liveStatus === 'connected') liveLostAt = Date.now()
  liveStatus = status
  listeners.forEach((listener) => listener())
}

export function subscribeLiveStatus(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Test-only: put the module-level status back to its starting point between tests. */
export function resetLiveStatusForTests(): void {
  liveStatus = 'disconnected'
  liveLostAt = null
}

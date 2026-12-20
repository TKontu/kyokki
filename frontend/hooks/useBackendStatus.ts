'use client'

/**
 * useBackendStatus (H45)
 *
 * The iPad runs unattended, so a screen that cannot reach the kitchen server must say so
 * rather than show month-old stock as if it were fresh. This derives that from the queries the
 * open page already runs - no polling of its own, and nothing to keep in sync.
 */

import { useEffect, useState } from 'react'
import { onlineManager, useQueryClient, type Query, type QueryClient } from '@tanstack/react-query'
import { isAPIError, isNetworkError } from '@/lib/api/errors'
import { getLiveLostAt, getLiveStatus, LIVE_POLL_MS, subscribeLiveStatus } from '@/lib/live'

/** Re-read the clock this often, so "4 minutes ago" keeps counting without a render storm. */
export const TICK_MS = 15_000

/**
 * Old enough to be worth saying while the lists poll every 30 s. Three times that poll
 * (`FALLBACK_POLL_MS`), so one slow or dropped request says nothing and a display that has
 * genuinely stopped updating does.
 */
const STALE_AFTER_MS = 90_000
/** The same while the live stream is healthy and the lists poll every 5 min (LU2): that poll,
 *  and a minute for a slow request. */
const STALE_AFTER_LIVE_MS = LIVE_POLL_MS + 60_000

export interface BackendStatus {
  /** The kitchen server is not answering, or this tablet is off the network. */
  unreachable: boolean
  /** When anything last landed, or null if nothing has yet. */
  lastSync: number | null
  /** When the oldest list on screen last landed, once that is longer ago than its poll explains;
   *  null while they are all fresh enough, or when nothing on screen polls. */
  staleSince: number | null
}

/**
 * A failure that says something about the connection rather than about one request.
 *
 * A 404 on a receipt somebody deleted is not a network problem, and banners that cry wolf get
 * ignored. A 5xx is: the server is reachable and cannot do its job, which on a wall display
 * means the same thing to the cook.
 */
function meansOutOfTouch(error: unknown): boolean {
  if (isNetworkError(error)) return true
  return isAPIError(error) && error.status >= 500
}

/** Whether something on screen keeps reading this query again by itself. */
function isPolled(query: Query): boolean {
  return query.observers.some(({ options: { enabled, refetchInterval } }) => {
    if (enabled === false) return false
    return Boolean(
      typeof refetchInterval === 'function' ? refetchInterval(query) : refetchInterval
    )
  })
}

/** When a polled query came on screen, and whether its cached copy was old enough to be read
 *  again at once. */
interface Opening {
  at: number
  asked: boolean
}
const openings = new WeakMap<Query, Opening>()

function openingOf(query: Query): Opening {
  let opening = openings.get(query)
  if (!opening) {
    opening = { at: Date.now(), asked: query.isStale() }
    openings.set(query, opening)
  }
  return opening
}

/**
 * Opening a page can put an old cached copy on screen, and that alone is no fault. If the page
 * asked for a new one, that request has the usual 90 s to land before the copy's age counts. If
 * the copy was fresh enough not to ask, the first poll is a whole interval away, so the wait
 * counts from the opening. Neither starts again while the query stays on screen.
 */
function isTooOld(landedAt: number, opening: Opening): boolean {
  const now = Date.now()
  if (opening.asked && now - opening.at <= STALE_AFTER_MS) return false
  const from = opening.asked ? landedAt : Math.max(landedAt, opening.at)
  if (now - from > STALE_AFTER_LIVE_MS) return true
  if (getLiveStatus() === 'connected') return false
  // What was fresh enough for the slow poll stays so until the fast one has had its time
  return now - Math.max(from, getLiveLostAt() ?? 0) > STALE_AFTER_MS
}

function read(client: QueryClient): BackendStatus {
  const queries = client.getQueryCache().getAll()
  let lastSync: number | null = null
  let staleSince: number | null = null
  let unreachable = !onlineManager.isOnline()

  for (const query of queries) {
    const { dataUpdatedAt, status, error } = query.state
    if (status === 'success' && dataUpdatedAt > 0) {
      lastSync = Math.max(lastSync ?? 0, dataUpdatedAt)
    }
    if (!isPolled(query)) {
      openings.delete(query)
    } else if (dataUpdatedAt > 0 && isTooOld(dataUpdatedAt, openingOf(query))) {
      // Whatever its last poll came to: a list keeps showing what it had when a poll fails.
      // The oldest one decides, as another that still lands says nothing about this one.
      staleSince = Math.min(staleSince ?? dataUpdatedAt, dataUpdatedAt)
    }
    if (status === 'error' && meansOutOfTouch(error)) {
      unreachable = true
    }
  }

  return { unreachable, lastSync, staleSince }
}

export function useBackendStatus(): BackendStatus {
  const client = useQueryClient()
  const [status, setStatus] = useState<BackendStatus>(() => read(client))

  useEffect(() => {
    const refresh = () => setStatus(read(client))
    refresh()
    const unsubscribeCache = client.getQueryCache().subscribe(refresh)
    const unsubscribeOnline = onlineManager.subscribe(refresh)
    const unsubscribeLive = subscribeLiveStatus(refresh)
    const ticker = setInterval(refresh, TICK_MS)
    return () => {
      unsubscribeCache()
      unsubscribeOnline()
      unsubscribeLive()
      clearInterval(ticker)
    }
  }, [client])

  return status
}

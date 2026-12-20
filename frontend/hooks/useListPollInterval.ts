/**
 * useListPollInterval (LU1)
 *
 * The one rule for how often a list on screen is read again: every 30 s while nothing else would
 * refresh it, every 5 min while the live stream does (`lib/live.ts`). Every list query on a screen
 * takes its `refetchInterval` from here, so a page nobody touches never depends on the stream alone.
 */

import { useSyncExternalStore } from 'react'
import {
  FALLBACK_POLL_MS,
  getLiveStatus,
  LIVE_POLL_MS,
  subscribeLiveStatus,
} from '@/lib/live'

export function useListPollInterval(): number {
  const status = useSyncExternalStore(
    subscribeLiveStatus,
    getLiveStatus,
    () => 'disconnected' as const
  )
  return status === 'connected' ? LIVE_POLL_MS : FALLBACK_POLL_MS
}

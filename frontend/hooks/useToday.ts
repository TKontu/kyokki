'use client'

/**
 * useToday (LU1)
 *
 * The local calendar day, as a value that changes by itself. Staleness, "Today" and every expiry
 * colour are worked out from the clock while rendering, and an untouched page has no reason to
 * render: a poll that brings the same stock back changes nothing. So a screen that shows any of
 * them calls this, and is rendered again when the day turns.
 *
 * It looks at the clock rather than waiting for midnight: a timer armed for midnight is late or
 * lost on an iPad that slept through it. Any tick after the fact notices, and so does the page
 * coming back into view.
 */

import { useSyncExternalStore } from 'react'
import { toISODate } from '@/lib/dates'

/** How soon after midnight, or after late timers resume, an untouched page has turned over. */
const CHECK_MS = 30_000
/** A press holds the new day back, so the tiles do not move under the finger - but no longer than
 *  any real press lasts, in case its end was never reported. */
const LONGEST_PRESS_MS = 10_000

let shown = ''
let timer: ReturnType<typeof setInterval> | null = null
let pressedAt: number | null = null
const listeners = new Set<() => void>()

function check(): void {
  if (pressedAt !== null && Date.now() - pressedAt < LONGEST_PRESS_MS) return
  const today = toISODate(new Date())
  if (today === shown) return
  shown = today
  listeners.forEach((listener) => listener())
}

const press = () => {
  pressedAt = Date.now()
}
const release = () => {
  pressedAt = null
}

function subscribe(listener: () => void): () => void {
  if (listeners.size === 0) {
    timer = setInterval(check, CHECK_MS)
    document.addEventListener('visibilitychange', check)
    window.addEventListener('pageshow', check)
    window.addEventListener('pointerdown', press, true)
    window.addEventListener('pointerup', release, true)
    window.addEventListener('pointercancel', release, true)
  }
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
    if (listeners.size > 0) return
    if (timer !== null) clearInterval(timer)
    document.removeEventListener('visibilitychange', check)
    window.removeEventListener('pageshow', check)
    window.removeEventListener('pointerdown', press, true)
    window.removeEventListener('pointerup', release, true)
    window.removeEventListener('pointercancel', release, true)
    release()
  }
}

function getSnapshot(): string {
  // Nobody is keeping `shown` current before the first subscriber
  if (listeners.size === 0) shown = toISODate(new Date())
  return shown
}

/** Today as a local YYYY-MM-DD. */
export function useToday(): string {
  // Nothing dated is drawn on the server: the lists load in the browser
  return useSyncExternalStore(subscribe, getSnapshot, () => '')
}

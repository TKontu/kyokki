/**
 * Which build this page is, which one the server runs, and whether now is a good moment to
 * move from one to the other (LU1). `hooks/useAppVersion.ts` decides when to ask.
 *
 * The page's own ID is compiled into the bundle (`next.config.mjs`), never learned from the
 * server: a page restored from an old cache would otherwise take the new build's ID for its own
 * and never update.
 */

import type { QueryClient } from '@tanstack/react-query'
import { offeredFailures } from '@/hooks/useFailedActions'

/** `app/version/route.ts`. Not under `/api`, which is the backend's. */
export const VERSION_PATH = '/version'

/** How often a visible page asks. An idle page is updated within this plus `IDLE_MS`. */
export const CHECK_INTERVAL_MS = 3 * 60_000
/** An answer slower than this is no answer. */
export const CHECK_TIMEOUT_MS = 10_000
/** How long nobody may have touched the page before it can be replaced. */
export const IDLE_MS = 2 * 60_000

/** The build this code came from; undefined in `next dev`, where nothing is ever checked. */
export function ownBuildId(): string | undefined {
  return process.env.KYOKKI_BUILD_ID
}

/**
 * The build the server runs, or null for "no news": unreachable, slow, or not an answer.
 *
 * Not `lib/api/client.ts`, whose every path is under `/api`: this asks the Next server itself.
 */
export async function fetchServerBuildId(): Promise<string | null> {
  // Not AbortSignal.timeout(), which iPadOS 15 does not have
  const abort = new AbortController()
  const timeout = setTimeout(() => abort.abort(), CHECK_TIMEOUT_MS)
  try {
    const response = await fetch(VERSION_PATH, { cache: 'no-store', signal: abort.signal })
    if (!response.ok) return null
    const body: unknown = await response.json()
    const buildId = (body as { buildId?: unknown } | null)?.buildId
    return typeof buildId === 'string' && buildId !== '' ? buildId : null
  } catch {
    return null
  } finally {
    clearTimeout(timeout)
  }
}

/** Screens where a half-done job lives in the page itself. `/receipts` is only a list. */
const BUSY_PATH = /^\/(receipt|scan)(\/|$)/

const TEXT_FIELD =
  'textarea, [contenteditable]:not([contenteditable="false"]), ' +
  'input:not([type="radio"], [type="checkbox"], [type="button"], [type="submit"], ' +
  '[type="reset"], [type="hidden"], [type="image"], [type="range"], [type="color"])'

function holdsText(field: Element): boolean {
  if (field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement) {
    // A number field reports '' for text it cannot read as a number
    return field.value !== '' || field.validity.badInput
  }
  return (field.textContent ?? '') !== ''
}

/** Whether a reload now would take something away from someone, however long they paused. */
export function isBusy(client: QueryClient): boolean {
  if (BUSY_PATH.test(window.location.pathname)) return true
  // `data-unsaved`: work a page holds outside any sheet or field, waiting for an answer
  if (document.querySelector('[role="dialog"], [data-unsaved]')) return true
  if (document.activeElement?.matches(TEXT_FIELD)) return true
  if (Array.from(document.querySelectorAll(TEXT_FIELD)).some(holdsText)) return true
  // A paused mutation is 'pending' too: it is waiting for the network to come back
  const mutations = client.getMutationCache().getAll()
  if (mutations.some(({ state }) => state.status === 'pending' || state.isPaused)) return true
  return offeredFailures(client).length > 0
}

/*
 * The server build this tab last reloaded for. If the page is still old after that, another
 * reload will not help either. Kept in `sessionStorage`, or in `window.name` (which also
 * survives a reload of the tab) where storage throws.
 */
const RELOADED_FOR_KEY = 'kyokki.reloadedFor'
const nameFor = (buildId: string) => `${RELOADED_FOR_KEY}=${buildId}`

export function alreadyReloadedFor(buildId: string): boolean {
  if (window.name === nameFor(buildId)) return true
  try {
    return window.sessionStorage.getItem(RELOADED_FOR_KEY) === buildId
  } catch {
    return false
  }
}

export function rememberReloadFor(buildId: string): void {
  try {
    window.sessionStorage.setItem(RELOADED_FOR_KEY, buildId)
  } catch {
    window.name = nameFor(buildId)
  }
}

/** The page and the server agree, so a later difference is a new one, whatever its ID. */
export function forgetReload(): void {
  if (window.name.startsWith(nameFor(''))) window.name = ''
  try {
    window.sessionStorage.removeItem(RELOADED_FOR_KEY)
  } catch {
    // Nothing was stored there either
  }
}

export function reloadPage(): void {
  window.location.reload()
}

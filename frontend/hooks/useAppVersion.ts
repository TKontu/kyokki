/**
 * useAppVersion (LU1)
 *
 * The kitchen iPad keeps one page open for weeks, so a new frontend used to reach it only when
 * someone reloaded by hand. Mounted once, in `app/providers.tsx`: while the page is visible it
 * asks the server which build it runs, and reloads when that is not the build this page came
 * from - but only when nobody is in the middle of anything (`isBusy`) and nobody has touched
 * the page for `IDLE_MS`. Otherwise it asks again at the next check.
 */

import { useEffect } from 'react'
import type { QueryClient } from '@tanstack/react-query'
import {
  CHECK_INTERVAL_MS,
  IDLE_MS,
  alreadyReloadedFor,
  fetchServerBuildId,
  forgetReload,
  isBusy,
  ownBuildId,
  reloadPage,
  rememberReloadFor,
} from '@/lib/appVersion'

/** What counts as touching the page. `scroll` is there for a flick still coasting. */
const TOUCHES = ['pointerdown', 'pointermove', 'keydown', 'input', 'wheel', 'scroll'] as const

/** Takes the `QueryClient` as a parameter for the same reason as `useLiveUpdates`. */
export function useAppVersion(queryClient: QueryClient): void {
  useEffect(() => {
    const own = ownBuildId()
    if (!own) return undefined

    let stopped = false
    let asking = false
    let lastTouch = Date.now()

    const onTouch = () => {
      lastTouch = Date.now()
    }

    const check = async () => {
      if (asking || document.visibilityState === 'hidden') return
      asking = true
      const server = await fetchServerBuildId()
      asking = false
      if (stopped || server === null) return
      if (server === own) {
        forgetReload()
        return
      }
      if (alreadyReloadedFor(server)) return
      // Looked at only now, so a tap made while the answer was on its way counts
      if (Date.now() - lastTouch < IDLE_MS || isBusy(queryClient)) return
      rememberReloadFor(server)
      reloadPage()
    }

    const timer = setInterval(check, CHECK_INTERVAL_MS)
    document.addEventListener('visibilitychange', check)
    // Capturing, because a scroll inside a list does not bubble
    const options = { capture: true, passive: true }
    TOUCHES.forEach((type) => window.addEventListener(type, onTouch, options))

    return () => {
      stopped = true
      clearInterval(timer)
      document.removeEventListener('visibilitychange', check)
      TOUCHES.forEach((type) => window.removeEventListener(type, onTouch, options))
    }
  }, [queryClient])
}

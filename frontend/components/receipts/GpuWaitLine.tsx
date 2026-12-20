'use client'

/**
 * GpuWaitLine (GQ2)
 * When a receipt that waits for the GPU should be read, or why it will not be. Nothing at all
 * when there is nothing to add to the chip: no wait, or a start nobody knows or that has passed.
 */

import React, { useEffect, useReducer } from 'react'
import { formatClock, formatComingDay } from '@/lib/dates'
import { useT } from '@/lib/i18n'
import type { GpuWait } from '@/types/receipt'

/** How soon an untouched page drops a start that has passed. */
const CHECK_MS = 30_000

export function GpuWaitLine({ wait }: { wait?: GpuWait | null }) {
  const { t, language } = useT()
  // A poll that brings the same answer back renders nothing, so the clock has to
  const [, look] = useReducer((count: number) => count + 1, 0)
  const start = wait?.state === 'waiting' ? wait.predicted_start : null
  useEffect(() => {
    if (!start) return undefined
    const timer = setInterval(look, CHECK_MS)
    return () => clearInterval(timer)
  }, [start])

  let text: string | null = null
  if (wait?.state === 'refused') {
    text = t('receipts.gpuWait.refused')
  } else if (start && new Date(start).getTime() > Date.now()) {
    const time = formatClock(start, language)
    const day = formatComingDay(start, language)
    text = day
      ? t('receipts.gpuWait.startOnDay', { day, time })
      : t('receipts.gpuWait.start', { time })
  }
  if (!text) return null

  return (
    <span className="block text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
      {text}
    </span>
  )
}

export default GpuWaitLine

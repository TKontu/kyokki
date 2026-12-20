'use client'

/**
 * ReceiptStatusChip (MVP-R8)
 * Where a receipt is in its life, in the words the kitchen uses rather than the status enum.
 * A receipt that has been read but not confirmed is the one that needs a person, so it is the
 * one that stands out. A queued receipt that waits for the GPU says that instead (GQ2); the
 * expected start, or a refusal, is `GpuWaitLine`'s to tell.
 */

import React from 'react'
import Badge, { type BadgeProps } from '@/components/ui/Badge'
import { useT } from '@/lib/i18n'
import type { GpuWait } from '@/types/receipt'

type Chip = { key: string; variant: BadgeProps['variant'] }

const CHIPS: Partial<Record<string, Chip>> = {
  // Rows from before MVP-R3, when uploads were not queued
  uploaded: { key: 'receipts.statusChip.uploaded', variant: 'default' },
  queued: { key: 'receipts.statusChip.queued', variant: 'info' },
  processing: { key: 'receipts.statusChip.processing', variant: 'info' },
  completed: { key: 'receipts.statusChip.completed', variant: 'warning' },
  failed: { key: 'receipts.statusChip.failed', variant: 'error' },
  confirmed: { key: 'receipts.statusChip.confirmed', variant: 'success' },
}
const WAITING_FOR_GPU: Chip = { key: 'receipts.statusChip.waitingForGpu', variant: 'info' }

// `status` is a plain string on purpose: the API can add a status without a frontend release.
export function ReceiptStatusChip({
  status,
  gpuWait,
}: {
  status: string
  gpuWait?: GpuWait | null
}) {
  const { t } = useT()
  // A status this build does not know shows itself. Falling back to "Not read yet" was a lie:
  // it would say a confirmed-and-archived receipt still needs reading (H04).
  const chip =
    status === 'queued' && gpuWait?.state === 'waiting' ? WAITING_FOR_GPU : CHIPS[status]
  const label = chip ? t(chip.key) : status
  return <Badge variant={chip?.variant ?? 'default'}>{label}</Badge>
}

export default ReceiptStatusChip

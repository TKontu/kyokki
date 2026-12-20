'use client'

/**
 * What a tile tap and its "…" do, shared by the fridge (`/`) and an area's grid (`/area/[id]`).
 *
 * A tap uses the item up: no sheet, no success toast (operator, 2026-09-22 and 2026-09-24 -
 * presence, not amounts). The header's Undo names what just happened - the confirmation, and
 * the way back from a mis-tap. In an area's grid the tile stays as a grey one for a day, and a
 * tap on it brings the item back (V4). "…" opens the item's sheet, and from there its edit
 * sheet.
 */

import React, { useState } from 'react'
import { ConsumptionSheet } from '@/components/inventory/ConsumptionSheet'
import { ItemEditSheet } from '@/components/inventory/ItemEditSheet'
import {
  useConsumeInventoryItem,
  useInventoryList,
  useUnconsumeInventoryItem,
  type InventoryListQuery,
} from '@/hooks/useInventory'
import { useToast } from '@/hooks/useToast'
import { useToday } from '@/hooks/useToday'
import { displayName } from '@/lib/displayName'
import { useErrorText } from '@/lib/errorText'
import { useT } from '@/lib/i18n'
import type { InventoryItem } from '@/types/inventory'

export function useStockActions(query?: InventoryListQuery) {
  // Both stock screens, and these sheets, colour and sort by how many days are left: rendered
  // again when the day turns, with the stock itself unchanged (LU1).
  useToday()
  // Same query key as the screen's own list, so this shares its cache instead of refetching.
  const list = useInventoryList(query)
  const items = list.data
  const consume = useConsumeInventoryItem()
  const unconsume = useUnconsumeInventoryItem()
  const toast = useToast()
  const { t, language } = useT()
  const errorText = useErrorText()
  const [moreId, setMoreId] = useState<string | null>(null)
  // Keep the item being edited even after a delete or "gone" drops it from the list, so the
  // sheet can finish (toast, close) before it unmounts.
  const [editing, setEditing] = useState<InventoryItem | null>(null)

  // Read the live cached item so the sheets reflect optimistic and refetched values.
  const moreItem = items?.find((item) => item.id === moreId) ?? null
  const liveEditing = editing ? items?.find((item) => item.id === editing.id) : undefined
  const editingItem = editing ? liveEditing ?? editing : null
  // Gone from a loaded list without this sheet's say - used up or deleted on another device.
  // The sheet decides what that means for itself: its own delete or "gone" is already closing.
  const editingGone = editing !== null && items !== undefined && liveEditing === undefined

  const shownName = (item: InventoryItem) =>
    displayName(item.product_display_names, item.product_name, language)

  /** `mutateAsync` so every failed tap reports, not only the last of a quick run. */
  const finishItem = (id: string) => {
    const item = items?.find((candidate) => candidate.id === id)
    if (!item) return
    consume
      .mutateAsync({ id, data: { quantity: item.current_quantity } })
      .catch((error) =>
        toast.error(
          errorText(error, t('inventory.consumption.usedUpError', { name: shownName(item) }))
        )
      )
  }

  /** A used-up (grey) tile comes back; anything else is used up. */
  const toggleItem = (id: string) => {
    const item = items?.find((candidate) => candidate.id === id)
    if (!item) return
    if (item.status !== 'empty') {
      finishItem(id)
      return
    }
    unconsume
      .mutateAsync(item)
      .catch((error) =>
        toast.error(
          errorText(error, t('inventory.consumption.bringBackError', { name: shownName(item) }))
        )
      )
  }

  const sheets = (
    <>
      <ConsumptionSheet
        item={moreItem}
        open={moreItem !== null}
        onClose={() => setMoreId(null)}
        onEdit={() => {
          setEditing(moreItem)
          setMoreId(null)
        }}
      />
      <ItemEditSheet
        item={editingItem}
        open={editingItem !== null}
        gone={editingGone}
        onClose={() => setEditing(null)}
      />
    </>
  )

  return { list, items, finishItem, toggleItem, openMore: setMoreId, sheets }
}

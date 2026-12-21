/**
 * useUndo (operator, 2026-09-22)
 * One general undo: the most recent change to stock, and again for the one before.
 *
 * The preview's key lives under `consumptionLogKeys.all`, so every inventory mutation that
 * writes to the history - consume, discard, restore, correct - already refreshes it.
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { consumptionLogKeys } from '@/hooks/useConsumptionLog'
import { inventoryKeys } from '@/hooks/useInventory'
import { useListPollInterval } from '@/hooks/useListPollInterval'
import { recipeKeys } from '@/hooks/useRecipes'
import inventoryAPI from '@/lib/api/inventory'
import type { UndoPreview } from '@/types/consumption'

export const undoKeys = {
  preview: () => [...consumptionLogKeys.all, 'undo'] as const,
}

/** What the next undo would reverse, or null. */
export function useUndoPreview() {
  // Another device's change moves this too, so it cannot wait for one made here (LU2)
  const refetchInterval = useListPollInterval()
  return useQuery<UndoPreview | null>({
    queryKey: undoKeys.preview(),
    queryFn: () => inventoryAPI.undoPreview(),
    refetchInterval,
  })
}

/** Undo the batch the preview showed. Success or refusal, everything it touched is refetched. */
export function useUndo() {
  const queryClient = useQueryClient()

  return useMutation({
    // Named for the status banner, which offers a failed one back (H45)
    meta: { label: 'status.action.undo' },
    mutationFn: (batchId: string) => inventoryAPI.undo(batchId),
    // Not idempotent in the way a retry would need: a second attempt after a lost response
    // would be refused as stale at best, and at worst undo the step before as well.
    retry: false,
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: inventoryKeys.all })
      queryClient.invalidateQueries({ queryKey: consumptionLogKeys.all })
      queryClient.invalidateQueries({ queryKey: recipeKeys.all })
    },
  })
}

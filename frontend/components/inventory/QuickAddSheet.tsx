'use client'

/**
 * QuickAddSheet Component
 * "+ Add" on the home page: the shared add sheet (RV3), posted as stock in one call.
 *
 * The backend still stores an amount (V2: presence, not amounts), so the request carries the
 * product's usual amount and unit, or one piece for a new product.
 */

import React from 'react'
import { AddItemSheet, type AddItemChoice } from '@/components/inventory/AddItemSheet'
import { useQuickAddInventoryItem } from '@/hooks/useInventory'
import { useToast } from '@/hooks/useToast'
import { isAPIError } from '@/lib/api/errors'
import { displayName } from '@/lib/displayName'
import { useT } from '@/lib/i18n'
import type { QuickAddRequest } from '@/types/inventory'

export interface QuickAddSheetProps {
  open: boolean
  onClose: () => void
}

function QuickAddForm({ onClose }: { onClose: () => void }) {
  const toast = useToast()
  const quickAdd = useQuickAddInventoryItem()
  const { t, language } = useT()

  const submit = (choice: AddItemChoice) => {
    const productName =
      choice.kind === 'existing'
        ? displayName(choice.product.display_names, choice.product.canonical_name, language)
        : choice.name
    const payload: QuickAddRequest = {
      // A new product sends no unit, so the server's own default applies.
      ...(choice.kind === 'existing'
        ? {
            product_id: choice.product.id,
            quantity: choice.product.default_quantity ?? 1,
            unit: choice.product.default_unit,
          }
        : { name: choice.name, category: choice.category, quantity: 1 }),
      // A picked product's own shelf is known, not guessed; a new name's is (H25).
      ...(choice.kind === 'existing' || choice.locationChosen
        ? { location: choice.location }
        : {}),
      ...(choice.expiryDate ? { expiry_date: choice.expiryDate } : {}),
    }

    quickAdd.mutate(payload, {
      onSuccess: (item) => {
        toast.success(
          t('inventory.quickAdd.addedToast', {
            name: displayName(item.product_display_names, item.product_name, language),
          })
        )
        onClose()
      },
      onError: (error) => {
        // Keep the sheet open so nothing typed is lost; 4xx messages are meant for people.
        const clientError = isAPIError(error) && error.status < 500 && error.message
        toast.error(
          clientError ? error.message : t('inventory.quickAdd.addError', { name: productName })
        )
      },
    })
  }

  return (
    <AddItemSheet
      title={t('inventory.quickAdd.title')}
      pending={quickAdd.isPending}
      onAdd={submit}
      onClose={onClose}
    />
  )
}

export function QuickAddSheet({ open, onClose }: QuickAddSheetProps) {
  // Mount the form only while open: it starts empty each time and fetches nothing when closed.
  return open ? <QuickAddForm onClose={onClose} /> : null
}

export default QuickAddSheet

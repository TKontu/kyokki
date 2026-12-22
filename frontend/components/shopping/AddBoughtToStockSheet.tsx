'use client'

/**
 * AddBoughtToStockSheet Component
 * SH1: offered (never automatic, operator ruling D3) after ticking a shopping item bought,
 * or from any bought row. Reuses the shared AddItemSheet (RV3 / SL1 / UI1) pre-filled with
 * the shopping item's linked product or free-text search name, and posts via quickAdd.
 */

import React from 'react'
import { AddItemSheet, type AddItemChoice } from '@/components/inventory/AddItemSheet'
import BottomSheet from '@/components/ui/BottomSheet'
import { useQuickAddInventoryItem } from '@/hooks/useInventory'
import { useProduct } from '@/hooks/useProducts'
import { useToast } from '@/hooks/useToast'
import { displayName } from '@/lib/displayName'
import { useErrorText } from '@/lib/errorText'
import { useT } from '@/lib/i18n'
import type { QuickAddRequest } from '@/types/inventory'
import type { ShoppingListItem } from '@/types/shopping'

export interface AddBoughtToStockSheetProps {
  /** The bought shopping item to add to stock; null when closed. */
  item: ShoppingListItem | null
  onClose: () => void
  /** Called once the item has been added to stock so the caller can clear any inline offer. */
  onAdded?: (item: ShoppingListItem) => void
}

function AddBoughtToStockForm({
  item,
  onClose,
  onAdded,
}: {
  item: ShoppingListItem
  onClose: () => void
  onAdded?: (item: ShoppingListItem) => void
}) {
  const toast = useToast()
  const quickAdd = useQuickAddInventoryItem()
  const productQuery = useProduct(item.product_master_id)
  const { t, language } = useT()
  const errorText = useErrorText()

  const shownName = displayName(item.product_display_names, item.name, language)

  const submit = (choice: AddItemChoice) => {
    const productName =
      choice.kind === 'existing'
        ? displayName(choice.product.display_names, choice.product.canonical_name, language)
        : choice.name
    const payload: QuickAddRequest = {
      // Same V2/H25 contract as QuickAddSheet: usual amount for an existing product, 1 for new.
      ...(choice.kind === 'existing'
        ? {
            product_id: choice.product.id,
            quantity: choice.product.default_quantity ?? 1,
            unit: choice.product.default_unit,
          }
        : { name: choice.name, category: choice.category, quantity: 1 }),
      ...(choice.kind === 'existing' || choice.locationChosen
        ? { location: choice.location }
        : {}),
      ...(choice.expiryDate ? { expiry_date: choice.expiryDate } : {}),
    }

    quickAdd.mutate(payload, {
      onSuccess: (added) => {
        toast.success(
          t('inventory.quickAdd.addedToast', {
            name: displayName(added.product_display_names, added.product_name, language),
          })
        )
        onAdded?.(item)
        onClose()
      },
      // Keep the sheet open on error so nothing chosen is lost.
      onError: (error) =>
        toast.error(errorText(error, t('inventory.quickAdd.addError', { name: productName }))),
    })
  }

  if (item.product_master_id && productQuery.isLoading) {
    return (
      <BottomSheet open onClose={onClose} title={t('shopping.addToStock.title')}>
        <p className="py-4 text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
          {t('shopping.addToStock.loading')}
        </p>
      </BottomSheet>
    )
  }

  return (
    <AddItemSheet
      key={productQuery.data?.id ?? item.id}
      title={t('shopping.addToStock.title')}
      initialTerm={shownName}
      initialProduct={productQuery.data}
      pending={quickAdd.isPending}
      onAdd={submit}
      onClose={onClose}
    />
  )
}

export function AddBoughtToStockSheet({ item, onClose, onAdded }: AddBoughtToStockSheetProps) {
  return item ? (
    <AddBoughtToStockForm key={item.id} item={item} onClose={onClose} onAdded={onAdded} />
  ) : null
}

export default AddBoughtToStockSheet

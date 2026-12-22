'use client'

/**
 * AddItemSheet Component
 * The one way to add an item (RV3): find a generic product or name a new one, then check where
 * it goes and when it expires. Quick Add and a receipt's missed item both open it; what "Add"
 * does with the answer is the caller's.
 *
 * No amount (V2, operator ask 2026-09-24: presence, not amounts).
 */

import React, { useMemo, useState } from 'react'
import BottomSheet from '@/components/ui/BottomSheet'
import Button from '@/components/ui/Button'
import { ChoiceGroup } from '@/components/ui/ChoiceGroup'
import { fieldInputClass, fieldLabelClass } from '@/components/ui/formStyles'
import { useCategories } from '@/hooks/useCategories'
import { ProductSearch } from '@/components/products/ProductSearch'
import { addDaysISO } from '@/lib/dates'
import { categoryName, displayName } from '@/lib/displayName'
import { useT } from '@/lib/i18n'
import { useLanguage } from '@/lib/language'
import { locationOptions } from '@/lib/stock'
import type { Category } from '@/types/category'
import type { InventoryLocation } from '@/types/inventory'
import type { ProductMaster } from '@/types/product'

/** What the cook asked to add: a product that exists, or a name and category for a new one. */
export type AddItemChoice = (
  | { kind: 'existing'; product: ProductMaster }
  | { kind: 'new'; name: string; category: string }
) & {
  /** Where the sheet showed it going; the cook's own answer only when `locationChosen`. */
  location: string
  /**
   * Whether the location is the cook's answer or the sheet's guess (H25): a typed name may
   * resolve to a product the client has never seen, whose own shelf is the right one - so a
   * guess must not be sent as if it were chosen.
   */
  locationChosen: boolean
  /** Set only when the cook changed the date; otherwise the server counts its own. */
  expiryDate?: string
}

export interface AddItemSheetProps {
  onClose: () => void
  /** The sheet stays open until the caller closes it, so a failed add loses nothing. */
  onAdd: (choice: AddItemChoice) => void
  /** Title of the search step. */
  title: string
  /** ISO date the default expiry counts from; today when left out. */
  expiryFrom?: string
  /** The caller is sending the item. */
  pending?: boolean
  /** Pre-filled search text when opening on the search step (e.g. a free-text shopping item). */
  initialTerm?: string
  /** Pre-selected product: skips the search step straight to location/expiry confirmation. */
  initialProduct?: ProductMaster
}

type Selection = { kind: 'existing'; product: ProductMaster } | { kind: 'new'; name: string }

const STORAGE_LOCATION: Partial<Record<string, InventoryLocation>> = {
  refrigerator: 'main_fridge',
  freezer: 'freezer',
  pantry: 'pantry',
}

/**
 * Where a product of this storage type lives. A storage type this build does not know keeps its
 * own name as the location, so the Location group still has something checked and Quick Add
 * still sends a value; without it the group was blank and the payload carried `undefined` (H04).
 */
function locationFor(storageType: string): string {
  return STORAGE_LOCATION[storageType] ?? storageType
}

/**
 * How many days an item keeps where it is going, by the server's rule (SL1): the frozen figure
 * when it goes into the freezer and does not live there anyway, the usual one otherwise - also
 * when nobody has a frozen figure.
 */
function shelfLifeAt(
  location: string,
  ownShelf: string,
  usualDays: number,
  frozenDays: number | null | undefined
): number {
  return location === 'freezer' && ownShelf !== 'freezer' ? (frozenDays ?? usualDays) : usualDays
}

/** Mount it only while open: it starts empty each time and fetches nothing when closed. */
export function AddItemSheet({
  onClose,
  onAdd,
  title,
  expiryFrom,
  pending = false,
  initialTerm = '',
  initialProduct,
}: AddItemSheetProps) {
  const categories = useCategories()
  const [language] = useLanguage()
  const { t } = useT()

  const [term, setTerm] = useState(initialTerm)
  const [selection, setSelection] = useState<Selection | null>(
    initialProduct ? { kind: 'existing', product: initialProduct } : null
  )
  const [categoryId, setCategoryId] = useState<string | null>(null)
  const [locationChosen, setLocationChosen] = useState(false)
  // A plain string: a product may name a storage type this build does not know (H04)
  const [location, setLocation] = useState<string>(
    initialProduct ? locationFor(initialProduct.storage_type) : 'main_fridge'
  )
  // The date the cook set; null while the sheet shows the server's own
  const [typedExpiry, setTypedExpiry] = useState<string | null>(null)

  const sortedCategories = useMemo(
    () => [...(categories.data ?? [])].sort((a, b) => a.sort_order - b.sort_order),
    [categories.data]
  )
  const categoryById = useMemo(
    () => new Map((categories.data ?? []).map((category) => [category.id, category])),
    [categories.data]
  )

  // Midnight local time: a bare ISO date parses as UTC, which is the day before west of it
  const defaultExpiry = (days: number) =>
    addDaysISO(days, expiryFrom ? new Date(`${expiryFrom}T00:00:00`) : undefined)

  /** The date the server will store for what is chosen so far; '' before a category is. */
  const shownExpiry = (): string => {
    if (selection?.kind === 'existing') {
      const { product } = selection
      return defaultExpiry(
        shelfLifeAt(
          location,
          locationFor(product.storage_type),
          product.default_shelf_life_days,
          product.frozen_shelf_life_days ??
            categoryById.get(product.category)?.frozen_shelf_life_days
        )
      )
    }
    const category = categoryId === null ? undefined : categoryById.get(categoryId)
    if (!category) return ''
    return defaultExpiry(
      shelfLifeAt(
        location,
        locationFor(category.default_storage),
        category.default_shelf_life_days,
        category.frozen_shelf_life_days
      )
    )
  }

  const pickExisting = (product: ProductMaster) => {
    setSelection({ kind: 'existing', product })
    setLocationChosen(false)
    setLocation(locationFor(product.storage_type))
    setTypedExpiry(null)
  }

  const pickNew = (name: string) => {
    setSelection({ kind: 'new', name })
    setCategoryId(null)
    setLocationChosen(false)
    setLocation('main_fridge')
    setTypedExpiry(null)
  }

  const pickCategory = (category: Category) => {
    setCategoryId(category.id)
    // The category's shelf is a default to show, not an answer to send: the server derives the
    // same one, and would derive a better one if the name resolves to an existing product.
    // It never replaces a location the cook already chose.
    if (!locationChosen) setLocation(locationFor(category.default_storage))
  }

  const canAdd = (selection?.kind === 'existing' || categoryId !== null) && !pending

  const submit = () => {
    if (!selection || !canAdd) return
    const details = {
      location,
      locationChosen,
      expiryDate: typedExpiry || undefined,
    }
    if (selection.kind === 'existing') onAdd({ ...selection, ...details })
    else if (categoryId) onAdd({ ...selection, category: categoryId, ...details })
  }

  if (!selection) {
    return (
      <BottomSheet open onClose={onClose} title={title}>
        {/* The same control the receipt review row uses to match a line (H15). */}
        <ProductSearch
          categories={categories.data ?? []}
          inputId="quick-add-search"
          term={term}
          onTermChange={setTerm}
          onPickExisting={pickExisting}
          onPickNew={pickNew}
        />
      </BottomSheet>
    )
  }

  const itemName =
    selection.kind === 'existing'
      ? displayName(selection.product.display_names, selection.product.canonical_name, language)
      : selection.name

  return (
    <BottomSheet
      open
      onClose={onClose}
      title={itemName}
      footer={
        <div className="grid grid-cols-2 gap-3">
          <Button variant="secondary" size="lg" onClick={() => setSelection(null)}>
            {t('inventory.quickAdd.back')}
          </Button>
          <Button data-primary size="lg" disabled={!canAdd} loading={pending} onClick={submit}>
            {t('inventory.quickAdd.add')}
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-4">
        {selection.kind === 'new' && (
          <>
            <p className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
              {t('inventory.quickAdd.newProduct')}
            </p>
            <div>
              <span className={fieldLabelClass} aria-hidden="true">
                {t('inventory.quickAdd.category')}
              </span>
              <div className="mt-1">
                <ChoiceGroup
                  label={t('inventory.quickAdd.category')}
                  name="quick-add-category"
                  className="grid-cols-2 sm:grid-cols-3"
                  value={categoryId}
                  options={sortedCategories.map((category) => ({
                    value: category.id,
                    label: `${category.icon ?? ''} ${categoryName(category, language)}`.trim(),
                  }))}
                  onChange={(id) => {
                    const category = categoryById.get(id)
                    if (category) pickCategory(category)
                  }}
                />
              </div>
            </div>
          </>
        )}

        <ChoiceGroup
          label={t('inventory.quickAdd.location')}
          name="quick-add-location"
          value={location}
          options={locationOptions(location, language)}
          onChange={(next) => {
            setLocationChosen(true)
            setLocation(next)
          }}
        />

        <div>
          <label htmlFor="quick-add-expiry" className={fieldLabelClass}>
            {t('inventory.quickAdd.expiry')}
          </label>
          <input
            id="quick-add-expiry"
            type="date"
            value={typedExpiry ?? shownExpiry()}
            onChange={(event) => setTypedExpiry(event.target.value)}
            className={`${fieldInputClass} mt-1`}
          />
        </div>
      </div>
    </BottomSheet>
  )
}

export default AddItemSheet

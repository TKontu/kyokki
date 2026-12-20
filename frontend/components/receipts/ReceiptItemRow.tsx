'use client'

/**
 * ReceiptItemRow
 * One read receipt line on the review screen (RV2):
 * - A line with an exact key (`item.product_id`) renders as a compact one-line row.
 * - A line with a weaker match (`item.suggestion`) starts with that product pre-selected
 *   and the row highlighted (not by colour alone) with the printed line and reason.
 * - A line matched to nothing shows "New: <name>" and its category.
 * Tapping a row opens its controls: change product, rename, category, re-analyse, and
 * "not this: new product".
 */

import React, { useMemo, useRef, useState } from 'react'
import { ProductSearch } from '@/components/products/ProductSearch'
import { ProvenanceChip } from '@/components/receipts/ProvenanceChip'
import Badge from '@/components/ui/Badge'
import Button from '@/components/ui/Button'
import {
  fieldErrorClass,
  fieldInputClass,
  fieldLabelClass,
} from '@/components/ui/formStyles'
import { useReanalyseLine } from '@/hooks/useReceipts'
import { useToast } from '@/hooks/useToast'
import { categoryName, displayName } from '@/lib/displayName'
import { useErrorText } from '@/lib/errorText'
import { useT, type TranslateParams } from '@/lib/i18n'
import { storeName } from '@/lib/receipts'
import type { Category } from '@/types/category'
import type { ExtractedItem, ReceiptSuggestion, ReceiptUnit } from '@/types/receipt'

/** What the review screen holds for one line while it is being edited. */
export interface ReviewRow {
  index: number
  include: boolean
  name: string
  category: string
  quantity: string
  unit: ReceiptUnit
  /**
   * The product the cook chose on this row, overriding what was proposed.
   * `null` means detached: treat the line as a new product named by `name` (H15).
   * `undefined` means untouched - whatever the read proposed (exact key or suggestion) stands.
   */
  productId?: string | null
  productName?: string | null
  productDisplayNames?: Record<string, string> | null
}

export interface ReceiptItemRowProps {
  item: ExtractedItem
  row: ReviewRow
  categories: Category[]
  onChange: (changes: Partial<ReviewRow>) => void
  /** The receipt this row belongs to, for the re-analyse request (Q38). */
  receiptId: string
  /** The cook has edited this row by hand since it loaded: a re-analyse asks before it overwrites. */
  dirty: boolean
  /** A re-analyse answered; the caller applies it to the row (and clears its own edits). */
  onReanalysed: (item: ExtractedItem) => void
  /** The receipt's chain, to say where an unverified alias was learned (CL8 L1). */
  storeChain?: string | null
}

/**
 * The product proposed as an uncertain match for this line, if any. A keyed line has none
 * (the contract never sends both).
 */
export function lineSuggestion(item: ExtractedItem): ReceiptSuggestion | null {
  return item.product_id ? null : (item.suggestion ?? null)
}

/**
 * The product this row will actually use (RV2): the cook's explicit choice (`productId`,
 * including `null` when detached), else the exact key, else the pre-selected suggestion.
 */
export function chosenProductId(item: ExtractedItem, row: ReviewRow): string | null {
  if (row.productId !== undefined) return row.productId
  return item.product_id ?? lineSuggestion(item)?.product_id ?? null
}

/**
 * True when the row is still using its pre-selected suggestion without the cook picking a
 * product (even the same product picked again clears this, so Confirm sends `product_id` alone).
 */
export function isUntouchedSuggestion(item: ExtractedItem, row: ReviewRow): boolean {
  return Boolean(lineSuggestion(item) && row.productId === undefined)
}

/** Why a product was suggested, in plain words. */
function reasonText(
  suggestion: ReceiptSuggestion,
  storeChain: string | null | undefined,
  t: (key: string, params?: TranslateParams) => string,
  language: Parameters<typeof storeName>[1]
): string {
  const chain = (value: string | null | undefined) =>
    storeName({ store_chain: value ?? null }, language)
  switch (suggestion.reason) {
    case 'selected':
      return t('receipt.itemRow.reason.selected')
    case 'unverified_alias':
      return t('receipt.itemRow.reason.unverifiedAlias', { chain: chain(storeChain) })
    case 'other_chain_alias':
      return suggestion.store_chain
        ? t('receipt.itemRow.reason.otherChainAliasAt', { chain: chain(suggestion.store_chain) })
        : t('receipt.itemRow.reason.otherChainAlias')
    case 'model_name':
      return t('receipt.itemRow.reason.modelName')
    case 'generic_name':
      return t('receipt.itemRow.reason.genericName')
    default:
      return ''
  }
}

/** A line can be added once it has a product to go to: a match, or a name and a category. */
export function canInclude(item: ExtractedItem, row: ReviewRow): boolean {
  if (chosenProductId(item, row)) return true
  return row.name.trim() !== '' && row.category !== ''
}

export function ReceiptItemRow({
  item,
  row,
  categories,
  onChange,
  receiptId,
  dirty,
  onReanalysed,
  storeChain,
}: ReceiptItemRowProps) {
  const [expanded, setExpanded] = useState(false)
  const [changing, setChanging] = useState(false)
  const [searchTerm, setSearchTerm] = useState('')
  const [reanalysing, setReanalysing] = useState(false)
  const [hint, setHint] = useState('')
  const toast = useToast()
  const errorText = useErrorText()
  const reanalyse = useReanalyseLine()
  const { t, language } = useT()
  // Read at response time, not at click time (F3): a mutation can take a while, and an
  // edit made to this row while it is in flight must still be caught. A plain closure
  // over the `dirty` prop would answer with whatever it was when `askAgain` was called.
  const dirtyRef = useRef(dirty)
  dirtyRef.current = dirty

  const productId = chosenProductId(item, row)
  const matched = Boolean(productId)
  const ready = canInclude(item, row)
  const rowId = `row-${item.index}`
  const suggestion = lineSuggestion(item)
  const untouched = isUntouchedSuggestion(item, row)
  const uncertain = matched && untouched
  const productName =
    row.productName !== undefined
      ? row.productName
      : (item.product_name ?? suggestion?.product_name ?? null)
  const productDisplayNames =
    row.productDisplayNames !== undefined
      ? row.productDisplayNames
      : (item.product_id ? item.product_display_names : suggestion?.product_display_names)
  const shownProductName = productName
    ? displayName(productDisplayNames, productName, language)
    : null
  // The cook's own choice is their word, whatever the read proposed.
  const chosenByCook = row.productId !== undefined
  const printedLine =
    item.price != null ? `${item.name} · ${item.price.toFixed(2)}` : item.name
  const preferredCategory = row.category || item.suggested_category || null

  const categoryLabel = useMemo(() => {
    if (!row.category) return ''
    const cat = categories.find((c) => c.id === row.category)
    return cat ? `${cat.icon ?? ''} ${categoryName(cat, language)}`.trim() : row.category
  }, [categories, language, row.category])

  const openPicker = () => {
    setSearchTerm('')
    setChanging(true)
  }

  const askAgain = () => {
    if (!item.line_id) return
    reanalyse.mutate(
      { receiptId, lineId: item.line_id, hint: hint.trim() || null },
      {
        onSuccess: (updated) => {
          if (dirtyRef.current && !window.confirm(t('receipt.itemRow.confirmOverwrite'))) {
            return
          }
          onReanalysed(updated)
          setReanalysing(false)
          setHint('')
        },
        // 'api': a model that is down or slow answers with a 5xx that says so
        onError: (error) =>
          toast.error(errorText(error, t('receipt.itemRow.reanalyseError'), 'api')),
      }
    )
  }

  const containerTone = !row.include
    ? 'border-dashed border-ui-border dark:border-ui-dark-border opacity-60'
    : uncertain
      ? 'border-amber-400 border-l-4 bg-amber-50/70 dark:border-amber-600 dark:bg-amber-950/40'
      : 'border-ui-border dark:border-ui-dark-border'

  return (
    <div
      aria-busy={reanalyse.isPending}
      className={`rounded-ui border px-3 py-2 ${containerTone} ${
        reanalyse.isPending ? 'opacity-70' : ''
      }`}
    >
      <div className="flex items-start gap-2">
        <span className="flex min-h-touch min-w-touch shrink-0 items-center justify-center">
          <input
            type="checkbox"
            id={`${rowId}-include`}
            checked={row.include}
            disabled={!ready}
            onChange={(event) => onChange({ include: event.target.checked })}
            aria-label={t('receipt.itemRow.include', { name: row.name || item.name })}
            className="h-6 w-6"
          />
        </span>
        <button
          type="button"
          aria-expanded={expanded}
          aria-label={t('receipt.itemRow.expandAriaLabel', {
            name: (matched ? shownProductName : row.name) || item.name,
          })}
          onClick={() => setExpanded((open) => !open)}
          className="min-h-touch flex-1 py-1 text-left"
        >
          {matched && !uncertain ? (
            // Compact one-line row for certain matches (RV2)
            <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
              <span className="text-base font-medium text-ui-text dark:text-ui-dark-text">
                {`→ ${shownProductName ?? ''}`}
              </span>
              <ProvenanceChip
                source={chosenByCook ? 'alias' : item.match_source}
                verified={chosenByCook || item.verified}
              />
              <span className="font-mono text-xs text-ui-text-tertiary dark:text-ui-dark-text-tertiary">
                {printedLine}
              </span>
            </div>
          ) : matched && uncertain && suggestion ? (
            // Highlighted uncertain match: non-colour badge + reason + printed line (RV2)
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-base font-medium text-ui-text dark:text-ui-dark-text">
                  {`→ ${shownProductName ?? ''}`}
                </span>
                <Badge variant="warning" size="sm">
                  {t('receipt.itemRow.uncertainBadge')}
                </Badge>
                <span className="text-xs text-ui-text-secondary dark:text-ui-dark-text-secondary">
                  {reasonText(suggestion, storeChain, t, language)}
                </span>
              </div>
              <p className="mt-0.5 font-mono text-xs text-ui-text-tertiary dark:text-ui-dark-text-tertiary">
                {printedLine}
              </p>
            </div>
          ) : (
            // New product: "New: <name>" and category, plus printed line (RV2)
            <div>
              <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                <span className="text-base font-medium text-ui-text dark:text-ui-dark-text">
                  {t('receipt.itemRow.newRow', { name: row.name })}
                </span>
                {categoryLabel && (
                  <span className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
                    {categoryLabel}
                  </span>
                )}
              </div>
              <p className="mt-0.5 font-mono text-xs text-ui-text-tertiary dark:text-ui-dark-text-tertiary">
                {printedLine}
              </p>
            </div>
          )}
        </button>
      </div>

      {!ready && (
        <p className={`${fieldErrorClass} mt-1`}>
          {row.name.trim() === ''
            ? t('receipt.itemRow.needName')
            : t('receipt.itemRow.needCategory')}
        </p>
      )}

      {expanded && (
        <div className="mt-2 border-t border-ui-border pt-3 dark:border-ui-dark-border">
          {!matched && (
            <div className="mb-3 flex flex-wrap items-end gap-3">
              <div className="min-w-48 flex-1">
                <label htmlFor={`${rowId}-name`} className={fieldLabelClass}>
                  {t('receipt.itemRow.productNameLabel')}
                </label>
                <input
                  id={`${rowId}-name`}
                  type="text"
                  aria-label={t('receipt.itemRow.productNameLabel')}
                  value={row.name}
                  onChange={(event) => onChange({ name: event.target.value })}
                  className={`${fieldInputClass} mt-1`}
                />
              </div>
              <div className="min-w-48 flex-1">
                <label htmlFor={`${rowId}-category`} className={fieldLabelClass}>
                  {t('common.category')}
                </label>
                <select
                  id={`${rowId}-category`}
                  aria-label={t('common.category')}
                  value={row.category}
                  onChange={(event) => onChange({ category: event.target.value })}
                  className={`${fieldInputClass} mt-1`}
                >
                  <option value="">{t('receipt.pickCategory')}</option>
                  {categories.map((category) => (
                    <option key={category.id} value={category.id}>
                      {`${category.icon ?? ''} ${categoryName(category, language)}`.trim()}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2">
            {!changing && (
              <Button
                variant="secondary"
                size="md"
                onClick={openPicker}
                aria-label={
                  matched
                    ? t('receipt.itemRow.changeAriaLabel', { name: shownProductName ?? item.name })
                    : t('receipt.itemRow.findExistingAriaLabel', { name: item.name })
                }
              >
                {matched ? t('receipt.itemRow.change') : t('receipt.itemRow.findExisting')}
              </Button>
            )}
            {matched && (
              <Button
                variant="ghost"
                size="md"
                onClick={() =>
                  onChange({ productId: null, productName: null, productDisplayNames: null })
                }
              >
                {t('receipt.itemRow.notThisNew')}
              </Button>
            )}
            {item.line_id && (
              <Button
                variant="ghost"
                size="md"
                aria-expanded={reanalysing}
                onClick={() => setReanalysing((open) => !open)}
              >
                {t('receipt.itemRow.reanalyse')}
              </Button>
            )}
          </div>

          {changing && (
            <div className="mt-3 rounded-ui border border-ui-border p-3 dark:border-ui-dark-border">
              <ProductSearch
                categories={categories}
                preferredCategory={preferredCategory}
                inputId={`${rowId}-search`}
                term={searchTerm}
                onTermChange={setSearchTerm}
                newLabel={(term) => t('receipt.itemRow.newProduct', { term })}
                onPickExisting={(product) => {
                  onChange({
                    productId: product.id,
                    productName: product.canonical_name,
                    productDisplayNames: product.display_names ?? null,
                    name: product.canonical_name,
                  })
                  setChanging(false)
                }}
                onPickNew={(name) => {
                  // Detach: the line becomes a new product named here, and confirm
                  // learns the printed name against it (H15).
                  onChange({
                    productId: null,
                    productName: null,
                    productDisplayNames: null,
                    name,
                  })
                  setChanging(false)
                }}
              />
              <Button
                variant="ghost"
                size="md"
                className="mt-2"
                onClick={() => setChanging(false)}
              >
                {t('common.cancel')}
              </Button>
            </div>
          )}

          {item.line_id && reanalysing && (
            <div className="mt-3 flex flex-wrap items-end gap-2">
              <div className="min-w-48 flex-1">
                <label htmlFor={`${rowId}-hint`} className={`${fieldLabelClass} sr-only`}>
                  {t('receipt.itemRow.whatIsIt')}
                </label>
                <input
                  id={`${rowId}-hint`}
                  type="text"
                  placeholder={t('receipt.itemRow.whatIsItPlaceholder')}
                  value={hint}
                  disabled={reanalyse.isPending}
                  onChange={(event) => setHint(event.target.value)}
                  className={fieldInputClass}
                />
              </div>
              <Button
                size="md"
                loading={reanalyse.isPending}
                disabled={reanalyse.isPending}
                onClick={askAgain}
              >
                {t('receipt.itemRow.askAgain')}
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export default ReceiptItemRow

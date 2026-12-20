'use client'

/**
 * Receipt review page (MVP-R7, RV2)
 * The last step of the receipt path: a receipt read by the worker becomes stock here. Each
 * line starts with its best match selected (exact key or highlighted uncertain suggestion),
 * ordered uncertain first, then new products, then certain matches; one Confirm puts
 * everything in as shown.
 */

import React, { useMemo, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import { AddItemSheet, type AddItemChoice } from '@/components/inventory/AddItemSheet'
import {
  ReceiptItemRow,
  canInclude,
  chosenProductId,
  isUntouchedSuggestion,
  lineSuggestion,
  type ReviewRow,
} from '@/components/receipts/ReceiptItemRow'
import { GpuWaitLine } from '@/components/receipts/GpuWaitLine'
import { ReceiptStatusChip } from '@/components/receipts/ReceiptStatusChip'
import { useCategories } from '@/hooks/useCategories'
import {
  receiptKeys,
  replaceReceiptItem,
  useConfirmReceipt,
  useReceipt,
  useReprocessReceipt,
} from '@/hooks/useReceipts'
import { useToast } from '@/hooks/useToast'
import { toISODate } from '@/lib/dates'
import { categoryName, displayName } from '@/lib/displayName'
import { useErrorText } from '@/lib/errorText'
import { useT } from '@/lib/i18n'
import { isStale, readMethod, receiptDate, storeName } from '@/lib/receipts'
import { LOCATION_OPTIONS } from '@/lib/stock'
import type {
  ConfirmedItemCreate,
  ExtractedItem,
  Receipt,
} from '@/types/receipt'

/** An item the read missed altogether, added by hand; confirmed as a free line (Q27, RV3). */
interface MissedItem {
  key: number
  choice: AddItemChoice
}

/**
 * A hand-added item as confirm takes it. It is on no receipt line, so it names no line and
 * teaches no alias. The amount is never asked for (V2): the product's usual one, or one piece.
 */
function confirmMissed(choice: AddItemChoice, purchaseDate: string): ConfirmedItemCreate {
  // Only the cook's own answer, and only a shelf confirm knows: one it does not would have the
  // whole receipt refused
  const location = choice.locationChosen
    ? LOCATION_OPTIONS.find((option) => option.value === choice.location)?.value
    : undefined
  return {
    ...(choice.kind === 'existing'
      ? {
          product_id: choice.product.id,
          quantity: choice.product.default_quantity ?? 1,
          unit: choice.product.default_unit,
        }
      : { name: choice.name, category: choice.category, quantity: 1, unit: 'pcs' }),
    purchase_date: purchaseDate,
    ...(location ? { location } : {}),
    ...(choice.expiryDate ? { expiry_date: choice.expiryDate } : {}),
  }
}

/**
 * Display tier for a receipt line (RV2): uncertain matches first (0), then new products (1),
 * then certain matches (2). Derived only from the served `item` so rows never jump while
 * the cook is editing.
 */
function displayTier(item: ExtractedItem): number {
  if (item.product_id) return 2
  if (lineSuggestion(item)) return 0
  return 1
}

/**
 * Whether the read lines differ from the printed total by more than rounding: 1% of the total,
 * and never less than 5 cents in whatever currency the receipt is in. Compared in integer cents,
 * as the backend does, so 0.95 against 1.00 is not a float away from a false alarm.
 */
function totalMismatch(itemsSum: number | null, receiptTotal: number | null): boolean {
  if (itemsSum === null || receiptTotal === null) return false
  const sumCents = Math.round(itemsSum * 100)
  const totalCents = Math.round(receiptTotal * 100)
  return Math.abs(totalCents - sumCents) > Math.max(5, Math.abs(totalCents) * 0.01)
}

/**
 * Nine of fifteen lines once vanished between the receipt and this screen without a word (Q27).
 * When the backend had to put lines back, or the read still does not account for the whole
 * receipt, say so, so the cook knows what to check.
 */
function CompletenessBanner({ receipt }: { receipt: Receipt }) {
  const { t } = useT()
  const completeness = receipt.completeness
  if (!completeness) return null
  const recovered = completeness.recovered_by_retry + completeness.recovered_raw_lines
  const unaccounted = completeness.unaccounted_lines
  const { items_sum: itemsSum, receipt_total: receiptTotal, text_lines: textLines } = completeness
  const mismatch = totalMismatch(itemsSum, receiptTotal)
  // Unusable entries on their own are not shown: if everything else accounts for the receipt,
  // the entries the model got wrong were not needed, and there is nothing for the cook to do.
  if (recovered <= 0 && unaccounted <= 0 && !mismatch) return null
  const invalid = completeness.invalid_entries
  // Composed from independent pieces, not one templated sentence: "1 of 2 lines was …" has a
  // plural noun (from the total) and a singular verb (from the one recovered line) - see
  // `en.ts`'s `receipt.completeness` docstring.
  const prefix =
    textLines === null
      ? String(recovered)
      : t('receipt.completeness.countOfTotal', { count: recovered, total: textLines })
  const lineNoun = t('receipt.completeness.lineNoun', { count: textLines ?? recovered })
  const notRead = t('receipt.completeness.notRead', { count: recovered })
  return (
    <div
      role="status"
      className="mb-4 rounded-ui border border-yellow-400 bg-yellow-50 p-3 text-sm text-yellow-900 dark:border-yellow-700 dark:bg-yellow-950 dark:text-yellow-200"
    >
      {recovered > 0 && <p>{`${prefix} ${lineNoun} ${notRead}`}</p>}
      {unaccounted > 0 && (
        <p>{t('receipt.completeness.unaccounted', { count: unaccounted })}</p>
      )}
      {mismatch && itemsSum !== null && receiptTotal !== null && (
        <p>
          {t('receipt.completeness.mismatch', {
            sum: itemsSum.toFixed(2),
            total: receiptTotal.toFixed(2),
          })}
        </p>
      )}
      {invalid > 0 && (
        <p className="mt-1">{t('receipt.completeness.invalid', { count: invalid })}</p>
      )}
    </div>
  )
}

/**
 * Marks a row the read put back. A raw line asks for a category only while it still needs one:
 * matched to a product, or given a category, it has nothing left to ask.
 */
function RecoveredMarker({ item, row }: { item: ExtractedItem; row: ReviewRow }) {
  const { t } = useT()
  if (!item.recovered) return null
  const needsCategory = !chosenProductId(item, row) && row.category === ''
  return (
    <p className="mb-1 flex flex-wrap items-center gap-2 text-sm text-yellow-700 dark:text-yellow-400">
      <span className="rounded-full border border-current px-2 py-0.5 text-xs font-medium">
        {t('receipt.recoveredBadge')}
      </span>
      {item.recovered === 'raw_line' && (
        <span>
          {needsCategory
            ? t('receipt.recoveredRawNeedsCategory')
            : t('receipt.recoveredRaw')}
        </span>
      )}
    </p>
  )
}

/** The text the read worked from, so the cook can check a line against it (Q28). */
function ReceiptText({ text }: { text: string }) {
  const [open, setOpen] = useState(false)
  const { t } = useT()
  return (
    <div className="mt-6">
      <button
        type="button"
        aria-expanded={open}
        aria-controls="receipt-text"
        onClick={() => setOpen((shown) => !shown)}
        className="min-h-touch text-sm text-ui-text-secondary underline dark:text-ui-dark-text-secondary"
      >
        {open ? t('receipt.text.hide') : t('receipt.text.show')}
      </button>
      {/* Always rendered, so aria-controls points at something; hidden while collapsed. */}
      <pre
        id="receipt-text"
        hidden={!open}
        className="mt-2 max-h-96 overflow-auto whitespace-pre rounded-ui border border-ui-border bg-gray-50 p-3 font-mono text-xs text-ui-text dark:border-ui-dark-border dark:bg-gray-900 dark:text-ui-dark-text"
      >
        {text}
      </pre>
    </div>
  )
}

function initialRow(item: ExtractedItem): ReviewRow {
  // generic_name is null when selection rejected its product (RV1/RV2): fall back to name
  const name = item.generic_name || item.name
  const category = item.suggested_category ?? ''
  return {
    index: item.index,
    // A line with nothing to go on starts skipped rather than silently creating a product
    include:
      Boolean(item.product_id || lineSuggestion(item)) ||
      (name.trim() !== '' && category !== ''),
    productName: undefined,
    name,
    category,
    // Not shown (V2, presence not amounts) and so not fixable here: a line read as nothing
    // still goes in as one, rather than blocking the whole receipt on a number nobody sees
    quantity: String(Number(item.quantity) > 0 ? item.quantity : 1),
    unit: item.unit,
  }
}

const mainClass = 'px-6 py-4'

function Frame({
  receiptId,
  children,
}: {
  receiptId?: string
  children: React.ReactNode
}) {
  const { t } = useT()
  return (
    <div>
      <header className="flex items-center justify-between border-b border-ui-border px-6 py-4 dark:border-ui-dark-border">
        <h1 className="text-xl font-semibold text-ui-text dark:text-ui-dark-text">
          {t('receipt.title')}
        </h1>
        <span className="flex items-center gap-4">
          {/* Everything the audit view shows (Q28) works whatever this screen made of the
              receipt, so the link does not wait on any particular status. */}
          {receiptId && (
            <Link
              href={`/receipts/${receiptId}`}
              className="text-sm text-ui-text-tertiary hover:underline dark:text-ui-dark-text-tertiary"
            >
              {t('receipt.auditLink')}
            </Link>
          )}
          <Link
            href="/receipts"
            className="text-sm text-ui-text-tertiary hover:underline dark:text-ui-dark-text-tertiary"
          >
            {t('receipt.backToReceipts')}
          </Link>
        </span>
      </header>
      <main className={mainClass}>{children}</main>
    </div>
  )
}

export default function ReceiptReviewPage({ params }: { params: { id: string } }) {
  const router = useRouter()
  const toast = useToast()
  const { t, language } = useT()
  const errorText = useErrorText()
  const queryClient = useQueryClient()
  const { data: receipt, isLoading, isError } = useReceipt(params.id)
  const { data: categories } = useCategories()
  const confirm = useConfirmReceipt()
  const reprocess = useReprocessReceipt()

  // Edits live here, keyed by line index; a row not touched yet uses the read values.
  const [edits, setEdits] = useState<Record<number, Partial<ReviewRow>>>({})

  // A re-analyse (Q38) answered for this line: it takes over, and its own edits are
  // dropped so the new generic name, category and product show through. Other rows'
  // `edits` are untouched - re-analysing one row must not reset the rest.
  const applyReanalysed = (updated: ExtractedItem) => {
    setEdits((current) => {
      if (!(updated.index in current)) return current
      const next = { ...current }
      delete next[updated.index]
      return next
    })
    if (receipt) {
      queryClient.setQueryData(
        receiptKeys.detail(receipt.id),
        replaceReceiptItem(receipt, updated)
      )
    }
  }
  // null until the cook taps Show/Hide: the fold starts open when it holds a recovered row.
  const [showHousehold, setShowHousehold] = useState<boolean | null>(null)
  // Whether the cook has ever opened the household fold on this receipt. Folding
  // is the model's guess; only a cook who has actually seen the lines can teach
  // anything from them (H08).
  const [householdSeen, setHouseholdSeen] = useState(false)
  // Items the read missed altogether, added by hand (Q27); keyed so one can be removed.
  const [missed, setMissed] = useState<MissedItem[]>([])
  const [nextMissedKey, setNextMissedKey] = useState(1)
  const [addingMissed, setAddingMissed] = useState(false)

  const sortedCategories = useMemo(
    () => [...(categories ?? [])].sort((a, b) => a.sort_order - b.sort_order),
    [categories]
  )

  const rows: { item: ExtractedItem; row: ReviewRow }[] = useMemo(() => {
    if (!receipt) return []
    return receipt.items.map((item) => {
      const base = initialRow(item)
      const change = edits[item.index] ?? {}
      const row = { ...base, ...change }
      // Choosing a category (or naming the line) includes it unless it was skipped on purpose
      if (change.include === undefined && !base.include && canInclude(item, row)) {
        row.include = true
      }
      return { item, row }
    })
  }, [receipt, edits])

  if (isLoading) {
    return (
      <Frame receiptId={params.id}>
        <div
          className="h-24 animate-pulse rounded-ui bg-gray-200 dark:bg-gray-700"
          aria-label={t('receipt.loading')}
        />
      </Frame>
    )
  }

  if (isError || !receipt) {
    return (
      <Frame receiptId={params.id}>
        <p role="alert" className="text-ui-text dark:text-ui-dark-text">
          {t('receipt.notFound')}
        </p>
      </Frame>
    )
  }

  const status = receipt.processing_status

  // "It usually takes about a minute" does not hold while the reader waits for a GPU (GQ2)
  if (status === 'queued' && receipt.gpu_wait) {
    return (
      <Frame receiptId={params.id}>
        <div className="flex flex-col items-start gap-2">
          <ReceiptStatusChip status={status} gpuWait={receipt.gpu_wait} />
          <GpuWaitLine wait={receipt.gpu_wait} />
        </div>
      </Frame>
    )
  }

  if (status === 'queued' || status === 'processing') {
    return (
      <Frame receiptId={params.id}>
        <p className="text-ui-text dark:text-ui-dark-text">{t('receipt.stillReading')}</p>
      </Frame>
    )
  }

  if (status === 'failed') {
    return (
      <Frame receiptId={params.id}>
        <p role="alert" className="mb-4 text-ui-text dark:text-ui-dark-text">
          {t('receipt.notRead')}
        </p>
        {receipt.error && (
          <p className="mb-4 text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
            {/* The reason is the server's English, and it changes nothing about what to do */}
            {language === 'en' ? receipt.error : t('receipt.failedHint')}
          </p>
        )}
        <Button
          size="lg"
          loading={reprocess.isPending}
          onClick={() =>
            reprocess.mutate(receipt.id, {
              onError: (error) => toast.error(errorText(error, t('receipt.reprocessError'))),
            })
          }
        >
          {t('receipt.readAgain')}
        </Button>
      </Frame>
    )
  }

  if (status === 'confirmed') {
    // Confirming used to drop the read method entirely, so the one screen you come back to
    // when stock looks wrong could not tell you whether the model had ever run (Q9).
    const method = readMethod(receipt, language)
    return (
      <Frame receiptId={params.id}>
        <p className="text-ui-text dark:text-ui-dark-text">
          {t('receipt.confirmedSummary', {
            store: storeName(receipt, language),
            date: receiptDate(receipt, language),
          })}
        </p>
        {method && (
          <p
            className={
              'mt-2 text-sm ' +
              (method.ok
                ? 'text-ui-text-secondary dark:text-ui-dark-text-secondary'
                : 'text-yellow-700 dark:text-yellow-400')
            }
          >
            {method.ok
              ? t('receipt.methodOk', { label: method.label })
              : t('receipt.methodNotOk', { label: method.label })}
          </p>
        )}
      </Frame>
    )
  }

  // Only 'completed' means there is something to review. Anything else — 'uploaded' from before
  // the queue existed (MVP-R3), or a status this build has never heard of — used to fall through
  // to the review form and render an empty list with an "Add 0 items" button. Say what is
  // actually going on and offer the one action that can move it along (H04).
  if (status !== 'completed') {
    return (
      <Frame receiptId={params.id}>
        <p role="alert" className="mb-4 text-ui-text dark:text-ui-dark-text">
          {status === 'uploaded'
            ? t('receipt.neverQueued')
            : t('receipt.unknownState', { status })}
        </p>
        <Button
          size="lg"
          loading={reprocess.isPending}
          onClick={() =>
            reprocess.mutate(receipt.id, {
              onError: (error) => toast.error(errorText(error, t('receipt.reprocessError'))),
            })
          }
        >
          {t('receipt.readItNow')}
        </Button>
      </Frame>
    )
  }

  // Household lines are folded away rather than scrolled past every week (Q1). Expanding
  // them puts them back as ordinary rows, so a misjudgement is one tap to fix.
  const household = rows.filter(({ item, row }) => item.non_food && !row.include)
  const visible = rows.filter((entry) => !household.includes(entry))
  const included = rows.filter(({ row }) => row.include)
  // The banner promises recovered lines are "below": a recovered line folded away as
  // household would break that, so the fold starts open until the cook says otherwise.
  const foldOpen = showHousehold ?? household.some(({ item }) => Boolean(item.recovered))
  const skipped = visible.length - included.length
  const toAdd = included.length + missed.length
  const purchaseDate = receipt.purchase_date ?? toISODate(new Date())

  const editRow = (index: number, changes: Partial<ReviewRow>) =>
    setEdits((current) => ({ ...current, [index]: { ...current[index], ...changes } }))

  // Uncertain first, then new products, then certain matches; stable by original index (RV2)
  const orderedRows = [...(foldOpen ? rows : visible)].sort(
    (a, b) => displayTier(a.item) - displayTier(b.item) || a.item.index - b.item.index
  )

  const submit = () => {
    const items: ConfirmedItemCreate[] = included.map(({ item, row }) => {
      // The cook's choice on the row wins over whatever the read proposed; detaching
      // (productId: null) sends a name and category instead, and confirm learns the
      // printed name against the product that results (H15).
      const productId = chosenProductId(item, row)
      const base = {
        index: item.index,
        line_id: item.line_id,
        quantity: Number(row.quantity),
        unit: row.unit,
        purchase_date: purchaseDate,
      }
      if (!productId) return { ...base, name: row.name.trim(), category: row.category }
      // Highlighted suggestion left alone: server stocks it without verifying on the first receipt (RV1/RV2)
      return isUntouchedSuggestion(item, row)
        ? { ...base, product_id: productId, untouched_suggestion: true }
        : { ...base, product_id: productId }
    })
    for (const { choice } of missed) items.push(confirmMissed(choice, purchaseDate))

    // Only teach from lines the cook has actually looked at. A misjudgement inside
    // a fold that was never opened would otherwise be remembered forever, hiding a
    // real food line from every future receipt (H08). A fold that is open now was seen.
    const nonFoodIndexes = householdSeen || foldOpen
      ? household.map(({ item }) => item.index)
      : []

    confirm.mutate(
      { id: receipt.id, data: { items, non_food_indexes: nonFoodIndexes } },
      {
        onSuccess: (result) => {
          const store = storeName(receipt, language)
          if (result.items_created === 0) {
            toast.success(t('receipt.toast.dismissed', { store }))
          } else {
            toast.success(
              t('receipt.toast.added', { count: result.items_created, store })
            )
          }
          router.push('/')
        },
        // Keep the review open so nothing edited is lost
        onError: (error) => toast.error(errorText(error, t('receipt.toast.addError'))),
      }
    )
  }

  return (
    <div>
      <header className="border-b border-ui-border px-6 py-4 dark:border-ui-dark-border">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-ui-text dark:text-ui-dark-text">
            {`${storeName(receipt, language)}, ${receiptDate(receipt, language)}`}
          </h1>
          <Link
            href="/receipts"
            className="text-sm text-ui-text-tertiary hover:underline dark:text-ui-dark-text-tertiary"
          >
            {t('receipt.backToReceipts')}
          </Link>
        </div>
        <p className="mt-1 text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
          {t('receipt.itemsRead', {
            count: receipt.items.length,
            matched: receipt.items_matched,
          })}
        </p>
        {/* A good read used to say nothing at all, so "no warning" and "nobody looked"
            were indistinguishable. Both now say which they were (Q9). */}
        {receipt.extraction_method === 'heuristic' ? (
          <p className="mt-2 text-sm text-yellow-700 dark:text-yellow-400">
            {t('receipt.readWithoutModel')}{' '}
            <button
              type="button"
              className="underline"
              onClick={() => reprocess.mutate(receipt.id)}
            >
              {t('receipt.readAgainWithModel')}
            </button>
          </p>
        ) : (
          readMethod(receipt, language) && (
            <p className="mt-1 text-sm text-ui-text-tertiary dark:text-ui-dark-text-tertiary">
              {readMethod(receipt, language)?.label}
            </p>
          )
        )}
      </header>

      <main className={`${mainClass} pb-32`}>
        <CompletenessBanner receipt={receipt} />
        <ul className="flex flex-col gap-3">
          {orderedRows.map(({ item, row }) => (
            <li key={item.index}>
              <RecoveredMarker item={item} row={row} />
              <ReceiptItemRow
                item={item}
                row={row}
                categories={sortedCategories}
                receiptId={receipt.id}
                dirty={Boolean(
                  edits[item.index] && Object.keys(edits[item.index]).length > 0
                )}
                onReanalysed={applyReanalysed}
                storeChain={receipt.store_chain}
                onChange={(changes) => editRow(item.index, changes)}
              />
            </li>
          ))}
        </ul>
        {missed.length > 0 && (
          <ul aria-label={t('receipt.handAdded.listLabel')} className="mt-3 flex flex-col gap-3">
            {missed.map(({ key, choice }) => {
              const name =
                choice.kind === 'existing'
                  ? displayName(choice.product.display_names, choice.product.canonical_name, language)
                  : choice.name
              const categoryId =
                choice.kind === 'existing' ? choice.product.category : choice.category
              const category = sortedCategories.find((c) => c.id === categoryId)
              return (
                <li
                  key={key}
                  className="flex items-center justify-between gap-3 rounded-ui border border-ui-border p-3 dark:border-ui-dark-border"
                >
                  <div className="min-w-0">
                    <p className="text-base font-medium text-ui-text dark:text-ui-dark-text">
                      {name}
                    </p>
                    <p className="text-sm text-ui-text-tertiary dark:text-ui-dark-text-tertiary">
                      {`${category ? categoryName(category, language) : categoryId} · ${t('receipt.handAdded.suffix')}`}
                    </p>
                  </div>
                  <Button
                    variant="ghost"
                    size="lg"
                    aria-label={t('receipt.handAdded.removeAriaLabel', { name })}
                    onClick={() =>
                      setMissed((current) => current.filter((other) => other.key !== key))
                    }
                  >
                    {t('receipt.handAdded.remove')}
                  </Button>
                </li>
              )
            })}
          </ul>
        )}
        <Button
          className="mt-3"
          variant="secondary"
          size="lg"
          onClick={() => setAddingMissed(true)}
        >
          {t('receipt.addMissed')}
        </Button>
        {addingMissed && (
          <AddItemSheet
            title={t('receipt.addMissed')}
            expiryFrom={purchaseDate}
            onAdd={(choice) => {
              setMissed((current) => [...current, { key: nextMissedKey, choice }])
              setNextMissedKey((key) => key + 1)
              setAddingMissed(false)
            }}
            onClose={() => setAddingMissed(false)}
          />
        )}
        {receipt.ocr_raw_text && <ReceiptText text={receipt.ocr_raw_text} />}
      </main>

      <footer className="fixed inset-x-0 bottom-0 flex items-center justify-between gap-4 border-t border-ui-border bg-white px-6 py-3 pb-[env(safe-area-inset-bottom)] dark:border-ui-dark-border dark:bg-ui-dark-bg">
        <div className="min-w-0 text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
          {/* Expiry is counted from the receipt's own date, not the day of adding - which is
              right, and which means a receipt from months ago silently adds a shelf of expired
              food. Keyed on the receipt date rather than per-item expiry: the client does not
              know a matched product's stored shelf life, only the model's guess for the line,
              so a per-item prediction would be wrong exactly when it mattered (Q10). */}
          {isStale(receipt) && (
            <p role="alert" className="text-yellow-700 dark:text-yellow-400">
              {t('receipt.staleWarning', { date: receiptDate(receipt, language) })}
            </p>
          )}
          <p>
            {skipped > 0
              ? t('receipt.skippedCount', { count: skipped })
              : t('receipt.nothingSkipped')}
          </p>
          {household.length > 0 && (
            <p className="truncate">
              {t('receipt.household', { count: household.length })}
              {household
                .map(({ item, row }) => row.name || item.generic_name || item.name)
                .join(', ')}
              {' · '}
              <button
                type="button"
                className="underline"
                onClick={() => {
                  setShowHousehold(!foldOpen)
                  setHouseholdSeen(true)
                }}
              >
                {foldOpen ? t('receipt.hide') : t('receipt.show')}
              </button>
            </p>
          )}
        </div>
        <Button
          size="lg"
          disabled={confirm.isPending}
          loading={confirm.isPending}
          onClick={submit}
        >
          {/* Confirming nothing is how an all-household receipt, a duplicate, or a
              read that found no lines gets finished. Without it the receipt stays
              `completed` and the home banner counts it as waiting forever (H08). */}
          {toAdd === 0
            ? t('receipt.dismiss')
            : t('receipt.addCount', { count: toAdd })}
        </Button>
      </footer>
    </div>
  )
}

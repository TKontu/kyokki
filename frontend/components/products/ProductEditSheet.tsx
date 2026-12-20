'use client'

/**
 * ProductEditSheet
 * Correct what the catalog believes about a product.
 *
 * A product's shelf life, piece weight and unit are learned from the first receipt
 * that created it, and until H18 none of them could be fixed afterwards. That made a
 * wrong first guess permanent: mince guessed at 5 days marks every future pack
 * expired on day six, and produce with the wrong piece weight counts wrong for ever.
 *
 * `unit_type` is derived server-side from `default_unit`, so it is never sent.
 *
 * H52 adds what the operator asked for on 2026-09-24: the category (a placeholder shelf
 * life follows it server-side), a frozen life of the product's own with the category's
 * as the fallback, and the names that make receipt lines land here.
 *
 * Q18-G2 adds the product's generated icon (ComfyUI, replacing the rejected SVG drawer): a
 * small image for a food product with no exact emoji, or the category emoji otherwise.
 * **Regenerate** queues a new render with a fresh seed, optionally with the cook's words
 * ("oval rye pastry with rice filling"), and **Use category emoji** drops the image. Neither
 * waits for Save: they act on the icon at once, and the image lands minutes later. When
 * generation is not configured on this server (`generation_enabled` false), a plain note
 * replaces the Regenerate button and its hint field. The image loads only as an <img>.
 *
 * The Q18 build adds the exact Apple emoji, ahead of the generated image in the same preview
 * (lib/productIcon.ts has the one precedence rule). A `proposed` emoji shows **Confirm** and
 * **Reject**; otherwise the picker below is limited to `GET /products/emoji/reference`, plus
 * "No emoji". None of it waits for Save either.
 *
 * Post-MVP frontier item 13 adds an editable Finnish name - a new product gets one proposed
 * in the background, marked "Proposed" until the cook edits it (`display_name_sources` says
 * whose word it is) - and, folded into this round because A1's auto-shopping sits right below
 * it, an editable Minimum stock (`min_stock_quantity`, already in the API; this sheet had no
 * field for it before).
 *
 * Icon curation (operator ask 2026-10-03) adds **Keep as canonical** - a develop-build-only
 * toggle (`ICON_CURATION_ENABLED`, `useIconLibraryStatus`) shown on an icon that is a ready,
 * actually-generated image with no emoji win, for the operator to later submit to the repo's
 * icon library (`docs/icon_library/README.md`). Folded in: **Regenerate** and its hint field
 * are now hidden whenever an exact or cook emoji wins the tile - asking for one used to reach
 * the API and fail with 409, since that image could never show; a short line explains why
 * instead.
 *
 * CL8 L1 (operator ruling, 2026-10-07): a rename asks before it saves whether the old name stays
 * as another name for the product (**Keep**, the default, `keep_old_name: true`) or is
 * forgotten so it no longer finds this product (**Forget it**). Other edits save as before.
 */

import { memo, useCallback, useEffect, useRef, useState } from 'react'

import BottomSheet from '@/components/ui/BottomSheet'
import Button from '@/components/ui/Button'
import { ChoiceGroup } from '@/components/ui/ChoiceGroup'
import {
  fieldHintClass,
  fieldInputClass,
  fieldLabelClass,
} from '@/components/ui/formStyles'
import { ProductNamesList } from '@/components/products/ProductNamesList'
import { SplitSheet } from '@/components/products/SplitSheet'
import { useCategories } from '@/hooks/useCategories'
import {
  useIconLibraryStatus,
  useMarkIcon,
  useUnmarkIcon,
} from '@/hooks/useIconLibrary'
import { useProductSources } from '@/hooks/useProductSplit'
import { useToast } from '@/hooks/useToast'
import {
  useClearProductIcon,
  useConfirmProductEmoji,
  useEmojiReference,
  useProduct,
  useRedrawProductIcon,
  useRejectProductEmoji,
  useSetProductEmoji,
  useUpdateProduct,
} from '@/hooks/useProducts'
import { iconUrl } from '@/lib/api/products'
import { useErrorText } from '@/lib/errorText'
import { categoryName, displayName } from '@/lib/displayName'
import { formatDate, useT } from '@/lib/i18n'
import { useLanguage } from '@/lib/language'
import { resolveProductIcon } from '@/lib/productIcon'
import { storeName } from '@/lib/receipts'
import type { Unit } from '@/types/inventory'
import { useFieldEdit } from '@/hooks/useFieldEdit'
import { FieldMoved } from '@/components/ui/FieldMoved'
import type {
  EmojiMatch,
  EmojiReferenceEntry,
  ProductMaster,
  ProductMasterUpdate,
  ProductSource,
} from '@/types/product'

/** An empty input is how "not known" is written in this sheet. */
function blankIfNull(value: number | null): string {
  return value == null ? '' : String(value)
}

const UNITS: Unit[] = ['pcs', 'g', 'dl', 'tsp', 'tbsp']

interface EmojiGridProps {
  entries: EmojiReferenceEntry[]
  emoji: string | null
  emojiMatch: EmojiMatch | null
  disabled: boolean
  noneLabel: string
  /** The reference list's names are English only: without them the emoji speaks for itself. */
  named: boolean
  onPick: (chosen: string | null) => void
}

/**
 * The emoji picker's buttons (166 of them). Memoized so typing in a field of this sheet does
 * not re-render every one of them on each keystroke - on the iPad that was the bulk of this
 * sheet's per-keystroke work (operator, 2026-10-07: "the UI responsiveness in product edit
 * view is horrible"). Re-renders only when the choice, the list or the busy state changes.
 */
const EmojiGrid = memo(function EmojiGrid({
  entries,
  emoji,
  emojiMatch,
  disabled,
  noneLabel,
  named,
  onPick,
}: EmojiGridProps) {
  return (
    <div className="flex flex-wrap gap-1">
      <button
        type="button"
        title={noneLabel}
        aria-label={noneLabel}
        aria-pressed={emojiMatch === 'cleared'}
        disabled={disabled}
        onClick={() => onPick(null)}
        className={`flex h-9 w-9 items-center justify-center rounded-ui border text-base ${
          emojiMatch === 'cleared'
            ? 'border-ui-text bg-ui-text text-white dark:border-ui-dark-text dark:bg-ui-dark-text dark:text-ui-dark-bg'
            : 'border-ui-border text-ui-text dark:border-ui-dark-border dark:text-ui-dark-text'
        }`}
      >
        ∅
      </button>
      {entries.map((entry) => {
        // The picker's own selection mark: a table-set exact match or the cook's own pick
        // both show as "this one is chosen" - only a pending proposal does not, since it is
        // not shown anywhere until confirmed.
        const selected =
          emoji === entry.emoji && (emojiMatch === 'exact' || emojiMatch === 'cook')
        return (
          <button
            key={entry.emoji}
            type="button"
            title={named ? entry.name : undefined}
            aria-label={named ? entry.name : undefined}
            aria-pressed={selected}
            disabled={disabled}
            onClick={() => onPick(entry.emoji)}
            className={`flex h-9 w-9 items-center justify-center rounded-ui border text-xl ${
              selected
                ? 'border-ui-text bg-ui-text dark:border-ui-dark-text dark:bg-ui-dark-text'
                : 'border-ui-border dark:border-ui-dark-border'
            }`}
          >
            {entry.emoji}
          </button>
        )
      })}
    </div>
  )
})

/** Stable empty list, so a missing reference does not defeat the grid's memo. */
const NO_EMOJI: EmojiReferenceEntry[] = []

export interface ProductEditSheetProps {
  product: ProductMaster
  onClose: () => void
  onSaved?: (product: ProductMaster) => void
}

/** Empty means "no value"; anything else must be a positive number. */
function positiveOrNull(raw: string): number | null | undefined {
  const tidy = raw.trim()
  if (tidy === '') return null
  const value = Number(tidy)
  return Number.isFinite(value) && value > 0 ? value : undefined
}

/** Like `positiveOrNull`, but zero counts - the minimum stock threshold that turns auto
 * shopping off is zero, not "no value" (A1's sibling lane). */
function nonNegativeOrNull(raw: string): number | null | undefined {
  const tidy = raw.trim()
  if (tidy === '') return null
  const value = Number(tidy)
  return Number.isFinite(value) && value >= 0 ? value : undefined
}

export function ProductEditSheet({
  product,
  onClose,
  onSaved,
}: ProductEditSheetProps) {
  const toast = useToast()
  const [language] = useLanguage()
  const { t } = useT()
  const errorText = useErrorText()
  // A unit the catalogue does not know (none today) shows as served, not as its key.
  const unitLabel = (value: string) => {
    const key = `productSheet.units.${value}`
    const label = t(key)
    return label === key ? value : label
  }
  const save = useUpdateProduct()
  const categories = useCategories()
  const redraw = useRedrawProductIcon()
  const clearIcon = useClearProductIcon()
  const emojiReference = useEmojiReference()
  const setEmoji = useSetProductEmoji()
  const confirmEmoji = useConfirmProductEmoji()
  const rejectEmoji = useRejectProductEmoji()
  const curationStatus = useIconLibraryStatus()
  const markIcon = useMarkIcon()
  const unmarkIcon = useUnmarkIcon()
  const [hint, setHint] = useState('')
  // CL8 L3: where the items came from, and the group the cook is moving off (if any)
  const sources = useProductSources(product.id)
  const [moving, setMoving] = useState<ProductSource | null>(null)
  // Save was tapped on a rename: the footer asks whether the old name stays (CL8 L1)
  const [askKeepName, setAskKeepName] = useState(false)
  // What the last icon or emoji action answered, until the product itself catches up (both
  // act at once, outside Save, so this sheet's own prop is briefly behind the server).
  const [liveAnswer, setLiveAnswer] = useState<ProductMaster | null>(null)
  const [brokenIcon, setBrokenIcon] = useState<number | null>(null)
  // Polls while the icon is pending (Q18-G2, F4 review), so "Generating..." clears on its
  // own once the render lands - otherwise nothing tells this open sheet it has.
  const polled = useProduct(product.id)
  // `product` (the prop) is the baseline; an instant action's own answer (`liveAnswer`) or
  // the poll replace it once they are at least as fresh - an action that does not happen to
  // bump `updated_at` must still win over the prop it was answering (the original reason
  // for `>=`, before the poll existed), and the poll winning a tie with an *already-applied*
  // `liveAnswer` is harmless: at that point they describe the same server state.
  const liveProduct = [liveAnswer, polled.data].reduce<ProductMaster>(
    (freshest, candidate) =>
      candidate != null &&
      Date.parse(candidate.updated_at) >= Date.parse(freshest.updated_at)
        ? candidate
        : freshest,
    product
  )
  const iconVersion = liveProduct.icon_version ?? null
  const iconStatus = liveProduct.icon_status ?? null
  const generationEnabled = liveProduct.generation_enabled ?? false
  const emoji = liveProduct.emoji ?? null
  const emojiMatch = liveProduct.emoji_match ?? null
  // An exact or cook emoji already wins the tile (lib/productIcon.ts's own precedence):
  // Regenerate could never show its result, so the sheet must not offer it (the bug this
  // round folds in - it used to, and asking for one failed with 409).
  const emojiWins = emojiMatch === 'exact' || emojiMatch === 'cook'
  // Icon curation (operator ask 2026-10-03): "Keep as canonical" is offered only on a
  // develop build (curationEnabled) for an icon that is actually a ready, generated image
  // (icon_seed set - a library icon never qualifies, it is already in the library) with no
  // emoji win - the same markability the API itself enforces.
  const curationEnabled = curationStatus.data?.curation_enabled ?? false
  const iconSeed = liveProduct.icon_seed ?? null
  const markable =
    curationEnabled && iconStatus === 'ready' && iconSeed != null && !emojiWins
  const marked = liveProduct.icon_canonical_at != null

  // Each field follows the product until the cook touches it, and says so if what they are
  // editing moves underneath them (H25) - two cooks on two screens is the case this is for.
  // They follow `liveProduct`, not the prop: the prop is whatever copy the opener held (the
  // catalog hands over its list row, which can be minutes old), while this sheet's own read
  // of the product is current. Following the prop is how a saved edit came back looking
  // unsaved until a reload (operator, 2026-10-07). A background proposal (Post-MVP frontier
  // item 13) lands the same way, as the icon and the emoji do.
  const nameField = useFieldEdit(liveProduct.canonical_name)
  const shelfLifeField = useFieldEdit(String(liveProduct.default_shelf_life_days))
  const openedField = useFieldEdit(blankIfNull(liveProduct.opened_shelf_life_days))
  const pieceField = useFieldEdit(blankIfNull(liveProduct.avg_piece_grams))
  const packField = useFieldEdit(blankIfNull(liveProduct.pack_grams))
  const unitField = useFieldEdit(liveProduct.default_unit)
  const categoryField = useFieldEdit(liveProduct.category)
  const frozenField = useFieldEdit(blankIfNull(liveProduct.frozen_shelf_life_days))
  const displayNameField = useFieldEdit(liveProduct.display_names?.fi ?? '')
  const minStockField = useFieldEdit(blankIfNull(liveProduct.min_stock_quantity))
  const name = nameField.value
  const shelfLife = shelfLifeField.value
  const openedShelfLife = openedField.value
  const pieceGrams = pieceField.value
  const packGrams = packField.value
  const unit = unitField.value as Unit
  const category = categoryField.value
  const frozenShelfLife = frozenField.value
  const displayNameFi = displayNameField.value
  const minStock = minStockField.value

  const shelfLifeValue = positiveOrNull(shelfLife)
  const openedValue = positiveOrNull(openedShelfLife)
  const pieceValue = positiveOrNull(pieceGrams)
  const packValue = positiveOrNull(packGrams)
  const frozenValue = positiveOrNull(frozenShelfLife)
  const minStockValue = nonNegativeOrNull(minStock)

  // Shelf life is the one field that may not be blank: every expiry date comes from it.
  const valid =
    name.trim() !== '' &&
    typeof shelfLifeValue === 'number' &&
    openedValue !== undefined &&
    pieceValue !== undefined &&
    packValue !== undefined &&
    frozenValue !== undefined &&
    minStockValue !== undefined

  // Send only what changed, so two cooks editing different fields do not fight - and only
  // what *this* cook changed, so a field that moved underneath is left where the server has it.
  const changes: ProductMasterUpdate = {}
  if (nameField.changed && name.trim() !== liveProduct.canonical_name) {
    changes.canonical_name = name.trim()
  }
  if (shelfLifeField.changed && valid) {
    changes.default_shelf_life_days = shelfLifeValue as number
  }
  if (openedField.changed) changes.opened_shelf_life_days = openedValue ?? null
  if (pieceField.changed) changes.avg_piece_grams = pieceValue ?? null
  if (packField.changed) changes.pack_grams = packValue ?? null
  if (unitField.changed) changes.default_unit = unit
  if (categoryField.changed && category !== liveProduct.category) changes.category = category
  if (frozenField.changed) changes.frozen_shelf_life_days = frozenValue ?? null
  // Blank means "nothing typed yet" (Post-MVP frontier item 13 has no "clear" affordance,
  // unlike the emoji's `cleared` state) - only a non-empty edit is sent.
  if (displayNameField.changed && displayNameFi.trim() !== '') {
    changes.display_names = { fi: displayNameFi.trim() }
  }
  if (minStockField.changed) changes.min_stock_quantity = minStockValue ?? null

  const dirty = Object.keys(changes).length > 0

  const sortedCategories = [...(categories.data ?? [])].sort(
    (a, b) => a.sort_order - b.sort_order
  )
  const categoryFrozen = sortedCategories.find((c) => c.id === category)
    ?.frozen_shelf_life_days
  const categoryEmoji = sortedCategories.find((c) => c.id === liveProduct.category)?.icon ?? ''

  const actionError = (error: unknown, fallback: string) => toast.error(errorText(error, fallback))
  const regenerateIcon = () => {
    redraw.mutate(
      { id: product.id, hint },
      {
        onSuccess: (updated) => {
          setLiveAnswer(updated)
          setHint('')
        },
        onError: (error) => actionError(error, t('productSheet.icon.regenerateError')),
      }
    )
  }
  const useCategoryIcon = () => {
    clearIcon.mutate(product.id, {
      onSuccess: (updated) => setLiveAnswer(updated),
      onError: (error) => actionError(error, t('productSheet.icon.clearError')),
    })
  }
  // The mark/unmark routes answer a mark entry, not the full product (unlike every other
  // icon action here) - merged onto liveProduct, with a fresh `updated_at` so it wins the
  // freshest-of-three reduce above over whatever the prop or an earlier poll last had.
  const toggleCanonical = () => {
    const mutation = marked ? unmarkIcon : markIcon
    mutation.mutate(product.id, {
      onSuccess: (entry) =>
        setLiveAnswer({
          ...liveProduct,
          icon_canonical_at: entry.marked_at,
          updated_at: new Date().toISOString(),
        }),
      onError: (error) => actionError(error, t('productSheet.icon.canonicalError')),
    })
  }
  const busyGenerating = redraw.isPending || iconStatus === 'pending'
  const iconNote = !generationEnabled
    ? t('productSheet.icon.notConfigured')
    : iconStatus === 'pending'
      ? t('productSheet.icon.pending')
      : iconStatus === 'failed'
        ? t('productSheet.icon.failed')
        : iconStatus === 'cleared'
          ? t('productSheet.icon.cleared')
          : iconStatus === null
            ? t('productSheet.icon.notGenerated')
            : null

  const pickEmoji = (chosen: string | null) => {
    setEmoji.mutate(
      { id: product.id, emoji: chosen },
      {
        onSuccess: (updated) => setLiveAnswer(updated),
        onError: (error) => actionError(error, t('productSheet.emoji.pickError')),
      }
    )
  }
  // One identity for the life of the sheet, calling the latest `pickEmoji`, so the memoized
  // grid is not re-rendered just because this component was.
  const pickEmojiRef = useRef(pickEmoji)
  useEffect(() => {
    pickEmojiRef.current = pickEmoji
  })
  const onPickEmoji = useCallback((chosen: string | null) => pickEmojiRef.current(chosen), [])
  const onConfirmEmoji = () => {
    confirmEmoji.mutate(product.id, {
      onSuccess: (updated) => setLiveAnswer(updated),
      onError: (error) => actionError(error, t('productSheet.emoji.confirmError')),
    })
  }
  const onRejectEmoji = () => {
    rejectEmoji.mutate(product.id, {
      onSuccess: (updated) => setLiveAnswer(updated),
      onError: (error) => actionError(error, t('productSheet.emoji.rejectError')),
    })
  }
  const emojiNote =
    emojiMatch === 'proposed'
      ? t('productSheet.emoji.proposed')
      : emojiMatch === 'cook'
        ? t('productSheet.emoji.cook')
        : emojiMatch === 'exact'
          ? t('productSheet.emoji.exact')
          : null

  const renaming = changes.canonical_name !== undefined
  const askingKeepName = askKeepName && renaming

  const submit = (keepOldName?: boolean) => {
    const data: ProductMasterUpdate =
      keepOldName === undefined ? changes : { ...changes, keep_old_name: keepOldName }
    save.mutate(
      { id: product.id, data },
      {
        onSuccess: (updated) => {
          toast.success(
            t('productSheet.saved', {
              name: displayName(updated.display_names, updated.canonical_name, language),
            })
          )
          onSaved?.(updated)
          onClose()
        },
        onError: (error) => {
          setAskKeepName(false)
          actionError(error, t('productSheet.saveError'))
        },
      }
    )
  }

  const productName = displayName(
    liveProduct.display_names,
    liveProduct.canonical_name,
    language
  )

  if (moving) {
    return (
      <SplitSheet
        productId={product.id}
        productName={productName}
        productCategory={liveProduct.category}
        itemIds={moving.item_ids}
        sourceGroup={moving}
        onClose={() => setMoving(null)}
      />
    )
  }

  const sourceGroups = sources.data?.sources ?? []

  return (
    <BottomSheet
      open
      onClose={onClose}
      title={t('productSheet.title', { name: productName })}
      footer={
        askingKeepName ? (
          <div>
            <p className="mb-2 text-sm text-ui-text dark:text-ui-dark-text">
              {t('productSheet.keepOldName.question', { name: liveProduct.canonical_name })}
            </p>
            <div className="flex gap-2">
              <Button
                variant="secondary"
                fullWidth
                disabled={save.isPending}
                onClick={() => submit(false)}
              >
                {t('productSheet.keepOldName.forget')}
              </Button>
              <Button
                data-primary
                fullWidth
                disabled={!valid || save.isPending}
                loading={save.isPending}
                onClick={() => submit(true)}
              >
                {t('productSheet.keepOldName.keep')}
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex gap-2">
            <Button variant="secondary" fullWidth onClick={onClose}>
              {t('common.cancel')}
            </Button>
            <Button
              data-primary
              fullWidth
              disabled={!dirty || !valid || save.isPending}
              loading={save.isPending}
              onClick={() => (renaming ? setAskKeepName(true) : submit())}
            >
              {t('common.save')}
            </Button>
          </div>
        )
      }
    >
      <fieldset className="mb-4">
        <legend className={fieldLabelClass}>{t('productSheet.icon.legend')}</legend>
        <div className="mt-1 flex items-center gap-3">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-ui border border-ui-border dark:border-ui-dark-border">
            {(() => {
              const preview = resolveProductIcon({
                emoji,
                emojiMatch,
                iconVersion: iconVersion !== brokenIcon ? iconVersion : null,
                categoryIcon: categoryEmoji,
              })
              return preview.kind === 'generated' ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={iconUrl(product.id, preview.version)}
                  alt=""
                  aria-hidden="true"
                  width={40}
                  height={40}
                  className="h-10 w-10"
                  onError={() => setBrokenIcon(preview.version)}
                />
              ) : (
                <span aria-hidden="true" className="text-3xl leading-none">
                  {preview.kind === 'none' ? '' : preview.value}
                </span>
              )
            })()}
          </div>
          {iconNote && <p className={fieldHintClass}>{iconNote}</p>}
        </div>
        {generationEnabled && !emojiWins && (
          <>
            <label htmlFor="product-icon-hint" className={`${fieldLabelClass} mt-2`}>
              {t('productSheet.icon.hintLabel')}
            </label>
            <input
              id="product-icon-hint"
              type="text"
              maxLength={200}
              placeholder={t('productSheet.icon.hintPlaceholder')}
              value={hint}
              onChange={(event) => setHint(event.target.value)}
              className={`${fieldInputClass} mt-1`}
            />
          </>
        )}
        {generationEnabled && emojiWins && (
          <p className={`${fieldHintClass} mt-2`}>
            {t('productSheet.icon.emojiWins')}
          </p>
        )}
        <div className="mt-2 flex gap-2">
          {generationEnabled && !emojiWins && (
            <Button
              variant="secondary"
              size="sm"
              loading={busyGenerating}
              onClick={regenerateIcon}
            >
              {t('productSheet.icon.regenerate')}
            </Button>
          )}
          {iconStatus !== 'cleared' && (
            <Button
              variant="ghost"
              size="sm"
              loading={clearIcon.isPending}
              onClick={useCategoryIcon}
            >
              {t('productSheet.icon.useCategoryEmoji')}
            </Button>
          )}
        </div>
        {markable && (
          <div className="mt-2">
            <Button
              variant={marked ? 'primary' : 'secondary'}
              size="sm"
              aria-pressed={marked}
              loading={markIcon.isPending || unmarkIcon.isPending}
              onClick={toggleCanonical}
            >
              {marked ? t('productSheet.icon.canonical') : t('productSheet.icon.keepCanonical')}
            </Button>
          </div>
        )}
      </fieldset>

      <fieldset className="mb-4">
        <legend className={fieldLabelClass}>{t('productSheet.emoji.legend')}</legend>
        {emojiMatch === 'proposed' && (
          <div className="mt-1 flex items-center gap-3">
            <span aria-hidden="true" className="text-3xl leading-none">
              {emoji}
            </span>
            <p className={fieldHintClass}>{emojiNote}</p>
            <Button
              size="sm"
              loading={confirmEmoji.isPending}
              onClick={onConfirmEmoji}
            >
              {t('productSheet.emoji.confirm')}
            </Button>
            <Button
              variant="ghost"
              size="sm"
              loading={rejectEmoji.isPending}
              onClick={onRejectEmoji}
            >
              {t('productSheet.emoji.reject')}
            </Button>
          </div>
        )}
        {emojiMatch !== 'proposed' && emojiNote && (
          <p className={`${fieldHintClass} mt-1`}>{emojiNote}</p>
        )}
        <div
          role="group"
          aria-label={t('productSheet.emoji.pickLabel')}
          className="mt-2 max-h-40 overflow-y-auto rounded-ui border border-ui-border p-2 dark:border-ui-dark-border"
        >
          <EmojiGrid
            entries={emojiReference.data ?? NO_EMOJI}
            emoji={emoji}
            emojiMatch={emojiMatch}
            disabled={setEmoji.isPending}
            noneLabel={t('productSheet.emoji.none')}
            named={language === 'en'}
            onPick={onPickEmoji}
          />
        </div>
      </fieldset>

      <label htmlFor="product-name" className={fieldLabelClass}>
        {t('productSheet.fields.name')}
      </label>
      <input
        id="product-name"
        type="text"
        aria-label={t('productSheet.fields.name')}
        value={name}
        onChange={(event) => nameField.set(event.target.value)}
        className={`${fieldInputClass} mt-1`}
      />
      <FieldMoved label={t('productSheet.fields.name')} field={nameField} />

      <label htmlFor="product-display-name-fi" className={`${fieldLabelClass} mt-4`}>
        {t('productSheet.fields.finnishName')}
      </label>
      <input
        id="product-display-name-fi"
        type="text"
        aria-label={t('productSheet.fields.finnishName')}
        placeholder={t('productSheet.fields.finnishPlaceholder')}
        value={displayNameFi}
        onChange={(event) => displayNameField.set(event.target.value)}
        className={`${fieldInputClass} mt-1`}
      />
      <p className={fieldHintClass}>
        {liveProduct.display_name_sources?.fi === 'model'
          ? t('productSheet.fields.finnishProposed')
          : liveProduct.display_names?.fi
            ? t('productSheet.fields.finnishOwn')
            : t('productSheet.fields.finnishBlank')}
      </p>
      <FieldMoved label={t('productSheet.fields.finnishName')} field={displayNameField} />

      <div className="mt-4 flex flex-wrap gap-4">
        <div className="w-32">
          <label htmlFor="product-shelf-life" className={fieldLabelClass}>
            {t('productSheet.fields.keepsFor')}
          </label>
          <input
            id="product-shelf-life"
            type="number"
            inputMode="numeric"
            min="1"
            aria-label={t('productSheet.fields.keepsFor')}
            value={shelfLife}
            onChange={(event) => shelfLifeField.set(event.target.value)}
            className={`${fieldInputClass} mt-1`}
          />
          <p className={fieldHintClass}>
            {liveProduct.shelf_life_source === 'category'
              ? t('productSheet.fields.keepsForHintCategory')
              : t('productSheet.fields.keepsForHint')}
          </p>
          <FieldMoved label={t('productSheet.fields.keepsFor')} field={shelfLifeField} />
        </div>

        <div className="w-32">
          <label htmlFor="product-opened-shelf-life" className={fieldLabelClass}>
            {t('productSheet.fields.opened')}
          </label>
          <input
            id="product-opened-shelf-life"
            type="number"
            inputMode="numeric"
            min="1"
            aria-label={t('productSheet.fields.opened')}
            value={openedShelfLife}
            onChange={(event) => openedField.set(event.target.value)}
            className={`${fieldInputClass} mt-1`}
          />
          <p className={fieldHintClass}>{t('productSheet.fields.openedHint')}</p>
          <FieldMoved label={t('productSheet.fields.opened')} field={openedField} />
        </div>

        <div className="w-32">
          <label htmlFor="product-frozen-shelf-life" className={fieldLabelClass}>
            {t('productSheet.fields.frozen')}
          </label>
          <input
            id="product-frozen-shelf-life"
            type="number"
            inputMode="numeric"
            min="1"
            aria-label={t('productSheet.fields.frozen')}
            placeholder={categoryFrozen == null ? '' : String(categoryFrozen)}
            value={frozenShelfLife}
            onChange={(event) => frozenField.set(event.target.value)}
            className={`${fieldInputClass} mt-1`}
          />
          <p className={fieldHintClass}>{t('productSheet.fields.frozenHint')}</p>
          <FieldMoved label={t('productSheet.fields.frozen')} field={frozenField} />
        </div>

        <div className="w-32">
          <label htmlFor="product-piece-grams" className={fieldLabelClass}>
            {t('productSheet.fields.piece')}
          </label>
          <input
            id="product-piece-grams"
            type="number"
            inputMode="decimal"
            min="0"
            step="any"
            aria-label={t('productSheet.fields.piece')}
            value={pieceGrams}
            onChange={(event) => pieceField.set(event.target.value)}
            className={`${fieldInputClass} mt-1`}
          />
          <p className={fieldHintClass}>{t('productSheet.fields.gramsHint')}</p>
        </div>

        <div className="w-32">
          <label htmlFor="product-pack-grams" className={fieldLabelClass}>
            {t('productSheet.fields.pack')}
          </label>
          <input
            id="product-pack-grams"
            type="number"
            inputMode="decimal"
            min="0"
            step="any"
            aria-label={t('productSheet.fields.pack')}
            value={packGrams}
            onChange={(event) => packField.set(event.target.value)}
            className={`${fieldInputClass} mt-1`}
          />
          <p className={fieldHintClass}>{t('productSheet.fields.gramsHint')}</p>
        </div>

        <div className="w-32">
          <label htmlFor="product-min-stock" className={fieldLabelClass}>
            {t('productSheet.fields.minStock')}
          </label>
          <input
            id="product-min-stock"
            type="number"
            inputMode="decimal"
            min="0"
            step="any"
            aria-label={t('productSheet.fields.minStock')}
            value={minStock}
            onChange={(event) => minStockField.set(event.target.value)}
            className={`${fieldInputClass} mt-1`}
          />
          <p className={fieldHintClass}>
            {t('productSheet.fields.minStockHint', {
              unit: unitLabel(liveProduct.default_unit),
            })}
          </p>
          <FieldMoved label={t('productSheet.fields.minStock')} field={minStockField} />
        </div>
      </div>

      <div className="mt-4">
        <ChoiceGroup
          label={t('productSheet.fields.unit')}
          name="product-unit"
          className="grid-cols-5"
          value={unit}
          options={UNITS.map((value) => ({ value, label: unitLabel(value) }))}
          onChange={unitField.set}
        />
      </div>

      {sortedCategories.length > 0 && (
        <div className="mt-4">
          <ChoiceGroup
            label={t('common.category')}
            name="product-category"
            className="grid-cols-2 sm:grid-cols-3"
            value={category}
            options={sortedCategories.map((c) => ({
              value: c.id,
              label: `${c.icon ?? ''} ${categoryName(c, language)}`.trim(),
            }))}
            onChange={categoryField.set}
          />
          <FieldMoved label={t('common.category')} field={categoryField} />
        </div>
      )}

      <ProductNamesList productId={product.id} />

      {/* CL8 L3: one product, several sources - a wrong join shows up here as a group that is
          really something else, and Move these… takes it off. One group: nothing to split. */}
      {sourceGroups.length > 1 && (
        <section aria-labelledby="product-sources-heading" className="mt-6">
          <h3 id="product-sources-heading" className={fieldLabelClass}>
            {t('split.sources.heading')}
          </h3>
          <p className={fieldHintClass}>{t('split.sources.hint')}</p>
          <ul className="mt-2 divide-y divide-ui-border dark:divide-ui-dark-border">
            {sourceGroups.map((group) => {
              const label = group.label || t('split.sources.manual')
              const dates =
                group.first_seen && group.last_seen
                  ? t('split.sources.dates', {
                      first: formatDate(group.first_seen, language),
                      last: formatDate(group.last_seen, language),
                    })
                  : null
              return (
                <li key={group.key} className="flex items-center gap-2 py-1.5">
                  <span className="flex flex-1 flex-col">
                    <span>
                      <span className={group.label ? 'font-mono text-sm' : ''}>{label}</span>
                      {group.store_chain && (
                        <span className={`ml-2 ${fieldHintClass} inline`}>
                          {storeName({ store_chain: group.store_chain }, language)}
                        </span>
                      )}
                    </span>
                    <span className={fieldHintClass}>
                      {t('split.sources.counts', {
                        active: group.active_count,
                        total: group.total_count,
                      })}
                      {dates ? ` · ${dates}` : ''}
                    </span>
                  </span>
                  {group.item_ids.length > 0 && (
                    <Button
                      variant="secondary"
                      size="md"
                      aria-label={t('split.sources.moveTheseLabel', { label })}
                      onClick={() => setMoving(group)}
                    >
                      {t('split.sources.moveThese')}
                    </Button>
                  )}
                </li>
              )
            })}
          </ul>
        </section>
      )}
    </BottomSheet>
  )
}

export default ProductEditSheet

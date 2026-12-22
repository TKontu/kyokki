'use client'

/**
 * CookRecipeSheet (RC7c)
 * Runs a `dry_run: true` cook preview (RC4) showing planned FEFO deductions and any
 * shortages (distinguishing required vs optional). When required shortages exist, offers an
 * explicit "Cook anyway (partial)" toggle (`allow_partial: true`) instead of failing with 409.
 * Confirming sends `dry_run: false` with a per-confirmation `Idempotency-Key`, closes the
 * sheet, and surfaces a toast with an Undo action backed by general undo (`useUndo`).
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Badge from '@/components/ui/Badge'
import BottomSheet from '@/components/ui/BottomSheet'
import Button from '@/components/ui/Button'
import { useCookRecipe } from '@/hooks/useRecipes'
import { useToast } from '@/hooks/useToast'
import { useUndo } from '@/hooks/useUndo'
import { newIdempotencyKey } from '@/lib/api/shopping'
import { useErrorText } from '@/lib/errorText'
import { formatDate, formatNumber, unitLabel, useT } from '@/lib/i18n'
import type {
  CookShortageReason,
  RecipeAvailability,
  RecipeCookRequest,
  RecipeCookResponse,
  RecipeCookSwapIn,
} from '@/types/recipe'

export interface CookRecipeSheetProps {
  open: boolean
  onClose: () => void
  recipeId: string
  recipeName: string
  servings: number
  availability?: RecipeAvailability
  expiryByIngredientId?: Map<string, string | null>
}

interface EligibleSwap {
  recipe_ingredient_id: string
  ingredient_name: string
  product_id: string
  product_name: string
  product_name_fi: string | null
  ratio: number
  earliest_expiry_date: string | null
}

function shortageReasonKey(reason: CookShortageReason): string {
  switch (reason) {
    case 'missing':
      return 'recipes.cookSheet.reasonMissing'
    case 'partial':
      return 'recipes.cookSheet.reasonPartial'
    case 'unlinked':
      return 'recipes.cookSheet.reasonUnlinked'
    case 'unit_mismatch':
      return 'recipes.cookSheet.reasonUnitMismatch'
  }
}

interface CookSheetContentProps {
  onClose: () => void
  recipeId: string
  recipeName: string
  servings: number
  availability?: RecipeAvailability
  expiryByIngredientId?: Map<string, string | null>
  onUndoBatch: (batchId: string) => void
}

function CookSheetContent({
  onClose,
  recipeId,
  recipeName,
  servings,
  availability,
  expiryByIngredientId,
  onUndoBatch,
}: CookSheetContentProps) {
  const { t, language } = useT()
  const toast = useToast()
  const errorText = useErrorText()

  const previewMutation = useCookRecipe()
  const confirmMutation = useCookRecipe()
  const runPreviewRef = useRef(previewMutation.mutate)
  runPreviewRef.current = previewMutation.mutate

  const eligibleSwaps = useMemo<EligibleSwap[]>(() => {
    const items: EligibleSwap[] = []
    for (const ing of availability?.ingredients ?? []) {
      if (ing.status === 'available') continue
      const firstInStock = (ing.confirmed_swaps ?? []).find((s) => s.in_stock)
      if (!firstInStock) continue
      items.push({
        recipe_ingredient_id: ing.ingredient_id,
        ingredient_name: ing.name,
        product_id: firstInStock.product_id,
        product_name: firstInStock.product_name,
        product_name_fi: firstInStock.product_name_fi,
        ratio: firstInStock.ratio,
        earliest_expiry_date: firstInStock.earliest_expiry_date,
      })
    }
    return items
  }, [availability])

  const [disabledSwapIds, setDisabledSwapIds] = useState<Set<string>>(() => new Set())
  const [preview, setPreview] = useState<RecipeCookResponse | null>(null)
  const [previewError, setPreviewError] = useState<unknown>(null)
  const [allowPartial, setAllowPartial] = useState(false)
  const confirmKeyRef = useRef<string | null>(null)
  const requestIdRef = useRef(0)

  const activeSwaps = useMemo<RecipeCookSwapIn[]>(
    () =>
      eligibleSwaps
        .filter((swap) => !disabledSwapIds.has(swap.recipe_ingredient_id))
        .map((swap) => ({
          recipe_ingredient_id: swap.recipe_ingredient_id,
          product_id: swap.product_id,
          ratio: swap.ratio,
        })),
    [eligibleSwaps, disabledSwapIds]
  )

  const swapExpiryByIngredientId = useMemo(() => {
    const map = new Map<string, string | null>()
    for (const swap of eligibleSwaps) {
      if (!disabledSwapIds.has(swap.recipe_ingredient_id)) {
        map.set(swap.recipe_ingredient_id, swap.earliest_expiry_date)
      }
    }
    return map
  }, [eligibleSwaps, disabledSwapIds])

  const loadPreview = useCallback(() => {
    requestIdRef.current += 1
    const myRequest = requestIdRef.current
    confirmKeyRef.current = null
    setPreview(null)
    setPreviewError(null)
    setAllowPartial(false)

    const body: RecipeCookRequest = {
      servings,
      dry_run: true,
      allow_partial: false,
    }
    if (activeSwaps.length > 0) {
      body.swaps = activeSwaps
    }

    runPreviewRef.current(
      {
        id: recipeId,
        body,
      },
      {
        onSuccess: (data) => {
          if (requestIdRef.current !== myRequest) return
          setPreview(data)
        },
        onError: (error) => {
          if (requestIdRef.current !== myRequest) return
          setPreviewError(error)
        },
      }
    )
  }, [recipeId, servings, activeSwaps])

  useEffect(() => {
    loadPreview()
    return () => {
      requestIdRef.current += 1
    }
  }, [loadPreview])

  const toggleSwap = (ingredientId: string) => {
    setDisabledSwapIds((prev) => {
      const next = new Set(prev)
      if (next.has(ingredientId)) {
        next.delete(ingredientId)
      } else {
        next.add(ingredientId)
      }
      return next
    })
  }

  const requiredShortages = preview?.shortages.filter((s) => !s.optional) ?? []
  const hasRequiredShortages = requiredShortages.length > 0
  const canConfirm =
    preview !== null &&
    !previewMutation.isPending &&
    !confirmMutation.isPending &&
    (!hasRequiredShortages || allowPartial)

  const handleConfirm = async () => {
    if (!canConfirm) return
    const idempotencyKey = confirmKeyRef.current ?? (confirmKeyRef.current = newIdempotencyKey())

    const body: RecipeCookRequest = {
      servings,
      dry_run: false,
      allow_partial: hasRequiredShortages ? allowPartial : false,
    }
    if (activeSwaps.length > 0) {
      body.swaps = activeSwaps
    }

    try {
      const result = await confirmMutation.mutateAsync({
        id: recipeId,
        body,
        idempotencyKey,
      })
      confirmKeyRef.current = null
      onClose()
      toast.success(
        t('recipes.cookSheet.cookedToast', { name: recipeName }),
        result.batch_id
          ? {
              duration: 8000,
              action: {
                label: t('inventory.undo.undo'),
                onClick: () => onUndoBatch(result.batch_id as string),
              },
            }
          : undefined
      )
    } catch (error) {
      toast.error(errorText(error, t('recipes.cookSheet.cookError')))
    }
  }

  const servingsLabel = t('recipes.servingsCount', { count: servings })

  return (
    <BottomSheet
      open
      onClose={onClose}
      title={t('recipes.cookSheet.title')}
      footer={
        <div className="grid grid-cols-2 gap-3">
          <Button
            type="button"
            variant="secondary"
            size="lg"
            disabled={confirmMutation.isPending}
            onClick={onClose}
          >
            {t('common.cancel')}
          </Button>
          <Button
            type="button"
            data-primary
            size="lg"
            disabled={!canConfirm}
            loading={confirmMutation.isPending}
            onClick={handleConfirm}
          >
            {hasRequiredShortages && allowPartial
              ? t('recipes.cookSheet.confirmPartial')
              : t('recipes.cookSheet.confirm')}
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        <p className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
          {t('recipes.cookSheet.servingsSummary', {
            name: recipeName,
            servings: servingsLabel,
          })}
        </p>

        {/* Active confirmed swaps for short/missing ingredients */}
        {eligibleSwaps.length > 0 && (
          <section className="space-y-2">
            <h3 className="text-sm font-semibold uppercase tracking-wide text-ui-text-secondary dark:text-ui-dark-text-secondary">
              {t('recipes.cookSheet.swapsHeading')}
            </h3>
            <ul className="divide-y divide-ui-border rounded-ui border border-ui-border px-3 dark:divide-ui-dark-border dark:border-ui-dark-border">
              {eligibleSwaps.map((swap) => {
                const checked = !disabledSwapIds.has(swap.recipe_ingredient_id)
                const productLabel =
                  language === 'fi' && swap.product_name_fi
                    ? swap.product_name_fi
                    : swap.product_name
                return (
                  <li key={swap.recipe_ingredient_id} className="py-2">
                    <label className="flex min-h-touch cursor-pointer items-center justify-between gap-2 text-sm text-ui-text dark:text-ui-dark-text">
                      <span className="flex items-center gap-2.5">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleSwap(swap.recipe_ingredient_id)}
                          className="h-5 w-5 rounded border-ui-border text-primary-600 focus:ring-primary-500"
                        />
                        <span>
                          {t('recipes.cookSheet.swapToggleLabel', {
                            ingredient: swap.ingredient_name,
                            product: productLabel,
                          })}
                        </span>
                      </span>
                      {swap.ratio !== 1 && (
                        <Badge variant="info" size="sm">
                          {t('recipes.cookSheet.swapRatio', {
                            ratio: formatNumber(swap.ratio, language),
                          })}
                        </Badge>
                      )}
                    </label>
                  </li>
                )
              })}
            </ul>
          </section>
        )}

        {previewMutation.isPending && !preview && (
          <p className="py-6 text-center text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
            {t('recipes.cookSheet.loading')}
          </p>
        )}

        {previewError !== null && (
          <div
            role="alert"
            className="flex flex-col items-center gap-3 rounded-ui border border-ui-border p-4 text-center dark:border-ui-dark-border"
          >
            <p className="text-sm text-ui-text dark:text-ui-dark-text">
              {errorText(previewError, t('recipes.cookSheet.previewError'))}
            </p>
            <Button type="button" variant="secondary" size="sm" onClick={loadPreview}>
              {t('common.tryAgain')}
            </Button>
          </div>
        )}

        {preview && (
          <>
            {/* Planned deductions */}
            <section className="space-y-2">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-ui-text-secondary dark:text-ui-dark-text-secondary">
                {t('recipes.cookSheet.deductionsHeading')}
              </h3>
              {preview.deductions.length === 0 ? (
                <p className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
                  {t('recipes.cookSheet.noDeductions')}
                </p>
              ) : (
                <ul className="divide-y divide-ui-border rounded-ui border border-ui-border px-3 dark:divide-ui-dark-border dark:border-ui-dark-border">
                  {preview.deductions.map((deduction) => {
                    const expiry = deduction.swapped
                      ? (swapExpiryByIngredientId.get(deduction.recipe_ingredient_id) ?? null)
                      : (expiryByIngredientId?.get(deduction.recipe_ingredient_id) ?? null)
                    const amountText = `${formatNumber(deduction.amount, language)} ${unitLabel(
                      deduction.unit,
                      t
                    )}`
                    return (
                      <li
                        key={`${deduction.recipe_ingredient_id}-${deduction.inventory_item_id}`}
                        className="flex flex-wrap items-center justify-between gap-2 py-2.5"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <p className="text-base font-medium text-ui-text dark:text-ui-dark-text">
                              {deduction.product_name}
                            </p>
                            {deduction.swapped && (
                              <Badge variant="info" size="sm">
                                {t('recipes.cookSheet.swappedBadge')}
                              </Badge>
                            )}
                          </div>
                          {expiry && (
                            <p className="text-xs text-ui-text-secondary dark:text-ui-dark-text-secondary">
                              {t('recipes.cookSheet.expiry', {
                                date: formatDate(expiry, language),
                              })}
                            </p>
                          )}
                        </div>
                        <span className="text-sm font-semibold text-ui-text dark:text-ui-dark-text">
                          {amountText}
                        </span>
                      </li>
                    )
                  })}
                </ul>
              )}
            </section>

            {/* Shortages */}
            {preview.shortages.length > 0 && (
              <section className="space-y-2">
                <h3 className="text-sm font-semibold uppercase tracking-wide text-ui-text-secondary dark:text-ui-dark-text-secondary">
                  {t('recipes.cookSheet.shortagesHeading')}
                </h3>
                <ul className="divide-y divide-ui-border rounded-ui border border-ui-border px-3 dark:divide-ui-dark-border dark:border-ui-dark-border">
                  {preview.shortages.map((shortage) => {
                    const shortAmount =
                      shortage.shortage_amount !== null
                        ? `${formatNumber(shortage.shortage_amount, language)}${
                            shortage.unit ? ` ${unitLabel(shortage.unit, t)}` : ''
                          }`
                        : null
                    return (
                      <li
                        key={`${shortage.recipe_ingredient_id}-${shortage.reason}`}
                        className="flex flex-wrap items-center justify-between gap-2 py-2.5"
                      >
                        <div className="min-w-0 flex-1">
                          <p className="text-base text-ui-text dark:text-ui-dark-text">
                            {shortage.ingredient_name}
                          </p>
                          {shortAmount && (
                            <p className="text-xs text-ui-text-secondary dark:text-ui-dark-text-secondary">
                              {t('recipes.cookSheet.shortBy', { amount: shortAmount })}
                            </p>
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge variant={shortage.optional ? 'default' : 'error'} size="sm">
                            {shortage.optional
                              ? t('recipes.detail.optional')
                              : t('recipes.cookSheet.required')}
                          </Badge>
                          <Badge
                            variant={shortage.reason === 'missing' ? 'error' : 'warning'}
                            size="sm"
                          >
                            {t(shortageReasonKey(shortage.reason))}
                          </Badge>
                        </div>
                      </li>
                    )
                  })}
                </ul>
              </section>
            )}

            {/* Explicit partial-cook opt-in when required shortages exist */}
            {hasRequiredShortages && (
              <div className="space-y-2 rounded-ui border border-amber-300 bg-amber-50 p-3 dark:border-amber-700 dark:bg-amber-950/30">
                <p className="text-sm text-ui-text dark:text-ui-dark-text">
                  {t('recipes.cookSheet.shortageWarning')}
                </p>
                <label className="flex min-h-touch cursor-pointer items-center gap-2.5 text-sm font-medium text-ui-text dark:text-ui-dark-text">
                  <input
                    type="checkbox"
                    checked={allowPartial}
                    onChange={(event) => setAllowPartial(event.target.checked)}
                    className="h-5 w-5 rounded border-ui-border text-primary-600 focus:ring-primary-500"
                  />
                  <span>{t('recipes.cookSheet.allowPartialToggle')}</span>
                </label>
              </div>
            )}
          </>
        )}
      </div>
    </BottomSheet>
  )
}

/**
 * Keeps `useUndo` mounted across sheet close so clicking "Undo" on the post-cook toast
 * always executes cleanly and refreshes inventory + recipe availability.
 */
export function CookRecipeSheet(props: CookRecipeSheetProps) {
  const undo = useUndo()
  const toast = useToast()
  const { t } = useT()
  const errorText = useErrorText()

  const handleUndoBatch = useCallback(
    (batchId: string) => {
      undo.mutate(batchId, {
        onSuccess: () => {
          toast.success(t('recipes.cookSheet.undoneToast'))
        },
        onError: (error) => {
          toast.error(errorText(error, t('inventory.undo.error')))
        },
      })
    },
    [undo, toast, t, errorText]
  )

  if (!props.open) return null
  return (
    <CookSheetContent
      onClose={props.onClose}
      recipeId={props.recipeId}
      recipeName={props.recipeName}
      servings={props.servings}
      availability={props.availability}
      expiryByIngredientId={props.expiryByIngredientId}
      onUndoBatch={handleUndoBatch}
    />
  )
}

export default CookRecipeSheet

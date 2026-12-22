'use client'

/**
 * SwapIngredientSheet (RC7d / RC6)
 * Shows confirmed swaps and ranked in-stock substitution candidates for one recipe ingredient.
 * Fetches `?suggest=false` on open and only triggers `?suggest=true` (LLM suggestion) when the
 * cook explicitly taps "Suggest with AI". Never modifies `recipe_ingredient.product_master_id`.
 */

import React, { useEffect, useMemo, useRef, useState } from 'react'
import Badge from '@/components/ui/Badge'
import BottomSheet from '@/components/ui/BottomSheet'
import Button from '@/components/ui/Button'
import {
  useConfirmIngredientSwap,
  useForgetIngredientSwap,
  useIngredientSwaps,
  useSuggestIngredientSwaps,
} from '@/hooks/useRecipes'
import { useToast } from '@/hooks/useToast'
import { useErrorText } from '@/lib/errorText'
import { formatDate, formatNumber, useT } from '@/lib/i18n'
import type { Language } from '@/lib/language'
import type {
  RecipeIngredient,
  RecipeSwapCandidateOut,
  RecipeSwapSource,
} from '@/types/recipe'

export interface SwapIngredientSheetProps {
  open: boolean
  onClose: () => void
  recipeId: string
  ingredient: RecipeIngredient | null
}

function candidateName(candidate: RecipeSwapCandidateOut, language: Language): string {
  if (language === 'fi' && candidate.product_name_fi) {
    return candidate.product_name_fi
  }
  return candidate.product_name
}

function sourceLabelKey(source: RecipeSwapSource): string {
  switch (source) {
    case 'confirmed':
      return 'recipes.swapSheet.sourceConfirmed'
    case 'neighbour':
      return 'recipes.swapSheet.sourceNeighbour'
    case 'same_category':
      return 'recipes.swapSheet.sourceSameCategory'
    case 'model':
      return 'recipes.swapSheet.sourceModel'
  }
}

function parseRatio(raw: string): number | null {
  const normalized = raw.trim().replace(',', '.')
  if (!normalized) return null
  const value = Number(normalized)
  if (!Number.isFinite(value) || value <= 0) return null
  return value
}

export function SwapIngredientSheet({
  open,
  onClose,
  recipeId,
  ingredient,
}: SwapIngredientSheetProps) {
  const { t, language } = useT()
  const toast = useToast()
  const errorText = useErrorText()

  const [suggestRequested, setSuggestRequested] = useState(false)
  const [isSuggesting, setIsSuggesting] = useState(false)
  const [modelCandidates, setModelCandidates] = useState<RecipeSwapCandidateOut[]>([])
  const [suggestError, setSuggestError] = useState<unknown>(null)
  const [ratios, setRatios] = useState<Record<string, string>>({})
  const [ratioErrors, setRatioErrors] = useState<Record<string, boolean>>({})
  const suggestRequestIdRef = useRef(0)

  useEffect(() => {
    suggestRequestIdRef.current += 1
    setSuggestRequested(false)
    setIsSuggesting(false)
    setModelCandidates([])
    setSuggestError(null)
    if (open) {
      setRatios({})
      setRatioErrors({})
    }
  }, [open, ingredient?.id])

  const ingredientId = ingredient?.id ?? null

  const baseQuery = useIngredientSwaps(recipeId, ingredientId, {
    suggest: false,
    enabled: open && Boolean(ingredientId),
  })

  const suggestMutation = useSuggestIngredientSwaps()
  const confirmMutation = useConfirmIngredientSwap()
  const forgetMutation = useForgetIngredientSwap()

  const candidates = useMemo(() => {
    const baseCandidates = baseQuery.data?.candidates ?? []
    if (modelCandidates.length === 0) {
      return baseCandidates
    }
    const baseProductIds = new Set(baseCandidates.map((c) => c.product_id))
    const extraModelCandidates = modelCandidates.filter(
      (c) => !baseProductIds.has(c.product_id)
    )
    return [...baseCandidates, ...extraModelCandidates]
  }, [baseQuery.data, modelCandidates])

  const confirmedCandidates = useMemo(
    () => candidates.filter((c) => c.source === 'confirmed'),
    [candidates]
  )
  const otherCandidates = useMemo(
    () => candidates.filter((c) => c.source !== 'confirmed'),
    [candidates]
  )

  if (!ingredient) return null

  const busy = confirmMutation.isPending || forgetMutation.isPending

  const getRatioValue = (candidate: RecipeSwapCandidateOut): string => {
    if (Object.hasOwn(ratios, candidate.product_id)) {
      return ratios[candidate.product_id]
    }
    return String(candidate.ratio || 1)
  }

  const handleConfirm = async (candidate: RecipeSwapCandidateOut) => {
    const parsed = parseRatio(getRatioValue(candidate))
    if (parsed === null) {
      setRatioErrors((prev) => ({ ...prev, [candidate.product_id]: true }))
      return
    }
    setRatioErrors((prev) => ({ ...prev, [candidate.product_id]: false }))
    const label = candidateName(candidate, language)
    try {
      await confirmMutation.mutateAsync({
        recipeId,
        ingredientId: ingredient.id,
        body: { product_id: candidate.product_id, ratio: parsed },
      })
      toast.success(t('recipes.swapSheet.confirmedToast', { name: label }))
    } catch (error) {
      toast.error(errorText(error, t('recipes.swapSheet.confirmError')))
    }
  }

  const handleForget = async (candidate: RecipeSwapCandidateOut) => {
    if (!candidate.swap_id) return
    try {
      await forgetMutation.mutateAsync({
        recipeId,
        ingredientId: ingredient.id,
        swapId: candidate.swap_id,
      })
      toast.success(t('recipes.swapSheet.forgottenToast'))
    } catch (error) {
      toast.error(errorText(error, t('recipes.swapSheet.forgetError')))
    }
  }

  const handleSuggestWithAi = async () => {
    const requestId = suggestRequestIdRef.current + 1
    suggestRequestIdRef.current = requestId
    setSuggestRequested(true)
    setIsSuggesting(true)
    setSuggestError(null)
    try {
      const response = await suggestMutation.mutateAsync({
        recipeId,
        ingredientId: ingredient.id,
      })
      if (suggestRequestIdRef.current !== requestId) return
      setModelCandidates(response.candidates.filter((c) => c.source === 'model'))
    } catch (error) {
      if (suggestRequestIdRef.current !== requestId) return
      setSuggestError(error)
    } finally {
      if (suggestRequestIdRef.current === requestId) {
        setIsSuggesting(false)
      }
    }
  }

  return (
    <BottomSheet open={open} onClose={onClose} title={t('recipes.swapSheet.title')}>
      <div className="space-y-4">
        <div className="space-y-1">
          <p className="text-sm font-medium text-ui-text dark:text-ui-dark-text">
            {t('recipes.swapSheet.ingredientLabel', { name: ingredient.name })}
          </p>
          <p className="text-xs text-ui-text-secondary dark:text-ui-dark-text-secondary">
            {t('recipes.swapSheet.hint')}
          </p>
        </div>

        {baseQuery.isPending && !baseQuery.data && (
          <p className="py-6 text-center text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
            {t('recipes.swapSheet.loading')}
          </p>
        )}

        {baseQuery.isError && (
          <div
            role="alert"
            className="flex flex-col items-center gap-3 rounded-ui border border-ui-border p-4 text-center dark:border-ui-dark-border"
          >
            <p className="text-sm text-ui-text dark:text-ui-dark-text">
              {errorText(baseQuery.error, t('recipes.swapSheet.loadError'))}
            </p>
            <Button type="button" variant="secondary" size="sm" onClick={() => baseQuery.refetch()}>
              {t('common.tryAgain')}
            </Button>
          </div>
        )}

        {!baseQuery.isPending && !baseQuery.isError && (
          <>
            {/* Confirmed swaps */}
            {confirmedCandidates.length > 0 && (
              <section className="space-y-2">
                <h3 className="text-sm font-semibold uppercase tracking-wide text-ui-text-secondary dark:text-ui-dark-text-secondary">
                  {t('recipes.swapSheet.confirmedHeading')}
                </h3>
                <ul className="divide-y divide-ui-border rounded-ui border border-ui-border px-3 dark:divide-ui-dark-border dark:border-ui-dark-border">
                  {confirmedCandidates.map((candidate) => {
                    const name = candidateName(candidate, language)
                    return (
                      <li
                        key={candidate.swap_id ?? candidate.product_id}
                        className="flex flex-wrap items-center justify-between gap-2 py-3"
                      >
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-base font-medium text-ui-text dark:text-ui-dark-text">
                              {name}
                            </span>
                            <Badge variant="info" size="sm">
                              {t('recipes.cookSheet.swapRatio', {
                                ratio: formatNumber(candidate.ratio, language),
                              })}
                            </Badge>
                            <Badge variant={candidate.in_stock ? 'success' : 'default'} size="sm">
                              {t(
                                candidate.in_stock
                                  ? 'recipes.swapSheet.inStock'
                                  : 'recipes.swapSheet.outOfStock'
                              )}
                            </Badge>
                          </div>
                          {candidate.earliest_expiry_date && (
                            <p className="text-xs text-ui-text-secondary dark:text-ui-dark-text-secondary">
                              {t('recipes.swapSheet.expiry', {
                                date: formatDate(candidate.earliest_expiry_date, language),
                              })}
                            </p>
                          )}
                        </div>
                        <Button
                          type="button"
                          variant="secondary"
                          size="sm"
                          disabled={busy || !candidate.swap_id}
                          onClick={() => handleForget(candidate)}
                        >
                          {t('recipes.swapSheet.forget')}
                        </Button>
                      </li>
                    )
                  })}
                </ul>
              </section>
            )}

            {/* In-stock neighbour, same-category, and model candidates */}
            <section className="space-y-2">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-ui-text-secondary dark:text-ui-dark-text-secondary">
                {t('recipes.swapSheet.candidatesHeading')}
              </h3>

              {otherCandidates.length === 0 ? (
                <p className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
                  {t('recipes.swapSheet.noCandidates')}
                </p>
              ) : (
                <ul className="divide-y divide-ui-border rounded-ui border border-ui-border px-3 dark:divide-ui-dark-border dark:border-ui-dark-border">
                  {otherCandidates.map((candidate) => {
                    const name = candidateName(candidate, language)
                    const ratioStr = getRatioValue(candidate)
                    const hasRatioError = Boolean(ratioErrors[candidate.product_id])
                    const inputId = `swap-ratio-${candidate.product_id}`
                    return (
                      <li
                        key={candidate.product_id}
                        className="flex flex-col gap-2.5 py-3 sm:flex-row sm:items-center sm:justify-between"
                      >
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-base font-medium text-ui-text dark:text-ui-dark-text">
                              {name}
                            </span>
                            <Badge
                              variant={candidate.source === 'model' ? 'info' : 'default'}
                              size="sm"
                            >
                              {t(sourceLabelKey(candidate.source))}
                            </Badge>
                          </div>
                          {candidate.earliest_expiry_date && (
                            <p className="text-xs text-ui-text-secondary dark:text-ui-dark-text-secondary">
                              {t('recipes.swapSheet.expiry', {
                                date: formatDate(candidate.earliest_expiry_date, language),
                              })}
                            </p>
                          )}
                          {candidate.reason && (
                            <p className="text-xs text-ui-text-secondary dark:text-ui-dark-text-secondary">
                              {candidate.reason}
                            </p>
                          )}
                          {hasRatioError && (
                            <p role="alert" className="text-xs text-red-600 dark:text-red-400">
                              {t('recipes.swapSheet.ratioInvalid')}
                            </p>
                          )}
                        </div>

                        <div className="flex items-center gap-2">
                          <label
                            htmlFor={inputId}
                            className="flex items-center gap-1.5 text-xs text-ui-text-secondary dark:text-ui-dark-text-secondary"
                          >
                            <span>{t('recipes.swapSheet.ratioLabel')}</span>
                            <input
                              id={inputId}
                              type="number"
                              inputMode="decimal"
                              step="any"
                              min="0.01"
                              value={ratioStr}
                              aria-label={`${t('recipes.swapSheet.ratioLabel')}: ${name}`}
                              onChange={(event) => {
                                setRatios((prev) => ({
                                  ...prev,
                                  [candidate.product_id]: event.target.value,
                                }))
                                setRatioErrors((prev) => ({
                                  ...prev,
                                  [candidate.product_id]: false,
                                }))
                              }}
                              className="min-h-touch w-20 rounded-ui border border-ui-border bg-white px-2 py-1 text-sm text-ui-text focus:border-primary-500 focus:outline-none focus:ring-2 focus:ring-primary-500 dark:border-ui-dark-border dark:bg-ui-dark-bg dark:text-ui-dark-text"
                            />
                          </label>
                          <Button
                            type="button"
                            variant="primary"
                            size="sm"
                            disabled={busy}
                            onClick={() => handleConfirm(candidate)}
                          >
                            {t('recipes.swapSheet.confirm')}
                          </Button>
                        </div>
                      </li>
                    )
                  })}
                </ul>
              )}
            </section>

            {/* Explicit AI suggestion trigger */}
            <div className="space-y-2 border-t border-ui-border pt-3 dark:border-ui-dark-border">
              <Button
                type="button"
                variant="secondary"
                size="md"
                loading={isSuggesting}
                disabled={busy || isSuggesting}
                onClick={handleSuggestWithAi}
              >
                {isSuggesting
                  ? t('recipes.swapSheet.suggestLoading')
                  : t('recipes.swapSheet.suggestWithAi')}
              </Button>

              {suggestRequested && suggestError !== null && (
                <p role="alert" className="text-sm text-red-600 dark:text-red-400">
                  {errorText(suggestError, t('recipes.swapSheet.suggestError'))}
                </p>
              )}

              {suggestRequested &&
                !isSuggesting &&
                suggestError === null &&
                modelCandidates.length === 0 && (
                  <p className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
                    {t('recipes.swapSheet.suggestEmpty')}
                  </p>
                )}
            </div>
          </>
        )}
      </div>
    </BottomSheet>
  )
}

export default SwapIngredientSheet

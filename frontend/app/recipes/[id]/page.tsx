'use client'

/**
 * Recipe detail screen (RC7).
 * Shows the recipe with servings stepper (`?servings=N`), section-grouped ingredients and steps,
 * step timers, explicit ingredient product linking (CL8), edit sheet, and delete confirmation.
 */

import React, { useMemo, useRef, useState } from 'react'
import Link from 'next/link'
import { useParams, useRouter } from 'next/navigation'
import { CookRecipeSheet } from '@/components/recipes/CookRecipeSheet'
import { IngredientLinkSheet } from '@/components/recipes/IngredientLinkSheet'
import { RecipeFormSheet } from '@/components/recipes/RecipeFormSheet'
import { SwapIngredientSheet } from '@/components/recipes/SwapIngredientSheet'
import { formatTimerRange, groupBySection } from '@/components/recipes/recipeFormatting'
import Badge from '@/components/ui/Badge'
import BottomSheet from '@/components/ui/BottomSheet'
import Button from '@/components/ui/Button'
import Card from '@/components/ui/Card'
import { SkeletonCard } from '@/components/ui/Skeleton'
import { useDeleteRecipe, useRecipe, useRecipeAvailability } from '@/hooks/useRecipes'
import { useGenerateShoppingList } from '@/hooks/useShopping'
import { useToast } from '@/hooks/useToast'
import { newIdempotencyKey } from '@/lib/api/shopping'
import { useErrorText } from '@/lib/errorText'
import { formatNumber, unitLabel, useT } from '@/lib/i18n'
import type { RecipeIngredient, RecipeIngredientAvailability } from '@/types/recipe'

export default function RecipeDetailPage() {
  const params = useParams<{ id: string }>()
  const router = useRouter()
  const recipeId = typeof params?.id === 'string' ? params.id : null

  const { t, language } = useT()
  const toast = useToast()
  const errorText = useErrorText()

  const [requestedServings, setRequestedServings] = useState<number | undefined>(undefined)
  const [cookOpen, setCookOpen] = useState(false)
  const [editOpen, setEditOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [linkingIngredient, setLinkingIngredient] = useState<RecipeIngredient | null>(null)
  const [swappingIngredient, setSwappingIngredient] = useState<RecipeIngredient | null>(null)
  const shoppingKeyRef = useRef<{ servings: number; key: string } | null>(null)

  const baseQuery = useRecipe(recipeId)
  const query = useRecipe(recipeId, requestedServings)
  const availabilityQuery = useRecipeAvailability(recipeId, requestedServings)
  const deleteMutation = useDeleteRecipe()
  const generateShopping = useGenerateShoppingList()

  const recipe = query.data
  const availability = availabilityQuery.data
  const editableRecipe = baseQuery.data ?? (requestedServings === undefined ? recipe : undefined)

  const availabilityByIngredientId = useMemo(() => {
    const map = new Map<string, RecipeIngredientAvailability>()
    for (const item of availability?.ingredients ?? []) {
      map.set(item.ingredient_id, item)
    }
    return map
  }, [availability])

  const expiryByIngredientId = useMemo(() => {
    const map = new Map<string, string | null>()
    for (const item of availability?.ingredients ?? []) {
      map.set(item.ingredient_id, item.earliest_expiry)
    }
    return map
  }, [availability])

  const ingredientGroups = useMemo(
    () => (recipe ? groupBySection(recipe.ingredients, recipe.sections) : []),
    [recipe]
  )
  const stepGroups = useMemo(
    () => (recipe ? groupBySection(recipe.steps, recipe.sections) : []),
    [recipe]
  )

  if (query.isPending) {
    return (
      <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-4 p-4 sm:p-6">
        <SkeletonCard />
        <SkeletonCard />
      </main>
    )
  }

  if (query.isError || !recipe) {
    return (
      <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-4 p-4 sm:p-6">
        <Link
          href="/recipes"
          className="inline-flex min-h-touch items-center text-sm font-medium text-primary-700 hover:underline dark:text-primary-300"
        >
          ← {t('recipes.detail.back')}
        </Link>
        <div
          role="alert"
          className="flex flex-col items-center justify-center gap-3 rounded-ui border border-ui-border px-6 py-10 text-center dark:border-ui-dark-border"
        >
          <p className="text-base font-medium text-ui-text dark:text-ui-dark-text">
            {errorText(query.error, t('recipes.detail.loadError'))}
          </p>
          <Button type="button" variant="secondary" onClick={() => query.refetch()}>
            {t('common.tryAgain')}
          </Button>
        </div>
      </main>
    )
  }

  const currentServings = requestedServings ?? recipe.scaled_servings ?? recipe.servings
  const isScaled = currentServings !== recipe.servings
  const hasMissingIngredients = Boolean(
    availability &&
      (availability.missing_count > 0 ||
        availability.partial_count > 0 ||
        availability.unlinked_count > 0)
  )

  const stepServings = (delta: number) => {
    const next = Math.max(1, Math.round((currentServings + delta) * 10) / 10)
    setRequestedServings(next === recipe.servings ? undefined : next)
  }

  const handleAddMissingToShopping = async () => {
    if (
      !shoppingKeyRef.current ||
      shoppingKeyRef.current.servings !== currentServings
    ) {
      shoppingKeyRef.current = { servings: currentServings, key: newIdempotencyKey() }
    }
    const idempotencyKey = shoppingKeyRef.current.key

    try {
      const result = await generateShopping.mutateAsync({
        sources: [{ recipe: { id: recipe.id, servings: currentServings } }],
        dry_run: false,
        idempotencyKey,
      })
      shoppingKeyRef.current = null
      const addedCount = result.added.length
      const updatedCount = result.updated.length
      if (addedCount === 0 && updatedCount === 0) {
        toast.success(t('recipes.detail.shoppingNothingMissing'))
      } else if (addedCount > 0 && updatedCount > 0) {
        toast.success(
          t('recipes.detail.shoppingAddedAndUpdated', {
            added: addedCount,
            updated: updatedCount,
          })
        )
      } else if (addedCount > 0) {
        toast.success(t('recipes.detail.shoppingAdded', { count: addedCount }))
      } else {
        toast.success(t('recipes.detail.shoppingUpdated', { count: updatedCount }))
      }
    } catch (error) {
      toast.error(errorText(error, t('recipes.detail.shoppingError')))
    }
  }

  const handleDelete = async () => {
    try {
      await deleteMutation.mutateAsync(recipe.id)
      toast.success(t('recipes.detail.deletedToast'))
      setDeleteOpen(false)
      router.push('/recipes')
    } catch (error) {
      toast.error(errorText(error, t('recipes.detail.deleteError')))
    }
  }

  let runningStepNumber = 0

  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 p-4 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/recipes"
          className="inline-flex min-h-touch items-center text-sm font-medium text-primary-700 hover:underline dark:text-primary-300"
        >
          ← {t('recipes.detail.back')}
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" variant="primary" onClick={() => setCookOpen(true)}>
            {t('recipes.detail.cook')}
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={!editableRecipe}
            onClick={() => setEditOpen(true)}
          >
            {t('recipes.detail.edit')}
          </Button>
          <Button type="button" variant="danger" onClick={() => setDeleteOpen(true)}>
            {t('recipes.detail.delete')}
          </Button>
        </div>
      </div>

      <header className="space-y-3">
        <h1 className="text-2xl font-bold text-ui-text dark:text-ui-dark-text sm:text-3xl">
          {recipe.name}
        </h1>
        {recipe.description && (
          <p className="text-base text-ui-text-secondary dark:text-ui-dark-text-secondary">
            {recipe.description}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-2">
          {recipe.total_time_minutes !== null && (
            <Badge variant="default" size="md">
              {t('recipes.totalTime', { minutes: recipe.total_time_minutes })}
            </Badge>
          )}
          {recipe.active_time_minutes !== null && (
            <Badge variant="default" size="md">
              {t('recipes.activeTime', { minutes: recipe.active_time_minutes })}
            </Badge>
          )}
          {recipe.difficulty && (
            <Badge variant="default" size="md">
              {recipe.difficulty}
            </Badge>
          )}
          {recipe.tags.map((tag) => (
            <Badge key={tag} variant="info" size="md">
              {tag}
            </Badge>
          ))}
        </div>
      </header>

      {/* Servings stepper */}
      <Card padding="md">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-base font-medium text-ui-text dark:text-ui-dark-text">
            {t('recipes.detail.servings')}
          </span>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="secondary"
              size="md"
              aria-label={t('recipes.detail.decreaseServings')}
              disabled={currentServings <= 1}
              onClick={() => stepServings(-1)}
            >
              −
            </Button>
            <span className="min-w-[3rem] text-center text-lg font-semibold text-ui-text dark:text-ui-dark-text">
              {formatNumber(currentServings, language)}
            </span>
            <Button
              type="button"
              variant="secondary"
              size="md"
              aria-label={t('recipes.detail.increaseServings')}
              onClick={() => stepServings(1)}
            >
              +
            </Button>
            {isScaled && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setRequestedServings(undefined)}
              >
                {t('recipes.detail.resetServings')}
              </Button>
            )}
          </div>
        </div>
      </Card>

      {/* Availability summary */}
      {availability && (
        <Card padding="md">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {availability.cookable ? (
                <Badge variant="success" size="md">
                  {t('recipes.availability.cookable')}
                </Badge>
              ) : availability.required_count > 0 ? (
                <Badge
                  variant={availability.available_count > 0 ? 'warning' : 'default'}
                  size="md"
                >
                  {t('recipes.availability.ratio', {
                    available: availability.available_count,
                    required: availability.required_count,
                  })}
                </Badge>
              ) : null}
              {!availability.cookable && availability.cookable_with_swaps && (
                <Badge variant="info" size="md">
                  {t('recipes.availability.cookableWithSwaps', {
                    count: availability.swaps_needed_count ?? 1,
                  })}
                </Badge>
              )}
              {availability.partial_count > 0 && (
                <Badge variant="warning" size="sm">
                  {t('recipes.availability.partialCount', { count: availability.partial_count })}
                </Badge>
              )}
              {availability.missing_count > 0 && (
                <Badge variant="error" size="sm">
                  {t('recipes.availability.missingCount', { count: availability.missing_count })}
                </Badge>
              )}
              {availability.unlinked_count > 0 && (
                <Badge variant="default" size="sm">
                  {t('recipes.availability.unlinkedCount', { count: availability.unlinked_count })}
                </Badge>
              )}
              {availability.expiring_score > 0 && (
                <Badge variant="warning" size="sm">
                  {t('recipes.availability.usesExpiring')}
                </Badge>
              )}
            </div>
            {hasMissingIngredients && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                loading={generateShopping.isPending}
                onClick={handleAddMissingToShopping}
              >
                {t('recipes.detail.addMissingToShopping')}
              </Button>
            )}
          </div>
        </Card>
      )}

      {/* Ingredients */}
      <section className="space-y-3">
        <h2 className="text-xl font-semibold text-ui-text dark:text-ui-dark-text">
          {t('recipes.detail.ingredientsHeading')}
        </h2>

        {ingredientGroups.length === 0 ? (
          <p className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
            {t('recipes.detail.noIngredients')}
          </p>
        ) : (
          <div className="space-y-4">
            {ingredientGroups.map((group) => (
              <Card key={group.section?.id ?? 'ungrouped-ingredients'} padding="md">
                {recipe.sections.length > 0 && (
                  <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-ui-text-secondary dark:text-ui-dark-text-secondary">
                    {group.section ? group.section.name : t('recipes.detail.ungrouped')}
                  </h3>
                )}
                <ul className="divide-y divide-ui-border dark:divide-ui-dark-border">
                  {group.items.map((ing) => {
                    const amountText =
                      ing.amount !== null
                        ? `${formatNumber(ing.amount, language)}${ing.unit ? ` ${unitLabel(ing.unit, t)}` : ''}`
                        : null
                    const ingAvail = availabilityByIngredientId.get(ing.id)
                    const confirmedSwaps = ingAvail?.confirmed_swaps ?? []
                    const showSwapAction =
                      (ingAvail !== undefined && ingAvail.status !== 'available') ||
                      confirmedSwaps.length > 0
                    const shortageText =
                      ingAvail && ingAvail.shortage_amount !== null
                        ? `${formatNumber(ingAvail.shortage_amount, language)}${ingAvail.unit ? ` ${unitLabel(ingAvail.unit, t)}` : ''}`
                        : null
                    return (
                      <li
                        key={ing.id}
                        className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
                      >
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-baseline gap-2">
                            {amountText && (
                              <span className="font-semibold text-ui-text dark:text-ui-dark-text">
                                {amountText}
                              </span>
                            )}
                            <span className="text-base text-ui-text dark:text-ui-dark-text">
                              {ing.name}
                            </span>
                            {ing.optional && (
                              <Badge variant="default" size="sm">
                                {t('recipes.detail.optional')}
                              </Badge>
                            )}
                          </div>
                          {ing.note && (
                            <p className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
                              {ing.note}
                            </p>
                          )}
                          {confirmedSwaps.length > 0 && (
                            <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                              {confirmedSwaps.map((swap) => {
                                const swapName =
                                  language === 'fi' && swap.product_name_fi
                                    ? swap.product_name_fi
                                    : swap.product_name
                                const swapLabel =
                                  swap.ratio !== 1
                                    ? t('recipes.detail.confirmedSwapWithRatio', {
                                        name: swapName,
                                        ratio: formatNumber(swap.ratio, language),
                                      })
                                    : t('recipes.detail.confirmedSwap', { name: swapName })
                                return (
                                  <Badge
                                    key={swap.swap_id}
                                    variant={swap.in_stock ? 'info' : 'default'}
                                    size="sm"
                                  >
                                    {swap.in_stock
                                      ? swapLabel
                                      : `${swapLabel} · ${t('recipes.detail.swapOutOfStock')}`}
                                  </Badge>
                                )
                              })}
                            </div>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                          {ingAvail && (
                            <>
                              {ingAvail.status === 'available' ? (
                                <Badge variant="success" size="sm">
                                  {t('recipes.availability.statusAvailable')}
                                </Badge>
                              ) : ingAvail.status === 'partial' ? (
                                <Badge variant="warning" size="sm">
                                  {shortageText
                                    ? t('recipes.availability.statusPartialShortage', {
                                        shortage: shortageText,
                                      })
                                    : t('recipes.availability.statusPartial')}
                                </Badge>
                              ) : ingAvail.status === 'missing' ? (
                                <Badge variant="error" size="sm">
                                  {t('recipes.availability.statusMissing')}
                                </Badge>
                              ) : (
                                <Badge variant="default" size="sm">
                                  {t('recipes.availability.statusUnlinked')}
                                </Badge>
                              )}
                              {ingAvail.unit_mismatch && (
                                <Badge variant="warning" size="sm">
                                  {t('recipes.availability.unitMismatch')}
                                </Badge>
                              )}
                            </>
                          )}
                          {showSwapAction && (
                            <Button
                              type="button"
                              variant="secondary"
                              size="sm"
                              onClick={() => setSwappingIngredient(ing)}
                            >
                              {t('recipes.detail.swap')}
                            </Button>
                          )}
                          {ing.product_id ? (
                            <>
                              <Badge variant="default" size="sm">
                                {t('recipes.detail.linkedTo', {
                                  name: ing.product_name ?? ing.product_id,
                                })}
                              </Badge>
                              <Button
                                type="button"
                                variant="ghost"
                                size="sm"
                                onClick={() => setLinkingIngredient(ing)}
                              >
                                {t('recipes.detail.changeLink')}
                              </Button>
                            </>
                          ) : (
                            <>
                              {!ingAvail && (
                                <Badge variant="warning" size="sm">
                                  {t('recipes.detail.unlinked')}
                                </Badge>
                              )}
                              <Button
                                type="button"
                                variant="secondary"
                                size="sm"
                                onClick={() => setLinkingIngredient(ing)}
                              >
                                {t('recipes.detail.linkToProduct')}
                              </Button>
                            </>
                          )}
                        </div>
                      </li>
                    )
                  })}
                </ul>
              </Card>
            ))}
          </div>
        )}
      </section>

      {/* Steps */}
      <section className="space-y-3">
        <h2 className="text-xl font-semibold text-ui-text dark:text-ui-dark-text">
          {t('recipes.detail.stepsHeading')}
        </h2>

        {stepGroups.length === 0 ? (
          <p className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
            {t('recipes.detail.noSteps')}
          </p>
        ) : (
          <div className="space-y-4">
            {stepGroups.map((group) => (
              <Card key={group.section?.id ?? 'ungrouped-steps'} padding="md">
                {recipe.sections.length > 0 && (
                  <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-ui-text-secondary dark:text-ui-dark-text-secondary">
                    {group.section ? group.section.name : t('recipes.detail.ungrouped')}
                  </h3>
                )}
                <ol className="space-y-4">
                  {group.items.map((step) => {
                    runningStepNumber += 1
                    const timer = formatTimerRange(
                      step.timer_min_seconds,
                      step.timer_max_seconds,
                      t
                    )
                    return (
                      <li key={step.id} className="flex gap-3">
                        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary-50 text-sm font-semibold text-primary-700 dark:bg-ui-dark-bg-tertiary dark:text-primary-200">
                          {runningStepNumber}
                        </span>
                        <div className="min-w-0 flex-1 space-y-1.5">
                          <p className="text-base text-ui-text dark:text-ui-dark-text">
                            {step.text}
                          </p>
                          {(timer || step.completion_criterion) && (
                            <div className="flex flex-wrap items-center gap-2">
                              {timer && (
                                <Badge variant="info" size="sm">
                                  ⏱ {timer}
                                </Badge>
                              )}
                              {step.completion_criterion && (
                                <span className="text-sm italic text-ui-text-secondary dark:text-ui-dark-text-secondary">
                                  {step.completion_criterion}
                                </span>
                              )}
                            </div>
                          )}
                        </div>
                      </li>
                    )
                  })}
                </ol>
              </Card>
            ))}
          </div>
        )}
      </section>

      <CookRecipeSheet
        open={cookOpen}
        onClose={() => setCookOpen(false)}
        recipeId={recipe.id}
        recipeName={recipe.name}
        servings={currentServings}
        availability={availability}
        expiryByIngredientId={expiryByIngredientId}
      />

      <SwapIngredientSheet
        open={swappingIngredient !== null}
        onClose={() => setSwappingIngredient(null)}
        recipeId={recipe.id}
        ingredient={swappingIngredient}
      />

      <IngredientLinkSheet
        open={linkingIngredient !== null}
        onClose={() => setLinkingIngredient(null)}
        recipeId={recipe.id}
        ingredient={linkingIngredient}
      />

      <RecipeFormSheet
        open={editOpen}
        onClose={() => setEditOpen(false)}
        recipe={editableRecipe}
      />

      <BottomSheet
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title={t('recipes.detail.deleteTitle')}
      >
        <div className="space-y-4">
          <p className="text-base text-ui-text dark:text-ui-dark-text">
            {t('recipes.detail.deleteConfirm', { name: recipe.name })}
          </p>
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="secondary"
              disabled={deleteMutation.isPending}
              onClick={() => setDeleteOpen(false)}
            >
              {t('recipes.detail.cancel')}
            </Button>
            <Button
              type="button"
              variant="danger"
              loading={deleteMutation.isPending}
              onClick={handleDelete}
            >
              {t('recipes.detail.deleteAction')}
            </Button>
          </div>
        </div>
      </BottomSheet>
    </main>
  )
}

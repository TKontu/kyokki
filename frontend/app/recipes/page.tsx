'use client'

/**
 * Recipes list screen (RC7).
 * Lists native recipes from GET /api/recipes with debounced search (`?q=`), tag filtering
 * (`?tag=`), clean empty state, and manual recipe creation.
 */

import React, { Suspense, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { ImportRecipeSheet } from '@/components/recipes/ImportRecipeSheet'
import { RecipeFormSheet } from '@/components/recipes/RecipeFormSheet'
import Badge from '@/components/ui/Badge'
import Button from '@/components/ui/Button'
import Card from '@/components/ui/Card'
import { fieldInputClass } from '@/components/ui/formStyles'
import { SkeletonCard } from '@/components/ui/Skeleton'
import { useDebouncedValue } from '@/hooks/useDebouncedValue'
import { SEARCH_DEBOUNCE_MS } from '@/hooks/useProducts'
import { useCookableRecipes, useRecipeList } from '@/hooks/useRecipes'
import { useErrorText } from '@/lib/errorText'
import { formatNumber, useT } from '@/lib/i18n'
import type { Recipe, RecipeAvailability, RecipeListParams } from '@/types/recipe'

type AvailabilityFilter = 'all' | 'cookable' | 'expiring'

function parseFilterParam(value: string | null): AvailabilityFilter {
  if (value === 'cookable' || value === 'expiring') return value
  return 'all'
}

function RecipeCard({
  recipe,
  availability,
}: {
  recipe: Recipe
  availability?: RecipeAvailability
}) {
  const { t, language } = useT()

  return (
    <Link
      href={`/recipes/${recipe.id}`}
      className="block rounded-ui focus:outline-none focus-visible:ring-2 focus-visible:ring-primary-500"
    >
      <Card hoverable padding="md" className="h-full">
        <div className="flex flex-col gap-2">
          <div className="flex items-start justify-between gap-2">
            <h2 className="text-lg font-semibold text-ui-text dark:text-ui-dark-text">
              {recipe.name}
            </h2>
            {recipe.total_time_minutes !== null && (
              <Badge variant="default" size="sm">
                {t('recipes.minutes', { minutes: recipe.total_time_minutes })}
              </Badge>
            )}
          </div>

          {availability && (
            <div className="flex flex-wrap items-center gap-1.5">
              {availability.cookable ? (
                <Badge variant="success" size="sm">
                  {t('recipes.availability.cookable')}
                </Badge>
              ) : availability.required_count > 0 ? (
                <Badge
                  variant={availability.available_count > 0 ? 'warning' : 'default'}
                  size="sm"
                >
                  {t('recipes.availability.ratio', {
                    available: availability.available_count,
                    required: availability.required_count,
                  })}
                </Badge>
              ) : null}
              {!availability.cookable && availability.cookable_with_swaps && (
                <Badge variant="info" size="sm">
                  {t('recipes.availability.cookableWithSwaps', {
                    count: availability.swaps_needed_count ?? 1,
                  })}
                </Badge>
              )}
              {availability.expiring_score > 0 && (
                <Badge variant="warning" size="sm">
                  {t('recipes.availability.usesExpiring')}
                </Badge>
              )}
            </div>
          )}

          {recipe.description && (
            <p className="line-clamp-2 text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
              {recipe.description}
            </p>
          )}

          <div className="flex flex-wrap items-center gap-2 text-xs text-ui-text-tertiary dark:text-ui-dark-text-tertiary">
            <span>
              {t('recipes.servingsCount', {
                count: recipe.servings,
              }).replace(String(recipe.servings), formatNumber(recipe.servings, language))}
            </span>
            <span aria-hidden="true">·</span>
            <span>
              {t('recipes.ingredientCount', { count: recipe.ingredients.length })}
            </span>
          </div>

          {recipe.tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5 pt-1">
              {recipe.tags.map((tag) => (
                <Badge key={tag} variant="info" size="sm">
                  {tag}
                </Badge>
              ))}
            </div>
          )}
        </div>
      </Card>
    </Link>
  )
}

function RecipesPageContent() {
  const { t } = useT()
  const errorText = useErrorText()
  const searchParams = useSearchParams()
  const urlFilter = searchParams.get('filter')
  const [search, setSearch] = useState('')
  const [selectedTag, setSelectedTag] = useState<string | null>(null)
  const [availabilityFilter, setAvailabilityFilter] = useState<AvailabilityFilter>(() =>
    parseFilterParam(urlFilter)
  )
  const [knownTags, setKnownTags] = useState<string[]>([])
  const [createOpen, setCreateOpen] = useState(false)
  const [importOpen, setImportOpen] = useState(false)

  useEffect(() => {
    setAvailabilityFilter(parseFilterParam(urlFilter))
  }, [urlFilter])

  const debouncedSearch = useDebouncedValue(search.trim(), SEARCH_DEBOUNCE_MS)

  const params = useMemo<RecipeListParams | undefined>(() => {
    const next: RecipeListParams = {}
    if (debouncedSearch) next.q = debouncedSearch
    if (selectedTag) next.tag = selectedTag
    return Object.keys(next).length > 0 ? next : undefined
  }, [debouncedSearch, selectedTag])

  const cookableParams = useMemo(
    () => ({ strategy: availabilityFilter === 'expiring' ? ('expiring' as const) : ('all' as const) }),
    [availabilityFilter]
  )

  const query = useRecipeList(params)
  const cookableQuery = useCookableRecipes(cookableParams)
  const recipes = useMemo(() => query.data ?? [], [query.data])

  const availabilityById = useMemo(() => {
    const map = new Map<string, RecipeAvailability>()
    for (const item of cookableQuery.data ?? []) {
      map.set(item.recipe_id, item)
    }
    return map
  }, [cookableQuery.data])

  const visibleRecipes = useMemo(() => {
    if (availabilityFilter === 'all') return recipes
    if (availabilityFilter === 'cookable') {
      return recipes.filter((recipe) => availabilityById.get(recipe.id)?.cookable === true)
    }
    return recipes
      .filter((recipe) => (availabilityById.get(recipe.id)?.expiring_score ?? 0) > 0)
      .sort((a, b) => {
        const availA = availabilityById.get(a.id)
        const availB = availabilityById.get(b.id)
        const scoreDiff = (availB?.expiring_score ?? 0) - (availA?.expiring_score ?? 0)
        if (scoreDiff !== 0) return scoreDiff
        const ratioDiff = (availB?.available_ratio ?? 0) - (availA?.available_ratio ?? 0)
        if (ratioDiff !== 0) return ratioDiff
        return a.name.localeCompare(b.name)
      })
  }, [recipes, availabilityFilter, availabilityById])

  const availableTags = useMemo(() => {
    const set = new Set<string>(knownTags)
    for (const recipe of recipes) {
      for (const tag of recipe.tags) set.add(tag)
    }
    if (selectedTag) set.add(selectedTag)
    return Array.from(set).sort((a, b) => a.localeCompare(b))
  }, [knownTags, recipes, selectedTag])

  const handleTagSelect = (tag: string | null) => {
    setKnownTags(availableTags)
    setSelectedTag((current) => (current === tag ? null : tag))
  }

  const hasFilters =
    debouncedSearch.length > 0 || selectedTag !== null || availabilityFilter !== 'all'
  const isLoadingList =
    query.isPending || (availabilityFilter !== 'all' && cookableQuery.isPending)

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-5 p-4 sm:p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-ui-text dark:text-ui-dark-text">
          {t('recipes.title')}
        </h1>
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" variant="secondary" onClick={() => setImportOpen(true)}>
            {t('recipes.importRecipe')}
          </Button>
          <Button type="button" variant="primary" onClick={() => setCreateOpen(true)}>
            {t('recipes.newRecipe')}
          </Button>
        </div>
      </header>

      <div className="space-y-3">
        <input
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder={t('recipes.searchPlaceholder')}
          aria-label={t('recipes.searchPlaceholder')}
          className={fieldInputClass}
        />

        <div
          role="group"
          aria-label={t('recipes.availabilityFilterLabel')}
          className="flex flex-wrap gap-2"
        >
          <button
            type="button"
            onClick={() => setAvailabilityFilter('all')}
            aria-pressed={availabilityFilter === 'all'}
            className={[
              'min-h-[36px] rounded-full border px-3 py-1 text-sm font-medium transition-colors',
              availabilityFilter === 'all'
                ? 'border-primary-600 bg-primary-600 text-white dark:border-primary-500 dark:bg-primary-500'
                : 'border-ui-border bg-white text-ui-text-secondary hover:bg-ui-bg-secondary dark:border-ui-dark-border dark:bg-ui-dark-bg dark:text-ui-dark-text-secondary dark:hover:bg-ui-dark-bg-secondary',
            ].join(' ')}
          >
            {t('recipes.filterAll')}
          </button>
          <button
            type="button"
            onClick={() => setAvailabilityFilter('cookable')}
            aria-pressed={availabilityFilter === 'cookable'}
            className={[
              'min-h-[36px] rounded-full border px-3 py-1 text-sm font-medium transition-colors',
              availabilityFilter === 'cookable'
                ? 'border-primary-600 bg-primary-600 text-white dark:border-primary-500 dark:bg-primary-500'
                : 'border-ui-border bg-white text-ui-text-secondary hover:bg-ui-bg-secondary dark:border-ui-dark-border dark:bg-ui-dark-bg dark:text-ui-dark-text-secondary dark:hover:bg-ui-dark-bg-secondary',
            ].join(' ')}
          >
            {t('recipes.filterCookable')}
          </button>
          <button
            type="button"
            onClick={() => setAvailabilityFilter('expiring')}
            aria-pressed={availabilityFilter === 'expiring'}
            className={[
              'min-h-[36px] rounded-full border px-3 py-1 text-sm font-medium transition-colors',
              availabilityFilter === 'expiring'
                ? 'border-primary-600 bg-primary-600 text-white dark:border-primary-500 dark:bg-primary-500'
                : 'border-ui-border bg-white text-ui-text-secondary hover:bg-ui-bg-secondary dark:border-ui-dark-border dark:bg-ui-dark-bg dark:text-ui-dark-text-secondary dark:hover:bg-ui-dark-bg-secondary',
            ].join(' ')}
          >
            {t('recipes.filterExpiring')}
          </button>
        </div>

        {availableTags.length > 0 && (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setSelectedTag(null)}
              aria-pressed={selectedTag === null}
              className={[
                'min-h-[36px] rounded-full border px-3 py-1 text-sm font-medium transition-colors',
                selectedTag === null
                  ? 'border-primary-600 bg-primary-600 text-white dark:border-primary-500 dark:bg-primary-500'
                  : 'border-ui-border bg-white text-ui-text-secondary hover:bg-ui-bg-secondary dark:border-ui-dark-border dark:bg-ui-dark-bg dark:text-ui-dark-text-secondary dark:hover:bg-ui-dark-bg-secondary',
              ].join(' ')}
            >
              {t('recipes.allTags')}
            </button>
            {availableTags.map((tag) => {
              const active = selectedTag === tag
              return (
                <button
                  key={tag}
                  type="button"
                  onClick={() => handleTagSelect(tag)}
                  aria-pressed={active}
                  className={[
                    'min-h-[36px] rounded-full border px-3 py-1 text-sm font-medium transition-colors',
                    active
                      ? 'border-primary-600 bg-primary-600 text-white dark:border-primary-500 dark:bg-primary-500'
                      : 'border-ui-border bg-white text-ui-text-secondary hover:bg-ui-bg-secondary dark:border-ui-dark-border dark:bg-ui-dark-bg dark:text-ui-dark-text-secondary dark:hover:bg-ui-dark-bg-secondary',
                  ].join(' ')}
                >
                  {tag}
                </button>
              )
            })}
          </div>
        )}
      </div>

      {isLoadingList ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
        </div>
      ) : query.isError ? (
        <div
          role="alert"
          className="flex flex-col items-center justify-center gap-3 rounded-ui border border-ui-border px-6 py-10 text-center dark:border-ui-dark-border"
        >
          <p className="text-base font-medium text-ui-text dark:text-ui-dark-text">
            {errorText(query.error, t('recipes.loadError'))}
          </p>
          <Button type="button" variant="secondary" onClick={() => query.refetch()}>
            {t('common.tryAgain')}
          </Button>
        </div>
      ) : visibleRecipes.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-ui border border-dashed border-ui-border px-6 py-12 text-center dark:border-ui-dark-border">
          <p className="text-lg font-semibold text-ui-text dark:text-ui-dark-text">
            {t(hasFilters ? 'recipes.noMatchesTitle' : 'recipes.emptyTitle')}
          </p>
          <p className="mt-1 max-w-md text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
            {t(hasFilters ? 'recipes.noMatchesSubtitle' : 'recipes.emptySubtitle')}
          </p>
          <div className="mt-4">
            {hasFilters ? (
              <Button
                type="button"
                variant="secondary"
                onClick={() => {
                  setSearch('')
                  setSelectedTag(null)
                  setAvailabilityFilter('all')
                }}
              >
                {t('recipes.clearFilters')}
              </Button>
            ) : (
              <Button type="button" variant="primary" onClick={() => setCreateOpen(true)}>
                {t('recipes.newRecipe')}
              </Button>
            )}
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {visibleRecipes.map((recipe) => (
            <RecipeCard
              key={recipe.id}
              recipe={recipe}
              availability={availabilityById.get(recipe.id)}
            />
          ))}
        </div>
      )}

      <RecipeFormSheet open={createOpen} onClose={() => setCreateOpen(false)} />
      <ImportRecipeSheet open={importOpen} onClose={() => setImportOpen(false)} />
    </main>
  )
}

export default function RecipesPage() {
  // `useSearchParams` (the `?filter=` query param from the fridge entry) opts the page out of
  // static rendering unless wrapped in a Suspense boundary.
  return (
    <Suspense fallback={null}>
      <RecipesPageContent />
    </Suspense>
  )
}

'use client'

/**
 * IngredientLinkSheet (RC7 / CL8)
 * Lets the cook explicitly link or unlink a recipe ingredient to a generic product via search.
 * No automatic guessing on manual edit.
 */

import React, { useEffect, useState } from 'react'
import Badge from '@/components/ui/Badge'
import BottomSheet from '@/components/ui/BottomSheet'
import Button from '@/components/ui/Button'
import { fieldInputClass } from '@/components/ui/formStyles'
import { useProductSearch } from '@/hooks/useProducts'
import { useLinkIngredientProduct } from '@/hooks/useRecipes'
import { useToast } from '@/hooks/useToast'
import { displayName } from '@/lib/displayName'
import { useErrorText } from '@/lib/errorText'
import { unitLabel, useT } from '@/lib/i18n'
import type { ProductMaster } from '@/types/product'
import type { RecipeIngredient } from '@/types/recipe'

export interface IngredientLinkSheetProps {
  open: boolean
  onClose: () => void
  recipeId: string
  ingredient: RecipeIngredient | null
}

export function IngredientLinkSheet({
  open,
  onClose,
  recipeId,
  ingredient,
}: IngredientLinkSheetProps) {
  const { t, language } = useT()
  const toast = useToast()
  const errorText = useErrorText()
  const [term, setTerm] = useState('')
  const search = useProductSearch(term)
  const linkMutation = useLinkIngredientProduct()

  useEffect(() => {
    if (open) {
      setTerm('')
    }
  }, [open, ingredient?.id])

  if (!ingredient) return null

  const handleSelect = async (product: ProductMaster) => {
    const label = displayName(product.display_names, product.canonical_name, language)
    try {
      await linkMutation.mutateAsync({
        recipeId,
        ingredientId: ingredient.id,
        body: { product_id: product.id },
      })
      toast.success(t('recipes.linkSheet.linkedToast', { name: label }))
      onClose()
    } catch (error) {
      toast.error(errorText(error, t('recipes.linkSheet.linkError')))
    }
  }

  const handleUnlink = async () => {
    try {
      await linkMutation.mutateAsync({
        recipeId,
        ingredientId: ingredient.id,
        body: { product_id: null },
      })
      toast.success(t('recipes.linkSheet.unlinkedToast'))
      onClose()
    } catch (error) {
      toast.error(errorText(error, t('recipes.linkSheet.linkError')))
    }
  }

  const trimmed = term.trim()
  const products = search.data ?? []

  return (
    <BottomSheet open={open} onClose={onClose} title={t('recipes.linkSheet.title')}>
      <div className="space-y-4">
        <p className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
          {t('recipes.linkSheet.ingredientLabel', { name: ingredient.name })}
        </p>

        {ingredient.product_id && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-ui border border-ui-border bg-ui-bg-secondary p-3 dark:border-ui-dark-border dark:bg-ui-dark-bg-secondary">
            <span className="text-sm font-medium text-ui-text dark:text-ui-dark-text">
              {t('recipes.linkSheet.currentLink', {
                name: ingredient.product_name ?? ingredient.product_id,
              })}
            </span>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              loading={linkMutation.isPending}
              onClick={handleUnlink}
            >
              {t('recipes.linkSheet.unlink')}
            </Button>
          </div>
        )}

        <input
          type="search"
          value={term}
          onChange={(event) => setTerm(event.target.value)}
          placeholder={t('recipes.linkSheet.searchPlaceholder')}
          aria-label={t('recipes.linkSheet.searchPlaceholder')}
          className={fieldInputClass}
          autoFocus
        />

        {trimmed.length === 0 ? (
          <p className="text-sm text-ui-text-tertiary dark:text-ui-dark-text-tertiary">
            {t('recipes.linkSheet.searchHint')}
          </p>
        ) : search.isFetching && products.length === 0 ? (
          <p className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
            {t('recipes.linkSheet.searching')}
          </p>
        ) : search.settled && products.length === 0 ? (
          <p className="text-sm text-ui-text-secondary dark:text-ui-dark-text-secondary">
            {t('recipes.linkSheet.noProducts')}
          </p>
        ) : (
          <ul className="space-y-2">
            {products.map((product) => {
              const name = displayName(product.display_names, product.canonical_name, language)
              return (
                <li key={product.id}>
                  <button
                    type="button"
                    disabled={linkMutation.isPending}
                    onClick={() => handleSelect(product)}
                    className="flex min-h-touch w-full items-center justify-between gap-3 rounded-ui border border-ui-border px-3 py-2 text-left hover:bg-ui-bg-secondary disabled:opacity-50 dark:border-ui-dark-border dark:hover:bg-ui-dark-bg-secondary"
                  >
                    <span className="min-w-0 truncate text-base text-ui-text dark:text-ui-dark-text">
                      {name}
                    </span>
                    <Badge variant="default" size="sm">
                      {unitLabel(product.default_unit, t)}
                    </Badge>
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </BottomSheet>
  )
}

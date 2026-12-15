'use client'

/**
 * ProductSearch
 * Find an existing product by name, or say it is a new one.
 *
 * Extracted from QuickAddSheet so the receipt review row can offer the same control
 * (H15). Interactive search is one of the two places string similarity still belongs:
 * a person makes the final choice, so a near miss costs a glance rather than a wrong
 * product learned for ever.
 */

import { useMemo } from 'react'
import {
  fieldInputClass,
  fieldLabelClass,
} from '@/components/ui/formStyles'
import { useProductList, useProductSearch } from '@/hooks/useProducts'
import { categoryName, displayName } from '@/lib/displayName'
import { useT } from '@/lib/i18n'
import { useLanguage } from '@/lib/language'
import type { Category } from '@/types/category'
import type { ProductMaster } from '@/types/product'

export interface ProductSearchProps {
  categories: Category[]
  onPickExisting: (product: ProductMaster) => void
  /** Called with the typed name when the cook says this is a new product. */
  onPickNew: (name: string) => void
  /**
   * Controlled by the caller so the term survives the caller's own navigation -
   * QuickAddSheet's Back button returns to a search box that still has the text in it.
   */
  term: string
  onTermChange: (term: string) => void
  /** When browsing before typing, show this category's group first (RV2). */
  preferredCategory?: string | null
  /** Label for the "new product" entry; defaults to the Quick Add wording. */
  newLabel?: (term: string) => string
  inputId?: string
  placeholder?: string
}

/** True when any of the product's known names (canonical or any language) equals `term`. */
function productMatchesName(product: ProductMaster, term: string): boolean {
  const needle = term.trim().toLowerCase()
  if (!needle) return false
  if (product.canonical_name.trim().toLowerCase() === needle) return true
  if (product.display_names) {
    for (const value of Object.values(product.display_names)) {
      if (value.trim().toLowerCase() === needle) return true
    }
  }
  return false
}

export function ProductSearch({
  categories,
  onPickExisting,
  onPickNew,
  term,
  onTermChange,
  preferredCategory,
  newLabel,
  inputId = 'product-search',
  placeholder,
}: ProductSearchProps) {
  const allProducts = useProductList()
  const search = useProductSearch(term)
  const [language] = useLanguage()
  const { t } = useT()
  const effectiveNewLabel = newLabel ?? ((term: string) => t('productSearch.createNew', { term }))
  const effectivePlaceholder = placeholder ?? t('productSearch.placeholder')

  const categoryById = useMemo(
    () => new Map(categories.map((category) => [category.id, category])),
    [categories]
  )

  const trimmed = term.trim()
  const results = trimmed && search.settled ? (search.data ?? []) : []
  // Offering "new" for a name that already exists (in any language) is how duplicates got
  // made - and so is offering it before the search for *this* word has answered (H25, RV2).
  const exactMatch = results.some((product) => productMatchesName(product, trimmed))
  const offerNew = Boolean(trimmed) && search.settled && !exactMatch

  const groupedAll = useMemo(() => {
    const items = allProducts?.data ?? []
    if (trimmed || items.length === 0) return []
    const byCategory = new Map<string, ProductMaster[]>()
    for (const product of items) {
      const list = byCategory.get(product.category) ?? []
      list.push(product)
      byCategory.set(product.category, list)
    }
    const orderedIds: string[] = []
    const seen = new Set<string>()
    if (preferredCategory && byCategory.has(preferredCategory)) {
      orderedIds.push(preferredCategory)
      seen.add(preferredCategory)
    }
    const sortedCats = [...categories].sort((a, b) => a.sort_order - b.sort_order)
    for (const cat of sortedCats) {
      if (!seen.has(cat.id) && byCategory.has(cat.id)) {
        orderedIds.push(cat.id)
        seen.add(cat.id)
      }
    }
    for (const catId of Array.from(byCategory.keys())) {
      if (!seen.has(catId)) orderedIds.push(catId)
    }
    return orderedIds.map((catId) => {
      const cat = categoryById.get(catId)
      const label = cat ? `${cat.icon ?? ''} ${categoryName(cat, language)}`.trim() : catId
      const products = [...(byCategory.get(catId) ?? [])].sort((a, b) =>
        displayName(a.display_names, a.canonical_name, language).localeCompare(
          displayName(b.display_names, b.canonical_name, language)
        )
      )
      return { id: catId, label, products }
    })
  }, [allProducts?.data, categories, categoryById, language, preferredCategory, trimmed])

  return (
    <>
      <label htmlFor={inputId} className={fieldLabelClass}>
        {t('productSearch.label')}
      </label>
      <input
        id={inputId}
        type="search"
        autoComplete="off"
        value={term}
        onChange={(event) => onTermChange(event.target.value)}
        placeholder={effectivePlaceholder}
        className={`${fieldInputClass} mt-1`}
      />
      {trimmed ? (
        <ul className="mt-3 flex flex-col gap-2">
          {results.map((product) => {
            const name = displayName(product.display_names, product.canonical_name, language)
            return (
              <li key={product.id}>
                <button
                  type="button"
                  aria-label={name}
                  onClick={() => onPickExisting(product)}
                  className="flex w-full min-h-touch items-center gap-2 rounded-ui border border-ui-border dark:border-ui-dark-border px-3 text-left text-ui-text dark:text-ui-dark-text"
                >
                  <span aria-hidden="true">
                    {categoryById.get(product.category)?.icon ?? ''}
                  </span>
                  {name}
                </button>
              </li>
            )
          })}
          {offerNew && (
            <li>
              <button
                type="button"
                onClick={() => onPickNew(trimmed)}
                className="flex w-full min-h-touch items-center rounded-ui border border-dashed border-ui-border dark:border-ui-dark-border px-3 text-left text-ui-text dark:text-ui-dark-text"
              >
                {effectiveNewLabel(trimmed)}
              </button>
            </li>
          )}
        </ul>
      ) : (
        <div className="mt-3 flex flex-col gap-3">
          {groupedAll.map((group) => (
            <div key={group.id}>
              <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-ui-text-secondary dark:text-ui-dark-text-secondary">
                {group.label}
              </p>
              <ul className="flex flex-col gap-2">
                {group.products.map((product) => {
                  const name = displayName(product.display_names, product.canonical_name, language)
                  return (
                    <li key={product.id}>
                      <button
                        type="button"
                        aria-label={name}
                        onClick={() => onPickExisting(product)}
                        className="flex w-full min-h-touch items-center gap-2 rounded-ui border border-ui-border dark:border-ui-dark-border px-3 text-left text-ui-text dark:text-ui-dark-text"
                      >
                        <span aria-hidden="true">
                          {categoryById.get(product.category)?.icon ?? ''}
                        </span>
                        {name}
                      </button>
                    </li>
                  )
                })}
              </ul>
            </div>
          ))}
        </div>
      )}
    </>
  )
}

export default ProductSearch

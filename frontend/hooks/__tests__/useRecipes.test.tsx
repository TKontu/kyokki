/**
 * TanStack Query hooks for recipes (RC7).
 */

import React from 'react'
import { renderHook, waitFor, act } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import recipesAPI from '@/lib/api/recipes'
import {
  recipeKeys,
  useRecipeList,
  useRecipe,
  useCreateRecipe,
  useUpdateRecipe,
  useDeleteRecipe,
  useLinkIngredientProduct,
} from '../useRecipes'
import type { Recipe } from '@/types/recipe'

jest.mock('@/lib/api/recipes', () => ({
  __esModule: true,
  default: {
    listRecipes: jest.fn(),
    getRecipe: jest.fn(),
    createRecipe: jest.fn(),
    updateRecipe: jest.fn(),
    deleteRecipe: jest.fn(),
    linkIngredientProduct: jest.fn(),
  },
}))

const mockedAPI = recipesAPI as jest.Mocked<typeof recipesAPI>

const SAMPLE_RECIPE: Recipe = {
  id: 'rec-1',
  name: 'Makaronilaatikko',
  description: null,
  servings: 4,
  scaled_servings: null,
  total_time_minutes: 60,
  active_time_minutes: 20,
  difficulty: 'easy',
  tags: ['arki'],
  source: 'manual',
  source_url: null,
  source_id: null,
  source_hash: null,
  language: 'fi',
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  sections: [],
  steps: [],
  ingredients: [],
}

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const Wrapper = ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { queryClient, Wrapper }
}

beforeEach(() => {
  jest.clearAllMocks()
})

describe('useRecipes hooks', () => {
  it('fetches the recipe list with filters', async () => {
    mockedAPI.listRecipes.mockResolvedValue([SAMPLE_RECIPE])
    const { Wrapper } = createWrapper()

    const { result } = renderHook(() => useRecipeList({ q: 'makaroni', tag: 'arki' }), {
      wrapper: Wrapper,
    })

    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(mockedAPI.listRecipes).toHaveBeenCalledWith({ q: 'makaroni', tag: 'arki' })
    expect(result.current.data).toEqual([SAMPLE_RECIPE])
  })

  it('fetches a recipe detail with optional servings', async () => {
    mockedAPI.getRecipe.mockResolvedValue({ ...SAMPLE_RECIPE, scaled_servings: 8 })
    const { Wrapper } = createWrapper()

    const { result } = renderHook(() => useRecipe('rec-1', 8), { wrapper: Wrapper })

    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(mockedAPI.getRecipe).toHaveBeenCalledWith('rec-1', 8)
    expect(result.current.data?.scaled_servings).toBe(8)
  })

  it('invalidates recipe queries on create, update, delete, and link', async () => {
    mockedAPI.createRecipe.mockResolvedValue(SAMPLE_RECIPE)
    mockedAPI.updateRecipe.mockResolvedValue(SAMPLE_RECIPE)
    mockedAPI.deleteRecipe.mockResolvedValue(undefined)
    mockedAPI.linkIngredientProduct.mockResolvedValue({
      id: 'ing-1',
      section_id: null,
      step_id: null,
      order: 0,
      name: 'Maito',
      amount: 5,
      unit: 'dl',
      note: null,
      optional: false,
      ingredient_id: null,
      product_id: 'prod-1',
      product_name: 'Milk',
      link_source: 'cook',
      sub_recipe_id: null,
    })

    const { queryClient, Wrapper } = createWrapper()
    const invalidate = jest.spyOn(queryClient, 'invalidateQueries')

    const { result: create } = renderHook(() => useCreateRecipe(), { wrapper: Wrapper })
    await act(async () => {
      await create.current.mutateAsync({ name: 'Makaronilaatikko', servings: 4 })
    })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: recipeKeys.all })

    invalidate.mockClear()
    const { result: update } = renderHook(() => useUpdateRecipe(), { wrapper: Wrapper })
    await act(async () => {
      await update.current.mutateAsync({ id: 'rec-1', data: { name: 'Uusi nimi' } })
    })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: recipeKeys.all })

    invalidate.mockClear()
    const { result: link } = renderHook(() => useLinkIngredientProduct(), { wrapper: Wrapper })
    await act(async () => {
      await link.current.mutateAsync({
        recipeId: 'rec-1',
        ingredientId: 'ing-1',
        body: { product_id: 'prod-1' },
      })
    })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: recipeKeys.all })

    invalidate.mockClear()
    const { result: del } = renderHook(() => useDeleteRecipe(), { wrapper: Wrapper })
    await act(async () => {
      await del.current.mutateAsync('rec-1')
    })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: recipeKeys.all })
  })
})

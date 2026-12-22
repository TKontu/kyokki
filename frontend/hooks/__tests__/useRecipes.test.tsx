/**
 * TanStack Query hooks for recipes (RC7).
 */

import React from 'react'
import { renderHook, waitFor, act } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { consumptionLogKeys } from '@/hooks/useConsumptionLog'
import { inventoryKeys } from '@/hooks/useInventory'
import recipesAPI from '@/lib/api/recipes'
import {
  recipeKeys,
  useRecipeList,
  useCookableRecipes,
  useRecipe,
  useRecipeAvailability,
  useCreateRecipe,
  useImportRecipe,
  useUpdateRecipe,
  useDeleteRecipe,
  useLinkIngredientProduct,
  useCookRecipe,
  useIngredientSwaps,
  useConfirmIngredientSwap,
  useForgetIngredientSwap,
} from '../useRecipes'
import type {
  Recipe,
  RecipeAvailability,
  RecipeCookResponse,
  RecipeImportResponse,
  RecipeSwapListResponse,
} from '@/types/recipe'

jest.mock('@/lib/api/recipes', () => ({
  __esModule: true,
  default: {
    listRecipes: jest.fn(),
    listCookableRecipes: jest.fn(),
    getRecipe: jest.fn(),
    getRecipeAvailability: jest.fn(),
    createRecipe: jest.fn(),
    importRecipe: jest.fn(),
    updateRecipe: jest.fn(),
    deleteRecipe: jest.fn(),
    linkIngredientProduct: jest.fn(),
    cookRecipe: jest.fn(),
    getIngredientSwaps: jest.fn(),
    confirmIngredientSwap: jest.fn(),
    forgetIngredientSwap: jest.fn(),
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

  it('fetches cookable recipes with strategy and servings', async () => {
    const sampleAvailability: RecipeAvailability = {
      recipe_id: 'rec-1',
      recipe_name: 'Makaronilaatikko',
      servings: 4,
      scaled_servings: null,
      cookable: true,
      available_ratio: 1,
      required_count: 2,
      available_count: 2,
      partial_count: 0,
      missing_count: 0,
      unlinked_count: 0,
      expiring_score: 0.5,
      ingredients: [],
    }
    mockedAPI.listCookableRecipes.mockResolvedValue([sampleAvailability])
    const { Wrapper } = createWrapper()

    const { result } = renderHook(() => useCookableRecipes({ strategy: 'expiring' }), {
      wrapper: Wrapper,
    })

    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(mockedAPI.listCookableRecipes).toHaveBeenCalledWith({ strategy: 'expiring' })
    expect(result.current.data).toEqual([sampleAvailability])
  })

  it('fetches single recipe availability for requested servings', async () => {
    const sampleAvailability: RecipeAvailability = {
      recipe_id: 'rec-1',
      recipe_name: 'Makaronilaatikko',
      servings: 4,
      scaled_servings: 6,
      cookable: false,
      available_ratio: 0.5,
      required_count: 2,
      available_count: 1,
      partial_count: 1,
      missing_count: 0,
      unlinked_count: 0,
      expiring_score: 0,
      ingredients: [],
    }
    mockedAPI.getRecipeAvailability.mockResolvedValue(sampleAvailability)
    const { Wrapper } = createWrapper()

    const { result } = renderHook(() => useRecipeAvailability('rec-1', 6), {
      wrapper: Wrapper,
    })

    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(mockedAPI.getRecipeAvailability).toHaveBeenCalledWith('rec-1', 6)
    expect(result.current.data).toEqual(sampleAvailability)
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

  it('useCookRecipe skips invalidation on dry_run and invalidates recipes, inventory, and undo on real cook', async () => {
    const dryResponse: RecipeCookResponse = {
      session_id: null,
      recipe_id: 'rec-1',
      recipe_name: 'Makaronilaatikko',
      servings: 4,
      dry_run: true,
      batch_id: null,
      deductions: [],
      shortages: [],
      swaps: [],
      cooked_at: null,
    }
    const realResponse: RecipeCookResponse = {
      ...dryResponse,
      session_id: 'sess-1',
      dry_run: false,
      batch_id: 'batch-1',
      cooked_at: '2026-10-01T12:00:00Z',
    }
    mockedAPI.cookRecipe
      .mockResolvedValueOnce(dryResponse)
      .mockResolvedValueOnce(realResponse)

    const { queryClient, Wrapper } = createWrapper()
    const invalidate = jest.spyOn(queryClient, 'invalidateQueries')

    const { result } = renderHook(() => useCookRecipe(), { wrapper: Wrapper })

    await act(async () => {
      await result.current.mutateAsync({
        id: 'rec-1',
        body: { servings: 4, dry_run: true },
      })
    })
    expect(mockedAPI.cookRecipe).toHaveBeenCalledWith(
      'rec-1',
      { servings: 4, dry_run: true },
      { idempotencyKey: undefined }
    )
    expect(invalidate).not.toHaveBeenCalled()

    await act(async () => {
      await result.current.mutateAsync({
        id: 'rec-1',
        body: { servings: 4, dry_run: false, allow_partial: true },
        idempotencyKey: 'cook-key-1',
      })
    })
    expect(mockedAPI.cookRecipe).toHaveBeenLastCalledWith(
      'rec-1',
      { servings: 4, dry_run: false, allow_partial: true },
      { idempotencyKey: 'cook-key-1' }
    )
    expect(invalidate).toHaveBeenCalledWith({ queryKey: recipeKeys.all })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: inventoryKeys.all })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: consumptionLogKeys.all })
  })

  it('useIngredientSwaps passes suggest=false by default and suggest=true when requested', async () => {
    const sampleSwaps: RecipeSwapListResponse = {
      recipe_id: 'rec-1',
      ingredient_id: 'ing-1',
      ingredient_name: 'Kermaviili',
      candidates: [],
    }
    mockedAPI.getIngredientSwaps.mockResolvedValue(sampleSwaps)
    const { Wrapper } = createWrapper()

    const { result: base } = renderHook(() => useIngredientSwaps('rec-1', 'ing-1'), {
      wrapper: Wrapper,
    })
    await waitFor(() => expect(base.current.isSuccess).toBe(true))
    expect(mockedAPI.getIngredientSwaps).toHaveBeenCalledWith('rec-1', 'ing-1', {
      suggest: false,
    })

    const { result: ai } = renderHook(
      () => useIngredientSwaps('rec-1', 'ing-1', { suggest: true }),
      { wrapper: Wrapper }
    )
    await waitFor(() => expect(ai.current.isSuccess).toBe(true))
    expect(mockedAPI.getIngredientSwaps).toHaveBeenCalledWith('rec-1', 'ing-1', {
      suggest: true,
    })
  })

  it('useConfirmIngredientSwap and useForgetIngredientSwap invalidate recipeKeys.all', async () => {
    mockedAPI.confirmIngredientSwap.mockResolvedValue({
      id: 'swap-1',
      recipe_ingredient_id: 'ing-1',
      product_id: 'prod-2',
      product_name: 'Crème fraîche',
      product_name_fi: 'Ranskankerma',
      ratio: 1,
      confirmed_at: '2026-10-01T12:00:00Z',
    })
    mockedAPI.forgetIngredientSwap.mockResolvedValue(undefined)

    const { queryClient, Wrapper } = createWrapper()
    const invalidate = jest.spyOn(queryClient, 'invalidateQueries')

    const { result: confirm } = renderHook(() => useConfirmIngredientSwap(), {
      wrapper: Wrapper,
    })
    await act(async () => {
      await confirm.current.mutateAsync({
        recipeId: 'rec-1',
        ingredientId: 'ing-1',
        body: { product_id: 'prod-2', ratio: 1 },
      })
    })
    expect(mockedAPI.confirmIngredientSwap).toHaveBeenCalledWith('rec-1', 'ing-1', {
      product_id: 'prod-2',
      ratio: 1,
    })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: recipeKeys.all })

    invalidate.mockClear()
    const { result: forget } = renderHook(() => useForgetIngredientSwap(), {
      wrapper: Wrapper,
    })
    await act(async () => {
      await forget.current.mutateAsync({
        recipeId: 'rec-1',
        ingredientId: 'ing-1',
        swapId: 'swap-1',
      })
    })
    expect(mockedAPI.forgetIngredientSwap).toHaveBeenCalledWith('rec-1', 'ing-1', 'swap-1')
    expect(invalidate).toHaveBeenCalledWith({ queryKey: recipeKeys.all })
  })

  it('useImportRecipe skips invalidation on dry_run and unchanged, invalidates on create/update', async () => {
    const basePreview: RecipeImportResponse['preview'] = {
      name: 'Makaronilaatikko',
      description: null,
      servings: 4,
      total_time_minutes: 60,
      active_time_minutes: 20,
      difficulty: 'easy',
      tags: ['arki'],
      source_url: null,
      source_id: 'src-1',
      source_hash: 'sha256:1',
      language: 'fi',
      sections: [],
      steps: [],
      ingredients: [],
    }
    const dryResponse: RecipeImportResponse = {
      action: 'create',
      dry_run: true,
      recipe: null,
      preview: basePreview,
      unlinked_ingredients: [],
      warnings: [],
    }
    const unchangedResponse: RecipeImportResponse = {
      action: 'unchanged',
      dry_run: false,
      recipe: SAMPLE_RECIPE,
      preview: basePreview,
      unlinked_ingredients: [],
      warnings: [],
    }
    const createdResponse: RecipeImportResponse = {
      action: 'create',
      dry_run: false,
      recipe: SAMPLE_RECIPE,
      preview: basePreview,
      unlinked_ingredients: [],
      warnings: [],
    }

    mockedAPI.importRecipe
      .mockResolvedValueOnce(dryResponse)
      .mockResolvedValueOnce(unchangedResponse)
      .mockResolvedValueOnce(createdResponse)

    const { queryClient, Wrapper } = createWrapper()
    const invalidate = jest.spyOn(queryClient, 'invalidateQueries')

    const { result } = renderHook(() => useImportRecipe(), { wrapper: Wrapper })

    await act(async () => {
      await result.current.mutateAsync({
        format: 'json_ld',
        payload: { '@type': 'Recipe', name: 'Makaronilaatikko' },
        dry_run: true,
      })
    })
    expect(invalidate).not.toHaveBeenCalled()

    await act(async () => {
      await result.current.mutateAsync({
        format: 'json_ld',
        payload: { '@type': 'Recipe', name: 'Makaronilaatikko' },
        dry_run: false,
      })
    })
    expect(invalidate).not.toHaveBeenCalled()

    await act(async () => {
      await result.current.mutateAsync({
        format: 'json_ld',
        payload: { '@type': 'Recipe', name: 'Makaronilaatikko' },
        dry_run: false,
      })
    })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: recipeKeys.all })
  })
})

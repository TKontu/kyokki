/**
 * useRecipes Hook (RC7)
 * TanStack Query hooks for native recipes backed by the RC1 `/api/recipes` API.
 */

import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { consumptionLogKeys } from '@/hooks/useConsumptionLog'
import { inventoryKeys } from '@/hooks/useInventory'
import { useListPollInterval } from '@/hooks/useListPollInterval'
import recipesAPI from '@/lib/api/recipes'
import type {
  CookableRecipesParams,
  IngredientProductLinkRequest,
  RecipeCookRequest,
  RecipeCreate,
  RecipeImportRequest,
  RecipeListParams,
  RecipeSwapIn,
  RecipeUpdate,
} from '@/types/recipe'

export const recipeKeys = {
  all: ['recipes'] as const,
  lists: () => [...recipeKeys.all, 'list'] as const,
  list: (params?: RecipeListParams) => [...recipeKeys.lists(), params] as const,
  details: () => [...recipeKeys.all, 'detail'] as const,
  detail: (id: string, servings?: number) =>
    [...recipeKeys.details(), id, servings ?? null] as const,
  cookables: () => [...recipeKeys.all, 'cookable'] as const,
  cookable: (params?: CookableRecipesParams) => [...recipeKeys.cookables(), params] as const,
  availabilities: () => [...recipeKeys.all, 'availability'] as const,
  availability: (id: string, servings?: number) =>
    [...recipeKeys.availabilities(), id, servings ?? null] as const,
  swaps: () => [...recipeKeys.all, 'swaps'] as const,
  ingredientSwaps: (recipeId: string, ingredientId: string, suggest = false) =>
    [...recipeKeys.swaps(), recipeId, ingredientId, suggest] as const,
}

/** Query: list recipes with optional search (`q`), `tag`, and `product_id` filters. */
export function useRecipeList(params?: RecipeListParams) {
  const refetchInterval = useListPollInterval()
  return useQuery({
    queryKey: recipeKeys.list(params),
    queryFn: () => recipesAPI.listRecipes(params),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    refetchInterval,
  })
}

/** Query: single recipe detail, optionally scaled to `servings`. */
export function useRecipe(id: string | null, servings?: number) {
  return useQuery({
    queryKey: recipeKeys.detail(id ?? '', servings),
    queryFn: () => recipesAPI.getRecipe(id as string, servings),
    enabled: Boolean(id),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
  })
}

/** Query: rank recipes by stock availability or expiring-stock usage (RC3). */
export function useCookableRecipes(params?: CookableRecipesParams) {
  const refetchInterval = useListPollInterval()
  return useQuery({
    queryKey: recipeKeys.cookable(params),
    queryFn: () => recipesAPI.listCookableRecipes(params),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    refetchInterval,
  })
}

/** Query: per-ingredient stock availability for a single recipe (RC3). */
export function useRecipeAvailability(id: string | null, servings?: number) {
  return useQuery({
    queryKey: recipeKeys.availability(id ?? '', servings),
    queryFn: () => recipesAPI.getRecipeAvailability(id as string, servings),
    enabled: Boolean(id),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
  })
}

/** Mutation: create a new recipe. */
export function useCreateRecipe() {
  const queryClient = useQueryClient()

  return useMutation({
    meta: { label: 'status.action.save' },
    mutationFn: (data: RecipeCreate) => recipesAPI.createRecipe(data),
    retry: false,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: recipeKeys.all })
    },
  })
}

/**
 * Mutation: import a recipe (dry-run preview or save) via POST /api/recipes/import (RC2).
 * Invalidates recipe queries only when a real import creates or updates a recipe.
 */
export function useImportRecipe() {
  const queryClient = useQueryClient()

  return useMutation({
    meta: { label: 'status.action.save' },
    mutationFn: (body: RecipeImportRequest) => recipesAPI.importRecipe(body),
    retry: false,
    onSuccess: (result) => {
      if (!result.dry_run && result.action !== 'unchanged') {
        queryClient.invalidateQueries({ queryKey: recipeKeys.all })
      }
    },
  })
}

/** Mutation: update an existing recipe. */
export function useUpdateRecipe() {
  const queryClient = useQueryClient()

  return useMutation({
    meta: { label: 'status.action.save' },
    mutationFn: ({ id, data }: { id: string; data: RecipeUpdate }) =>
      recipesAPI.updateRecipe(id, data),
    retry: false,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: recipeKeys.all })
    },
  })
}

/** Mutation: delete a recipe. */
export function useDeleteRecipe() {
  const queryClient = useQueryClient()

  return useMutation({
    meta: { label: 'status.action.delete' },
    mutationFn: (id: string) => recipesAPI.deleteRecipe(id),
    retry: false,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: recipeKeys.all })
    },
  })
}

/** Mutation: link or unlink an ingredient to a generic product (CL8). */
export function useLinkIngredientProduct() {
  const queryClient = useQueryClient()

  return useMutation({
    meta: { label: 'status.action.save' },
    mutationFn: ({
      recipeId,
      ingredientId,
      body,
    }: {
      recipeId: string
      ingredientId: string
      body: IngredientProductLinkRequest
    }) => recipesAPI.linkIngredientProduct(recipeId, ingredientId, body),
    retry: false,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: recipeKeys.all })
    },
  })
}

/**
 * Mutation: cook a recipe or run a dry-run preview (RC4).
 * A dry run does not mutate stock, so caches are only invalidated on an applied cook.
 */
export function useCookRecipe() {
  const queryClient = useQueryClient()

  return useMutation({
    meta: { label: 'status.action.cook' },
    mutationFn: ({
      id,
      body,
      idempotencyKey,
    }: {
      id: string
      body: RecipeCookRequest
      idempotencyKey?: string
    }) => recipesAPI.cookRecipe(id, body, { idempotencyKey }),
    retry: false,
    onSuccess: (result) => {
      if (result.dry_run) return
      queryClient.invalidateQueries({ queryKey: recipeKeys.all })
      queryClient.invalidateQueries({ queryKey: inventoryKeys.all })
      queryClient.invalidateQueries({ queryKey: consumptionLogKeys.all })
    },
  })
}

/** Query: ranked swap candidates for one recipe ingredient (RC6). */
export function useIngredientSwaps(
  recipeId: string | null,
  ingredientId: string | null,
  options?: { suggest?: boolean; enabled?: boolean }
) {
  const suggest = Boolean(options?.suggest)
  return useQuery({
    queryKey: recipeKeys.ingredientSwaps(recipeId ?? '', ingredientId ?? '', suggest),
    queryFn: () =>
      recipesAPI.getIngredientSwaps(recipeId as string, ingredientId as string, { suggest }),
    enabled: Boolean(recipeId && ingredientId) && (options?.enabled ?? true),
    staleTime: suggest ? 0 : 30_000,
    retry: false,
  })
}

/**
 * Mutation: explicitly request LLM swap suggestions (`?suggest=true`) on user tap only (RC6).
 * Kept out of the query cache so cache invalidations, SSE events, or window focus never
 * trigger unsolicited LLM calls.
 */
export function useSuggestIngredientSwaps() {
  return useMutation({
    mutationFn: ({
      recipeId,
      ingredientId,
    }: {
      recipeId: string
      ingredientId: string
    }) => recipesAPI.getIngredientSwaps(recipeId, ingredientId, { suggest: true }),
    retry: false,
  })
}

/** Mutation: confirm (upsert) a swap for one recipe ingredient (RC6). */
export function useConfirmIngredientSwap() {
  const queryClient = useQueryClient()

  return useMutation({
    meta: { label: 'status.action.save' },
    mutationFn: ({
      recipeId,
      ingredientId,
      body,
    }: {
      recipeId: string
      ingredientId: string
      body: RecipeSwapIn
    }) => recipesAPI.confirmIngredientSwap(recipeId, ingredientId, body),
    retry: false,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: recipeKeys.all })
    },
  })
}

/** Mutation: forget a previously confirmed swap for one recipe ingredient (RC6). */
export function useForgetIngredientSwap() {
  const queryClient = useQueryClient()

  return useMutation({
    meta: { label: 'status.action.delete' },
    mutationFn: ({
      recipeId,
      ingredientId,
      swapId,
    }: {
      recipeId: string
      ingredientId: string
      swapId: string
    }) => recipesAPI.forgetIngredientSwap(recipeId, ingredientId, swapId),
    retry: false,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: recipeKeys.all })
    },
  })
}

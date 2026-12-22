/**
 * Recipes API (RC7)
 * CRUD and ingredient product linking over /api/recipes, mirroring
 * backend/app/api/endpoints/recipes.py (RC1).
 */

import apiClient from './client'
import type {
  CookableRecipesParams,
  IngredientProductLinkRequest,
  Recipe,
  RecipeAvailability,
  RecipeCookRequest,
  RecipeCookResponse,
  RecipeCreate,
  RecipeImportRequest,
  RecipeImportResponse,
  RecipeIngredient,
  RecipeListParams,
  RecipeSwapIn,
  RecipeSwapListResponse,
  RecipeSwapOut,
  RecipeUpdate,
} from '@/types/recipe'

/** List recipes with optional search (`q`), product link (`product_id`), and `tag` filters. */
export async function listRecipes(params?: RecipeListParams): Promise<Recipe[]> {
  return apiClient.get<Recipe[]>(
    '/recipes',
    params as Record<string, string | number | boolean | undefined>
  )
}

/** Get one recipe by ID, optionally scaling ingredient amounts to `servings`. */
export async function getRecipe(id: string, servings?: number): Promise<Recipe> {
  return apiClient.get<Recipe>(
    `/recipes/${id}`,
    servings !== undefined ? { servings } : undefined
  )
}

/** Create a new recipe with sections, steps, and auto-linked ingredients. */
export async function createRecipe(data: RecipeCreate): Promise<Recipe> {
  return apiClient.post<Recipe>('/recipes', data)
}

/** Import a recipe from schema.org JSON-LD or HowToCook Format 1 JSON (RC2). */
export async function importRecipe(body: RecipeImportRequest): Promise<RecipeImportResponse> {
  return apiClient.post<RecipeImportResponse>('/recipes/import', body)
}

/** Update recipe metadata and optionally replace sections, steps, or ingredients. */
export async function updateRecipe(id: string, data: RecipeUpdate): Promise<Recipe> {
  return apiClient.patch<Recipe>(`/recipes/${id}`, data)
}

/** Delete a recipe. */
export async function deleteRecipe(id: string): Promise<void> {
  return apiClient.delete<void>(`/recipes/${id}`)
}

/** Explicitly link or unlink a recipe ingredient to a generic product (CL8). */
export async function linkIngredientProduct(
  recipeId: string,
  ingredientId: string,
  body: IngredientProductLinkRequest
): Promise<RecipeIngredient> {
  return apiClient.put<RecipeIngredient>(
    `/recipes/${recipeId}/ingredients/${ingredientId}/product`,
    body
  )
}

/** Rank recipes by stock availability (`all`) or soon-expiring stock usage (`expiring`) (RC3). */
export async function listCookableRecipes(
  params?: CookableRecipesParams
): Promise<RecipeAvailability[]> {
  return apiClient.get<RecipeAvailability[]>(
    '/recipes/cookable',
    params as Record<string, string | number | boolean | undefined>
  )
}

/** Get per-ingredient stock availability and shortage details for a single recipe (RC3). */
export async function getRecipeAvailability(
  id: string,
  servings?: number
): Promise<RecipeAvailability> {
  return apiClient.get<RecipeAvailability>(
    `/recipes/${id}/availability`,
    servings !== undefined ? { servings } : undefined
  )
}

/** Cook a recipe (or dry-run it) with FEFO deduction, undo batching, and idempotency (RC4). */
export async function cookRecipe(
  id: string,
  body: RecipeCookRequest,
  options?: { idempotencyKey?: string }
): Promise<RecipeCookResponse> {
  const idempotencyKey = options?.idempotencyKey
  return apiClient.request<RecipeCookResponse>('POST', `/recipes/${id}/cook`, {
    body,
    headers: body.dry_run || !idempotencyKey ? undefined : { 'Idempotency-Key': idempotencyKey },
  })
}

/** List ranked substitution candidates for one recipe ingredient (RC6). */
export async function getIngredientSwaps(
  recipeId: string,
  ingredientId: string,
  options?: { suggest?: boolean }
): Promise<RecipeSwapListResponse> {
  return apiClient.get<RecipeSwapListResponse>(
    `/recipes/${recipeId}/ingredients/${ingredientId}/swaps`,
    { suggest: Boolean(options?.suggest) }
  )
}

/** Confirm (upsert) a swap for one recipe ingredient without modifying product links (RC6). */
export async function confirmIngredientSwap(
  recipeId: string,
  ingredientId: string,
  body: RecipeSwapIn
): Promise<RecipeSwapOut> {
  return apiClient.post<RecipeSwapOut>(
    `/recipes/${recipeId}/ingredients/${ingredientId}/swaps`,
    body
  )
}

/** Forget a previously confirmed swap for one recipe ingredient (RC6). */
export async function forgetIngredientSwap(
  recipeId: string,
  ingredientId: string,
  swapId: string
): Promise<void> {
  return apiClient.delete<void>(
    `/recipes/${recipeId}/ingredients/${ingredientId}/swaps/${swapId}`
  )
}

const recipesAPI = {
  listRecipes,
  listCookableRecipes,
  getRecipe,
  getRecipeAvailability,
  createRecipe,
  importRecipe,
  updateRecipe,
  deleteRecipe,
  linkIngredientProduct,
  cookRecipe,
  getIngredientSwaps,
  confirmIngredientSwap,
  forgetIngredientSwap,
}

export default recipesAPI

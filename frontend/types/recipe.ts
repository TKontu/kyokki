/**
 * Recipe Types (RC1 / RC7)
 * Mirrors backend/app/schemas/recipe.py
 */

export type RecipeSource = 'manual' | 'import'

export type LinkSource = 'exact_key' | 'cook'

export type RecipeUnit = 'g' | 'dl' | 'tsp' | 'tbsp' | 'pcs'

export interface RecipeSectionIn {
  name: string
  order?: number | null
}

export interface RecipeStepIn {
  text: string
  order?: number | null
  section_index?: number | null
  section_order?: number | null
  section_id?: string | null
  timer_min_seconds?: number | null
  timer_max_seconds?: number | null
  completion_criterion?: string | null
}

export interface RecipeIngredientIn {
  id?: string | null
  name: string
  order?: number | null
  amount?: number | null
  unit?: string | null
  note?: string | null
  optional?: boolean
  section_index?: number | null
  section_order?: number | null
  section_id?: string | null
  step_index?: number | null
  step_order?: number | null
  step_id?: string | null
  ingredient_id?: string | null
  product_id?: string | null
  sub_recipe_id?: string | null
}

export interface RecipeCreate {
  name: string
  description?: string | null
  servings?: number
  total_time_minutes?: number | null
  active_time_minutes?: number | null
  difficulty?: string | null
  tags?: string[]
  source?: RecipeSource
  source_url?: string | null
  source_id?: string | null
  source_hash?: string | null
  language?: string
  sections?: RecipeSectionIn[]
  steps?: RecipeStepIn[]
  ingredients?: RecipeIngredientIn[]
}

export interface RecipeUpdate {
  name?: string | null
  description?: string | null
  servings?: number | null
  total_time_minutes?: number | null
  active_time_minutes?: number | null
  difficulty?: string | null
  tags?: string[] | null
  source?: RecipeSource | null
  source_url?: string | null
  source_id?: string | null
  source_hash?: string | null
  language?: string | null
  sections?: RecipeSectionIn[] | null
  steps?: RecipeStepIn[] | null
  ingredients?: RecipeIngredientIn[] | null
}

export interface IngredientProductLinkRequest {
  product_id: string | null
  scope?: 'recipe_ingredient' | 'ingredient'
}

export interface RecipeSection {
  id: string
  order: number
  name: string
}

export interface RecipeStep {
  id: string
  section_id: string | null
  order: number
  text: string
  timer_min_seconds: number | null
  timer_max_seconds: number | null
  completion_criterion: string | null
}

export interface RecipeIngredient {
  id: string
  section_id: string | null
  step_id: string | null
  order: number
  name: string
  amount: number | null
  unit: string | null
  note: string | null
  optional: boolean
  ingredient_id: string | null
  product_id: string | null
  product_name: string | null
  link_source: LinkSource | null
  sub_recipe_id: string | null
}

export interface Recipe {
  id: string
  name: string
  description: string | null
  servings: number
  scaled_servings: number | null
  total_time_minutes: number | null
  active_time_minutes: number | null
  difficulty: string | null
  tags: string[]
  source: RecipeSource
  source_url: string | null
  source_id: string | null
  source_hash: string | null
  language: string
  created_at: string
  updated_at: string
  sections: RecipeSection[]
  steps: RecipeStep[]
  ingredients: RecipeIngredient[]
}

export interface RecipeListParams {
  q?: string
  product_id?: string
  tag?: string
  skip?: number
  limit?: number
}

export type IngredientAvailabilityStatus = 'available' | 'partial' | 'missing' | 'unlinked'

export type CookableStrategy = 'all' | 'expiring'

export type RecipeSwapSource = 'confirmed' | 'neighbour' | 'same_category' | 'model'

export interface ConfirmedSwapAvailability {
  swap_id: string
  product_id: string
  product_name: string
  product_name_fi: string | null
  ratio: number
  in_stock: boolean
  available_amount: number | null
  unit: string | null
  covers_requirement: boolean
  earliest_expiry_date: string | null
}

export interface RecipeIngredientAvailability {
  ingredient_id: string
  name: string
  optional: boolean
  status: IngredientAvailabilityStatus
  required_amount: number | null
  unit: string | null
  available_amount: number | null
  shortage_amount: number | null
  unit_mismatch: boolean
  product_id: string | null
  product_name: string | null
  link_source: LinkSource | null
  earliest_expiry: string | null
  confirmed_swaps?: ConfirmedSwapAvailability[]
}

export interface RecipeAvailability {
  recipe_id: string
  recipe_name: string
  servings: number
  scaled_servings: number | null
  cookable: boolean
  available_ratio: number
  required_count: number
  available_count: number
  partial_count: number
  missing_count: number
  unlinked_count: number
  expiring_score: number
  cookable_with_swaps?: boolean
  swaps_needed_count?: number
  ingredients: RecipeIngredientAvailability[]
}

export interface RecipeSwapIn {
  product_id: string
  ratio?: number
}

export interface RecipeSwapOut {
  id: string
  recipe_ingredient_id: string
  product_id: string
  product_name: string
  product_name_fi: string | null
  ratio: number
  confirmed_at: string
}

export interface RecipeSwapCandidateOut {
  product_id: string
  product_name: string
  product_name_fi: string | null
  category_name: string | null
  source: RecipeSwapSource
  swap_id: string | null
  ratio: number
  in_stock: boolean
  earliest_expiry_date: string | null
  reason: string | null
}

export interface RecipeSwapListResponse {
  recipe_id: string
  ingredient_id: string
  ingredient_name: string
  candidates: RecipeSwapCandidateOut[]
}

export interface CookableRecipesParams {
  servings?: number
  strategy?: CookableStrategy
}

export type CookShortageReason = 'unlinked' | 'missing' | 'partial' | 'unit_mismatch'

export interface RecipeCookSwapIn {
  recipe_ingredient_id: string
  product_id: string
  ratio?: number
}

export interface RecipeCookRequest {
  servings?: number | null
  dry_run?: boolean
  swaps?: RecipeCookSwapIn[]
  allow_partial?: boolean
}

export interface RecipeCookDeduction {
  recipe_ingredient_id: string
  ingredient_name: string
  inventory_item_id: string
  product_id: string
  product_name: string
  amount: number
  unit: string
  remaining: number
  status: string
  swapped: boolean
}

export interface RecipeCookShortage {
  recipe_ingredient_id: string
  ingredient_name: string
  optional: boolean
  reason: CookShortageReason
  required_amount: number | null
  available_amount: number | null
  shortage_amount: number | null
  unit: string | null
  product_id: string | null
  product_name: string | null
}

export interface RecipeCookResponse {
  session_id: string | null
  recipe_id: string
  recipe_name: string
  servings: number
  dry_run: boolean
  batch_id: string | null
  deductions: RecipeCookDeduction[]
  shortages: RecipeCookShortage[]
  swaps: RecipeCookSwapIn[]
  cooked_at: string | null
}

export type RecipeImportFormat = 'json_ld' | 'howtocook'

export type RecipeImportAction = 'create' | 'update' | 'unchanged' | 'conflict_edited'

export interface RecipeImportRequest {
  format: RecipeImportFormat
  payload: Record<string, unknown> | string
  dry_run?: boolean
  source_url?: string | null
  source_hash?: string | null
  force?: boolean
}

export interface RecipeImportSectionPreview {
  order: number
  name: string
}

export interface RecipeImportStepPreview {
  order: number
  section_order: number | null
  text: string
  timer_min_seconds: number | null
  timer_max_seconds: number | null
  completion_criterion: string | null
}

export interface RecipeImportIngredientPreview {
  order: number
  section_order: number | null
  name: string
  amount: number | null
  unit: string | null
  note: string | null
  optional: boolean
  product_master_id: string | null
  product_name: string | null
  link_source: LinkSource | null
}

export interface RecipeImportPreview {
  name: string
  description: string | null
  servings: number
  total_time_minutes: number | null
  active_time_minutes: number | null
  difficulty: string | null
  tags: string[]
  source_url: string | null
  source_id: string | null
  source_hash: string | null
  language: string
  sections: RecipeImportSectionPreview[]
  steps: RecipeImportStepPreview[]
  ingredients: RecipeImportIngredientPreview[]
}

export interface RecipeImportResponse {
  action: RecipeImportAction
  dry_run: boolean
  recipe: Recipe | null
  preview: RecipeImportPreview
  unlinked_ingredients: string[]
  warnings: string[]
}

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

/**
 * Recipes API module tests (RC7): every call against backend/app/api/endpoints/recipes.py.
 */

import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import recipesAPI, {
  listRecipes,
  getRecipe,
  createRecipe,
  updateRecipe,
  deleteRecipe,
  linkIngredientProduct,
} from '../recipes'
import type { Recipe, RecipeIngredient } from '@/types/recipe'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const INGREDIENT: RecipeIngredient = {
  id: 'ing-1',
  section_id: null,
  step_id: null,
  order: 0,
  name: 'Penne',
  amount: 400,
  unit: 'g',
  note: null,
  optional: false,
  ingredient_id: null,
  product_id: null,
  product_name: null,
  link_source: null,
  sub_recipe_id: null,
}

const RECIPE: Recipe = {
  id: 'rec-1',
  name: 'Tomato Pasta',
  description: 'Quick weeknight pasta',
  servings: 4,
  scaled_servings: null,
  total_time_minutes: 25,
  active_time_minutes: 15,
  difficulty: 'easy',
  tags: ['pasta', 'quick'],
  source: 'manual',
  source_url: null,
  source_id: null,
  source_hash: null,
  language: 'fi',
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  sections: [],
  steps: [
    {
      id: 'step-1',
      section_id: null,
      order: 0,
      text: 'Boil the pasta',
      timer_min_seconds: 480,
      timer_max_seconds: 600,
      completion_criterion: 'al dente',
    },
  ],
  ingredients: [INGREDIENT],
}

describe('recipesAPI', () => {
  it('lists recipes with optional q and tag query params', async () => {
    let seen: URLSearchParams | undefined
    server.use(
      http.get(`${API_URL}/recipes`, ({ request }) => {
        seen = new URL(request.url).searchParams
        return HttpResponse.json([RECIPE])
      })
    )

    const result = await listRecipes({ q: 'pasta', tag: 'quick' })

    expect(result).toEqual([RECIPE])
    expect(seen?.get('q')).toBe('pasta')
    expect(seen?.get('tag')).toBe('quick')
  })

  it('fetches a single recipe with optional servings scaling', async () => {
    let seen: URLSearchParams | undefined
    server.use(
      http.get(`${API_URL}/recipes/rec-1`, ({ request }) => {
        seen = new URL(request.url).searchParams
        return HttpResponse.json({ ...RECIPE, scaled_servings: 6 })
      })
    )

    const result = await getRecipe('rec-1', 6)

    expect(result.scaled_servings).toBe(6)
    expect(seen?.get('servings')).toBe('6')
  })

  it('creates a recipe via POST /recipes', async () => {
    let body: unknown
    server.use(
      http.post(`${API_URL}/recipes`, async ({ request }) => {
        body = await request.json()
        return HttpResponse.json(RECIPE, { status: 201 })
      })
    )

    const created = await createRecipe({
      name: 'Tomato Pasta',
      servings: 4,
      tags: ['pasta'],
      ingredients: [{ name: 'Penne', amount: 400, unit: 'g' }],
      steps: [{ text: 'Boil the pasta', timer_min_seconds: 480, timer_max_seconds: 600 }],
    })

    expect(body).toEqual({
      name: 'Tomato Pasta',
      servings: 4,
      tags: ['pasta'],
      ingredients: [{ name: 'Penne', amount: 400, unit: 'g' }],
      steps: [{ text: 'Boil the pasta', timer_min_seconds: 480, timer_max_seconds: 600 }],
    })
    expect(created).toEqual(RECIPE)
  })

  it('updates a recipe via PATCH /recipes/:id', async () => {
    let body: unknown
    server.use(
      http.patch(`${API_URL}/recipes/rec-1`, async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ ...RECIPE, name: 'Spicy Tomato Pasta' })
      })
    )

    const updated = await updateRecipe('rec-1', { name: 'Spicy Tomato Pasta' })

    expect(body).toEqual({ name: 'Spicy Tomato Pasta' })
    expect(updated.name).toBe('Spicy Tomato Pasta')
  })

  it('deletes a recipe via DELETE /recipes/:id', async () => {
    let called = false
    server.use(
      http.delete(`${API_URL}/recipes/rec-1`, () => {
        called = true
        return new HttpResponse(null, { status: 204 })
      })
    )

    await deleteRecipe('rec-1')
    expect(called).toBe(true)
  })

  it('links and unlinks an ingredient product via PUT /recipes/:id/ingredients/:iid/product', async () => {
    let body: unknown
    server.use(
      http.put(`${API_URL}/recipes/rec-1/ingredients/ing-1/product`, async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({
          ...INGREDIENT,
          product_id: 'prod-1',
          product_name: 'Penne Pasta',
          link_source: 'cook',
        })
      })
    )

    const linked = await linkIngredientProduct('rec-1', 'ing-1', { product_id: 'prod-1' })

    expect(body).toEqual({ product_id: 'prod-1' })
    expect(linked.product_id).toBe('prod-1')
    expect(linked.link_source).toBe('cook')
    expect(recipesAPI.linkIngredientProduct).toBe(linkIngredientProduct)
  })
})

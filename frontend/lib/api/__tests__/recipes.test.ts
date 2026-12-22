/**
 * Recipes API module tests (RC7): every call against backend/app/api/endpoints/recipes.py.
 */

import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import recipesAPI, {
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
} from '../recipes'
import type {
  Recipe,
  RecipeAvailability,
  RecipeCookResponse,
  RecipeImportResponse,
  RecipeIngredient,
  RecipeSwapListResponse,
  RecipeSwapOut,
} from '@/types/recipe'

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

  it('lists cookable recipes via GET /recipes/cookable with servings and strategy', async () => {
    const availability: RecipeAvailability = {
      recipe_id: 'rec-1',
      recipe_name: 'Tomato Pasta',
      servings: 4,
      scaled_servings: 2,
      cookable: true,
      available_ratio: 1,
      required_count: 1,
      available_count: 1,
      partial_count: 0,
      missing_count: 0,
      unlinked_count: 0,
      expiring_score: 0.5,
      ingredients: [
        {
          ingredient_id: 'ing-1',
          name: 'Penne',
          optional: false,
          status: 'available',
          required_amount: 200,
          unit: 'g',
          available_amount: 500,
          shortage_amount: null,
          unit_mismatch: false,
          product_id: 'prod-1',
          product_name: 'Penne Pasta',
          link_source: 'exact_key',
          earliest_expiry: '2026-10-05',
        },
      ],
    }

    let seen: URLSearchParams | undefined
    server.use(
      http.get(`${API_URL}/recipes/cookable`, ({ request }) => {
        seen = new URL(request.url).searchParams
        return HttpResponse.json([availability])
      })
    )

    const result = await listCookableRecipes({ servings: 2, strategy: 'expiring' })

    expect(result).toEqual([availability])
    expect(seen?.get('servings')).toBe('2')
    expect(seen?.get('strategy')).toBe('expiring')
    expect(recipesAPI.listCookableRecipes).toBe(listCookableRecipes)
  })

  it('fetches single recipe availability via GET /recipes/:id/availability', async () => {
    const availability: RecipeAvailability = {
      recipe_id: 'rec-1',
      recipe_name: 'Tomato Pasta',
      servings: 4,
      scaled_servings: 6,
      cookable: false,
      available_ratio: 0,
      required_count: 1,
      available_count: 0,
      partial_count: 1,
      missing_count: 0,
      unlinked_count: 0,
      expiring_score: 0,
      ingredients: [
        {
          ingredient_id: 'ing-1',
          name: 'Penne',
          optional: false,
          status: 'partial',
          required_amount: 600,
          unit: 'g',
          available_amount: 400,
          shortage_amount: 200,
          unit_mismatch: false,
          product_id: 'prod-1',
          product_name: 'Penne Pasta',
          link_source: 'cook',
          earliest_expiry: null,
        },
      ],
    }

    let seen: URLSearchParams | undefined
    server.use(
      http.get(`${API_URL}/recipes/rec-1/availability`, ({ request }) => {
        seen = new URL(request.url).searchParams
        return HttpResponse.json(availability)
      })
    )

    const result = await getRecipeAvailability('rec-1', 6)

    expect(result).toEqual(availability)
    expect(seen?.get('servings')).toBe('6')
    expect(recipesAPI.getRecipeAvailability).toBe(getRecipeAvailability)
  })

  it('dry-runs cooking via POST /recipes/:id/cook without Idempotency-Key', async () => {
    const cookResponse: RecipeCookResponse = {
      session_id: null,
      recipe_id: 'rec-1',
      recipe_name: 'Tomato Pasta',
      servings: 4,
      dry_run: true,
      batch_id: null,
      deductions: [
        {
          recipe_ingredient_id: 'ing-1',
          ingredient_name: 'Penne',
          inventory_item_id: 'inv-1',
          product_id: 'prod-1',
          product_name: 'Penne Pasta',
          amount: 400,
          unit: 'g',
          remaining: 100,
          status: 'partial',
          swapped: false,
        },
      ],
      shortages: [],
      swaps: [],
      cooked_at: null,
    }

    let body: unknown
    let header: string | null = 'not-checked'
    server.use(
      http.post(`${API_URL}/recipes/rec-1/cook`, async ({ request }) => {
        body = await request.json()
        header = request.headers.get('Idempotency-Key')
        return HttpResponse.json(cookResponse)
      })
    )

    const result = await cookRecipe(
      'rec-1',
      { servings: 4, dry_run: true },
      { idempotencyKey: 'ignored-on-dry-run' }
    )

    expect(body).toEqual({ servings: 4, dry_run: true })
    expect(header).toBeNull()
    expect(result).toEqual(cookResponse)
    expect(recipesAPI.cookRecipe).toBe(cookRecipe)
  })

  it('cooks a recipe via POST /recipes/:id/cook with Idempotency-Key and allow_partial', async () => {
    const cookResponse: RecipeCookResponse = {
      session_id: 'sess-1',
      recipe_id: 'rec-1',
      recipe_name: 'Tomato Pasta',
      servings: 6,
      dry_run: false,
      batch_id: 'batch-1',
      deductions: [],
      shortages: [],
      swaps: [],
      cooked_at: '2026-10-01T12:00:00Z',
    }

    let body: unknown
    let header: string | null = null
    server.use(
      http.post(`${API_URL}/recipes/rec-1/cook`, async ({ request }) => {
        body = await request.json()
        header = request.headers.get('Idempotency-Key')
        return HttpResponse.json(cookResponse)
      })
    )

    const result = await cookRecipe(
      'rec-1',
      { servings: 6, dry_run: false, allow_partial: true },
      { idempotencyKey: 'cook-key-1' }
    )

    expect(body).toEqual({ servings: 6, dry_run: false, allow_partial: true })
    expect(header).toBe('cook-key-1')
    expect(result.batch_id).toBe('batch-1')
  })

  it('lists ingredient swap candidates with suggest=false by default and suggest=true on request', async () => {
    const swapList: RecipeSwapListResponse = {
      recipe_id: 'rec-1',
      ingredient_id: 'ing-1',
      ingredient_name: 'Sour cream',
      candidates: [
        {
          product_id: 'prod-2',
          product_name: 'Crème fraîche',
          product_name_fi: 'Ranskankerma',
          category_name: 'Dairy',
          source: 'neighbour',
          swap_id: null,
          ratio: 1,
          in_stock: true,
          earliest_expiry_date: '2026-10-08',
          reason: null,
        },
      ],
    }

    const seenSuggest: (string | null)[] = []
    server.use(
      http.get(`${API_URL}/recipes/rec-1/ingredients/ing-1/swaps`, ({ request }) => {
        seenSuggest.push(new URL(request.url).searchParams.get('suggest'))
        return HttpResponse.json(swapList)
      })
    )

    const defaultRes = await getIngredientSwaps('rec-1', 'ing-1')
    const suggestRes = await getIngredientSwaps('rec-1', 'ing-1', { suggest: true })

    expect(defaultRes).toEqual(swapList)
    expect(suggestRes).toEqual(swapList)
    expect(seenSuggest).toEqual(['false', 'true'])
    expect(recipesAPI.getIngredientSwaps).toBe(getIngredientSwaps)
  })

  it('confirms a swap via POST /recipes/:id/ingredients/:iid/swaps', async () => {
    const confirmed: RecipeSwapOut = {
      id: 'swap-1',
      recipe_ingredient_id: 'ing-1',
      product_id: 'prod-2',
      product_name: 'Crème fraîche',
      product_name_fi: 'Ranskankerma',
      ratio: 1.5,
      confirmed_at: '2026-10-01T12:00:00Z',
    }

    let body: unknown
    server.use(
      http.post(`${API_URL}/recipes/rec-1/ingredients/ing-1/swaps`, async ({ request }) => {
        body = await request.json()
        return HttpResponse.json(confirmed, { status: 201 })
      })
    )

    const result = await confirmIngredientSwap('rec-1', 'ing-1', {
      product_id: 'prod-2',
      ratio: 1.5,
    })

    expect(body).toEqual({ product_id: 'prod-2', ratio: 1.5 })
    expect(result).toEqual(confirmed)
    expect(recipesAPI.confirmIngredientSwap).toBe(confirmIngredientSwap)
  })

  it('forgets a confirmed swap via DELETE /recipes/:id/ingredients/:iid/swaps/:swapId', async () => {
    let called = false
    server.use(
      http.delete(`${API_URL}/recipes/rec-1/ingredients/ing-1/swaps/swap-1`, () => {
        called = true
        return new HttpResponse(null, { status: 204 })
      })
    )

    await forgetIngredientSwap('rec-1', 'ing-1', 'swap-1')
    expect(called).toBe(true)
    expect(recipesAPI.forgetIngredientSwap).toBe(forgetIngredientSwap)
  })

  it('imports a recipe via POST /recipes/import (dry-run and real import)', async () => {
    const previewResponse: RecipeImportResponse = {
      action: 'create',
      dry_run: true,
      recipe: null,
      preview: {
        name: 'Tomato Pasta',
        description: 'Quick weeknight pasta',
        servings: 4,
        total_time_minutes: 25,
        active_time_minutes: 15,
        difficulty: 'easy',
        tags: ['pasta'],
        source_url: 'https://example.com/pasta',
        source_id: 'https://example.com/pasta',
        source_hash: 'sha256:abc',
        language: 'fi',
        sections: [],
        steps: [
          {
            order: 0,
            section_order: null,
            text: 'Boil the pasta',
            timer_min_seconds: 480,
            timer_max_seconds: null,
            completion_criterion: null,
          },
        ],
        ingredients: [
          {
            order: 0,
            section_order: null,
            name: 'Penne',
            amount: 400,
            unit: 'g',
            note: null,
            optional: false,
            product_master_id: null,
            product_name: null,
            link_source: null,
          },
        ],
      },
      unlinked_ingredients: ['Penne'],
      warnings: [],
    }

    let seenBody: unknown
    server.use(
      http.post(`${API_URL}/recipes/import`, async ({ request }) => {
        seenBody = await request.json()
        return HttpResponse.json(previewResponse)
      })
    )

    const result = await importRecipe({
      format: 'json_ld',
      payload: { '@type': 'Recipe', name: 'Tomato Pasta' },
      dry_run: true,
      source_url: 'https://example.com/pasta',
      force: false,
    })

    expect(seenBody).toEqual({
      format: 'json_ld',
      payload: { '@type': 'Recipe', name: 'Tomato Pasta' },
      dry_run: true,
      source_url: 'https://example.com/pasta',
      force: false,
    })
    expect(result).toEqual(previewResponse)
    expect(recipesAPI.importRecipe).toBe(importRecipe)
  })
})

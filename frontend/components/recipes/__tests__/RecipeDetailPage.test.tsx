/**
 * Recipe detail page tests (RC7): servings stepper, sections/steps/timers, ingredient
 * product linking (CL8), edit, and delete with confirmation.
 */

import React from 'react'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '@/components/ui/Toast'
import { LANGUAGE_KEY } from '@/lib/language'
import recipesAPI from '@/lib/api/recipes'
import productsAPI from '@/lib/api/products'
import RecipeDetailPage from '@/app/recipes/[id]/page'
import type { Recipe, RecipeAvailability } from '@/types/recipe'
import type { ProductMaster } from '@/types/product'

const mockPush = jest.fn()
jest.mock('next/navigation', () => ({
  useParams: () => ({ id: 'rec-1' }),
  useRouter: () => ({ push: mockPush }),
}))

jest.mock('@/lib/api/recipes', () => ({
  __esModule: true,
  default: {
    listRecipes: jest.fn(),
    listCookableRecipes: jest.fn(),
    getRecipe: jest.fn(),
    getRecipeAvailability: jest.fn(),
    createRecipe: jest.fn(),
    updateRecipe: jest.fn(),
    deleteRecipe: jest.fn(),
    linkIngredientProduct: jest.fn(),
  },
}))

jest.mock('@/lib/api/products', () => ({
  __esModule: true,
  default: {
    list: jest.fn(),
  },
}))

const mockedRecipes = recipesAPI as jest.Mocked<typeof recipesAPI>
const mockedProducts = productsAPI as jest.Mocked<typeof productsAPI>

const RECIPE: Recipe = {
  id: 'rec-1',
  name: 'Tomaattipasta',
  description: 'Helppo arkiruoka',
  servings: 4,
  scaled_servings: null,
  total_time_minutes: 25,
  active_time_minutes: 15,
  difficulty: 'easy',
  tags: ['pasta'],
  source: 'manual',
  source_url: null,
  source_id: null,
  source_hash: null,
  language: 'fi',
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  sections: [{ id: 'sec-1', order: 0, name: 'Kastike' }],
  steps: [
    {
      id: 'step-1',
      section_id: 'sec-1',
      order: 0,
      text: 'Hauduta kastiketta',
      timer_min_seconds: 600,
      timer_max_seconds: 900,
      completion_criterion: 'kunnes sakeutuu',
    },
  ],
  ingredients: [
    {
      id: 'ing-1',
      section_id: 'sec-1',
      step_id: null,
      order: 0,
      name: 'Tomaattimurska',
      amount: 400,
      unit: 'g',
      note: 'hyvälaatuinen',
      optional: false,
      ingredient_id: null,
      product_id: null,
      product_name: null,
      link_source: null,
      sub_recipe_id: null,
    },
    {
      id: 'ing-2',
      section_id: null,
      step_id: null,
      order: 1,
      name: 'Penne',
      amount: 300,
      unit: 'g',
      note: null,
      optional: false,
      ingredient_id: null,
      product_id: 'prod-2',
      product_name: 'Penne',
      link_source: 'exact_key',
      sub_recipe_id: null,
    },
  ],
}

const PRODUCT_CANDIDATE: ProductMaster = {
  id: 'prod-1',
  canonical_name: 'Crushed Tomatoes',
  display_names: { fi: 'Tomaattimurska' },
  category: 'pantry',
  storage_type: 'pantry',
  unit_type: 'weight',
  default_unit: 'g',
  default_shelf_life_days: 365,
  opened_shelf_life_days: 5,
  frozen_shelf_life_days: null,
  shelf_life_source: 'category',
  avg_piece_grams: null,
  pack_grams: 400,
  default_quantity: null,
  min_stock_quantity: null,
  reorder_quantity: null,
  off_product_id: null,
  off_data: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
}

function renderDetail() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <RecipeDetailPage />
      </ToastProvider>
    </QueryClientProvider>
  )
}

beforeEach(() => {
  jest.clearAllMocks()
  mockedRecipes.getRecipeAvailability.mockResolvedValue({
    recipe_id: 'rec-1',
    recipe_name: 'Tomaattipasta',
    servings: 4,
    scaled_servings: null,
    cookable: false,
    available_ratio: 0.5,
    required_count: 2,
    available_count: 1,
    partial_count: 0,
    missing_count: 0,
    unlinked_count: 1,
    expiring_score: 0,
    ingredients: [],
  })
  window.localStorage.setItem(LANGUAGE_KEY, 'fi')
})

afterEach(() => {
  window.localStorage.clear()
})

describe('RecipeDetailPage', () => {
  it('renders sections, steps with timers, and steps servings up/down', async () => {
    const user = userEvent.setup()
    mockedRecipes.getRecipe.mockImplementation(async (_id, servings) =>
      servings
        ? {
            ...RECIPE,
            scaled_servings: servings,
            ingredients: RECIPE.ingredients.map((ing) => ({
              ...ing,
              amount: ing.amount ? (ing.amount * servings) / RECIPE.servings : null,
            })),
          }
        : RECIPE
    )

    renderDetail()

    expect(await screen.findByRole('heading', { name: 'Tomaattipasta' })).toBeInTheDocument()
    // Section header appears
    expect(screen.getAllByText('Kastike').length).toBeGreaterThanOrEqual(1)
    // Timer range displayed cleanly (600-900s -> 10–15 min)
    expect(screen.getByText(/10–15 min/)).toBeInTheDocument()
    expect(screen.getByText('kunnes sakeutuu')).toBeInTheDocument()

    // Step servings up from 4 -> 5
    await user.click(screen.getByRole('button', { name: 'Lisää annos' }))
    await waitFor(() => expect(mockedRecipes.getRecipe).toHaveBeenCalledWith('rec-1', 5))
    expect(await screen.findByText(/500 g/)).toBeInTheDocument()
  })

  it('links an unlinked ingredient via the product picker sheet', async () => {
    const user = userEvent.setup()
    mockedRecipes.getRecipe.mockResolvedValue(RECIPE)
    mockedProducts.list.mockResolvedValue([PRODUCT_CANDIDATE])
    mockedRecipes.linkIngredientProduct.mockResolvedValue({
      ...RECIPE.ingredients[0],
      product_id: 'prod-1',
      product_name: 'Crushed Tomatoes',
      link_source: 'cook',
    })

    renderDetail()
    await screen.findByRole('heading', { name: 'Tomaattipasta' })

    await user.click(screen.getByRole('button', { name: 'Linkitä tuotteeseen' }))

    const dialog = screen.getByRole('dialog')
    const searchInput = within(dialog).getByPlaceholderText('Hae tuotteita…')
    await user.type(searchInput, 'tomaatti')

    const option = await within(dialog).findByRole('button', { name: /Tomaattimurska/i })
    await user.click(option)

    await waitFor(() =>
      expect(mockedRecipes.linkIngredientProduct).toHaveBeenCalledWith('rec-1', 'ing-1', {
        product_id: 'prod-1',
      })
    )
  })

  it('unlinks a linked ingredient via the product picker sheet', async () => {
    const user = userEvent.setup()
    mockedRecipes.getRecipe.mockResolvedValue(RECIPE)
    mockedRecipes.linkIngredientProduct.mockResolvedValue({
      ...RECIPE.ingredients[1],
      product_id: null,
      product_name: null,
      link_source: null,
    })

    renderDetail()
    await screen.findByRole('heading', { name: 'Tomaattipasta' })

    // Use fireEvent.click to avoid BottomSheet's 500ms cross-test tap-through guard.
    fireEvent.click(screen.getByRole('button', { name: 'Vaihda linkki' }))

    const dialog = screen.getByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Poista linkki' }))

    await waitFor(() =>
      expect(mockedRecipes.linkIngredientProduct).toHaveBeenCalledWith('rec-1', 'ing-2', {
        product_id: null,
      })
    )
  })

  it('edits the recipe via the edit sheet', async () => {
    const user = userEvent.setup()
    mockedRecipes.getRecipe.mockResolvedValue(RECIPE)
    mockedRecipes.updateRecipe.mockResolvedValue({ ...RECIPE, name: 'Mausteinen tomaattipasta' })

    renderDetail()
    await screen.findByRole('heading', { name: 'Tomaattipasta' })

    fireEvent.click(screen.getByRole('button', { name: 'Muokkaa' }))

    const dialog = screen.getByRole('dialog')
    const nameInput = within(dialog).getByLabelText('Nimi')
    await user.clear(nameInput)
    await user.type(nameInput, 'Mausteinen tomaattipasta')
    await user.click(within(dialog).getByRole('button', { name: 'Tallenna resepti' }))

    await waitFor(() => expect(mockedRecipes.updateRecipe).toHaveBeenCalledTimes(1))
    expect(mockedRecipes.updateRecipe).toHaveBeenCalledWith(
      'rec-1',
      expect.objectContaining({ name: 'Mausteinen tomaattipasta' })
    )
  })

  it('edits with unscaled amounts even when servings are scaled', async () => {
    const user = userEvent.setup()
    mockedRecipes.getRecipe.mockImplementation(async (_id, servings) =>
      servings
        ? {
            ...RECIPE,
            scaled_servings: servings,
            ingredients: RECIPE.ingredients.map((ing) => ({
              ...ing,
              amount: ing.amount ? (ing.amount * servings) / RECIPE.servings : null,
            })),
          }
        : RECIPE
    )
    mockedRecipes.updateRecipe.mockResolvedValue(RECIPE)

    renderDetail()
    await screen.findByRole('heading', { name: 'Tomaattipasta' })

    fireEvent.click(screen.getByRole('button', { name: 'Lisää annos' }))
    expect(await screen.findByText(/500 g/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Muokkaa' }))
    const dialog = screen.getByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Tallenna resepti' }))

    await waitFor(() => expect(mockedRecipes.updateRecipe).toHaveBeenCalledTimes(1))
    expect(mockedRecipes.updateRecipe).toHaveBeenCalledWith(
      'rec-1',
      expect.objectContaining({
        servings: 4,
        ingredients: expect.arrayContaining([
          expect.objectContaining({ id: 'ing-1', amount: 400 }),
          expect.objectContaining({ id: 'ing-2', amount: 300 }),
        ]),
      })
    )
  })

  it('preserves remaining section assignments when an earlier section is removed', async () => {
    const user = userEvent.setup()
    const multiSectionRecipe: Recipe = {
      ...RECIPE,
      sections: [
        { id: 'sec-1', order: 0, name: 'Pohja' },
        { id: 'sec-2', order: 1, name: 'Kastike' },
      ],
      ingredients: [
        { ...RECIPE.ingredients[0], section_id: 'sec-1' },
        { ...RECIPE.ingredients[1], section_id: 'sec-2' },
      ],
      steps: [{ ...RECIPE.steps[0], section_id: 'sec-2' }],
    }
    mockedRecipes.getRecipe.mockResolvedValue(multiSectionRecipe)
    mockedRecipes.updateRecipe.mockResolvedValue(multiSectionRecipe)

    renderDetail()
    await screen.findByRole('heading', { name: 'Tomaattipasta' })

    fireEvent.click(screen.getByRole('button', { name: 'Muokkaa' }))
    const dialog = screen.getByRole('dialog')
    const removeSectionButtons = within(dialog).getAllByRole('button', { name: 'Poista osio' })
    await user.click(removeSectionButtons[0])
    await user.click(within(dialog).getByRole('button', { name: 'Tallenna resepti' }))

    await waitFor(() => expect(mockedRecipes.updateRecipe).toHaveBeenCalledTimes(1))
    const [, submitted] = mockedRecipes.updateRecipe.mock.calls[0]
    expect(submitted.sections).toEqual([{ name: 'Kastike', order: 0 }])
    expect(submitted.ingredients?.[0].section_index).toBeUndefined()
    expect(submitted.ingredients?.[1].section_index).toBe(0)
    expect(submitted.steps?.[0].section_index).toBe(0)
  })

  it('deletes the recipe after confirmation and navigates back to /recipes', async () => {
    const user = userEvent.setup()
    mockedRecipes.getRecipe.mockResolvedValue(RECIPE)
    mockedRecipes.deleteRecipe.mockResolvedValue(undefined)

    renderDetail()
    await screen.findByRole('heading', { name: 'Tomaattipasta' })

    fireEvent.click(screen.getByRole('button', { name: 'Poista' }))

    const dialog = screen.getByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Poista resepti' }))

    await waitFor(() => expect(mockedRecipes.deleteRecipe).toHaveBeenCalledWith('rec-1'))
    expect(mockPush).toHaveBeenCalledWith('/recipes')
  })

  it('shows availability summary and per-ingredient stock status synced with servings stepper', async () => {
    const fourIngredientRecipe: Recipe = {
      ...RECIPE,
      ingredients: [
        ...RECIPE.ingredients,
        {
          id: 'ing-3',
          section_id: null,
          step_id: null,
          order: 2,
          name: 'Parmesaani',
          amount: 100,
          unit: 'g',
          note: null,
          optional: false,
          ingredient_id: null,
          product_id: 'prod-3',
          product_name: 'Parmesan',
          link_source: 'cook',
          sub_recipe_id: null,
        },
        {
          id: 'ing-4',
          section_id: null,
          step_id: null,
          order: 3,
          name: 'Valkosipuli',
          amount: 2,
          unit: 'pcs',
          note: null,
          optional: false,
          ingredient_id: null,
          product_id: 'prod-4',
          product_name: 'Garlic',
          link_source: 'exact_key',
          sub_recipe_id: null,
        },
      ],
    }

    const baseAvailability: RecipeAvailability = {
      recipe_id: 'rec-1',
      recipe_name: 'Tomaattipasta',
      servings: 4,
      scaled_servings: null,
      cookable: false,
      available_ratio: 0.25,
      required_count: 4,
      available_count: 1,
      partial_count: 1,
      missing_count: 1,
      unlinked_count: 1,
      expiring_score: 0.5,
      ingredients: [
        {
          ingredient_id: 'ing-1',
          name: 'Tomaattimurska',
          optional: false,
          status: 'unlinked',
          required_amount: 400,
          unit: 'g',
          available_amount: null,
          shortage_amount: null,
          unit_mismatch: false,
          product_id: null,
          product_name: null,
          link_source: null,
          earliest_expiry: null,
        },
        {
          ingredient_id: 'ing-2',
          name: 'Penne',
          optional: false,
          status: 'available',
          required_amount: 300,
          unit: 'g',
          available_amount: 500,
          shortage_amount: null,
          unit_mismatch: false,
          product_id: 'prod-2',
          product_name: 'Penne',
          link_source: 'exact_key',
          earliest_expiry: '2026-10-03',
        },
        {
          ingredient_id: 'ing-3',
          name: 'Parmesaani',
          optional: false,
          status: 'partial',
          required_amount: 100,
          unit: 'g',
          available_amount: 40,
          shortage_amount: 60,
          unit_mismatch: false,
          product_id: 'prod-3',
          product_name: 'Parmesan',
          link_source: 'cook',
          earliest_expiry: null,
        },
        {
          ingredient_id: 'ing-4',
          name: 'Valkosipuli',
          optional: false,
          status: 'missing',
          required_amount: 2,
          unit: 'pcs',
          available_amount: 0,
          shortage_amount: 2,
          unit_mismatch: true,
          product_id: 'prod-4',
          product_name: 'Garlic',
          link_source: 'exact_key',
          earliest_expiry: null,
        },
      ],
    }

    mockedRecipes.getRecipe.mockResolvedValue(fourIngredientRecipe)
    mockedRecipes.getRecipeAvailability.mockResolvedValue(baseAvailability)

    renderDetail()

    expect(await screen.findByText('1/4 saatavilla')).toBeInTheDocument()
    expect(screen.getByText('1 puuttuu')).toBeInTheDocument()
    expect(screen.getByText('1 osittain')).toBeInTheDocument()
    expect(screen.getByText('1 linkittämätön')).toBeInTheDocument()

    expect(screen.getByText('Saatavilla')).toBeInTheDocument()
    expect(screen.getByText('Osittain (puuttuu 60 g)')).toBeInTheDocument()
    expect(screen.getByText('Puuttuu')).toBeInTheDocument()
    expect(screen.getByText('Ei linkitetty')).toBeInTheDocument()
    expect(screen.getByText('Yksikköristiriita')).toBeInTheDocument()

    // Stepping servings re-queries availability with the new servings count
    fireEvent.click(screen.getByRole('button', { name: 'Lisää annos' }))
    await waitFor(() =>
      expect(mockedRecipes.getRecipeAvailability).toHaveBeenCalledWith('rec-1', 5)
    )
  })
})

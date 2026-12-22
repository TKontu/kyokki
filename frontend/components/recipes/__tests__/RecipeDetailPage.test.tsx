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
import shoppingAPI from '@/lib/api/shopping'
import inventoryAPI from '@/lib/api/inventory'
import RecipeDetailPage from '@/app/recipes/[id]/page'
import type { Recipe, RecipeAvailability, RecipeCookResponse } from '@/types/recipe'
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
    cookRecipe: jest.fn(),
    getIngredientSwaps: jest.fn(),
    confirmIngredientSwap: jest.fn(),
    forgetIngredientSwap: jest.fn(),
  },
}))

jest.mock('@/lib/api/products', () => ({
  __esModule: true,
  default: {
    list: jest.fn(),
  },
}))

jest.mock('@/lib/api/shopping', () => ({
  __esModule: true,
  newIdempotencyKey: jest.fn(() => 'mock-idempotency-key'),
  default: {
    generate: jest.fn(),
    newIdempotencyKey: jest.fn(() => 'mock-idempotency-key'),
  },
}))

jest.mock('@/lib/api/inventory', () => ({
  __esModule: true,
  default: {
    undo: jest.fn(),
    undoPreview: jest.fn(),
  },
}))

const mockedRecipes = recipesAPI as jest.Mocked<typeof recipesAPI>
const mockedProducts = productsAPI as jest.Mocked<typeof productsAPI>
const mockedShopping = shoppingAPI as jest.Mocked<typeof shoppingAPI>
const mockedInventory = inventoryAPI as jest.Mocked<typeof inventoryAPI>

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

  it('opens Cook dry-run sheet, confirms cook with Idempotency-Key, and triggers Undo from toast', async () => {
    const user = userEvent.setup()
    mockedRecipes.getRecipe.mockResolvedValue(RECIPE)
    mockedRecipes.getRecipeAvailability.mockResolvedValue({
      recipe_id: 'rec-1',
      recipe_name: 'Tomaattipasta',
      servings: 4,
      scaled_servings: null,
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
          earliest_expiry: '2026-10-05',
        },
      ],
    })

    const dryRunResponse: RecipeCookResponse = {
      session_id: null,
      recipe_id: 'rec-1',
      recipe_name: 'Tomaattipasta',
      servings: 4,
      dry_run: true,
      batch_id: null,
      deductions: [
        {
          recipe_ingredient_id: 'ing-2',
          ingredient_name: 'Penne',
          inventory_item_id: 'inv-1',
          product_id: 'prod-2',
          product_name: 'Penne',
          amount: 300,
          unit: 'g',
          remaining: 200,
          status: 'partial',
          swapped: false,
        },
      ],
      shortages: [],
      swaps: [],
      cooked_at: null,
    }
    const realCookResponse: RecipeCookResponse = {
      ...dryRunResponse,
      session_id: 'sess-1',
      dry_run: false,
      batch_id: 'batch-cook-1',
      cooked_at: '2026-10-01T12:00:00Z',
    }

    mockedRecipes.cookRecipe
      .mockResolvedValueOnce(dryRunResponse)
      .mockResolvedValueOnce(realCookResponse)
    mockedInventory.undo.mockResolvedValue({ undone: 1 })

    renderDetail()
    await screen.findByRole('heading', { name: 'Tomaattipasta' })

    // No missing ingredients -> shopping button hidden
    expect(
      screen.queryByRole('button', { name: 'Lisää puuttuvat ostoslistalle' })
    ).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Valmista' }))

    const dialog = await screen.findByRole('dialog')
    await waitFor(() =>
      expect(mockedRecipes.cookRecipe).toHaveBeenCalledWith(
        'rec-1',
        { servings: 4, dry_run: true, allow_partial: false },
        { idempotencyKey: undefined }
      )
    )
    expect(await within(dialog).findByText('Vähennetään varastosta')).toBeInTheDocument()
    expect(within(dialog).getByText('Penne')).toBeInTheDocument()
    expect(within(dialog).getByText('300 g')).toBeInTheDocument()
    expect(within(dialog).getByText(/Parasta ennen/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Vahvista valmistus' }))

    await waitFor(() =>
      expect(mockedRecipes.cookRecipe).toHaveBeenLastCalledWith(
        'rec-1',
        { servings: 4, dry_run: false, allow_partial: false },
        { idempotencyKey: 'mock-idempotency-key' }
      )
    )

    // Sheet closes and toast with Undo action appears
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(await screen.findByText('Valmistettu: "Tomaattipasta"')).toBeInTheDocument()

    const undoBtn = screen.getByRole('button', { name: 'Kumoa' })
    // Use fireEvent.click to avoid BottomSheet's 500ms tap-through guard right after close.
    fireEvent.click(undoBtn)

    await waitFor(() => expect(mockedInventory.undo).toHaveBeenCalledWith('batch-cook-1'))
    expect(await screen.findByText('Valmistus kumottu')).toBeInTheDocument()
  })

  it('requires explicit allow_partial opt-in when required shortages exist', async () => {
    const user = userEvent.setup()
    mockedRecipes.getRecipe.mockResolvedValue(RECIPE)
    const dryRunWithShortages: RecipeCookResponse = {
      session_id: null,
      recipe_id: 'rec-1',
      recipe_name: 'Tomaattipasta',
      servings: 4,
      dry_run: true,
      batch_id: null,
      deductions: [
        {
          recipe_ingredient_id: 'ing-2',
          ingredient_name: 'Penne',
          inventory_item_id: 'inv-1',
          product_id: 'prod-2',
          product_name: 'Penne',
          amount: 300,
          unit: 'g',
          remaining: 0,
          status: 'empty',
          swapped: false,
        },
      ],
      shortages: [
        {
          recipe_ingredient_id: 'ing-1',
          ingredient_name: 'Tomaattimurska',
          optional: false,
          reason: 'missing',
          required_amount: 400,
          available_amount: 0,
          shortage_amount: 400,
          unit: 'g',
          product_id: 'prod-1',
          product_name: 'Tomaattimurska',
        },
        {
          recipe_ingredient_id: 'ing-opt',
          ingredient_name: 'Basilika',
          optional: true,
          reason: 'unlinked',
          required_amount: null,
          available_amount: null,
          shortage_amount: null,
          unit: null,
          product_id: null,
          product_name: null,
        },
      ],
      swaps: [],
      cooked_at: null,
    }
    const partialCookResponse: RecipeCookResponse = {
      ...dryRunWithShortages,
      session_id: 'sess-2',
      dry_run: false,
      batch_id: 'batch-cook-2',
      cooked_at: '2026-10-01T12:05:00Z',
    }
    mockedRecipes.cookRecipe
      .mockResolvedValueOnce(dryRunWithShortages)
      .mockResolvedValueOnce(partialCookResponse)

    renderDetail()
    await screen.findByRole('heading', { name: 'Tomaattipasta' })

    fireEvent.click(screen.getByRole('button', { name: 'Valmista' }))

    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByText('Puutteet')).toBeInTheDocument()
    expect(within(dialog).getByText('Tomaattimurska')).toBeInTheDocument()
    expect(within(dialog).getByText('Pakollinen')).toBeInTheDocument()
    expect(within(dialog).getByText('Basilika')).toBeInTheDocument()
    expect(within(dialog).getByText('Valinnainen')).toBeInTheDocument()
    expect(within(dialog).getByText('Puuttuu 400 g')).toBeInTheDocument()

    // Confirm button is disabled until allow_partial is checked
    const confirmBtn = within(dialog).getByRole('button', { name: 'Vahvista valmistus' })
    expect(confirmBtn).toBeDisabled()

    await user.click(within(dialog).getByRole('checkbox', { name: 'Valmista silti (osittain)' }))

    const partialBtn = within(dialog).getByRole('button', { name: 'Valmista silti (osittain)' })
    expect(partialBtn).toBeEnabled()
    await user.click(partialBtn)

    await waitFor(() =>
      expect(mockedRecipes.cookRecipe).toHaveBeenLastCalledWith(
        'rec-1',
        { servings: 4, dry_run: false, allow_partial: true },
        { idempotencyKey: 'mock-idempotency-key' }
      )
    )
  })

  it('adds missing ingredients to the shopping list for the current servings count', async () => {
    mockedRecipes.getRecipe.mockResolvedValue(RECIPE)
    mockedShopping.generate.mockResolvedValue({
      added: [
        {
          product_id: null,
          name: 'Tomaattimurska',
          need: 500,
          unit: 'g',
          on_hand: null,
          min_stock: 0,
          item_id: 'shop-1',
          reason: 'Tomaattipasta',
        },
      ],
      updated: [],
      unchanged: [],
      skipped: [],
      dry_run: false,
    })

    renderDetail()
    await screen.findByRole('heading', { name: 'Tomaattipasta' })

    // Step servings to 5 first
    fireEvent.click(screen.getByRole('button', { name: 'Lisää annos' }))
    await waitFor(() =>
      expect(mockedRecipes.getRecipeAvailability).toHaveBeenCalledWith('rec-1', 5)
    )

    // Use fireEvent.click to avoid BottomSheet's 500ms cross-test tap-through guard.
    fireEvent.click(screen.getByRole('button', { name: 'Lisää puuttuvat ostoslistalle' }))

    await waitFor(() =>
      expect(mockedShopping.generate).toHaveBeenCalledWith(
        { sources: [{ recipe: { id: 'rec-1', servings: 5 } }], dry_run: false },
        'mock-idempotency-key'
      )
    )
    expect(await screen.findByText('Lisättiin 1 tuote ostoslistalle')).toBeInTheDocument()
  })

  it('renders Cook sheet and Add missing to shopping list copy in English', async () => {
    window.localStorage.setItem(LANGUAGE_KEY, 'en')
    mockedRecipes.getRecipe.mockResolvedValue(RECIPE)
    mockedShopping.generate.mockResolvedValue({
      added: [],
      updated: [],
      unchanged: [],
      skipped: [],
      dry_run: false,
    })
    mockedRecipes.cookRecipe.mockResolvedValue({
      session_id: null,
      recipe_id: 'rec-1',
      recipe_name: 'Tomaattipasta',
      servings: 4,
      dry_run: true,
      batch_id: null,
      deductions: [],
      shortages: [],
      swaps: [],
      cooked_at: null,
    })

    renderDetail()
    await screen.findByRole('heading', { name: 'Tomaattipasta' })

    fireEvent.click(screen.getByRole('button', { name: 'Add missing to shopping list' }))
    expect(
      await screen.findByText('Everything needed is already in stock or on the shopping list')
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Cook' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Cook recipe')).toBeInTheDocument()
    expect(await within(dialog).findByText('No stock items will be deducted.')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Confirm cook' })).toBeEnabled()
  })

  it('shows honest cookable_with_swaps badge, opens Swap sheet on short ingredients, and passes confirmed swaps into CookRecipeSheet', async () => {
    const user = userEvent.setup()
    mockedRecipes.getRecipe.mockResolvedValue(RECIPE)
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
      missing_count: 1,
      unlinked_count: 0,
      expiring_score: 0,
      cookable_with_swaps: true,
      swaps_needed_count: 1,
      ingredients: [
        {
          ingredient_id: 'ing-1',
          name: 'Tomaattimurska',
          optional: false,
          status: 'missing',
          required_amount: 400,
          unit: 'g',
          available_amount: 0,
          shortage_amount: 400,
          unit_mismatch: false,
          product_id: 'prod-1',
          product_name: 'Crushed Tomatoes',
          link_source: 'exact_key',
          earliest_expiry: null,
          confirmed_swaps: [
            {
              swap_id: 'swap-1',
              product_id: 'prod-passata',
              product_name: 'Tomato Passata',
              product_name_fi: 'Tomaattipyree',
              ratio: 1,
              in_stock: true,
              available_amount: 500,
              unit: 'g',
              covers_requirement: true,
              earliest_expiry_date: '2026-10-12',
            },
          ],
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
          earliest_expiry: '2026-10-10',
          confirmed_swaps: [],
        },
      ],
    })
    mockedRecipes.getIngredientSwaps.mockResolvedValue({
      recipe_id: 'rec-1',
      ingredient_id: 'ing-1',
      ingredient_name: 'Tomaattimurska',
      candidates: [],
    })

    const swappedDryRun: RecipeCookResponse = {
      session_id: null,
      recipe_id: 'rec-1',
      recipe_name: 'Tomaattipasta',
      servings: 4,
      dry_run: true,
      batch_id: null,
      deductions: [
        {
          recipe_ingredient_id: 'ing-1',
          ingredient_name: 'Tomaattimurska',
          inventory_item_id: 'inv-passata',
          product_id: 'prod-passata',
          product_name: 'Tomaattipyree',
          amount: 400,
          unit: 'g',
          remaining: 100,
          status: 'partial',
          swapped: true,
        },
      ],
      shortages: [],
      swaps: [{ recipe_ingredient_id: 'ing-1', product_id: 'prod-passata', ratio: 1 }],
      cooked_at: null,
    }
    mockedRecipes.cookRecipe
      .mockResolvedValueOnce(swappedDryRun)
      .mockResolvedValueOnce({
        ...swappedDryRun,
        session_id: 'sess-swap-1',
        dry_run: false,
        batch_id: 'batch-swap-1',
        cooked_at: '2026-10-01T12:10:00Z',
      })

    renderDetail()

    // Exact-link availability badge stays untouched alongside honest cookable_with_swaps badge
    expect(await screen.findByText('1/2 saatavilla')).toBeInTheDocument()
    expect(screen.getByText('Valmistettavissa 1 vaihdolla')).toBeInTheDocument()
    // Confirmed swap shown clearly beneath the ingredient
    expect(screen.getByText('Vaihto: Tomaattipyree')).toBeInTheDocument()

    // Only the missing ingredient gets the Swap… button (not available Penne)
    const swapButtons = screen.getAllByRole('button', { name: 'Vaihda…' })
    expect(swapButtons).toHaveLength(1)

    // Opening Swap… calls getIngredientSwaps with suggest=false
    fireEvent.click(swapButtons[0])
    const swapDialog = await screen.findByRole('dialog')
    expect(within(swapDialog).getByText('Korvaa ainesosa')).toBeInTheDocument()
    await waitFor(() =>
      expect(mockedRecipes.getIngredientSwaps).toHaveBeenCalledWith('rec-1', 'ing-1', {
        suggest: false,
      })
    )
    await user.click(within(swapDialog).getByRole('button', { name: 'Sulje' }))

    // Opening Cook passes confirmed swaps on dry-run and confirm
    fireEvent.click(screen.getByRole('button', { name: 'Valmista' }))
    const cookDialog = await screen.findByRole('dialog')

    await waitFor(() =>
      expect(mockedRecipes.cookRecipe).toHaveBeenCalledWith(
        'rec-1',
        {
          servings: 4,
          dry_run: true,
          allow_partial: false,
          swaps: [{ recipe_ingredient_id: 'ing-1', product_id: 'prod-passata', ratio: 1 }],
        },
        { idempotencyKey: undefined }
      )
    )
    expect(within(cookDialog).getByText('Käytettävät vaihdot')).toBeInTheDocument()
    expect(
      within(cookDialog).getByRole('checkbox', { name: 'Tomaattimurska → Tomaattipyree' })
    ).toBeChecked()
    expect(await within(cookDialog).findByText('Vaihto')).toBeInTheDocument()

    await user.click(within(cookDialog).getByRole('button', { name: 'Vahvista valmistus' }))
    await waitFor(() =>
      expect(mockedRecipes.cookRecipe).toHaveBeenLastCalledWith(
        'rec-1',
        {
          servings: 4,
          dry_run: false,
          allow_partial: false,
          swaps: [{ recipe_ingredient_id: 'ing-1', product_id: 'prod-passata', ratio: 1 }],
        },
        { idempotencyKey: 'mock-idempotency-key' }
      )
    )
  })

  it('uses the active swap expiry date instead of original ingredient expiry for swapped partial ingredients in CookRecipeSheet', async () => {
    mockedRecipes.getRecipe.mockResolvedValue(RECIPE)
    mockedRecipes.getRecipeAvailability.mockResolvedValue({
      recipe_id: 'rec-1',
      recipe_name: 'Tomaattipasta',
      servings: 4,
      scaled_servings: null,
      cookable: false,
      available_ratio: 0.5,
      required_count: 2,
      available_count: 1,
      partial_count: 1,
      missing_count: 0,
      unlinked_count: 0,
      expiring_score: 0,
      cookable_with_swaps: true,
      swaps_needed_count: 1,
      ingredients: [
        {
          ingredient_id: 'ing-1',
          name: 'Tomaattimurska',
          optional: false,
          status: 'partial',
          required_amount: 400,
          unit: 'g',
          available_amount: 150,
          shortage_amount: 250,
          unit_mismatch: false,
          product_id: 'prod-1',
          product_name: 'Crushed Tomatoes',
          link_source: 'exact_key',
          earliest_expiry: '2026-10-03',
          confirmed_swaps: [
            {
              swap_id: 'swap-1',
              product_id: 'prod-passata',
              product_name: 'Tomato Passata',
              product_name_fi: 'Tomaattipyree',
              ratio: 1,
              in_stock: true,
              available_amount: 500,
              unit: 'g',
              covers_requirement: true,
              earliest_expiry_date: '2026-10-18',
            },
          ],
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
          earliest_expiry: '2026-10-10',
          confirmed_swaps: [],
        },
      ],
    })
    mockedRecipes.cookRecipe.mockResolvedValue({
      session_id: null,
      recipe_id: 'rec-1',
      recipe_name: 'Tomaattipasta',
      servings: 4,
      dry_run: true,
      batch_id: null,
      deductions: [
        {
          recipe_ingredient_id: 'ing-1',
          ingredient_name: 'Tomaattimurska',
          inventory_item_id: 'inv-passata',
          product_id: 'prod-passata',
          product_name: 'Tomaattipyree',
          amount: 400,
          unit: 'g',
          remaining: 100,
          status: 'partial',
          swapped: true,
        },
        {
          recipe_ingredient_id: 'ing-2',
          ingredient_name: 'Penne',
          inventory_item_id: 'inv-penne',
          product_id: 'prod-2',
          product_name: 'Penne',
          amount: 300,
          unit: 'g',
          remaining: 200,
          status: 'partial',
          swapped: false,
        },
      ],
      shortages: [],
      swaps: [{ recipe_ingredient_id: 'ing-1', product_id: 'prod-passata', ratio: 1 }],
      cooked_at: null,
    })

    renderDetail()
    expect(await screen.findByText('Valmistettavissa 1 vaihdolla')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Valmista' }))
    const cookDialog = await screen.findByRole('dialog')

    // Swap's expiry (18. lokakuuta 2026) is shown, not the original partial ingredient's expiry (3. lokakuuta 2026)
    expect(await within(cookDialog).findByText(/18\. lokakuuta 2026/)).toBeInTheDocument()
    expect(within(cookDialog).queryByText(/3\. lokakuuta 2026/)).not.toBeInTheDocument()
    // Non-swapped ingredient still uses its own expiry (10. lokakuuta 2026)
    expect(within(cookDialog).getByText(/10\. lokakuuta 2026/)).toBeInTheDocument()
  })
})

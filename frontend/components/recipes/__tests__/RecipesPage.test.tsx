/**
 * Recipes list page tests (RC7): list, search, tag filter, Finnish empty state, and create.
 */

import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '@/components/ui/Toast'
import { LANGUAGE_KEY } from '@/lib/language'
import recipesAPI from '@/lib/api/recipes'
import RecipesPage from '@/app/recipes/page'
import type { Recipe, RecipeAvailability } from '@/types/recipe'

let mockSearch = ''
const mockPush = jest.fn()
jest.mock('next/navigation', () => ({
  useSearchParams: () => new URLSearchParams(mockSearch),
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
    importRecipe: jest.fn(),
    updateRecipe: jest.fn(),
    deleteRecipe: jest.fn(),
    linkIngredientProduct: jest.fn(),
  },
}))

const mockedAPI = recipesAPI as jest.Mocked<typeof recipesAPI>

const PASTA: Recipe = {
  id: 'rec-1',
  name: 'Tomaattipasta',
  description: 'Nopea arki-illan pasta',
  servings: 4,
  scaled_servings: null,
  total_time_minutes: 20,
  active_time_minutes: 15,
  difficulty: 'easy',
  tags: ['pasta', 'nopea'],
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
      id: 's-1',
      section_id: null,
      order: 0,
      text: 'Keitä pasta',
      timer_min_seconds: 480,
      timer_max_seconds: null,
      completion_criterion: null,
    },
  ],
  ingredients: [
    {
      id: 'i-1',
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
    },
  ],
}

const SOUP: Recipe = {
  ...PASTA,
  id: 'rec-2',
  name: 'Lohikeitto',
  description: 'Perinteinen keitto',
  total_time_minutes: 35,
  tags: ['keitto'],
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <RecipesPage />
      </ToastProvider>
    </QueryClientProvider>
  )
}

beforeEach(() => {
  jest.clearAllMocks()
  mockSearch = ''
  mockedAPI.listCookableRecipes.mockResolvedValue([])
  window.localStorage.setItem(LANGUAGE_KEY, 'fi')
})

afterEach(() => {
  window.localStorage.clear()
})

describe('RecipesPage', () => {
  it('lists recipes and links each card to /recipes/:id', async () => {
    mockedAPI.listRecipes.mockResolvedValue([PASTA, SOUP])
    renderPage()

    expect(await screen.findByText('Tomaattipasta')).toBeInTheDocument()
    expect(screen.getByText('Lohikeitto')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Tomaattipasta/i })).toHaveAttribute(
      'href',
      '/recipes/rec-1'
    )
  })

  it('filters by search term (q) and tag', async () => {
    const user = userEvent.setup()
    mockedAPI.listRecipes.mockResolvedValue([PASTA, SOUP])
    renderPage()

    await screen.findByText('Tomaattipasta')

    // Click a tag chip
    await user.click(screen.getByRole('button', { name: 'keitto' }))
    await waitFor(() =>
      expect(mockedAPI.listRecipes).toHaveBeenCalledWith(
        expect.objectContaining({ tag: 'keitto' })
      )
    )

    // Type in search input
    const search = screen.getByPlaceholderText('Hae reseptejä…')
    await user.type(search, 'lohi')
    await waitFor(
      () =>
        expect(mockedAPI.listRecipes).toHaveBeenCalledWith(
          expect.objectContaining({ q: 'lohi', tag: 'keitto' })
        ),
      { timeout: 1500 }
    )
  })

  it('shows a Finnish empty state when no recipes match', async () => {
    mockedAPI.listRecipes.mockResolvedValue([])
    renderPage()

    expect(await screen.findByText('Ei vielä reseptejä')).toBeInTheDocument()
  })

  it('lets the cook create a recipe with ingredients and steps', async () => {
    const user = userEvent.setup()
    mockedAPI.listRecipes.mockResolvedValue([])
    mockedAPI.createRecipe.mockResolvedValue(PASTA)
    renderPage()

    await screen.findByText('Ei vielä reseptejä')

    await user.click(screen.getAllByRole('button', { name: 'Uusi resepti' })[0])

    await user.type(screen.getByLabelText('Nimi'), 'Tomaattipasta')
    await user.clear(screen.getByLabelText('Annokset'))
    await user.type(screen.getByLabelText('Annokset'), '4')
    await user.type(screen.getByLabelText('Kokonaisaika (min)'), '20')
    await user.type(screen.getByLabelText('Tunnisteet'), 'pasta, nopea')

    // Fill first ingredient row
    await user.type(screen.getByPlaceholderText('Ainesosa'), 'Penne')
    await user.type(screen.getByPlaceholderText('Määrä'), '400')

    // Fill first step row
    await user.type(screen.getByPlaceholderText('Vaiheen ohje'), 'Keitä pasta')

    await user.click(screen.getByRole('button', { name: 'Tallenna resepti' }))

    await waitFor(() => expect(mockedAPI.createRecipe).toHaveBeenCalledTimes(1))
    expect(mockedAPI.createRecipe).toHaveBeenCalledWith(
      expect.objectContaining({
        name: 'Tomaattipasta',
        servings: 4,
        total_time_minutes: 20,
        tags: ['pasta', 'nopea'],
        ingredients: [expect.objectContaining({ name: 'Penne', amount: 400, unit: 'g' })],
        steps: [expect.objectContaining({ text: 'Keitä pasta' })],
      })
    )
  })

  it('shows availability badges and filters by cookable and expiring recipes', async () => {
    const pastaAvailability: RecipeAvailability = {
      recipe_id: 'rec-1',
      recipe_name: 'Tomaattipasta',
      servings: 4,
      scaled_servings: null,
      cookable: true,
      available_ratio: 1,
      required_count: 2,
      available_count: 2,
      partial_count: 0,
      missing_count: 0,
      unlinked_count: 0,
      expiring_score: 0,
      ingredients: [],
    }
    const soupAvailability: RecipeAvailability = {
      recipe_id: 'rec-2',
      recipe_name: 'Lohikeitto',
      servings: 4,
      scaled_servings: null,
      cookable: false,
      available_ratio: 0.75,
      required_count: 4,
      available_count: 3,
      partial_count: 0,
      missing_count: 1,
      unlinked_count: 0,
      expiring_score: 0.85,
      ingredients: [],
    }

    mockedAPI.listRecipes.mockResolvedValue([PASTA, SOUP])
    mockedAPI.listCookableRecipes.mockImplementation(async (params) =>
      params?.strategy === 'expiring'
        ? [soupAvailability, pastaAvailability]
        : [pastaAvailability, soupAvailability]
    )

    renderPage()

    expect(await screen.findByText('Tomaattipasta')).toBeInTheDocument()
    expect(await screen.findByText('Voi kokata')).toBeInTheDocument()
    expect(screen.getByText('3/4 saatavilla')).toBeInTheDocument()
    expect(screen.getAllByText('Käyttää vanhenevia').length).toBeGreaterThanOrEqual(2)

    // Filter to "Can cook now"
    fireEvent.click(screen.getByRole('button', { name: 'Voi kokata nyt' }))
    expect(screen.getByText('Tomaattipasta')).toBeInTheDocument()
    expect(screen.queryByText('Lohikeitto')).not.toBeInTheDocument()

    // Filter to "Uses expiring"
    fireEvent.click(screen.getByRole('button', { name: 'Käyttää vanhenevia' }))
    await waitFor(() =>
      expect(mockedAPI.listCookableRecipes).toHaveBeenCalledWith({ strategy: 'expiring' })
    )
    expect(screen.getByText('Lohikeitto')).toBeInTheDocument()
    expect(screen.queryByText('Tomaattipasta')).not.toBeInTheDocument()
  })

  it('sorts expiring recipes by expiring_score desc and renders English availability labels', async () => {
    window.localStorage.setItem(LANGUAGE_KEY, 'en')
    const pastaAvailability: RecipeAvailability = {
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
      expiring_score: 0.25,
      ingredients: [],
    }
    const soupAvailability: RecipeAvailability = {
      recipe_id: 'rec-2',
      recipe_name: 'Lohikeitto',
      servings: 4,
      scaled_servings: null,
      cookable: false,
      available_ratio: 0.5,
      required_count: 2,
      available_count: 1,
      partial_count: 0,
      missing_count: 1,
      unlinked_count: 0,
      expiring_score: 0.9,
      ingredients: [],
    }

    mockedAPI.listRecipes.mockResolvedValue([PASTA, SOUP])
    mockedAPI.listCookableRecipes.mockResolvedValue([soupAvailability, pastaAvailability])

    renderPage()

    expect(await screen.findByText('Can cook')).toBeInTheDocument()
    expect(screen.getByText('1/2 available')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Uses expiring' }))
    await waitFor(() =>
      expect(mockedAPI.listCookableRecipes).toHaveBeenCalledWith({ strategy: 'expiring' })
    )
    const headings = screen.getAllByRole('heading', { level: 2 }).map((el) => el.textContent)
    expect(headings).toEqual(['Lohikeitto', 'Tomaattipasta'])
  })

  it('honours initial ?filter=cookable and ?filter=expiring query params and shows honest cookable_with_swaps badge', async () => {
    const pastaAvailability: RecipeAvailability = {
      recipe_id: 'rec-1',
      recipe_name: 'Tomaattipasta',
      servings: 4,
      scaled_servings: null,
      cookable: true,
      available_ratio: 1,
      required_count: 2,
      available_count: 2,
      partial_count: 0,
      missing_count: 0,
      unlinked_count: 0,
      expiring_score: 0,
      cookable_with_swaps: false,
      swaps_needed_count: 0,
      ingredients: [],
    }
    const soupAvailability: RecipeAvailability = {
      recipe_id: 'rec-2',
      recipe_name: 'Lohikeitto',
      servings: 4,
      scaled_servings: null,
      cookable: false,
      available_ratio: 0.75,
      required_count: 4,
      available_count: 3,
      partial_count: 0,
      missing_count: 1,
      unlinked_count: 0,
      expiring_score: 0.85,
      cookable_with_swaps: true,
      swaps_needed_count: 1,
      ingredients: [],
    }

    mockedAPI.listRecipes.mockResolvedValue([PASTA, SOUP])
    mockedAPI.listCookableRecipes.mockResolvedValue([pastaAvailability, soupAvailability])

    // Landing from Fridge ("Mitä tänään?") opens directly on cookable filter
    mockSearch = 'filter=cookable'
    const first = renderPage()
    expect(await screen.findByText('Tomaattipasta')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Voi kokata nyt' })).toHaveAttribute(
      'aria-pressed',
      'true'
    )
    expect(screen.queryByText('Lohikeitto')).not.toBeInTheDocument()
    first.unmount()

    // Landing with ?filter=expiring shows expiring recipe with honest secondary swap badge
    mockSearch = 'filter=expiring'
    renderPage()
    expect(await screen.findByText('Lohikeitto')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Käyttää vanhenevia' })).toHaveAttribute(
      'aria-pressed',
      'true'
    )
    expect(screen.getByText('3/4 saatavilla')).toBeInTheDocument()
    expect(screen.getByText('Valmistettavissa 1 vaihdolla')).toBeInTheDocument()
  })

  it('opens the ImportRecipeSheet from the header Import button', async () => {
    mockedAPI.listRecipes.mockResolvedValue([PASTA])
    renderPage()

    await screen.findByText('Tomaattipasta')

    // Use fireEvent.click (detail === 0) so the UI1 BottomSheet tap-through guard
    // from earlier sheet-closing tests in this file does not swallow the click.
    fireEvent.click(screen.getByRole('button', { name: 'Tuo' }))
    expect(screen.getByRole('dialog', { name: 'Tuo resepti' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'JSON-LD (schema.org)' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'HowToCook JSON' })).toBeInTheDocument()
  })
})

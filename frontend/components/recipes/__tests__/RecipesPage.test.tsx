/**
 * Recipes list page tests (RC7): list, search, tag filter, Finnish empty state, and create.
 */

import React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '@/components/ui/Toast'
import { LANGUAGE_KEY } from '@/lib/language'
import recipesAPI from '@/lib/api/recipes'
import RecipesPage from '@/app/recipes/page'
import type { Recipe } from '@/types/recipe'

jest.mock('@/lib/api/recipes', () => ({
  __esModule: true,
  default: {
    listRecipes: jest.fn(),
    getRecipe: jest.fn(),
    createRecipe: jest.fn(),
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
})

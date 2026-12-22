/**
 * ImportRecipeSheet tests (RC7e):
 * Format auto-detection, file upload, pasted JSON, dry-run preview, unlinked ingredients,
 * warnings, create/update/unchanged/conflict_edited flows, error display, and clean reset.
 */

import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  ImportRecipeSheet,
  detectImportFormat,
} from '@/components/recipes/ImportRecipeSheet'
import { ToastProvider } from '@/components/ui/Toast'
import { APIError } from '@/lib/api/errors'
import recipesAPI from '@/lib/api/recipes'
import { LANGUAGE_KEY } from '@/lib/language'
import type { Recipe, RecipeImportResponse } from '@/types/recipe'

const mockPush = jest.fn()
jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: mockPush }),
}))

jest.mock('@/lib/api/recipes', () => ({
  __esModule: true,
  default: {
    importRecipe: jest.fn(),
  },
}))

const mockedAPI = recipesAPI as jest.Mocked<typeof recipesAPI>

const SAMPLE_RECIPE: Recipe = {
  id: 'rec-99',
  name: 'Lohikeitto',
  description: 'Kermainen lohikeitto',
  servings: 4,
  scaled_servings: null,
  total_time_minutes: 35,
  active_time_minutes: 15,
  difficulty: 'easy',
  tags: ['keitto', 'kala'],
  source: 'import',
  source_url: 'https://example.fi/lohikeitto',
  source_id: 'https://example.fi/lohikeitto',
  source_hash: 'sha256:abc',
  language: 'fi',
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  sections: [],
  steps: [
    {
      id: 'st-1',
      section_id: null,
      order: 0,
      text: 'Keitä perunat',
      timer_min_seconds: 600,
      timer_max_seconds: null,
      completion_criterion: null,
    },
  ],
  ingredients: [
    {
      id: 'in-1',
      section_id: null,
      step_id: null,
      order: 0,
      name: 'Lohi',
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

function makePreviewResponse(
  overrides: Partial<RecipeImportResponse> = {}
): RecipeImportResponse {
  return {
    action: 'create',
    dry_run: true,
    recipe: null,
    preview: {
      name: 'Lohikeitto',
      description: 'Kermainen lohikeitto',
      servings: 4,
      total_time_minutes: 35,
      active_time_minutes: 15,
      difficulty: 'easy',
      tags: ['keitto', 'kala'],
      source_url: 'https://example.fi/lohikeitto',
      source_id: 'https://example.fi/lohikeitto',
      source_hash: 'sha256:abc',
      language: 'fi',
      sections: [],
      steps: [
        {
          order: 0,
          section_order: null,
          text: 'Keitä perunat',
          timer_min_seconds: 600,
          timer_max_seconds: null,
          completion_criterion: null,
        },
        {
          order: 1,
          section_order: null,
          text: 'Lisää lohi ja kerma',
          timer_min_seconds: 300,
          timer_max_seconds: null,
          completion_criterion: null,
        },
      ],
      ingredients: [
        {
          order: 0,
          section_order: null,
          name: 'Lohi',
          amount: 400,
          unit: 'g',
          note: null,
          optional: false,
          product_master_id: null,
          product_name: null,
          link_source: null,
        },
        {
          order: 1,
          section_order: null,
          name: 'Tilli',
          amount: 1,
          unit: 'pcs',
          note: null,
          optional: true,
          product_master_id: null,
          product_name: null,
          link_source: null,
        },
      ],
    },
    unlinked_ingredients: ['Lohi', 'Tilli'],
    warnings: ['Tuntematon yksikkö rivillä 2'],
    ...overrides,
  }
}

function renderSheet(props: { open?: boolean; onClose?: jest.Mock } = {}) {
  const onClose = props.onClose ?? jest.fn()
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const view = render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <ImportRecipeSheet open={props.open ?? true} onClose={onClose} />
      </ToastProvider>
    </QueryClientProvider>
  )
  return { ...view, onClose, client }
}

beforeEach(() => {
  jest.clearAllMocks()
  window.localStorage.setItem(LANGUAGE_KEY, 'fi')
})

afterEach(() => {
  window.localStorage.clear()
})

describe('detectImportFormat', () => {
  it('detects HowToCook Format 1 when format === 1 and ingredients is an array', () => {
    expect(detectImportFormat({ format: 1, name: 'Test', ingredients: [] })).toBe('howtocook')
  })

  it('detects schema.org JSON-LD from @type, @graph, or array of JSON-LD objects', () => {
    expect(detectImportFormat({ '@type': 'Recipe', name: 'Test' })).toBe('json_ld')
    expect(detectImportFormat({ '@graph': [{ '@type': 'Recipe' }] })).toBe('json_ld')
    expect(detectImportFormat([{ '@context': 'https://schema.org', '@type': 'Recipe' }])).toBe(
      'json_ld'
    )
  })

  it('returns null for unrecognized JSON', () => {
    expect(detectImportFormat({ name: 'Plain' })).toBeNull()
    expect(detectImportFormat(null)).toBeNull()
    expect(detectImportFormat('string')).toBeNull()
  })
})

describe('ImportRecipeSheet', () => {
  it('auto-detects howtocook from an uploaded .json file, allows manual override, previews, and imports', async () => {
    const user = userEvent.setup()
    const onClose = jest.fn()
    mockedAPI.importRecipe
      .mockResolvedValueOnce(makePreviewResponse({ action: 'create', dry_run: true }))
      .mockResolvedValueOnce(
        makePreviewResponse({ action: 'create', dry_run: false, recipe: SAMPLE_RECIPE })
      )

    renderSheet({ onClose })

    // Default format is json_ld
    const jsonLdBtn = screen.getByRole('button', { name: 'JSON-LD (schema.org)' })
    const howToCookBtn = screen.getByRole('button', { name: 'HowToCook JSON' })
    expect(jsonLdBtn).toHaveAttribute('aria-pressed', 'true')
    expect(howToCookBtn).toHaveAttribute('aria-pressed', 'false')

    // Upload a HowToCook .json file
    const htcPayload = { format: 1, name: 'Lohikeitto', ingredients: [{ name: 'Lohi' }] }
    const file = new File([JSON.stringify(htcPayload)], 'lohikeitto.json', {
      type: 'application/json',
    })
    const fileInput = screen.getByLabelText('JSON-tiedosto') as HTMLInputElement
    await user.upload(fileInput, file)

    await waitFor(() => expect(howToCookBtn).toHaveAttribute('aria-pressed', 'true'))
    expect(screen.getByText('Ladattu tiedosto: lohikeitto.json')).toBeInTheDocument()

    // Optional source URL
    await user.type(
      screen.getByLabelText('Lähdeosoite (valinnainen)'),
      'https://example.fi/lohikeitto'
    )

    // Preview (dry_run: true)
    await user.click(screen.getByRole('button', { name: 'Esikatsele' }))

    await waitFor(() => expect(mockedAPI.importRecipe).toHaveBeenCalledTimes(1))
    expect(mockedAPI.importRecipe).toHaveBeenCalledWith({
      format: 'howtocook',
      payload: htcPayload,
      dry_run: true,
      source_url: 'https://example.fi/lohikeitto',
      force: false,
    })

    // Preview summary, action badge, unlinked ingredients, and warnings
    expect(await screen.findByText('Lohikeitto')).toBeInTheDocument()
    expect(screen.getByText('Uusi resepti')).toBeInTheDocument()
    expect(screen.getByText('4 annosta')).toBeInTheDocument()
    expect(screen.getByText('Kokonaisaika 35 min')).toBeInTheDocument()
    expect(screen.getByText('2 ainesosaa')).toBeInTheDocument()
    expect(screen.getByText('2 vaihetta')).toBeInTheDocument()
    expect(screen.getByText('2 linkittämätöntä ainesosaa')).toBeInTheDocument()
    expect(screen.getByText('Lohi')).toBeInTheDocument()
    expect(screen.getByText('Tilli')).toBeInTheDocument()
    expect(screen.getByText('Tuntematon yksikkö rivillä 2')).toBeInTheDocument()

    // Confirm real import (dry_run: false)
    await user.click(screen.getByRole('button', { name: 'Tuo resepti' }))

    await waitFor(() => expect(mockedAPI.importRecipe).toHaveBeenCalledTimes(2))
    expect(mockedAPI.importRecipe).toHaveBeenLastCalledWith({
      format: 'howtocook',
      payload: htcPayload,
      dry_run: false,
      source_url: 'https://example.fi/lohikeitto',
      force: false,
    })
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(mockPush).toHaveBeenCalledWith('/recipes/rec-99')
    expect(screen.getByText('Tuotu: "Lohikeitto"')).toBeInTheDocument()
  })

  it('shows inline validation error for malformed JSON and backend 400 invalid errors', async () => {
    const user = userEvent.setup()
    renderSheet()

    const textarea = screen.getByLabelText('Reseptin JSON')
    fireEvent.change(textarea, { target: { value: '{ bad json' } })
    await user.click(screen.getByRole('button', { name: 'Esikatsele' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Anna kelvollinen JSON')
    expect(mockedAPI.importRecipe).not.toHaveBeenCalled()

    // Valid JSON but backend rejects with 400 invalid
    mockedAPI.importRecipe.mockRejectedValueOnce(
      new APIError(400, 'invalid', 'Missing recipe name')
    )
    fireEvent.change(textarea, { target: { value: '{"@type":"Recipe"}' } })
    await user.click(screen.getByRole('button', { name: 'Esikatsele' }))

    await waitFor(() => expect(mockedAPI.importRecipe).toHaveBeenCalledTimes(1))
    expect(screen.getByRole('alert')).toBeInTheDocument()
  })

  it('handles unchanged preview without offering a redundant import button', async () => {
    const user = userEvent.setup()
    const onClose = jest.fn()
    mockedAPI.importRecipe.mockResolvedValueOnce(
      makePreviewResponse({
        action: 'unchanged',
        dry_run: true,
        unlinked_ingredients: [],
        warnings: [],
      })
    )

    renderSheet({ onClose })

    fireEvent.change(screen.getByLabelText('Reseptin JSON'), {
      target: { value: '{"@type":"Recipe","name":"Lohikeitto"}' },
    })
    await user.click(screen.getByRole('button', { name: 'Esikatsele' }))

    expect(await screen.findByText('Jo ajan tasalla')).toBeInTheDocument()
    expect(screen.getByText('Tämä resepti on jo tuotu ja ajan tasalla.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Tuo resepti' })).not.toBeInTheDocument()

    // Close button in footer closes sheet cleanly
    const closeButtons = screen.getAllByRole('button', { name: 'Sulje' })
    await user.click(closeButtons[closeButtons.length - 1])
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('requires explicit overwrite confirmation on conflict_edited and sends force: true', async () => {
    const user = userEvent.setup()
    const onClose = jest.fn()
    mockedAPI.importRecipe
      .mockResolvedValueOnce(
        makePreviewResponse({
          action: 'conflict_edited',
          dry_run: true,
          unlinked_ingredients: [],
          warnings: [],
        })
      )
      .mockResolvedValueOnce(
        makePreviewResponse({
          action: 'update',
          dry_run: false,
          recipe: SAMPLE_RECIPE,
          unlinked_ingredients: [],
          warnings: [],
        })
      )

    renderSheet({ onClose })

    fireEvent.change(screen.getByLabelText('Reseptin JSON'), {
      target: { value: '{"@type":"Recipe","name":"Lohikeitto"}' },
    })
    await user.click(screen.getByRole('button', { name: 'Esikatsele' }))

    expect(await screen.findByText('Muokattu Kyokkissa')).toBeInTheDocument()
    const importBtn = screen.getByRole('button', { name: 'Tuo resepti' })
    expect(importBtn).toBeDisabled()

    await user.click(screen.getByLabelText('Korvaa muokattu resepti'))
    expect(importBtn).toBeEnabled()

    await user.click(importBtn)
    await waitFor(() => expect(mockedAPI.importRecipe).toHaveBeenCalledTimes(2))
    expect(mockedAPI.importRecipe).toHaveBeenLastCalledWith({
      format: 'json_ld',
      payload: { '@type': 'Recipe', name: 'Lohikeitto' },
      dry_run: false,
      source_url: null,
      force: true,
    })
    expect(onClose).toHaveBeenCalledTimes(1)
    expect(mockPush).toHaveBeenCalledWith('/recipes/rec-99')
    expect(screen.getByText('Päivitetty: "Lohikeitto"')).toBeInTheDocument()
  })

  it('resets state cleanly when closed and reopened', async () => {
    const onClose = jest.fn()
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    })
    const { rerender } = render(
      <QueryClientProvider client={client}>
        <ToastProvider>
          <ImportRecipeSheet open onClose={onClose} />
        </ToastProvider>
      </QueryClientProvider>
    )

    fireEvent.change(screen.getByLabelText('Reseptin JSON'), {
      target: { value: '{"format":1,"ingredients":[]}' },
    })
    expect(screen.getByRole('button', { name: 'HowToCook JSON' })).toHaveAttribute(
      'aria-pressed',
      'true'
    )

    rerender(
      <QueryClientProvider client={client}>
        <ToastProvider>
          <ImportRecipeSheet open={false} onClose={onClose} />
        </ToastProvider>
      </QueryClientProvider>
    )
    rerender(
      <QueryClientProvider client={client}>
        <ToastProvider>
          <ImportRecipeSheet open onClose={onClose} />
        </ToastProvider>
      </QueryClientProvider>
    )

    expect(screen.getByLabelText('Reseptin JSON')).toHaveValue('')
    expect(screen.getByRole('button', { name: 'JSON-LD (schema.org)' })).toHaveAttribute(
      'aria-pressed',
      'true'
    )
  })
})

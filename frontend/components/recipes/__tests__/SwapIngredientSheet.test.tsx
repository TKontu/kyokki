/**
 * SwapIngredientSheet tests (RC7d / RC6):
 * - fetches `?suggest=false` on open (never `suggest=true` automatically)
 * - shows confirmed swaps first with Forget action, then in-stock candidates with ratio + expiry
 * - confirms a candidate with custom ratio and shows toast (never touches product link)
 * - triggers `?suggest=true` only on explicit "Suggest with AI" tap and handles empty/populated results
 */

import React from 'react'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '@/components/ui/Toast'
import { SwapIngredientSheet } from '@/components/recipes/SwapIngredientSheet'
import { LANGUAGE_KEY } from '@/lib/language'
import recipesAPI from '@/lib/api/recipes'
import type { RecipeIngredient, RecipeSwapListResponse } from '@/types/recipe'

jest.mock('@/lib/api/recipes', () => ({
  __esModule: true,
  default: {
    getIngredientSwaps: jest.fn(),
    confirmIngredientSwap: jest.fn(),
    forgetIngredientSwap: jest.fn(),
    linkIngredientProduct: jest.fn(),
  },
}))

const mockedAPI = recipesAPI as jest.Mocked<typeof recipesAPI>

const INGREDIENT: RecipeIngredient = {
  id: 'ing-1',
  section_id: null,
  step_id: null,
  order: 0,
  name: 'Kermaviili',
  amount: 2,
  unit: 'dl',
  note: null,
  optional: false,
  ingredient_id: null,
  product_id: 'prod-sour-cream',
  product_name: 'Sour cream',
  link_source: 'exact_key',
  sub_recipe_id: null,
}

const BASE_SWAPS: RecipeSwapListResponse = {
  recipe_id: 'rec-1',
  ingredient_id: 'ing-1',
  ingredient_name: 'Kermaviili',
  candidates: [
    {
      product_id: 'prod-quark',
      product_name: 'Quark',
      product_name_fi: 'Maitorahka',
      category_name: 'Dairy',
      source: 'confirmed',
      swap_id: 'swap-confirmed-1',
      ratio: 1,
      in_stock: true,
      earliest_expiry_date: '2026-10-06',
      reason: null,
    },
    {
      product_id: 'prod-creme',
      product_name: 'Crème fraîche',
      product_name_fi: 'Ranskankerma',
      category_name: 'Dairy',
      source: 'neighbour',
      swap_id: null,
      ratio: 1,
      in_stock: true,
      earliest_expiry_date: '2026-10-05',
      reason: null,
    },
    {
      product_id: 'prod-yogurt',
      product_name: 'Greek yogurt',
      product_name_fi: 'Kreikkalainen jogurtti',
      category_name: 'Dairy',
      source: 'same_category',
      swap_id: null,
      ratio: 1,
      in_stock: true,
      earliest_expiry_date: null,
      reason: null,
    },
  ],
}

function renderSheet(props?: Partial<React.ComponentProps<typeof SwapIngredientSheet>>) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <SwapIngredientSheet
          open
          onClose={jest.fn()}
          recipeId="rec-1"
          ingredient={INGREDIENT}
          {...props}
        />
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

describe('SwapIngredientSheet', () => {
  it('fetches suggest=false on open, shows confirmed swaps first, and allows confirm with ratio and forget', async () => {
    const user = userEvent.setup()
    mockedAPI.getIngredientSwaps.mockResolvedValue(BASE_SWAPS)
    mockedAPI.confirmIngredientSwap.mockResolvedValue({
      id: 'swap-new-1',
      recipe_ingredient_id: 'ing-1',
      product_id: 'prod-creme',
      product_name: 'Crème fraîche',
      product_name_fi: 'Ranskankerma',
      ratio: 1.5,
      confirmed_at: '2026-10-01T12:00:00Z',
    })
    mockedAPI.forgetIngredientSwap.mockResolvedValue(undefined)

    renderSheet()

    const dialog = await screen.findByRole('dialog')
    await waitFor(() =>
      expect(mockedAPI.getIngredientSwaps).toHaveBeenCalledWith('rec-1', 'ing-1', {
        suggest: false,
      })
    )
    // Never calls suggest=true automatically
    expect(mockedAPI.getIngredientSwaps).not.toHaveBeenCalledWith('rec-1', 'ing-1', {
      suggest: true,
    })

    expect(await within(dialog).findByText('Tallennetut vaihdot')).toBeInTheDocument()
    expect(within(dialog).getByText('Maitorahka')).toBeInTheDocument()
    expect(within(dialog).getByText('Ranskankerma')).toBeInTheDocument()
    expect(within(dialog).getByText('Samankaltainen')).toBeInTheDocument()
    expect(within(dialog).getByText('Sama kategoria')).toBeInTheDocument()

    // Confirm Ranskankerma with custom ratio 1.5
    const ratioInput = within(dialog).getByLabelText('Suhde: Ranskankerma')
    await user.clear(ratioInput)
    await user.type(ratioInput, '1.5')

    const confirmButtons = within(dialog).getAllByRole('button', { name: 'Vahvista vaihto' })
    await user.click(confirmButtons[0])

    await waitFor(() =>
      expect(mockedAPI.confirmIngredientSwap).toHaveBeenCalledWith('rec-1', 'ing-1', {
        product_id: 'prod-creme',
        ratio: 1.5,
      })
    )
    expect(mockedAPI.linkIngredientProduct).not.toHaveBeenCalled()
    expect(await screen.findByText('Vaihto tallennettu: Ranskankerma')).toBeInTheDocument()

    // Forget confirmed swap
    await user.click(within(dialog).getByRole('button', { name: 'Unohda' }))
    await waitFor(() =>
      expect(mockedAPI.forgetIngredientSwap).toHaveBeenCalledWith(
        'rec-1',
        'ing-1',
        'swap-confirmed-1'
      )
    )
    expect(await screen.findByText('Vaihto unohdettu')).toBeInTheDocument()
  })

  it('triggers suggest=true only on explicit AI button tap and renders returned model candidates', async () => {
    const user = userEvent.setup()
    mockedAPI.getIngredientSwaps.mockImplementation(async (_rid, _iid, options) => {
      if (options?.suggest) {
        return {
          ...BASE_SWAPS,
          candidates: [
            ...BASE_SWAPS.candidates,
            {
              product_id: 'prod-oat-fraiche',
              product_name: 'Oat fraiche',
              product_name_fi: 'Kaurafraiche',
              category_name: 'Plant-based',
              source: 'model',
              swap_id: null,
              ratio: 1,
              in_stock: true,
              earliest_expiry_date: '2026-10-09',
              reason: 'Kermainen rakenne kastikkeeseen',
            },
          ],
        }
      }
      return BASE_SWAPS
    })

    renderSheet()

    const dialog = await screen.findByRole('dialog')
    await within(dialog).findByText('Ranskankerma')

    expect(mockedAPI.getIngredientSwaps).toHaveBeenCalledTimes(1)
    expect(within(dialog).queryByText('Kaurafraiche')).not.toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Ehdota tekoälyllä' }))

    await waitFor(() =>
      expect(mockedAPI.getIngredientSwaps).toHaveBeenCalledWith('rec-1', 'ing-1', {
        suggest: true,
      })
    )
    expect(await within(dialog).findByText('Kaurafraiche')).toBeInTheDocument()
    expect(within(dialog).getByText('Tekoälyehdotus')).toBeInTheDocument()
    expect(within(dialog).getByText('Kermainen rakenne kastikkeeseen')).toBeInTheDocument()
  })

  it('shows a graceful empty state when AI returns no model candidates and renders English copy', async () => {
    window.localStorage.setItem(LANGUAGE_KEY, 'en')
    const user = userEvent.setup()
    mockedAPI.getIngredientSwaps.mockResolvedValue({
      recipe_id: 'rec-1',
      ingredient_id: 'ing-1',
      ingredient_name: 'Sour cream',
      candidates: [],
    })

    renderSheet()

    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByText('No direct in-stock candidates found.')).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Suggest with AI' }))
    expect(
      await within(dialog).findByText('AI found no suitable in-stock swaps.')
    ).toBeInTheDocument()
  })

  it('does not re-invoke suggest=true after confirming or forgetting a swap and deduplicates confirmed model candidates', async () => {
    const user = userEvent.setup()
    let oatConfirmed = false

    mockedAPI.getIngredientSwaps.mockImplementation(async (_rid, _iid, options) => {
      const confirmedOat = {
        product_id: 'prod-oat-fraiche',
        product_name: 'Oat fraiche',
        product_name_fi: 'Kaurafraiche',
        category_name: 'Plant-based',
        source: 'confirmed' as const,
        swap_id: 'swap-oat-1',
        ratio: 1,
        in_stock: true,
        earliest_expiry_date: '2026-10-09',
        reason: null,
      }
      if (options?.suggest) {
        return {
          ...BASE_SWAPS,
          candidates: [
            ...BASE_SWAPS.candidates,
            {
              product_id: 'prod-oat-fraiche',
              product_name: 'Oat fraiche',
              product_name_fi: 'Kaurafraiche',
              category_name: 'Plant-based',
              source: 'model',
              swap_id: null,
              ratio: 1,
              in_stock: true,
              earliest_expiry_date: '2026-10-09',
              reason: 'Kermainen rakenne kastikkeeseen',
            },
          ],
        }
      }
      return {
        ...BASE_SWAPS,
        candidates: oatConfirmed
          ? [confirmedOat, ...BASE_SWAPS.candidates]
          : BASE_SWAPS.candidates,
      }
    })
    mockedAPI.confirmIngredientSwap.mockImplementation(async () => {
      oatConfirmed = true
      return {
        id: 'swap-oat-1',
        recipe_ingredient_id: 'ing-1',
        product_id: 'prod-oat-fraiche',
        product_name: 'Oat fraiche',
        product_name_fi: 'Kaurafraiche',
        ratio: 1,
        confirmed_at: '2026-10-01T12:05:00Z',
      }
    })
    mockedAPI.forgetIngredientSwap.mockImplementation(async () => {
      oatConfirmed = false
    })

    renderSheet()

    const dialog = await screen.findByRole('dialog')
    await within(dialog).findByText('Ranskankerma')

    // Explicitly request AI suggestions once
    await user.click(within(dialog).getByRole('button', { name: 'Ehdota tekoälyllä' }))
    expect(await within(dialog).findByText('Kaurafraiche')).toBeInTheDocument()

    const suggestTrueCalls = () =>
      mockedAPI.getIngredientSwaps.mock.calls.filter(([, , opts]) => opts?.suggest === true)
    expect(suggestTrueCalls()).toHaveLength(1)

    // Confirm the AI-suggested candidate (last "Vahvista vaihto" button)
    const confirmButtons = within(dialog).getAllByRole('button', { name: 'Vahvista vaihto' })
    await user.click(confirmButtons[confirmButtons.length - 1])

    await waitFor(() =>
      expect(mockedAPI.confirmIngredientSwap).toHaveBeenCalledWith('rec-1', 'ing-1', {
        product_id: 'prod-oat-fraiche',
        ratio: 1,
      })
    )
    // Base query refetched and deduplicated Kaurafraiche into Confirmed swaps (only 1 instance)
    await waitFor(() =>
      expect(within(dialog).getAllByText('Kaurafraiche')).toHaveLength(1)
    )
    expect(within(dialog).queryByText('Tekoälyehdotus')).not.toBeInTheDocument()
    expect(suggestTrueCalls()).toHaveLength(1)

    // Forget a confirmed swap (invalidates recipeKeys.all again)
    const forgetButtons = within(dialog).getAllByRole('button', { name: 'Unohda' })
    await user.click(forgetButtons[0])
    await waitFor(() =>
      expect(mockedAPI.forgetIngredientSwap).toHaveBeenCalledWith(
        'rec-1',
        'ing-1',
        'swap-oat-1'
      )
    )
    await waitFor(() =>
      expect(
        mockedAPI.getIngredientSwaps.mock.calls.filter(([, , opts]) => opts?.suggest === false)
          .length
      ).toBeGreaterThanOrEqual(3)
    )
    // Still never re-invoked with suggest=true
    expect(suggestTrueCalls()).toHaveLength(1)
  })
})

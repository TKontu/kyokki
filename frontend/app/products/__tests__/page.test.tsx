/**
 * The catalog (Q11).
 *
 * Two things this screen exists for: reaching a product that is not in stock, and saying
 * which shelf lives are guesses. Before it, `ProductEditSheet` was rendered from exactly
 * one place - an inventory item's edit sheet - so 35 of the homelab's 50 products could
 * not be opened at all.
 */

import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import { ToastProvider } from '@/components/ui/Toast'
import { isBusy } from '@/lib/appVersion'
import ProductsPage from '../page'
import type { CatalogEstimateResponse, ProductMaster } from '@/types/product'

// `/products?q=<name>` (H58 friction, 2026-10-01): the audit view's item links land here.
const replace = jest.fn()
let mockSearch = ''
jest.mock('next/navigation', () => ({
  useRouter: () => ({ replace }),
  usePathname: () => '/products',
  useSearchParams: () => new URLSearchParams(mockSearch),
}))

const CATEGORIES = [
  {
    id: 'meat',
    display_name: 'Meat & Poultry',
    icon: '🥩',
    default_shelf_life_days: 5,
    sort_order: 10,
    default_storage: 'refrigerator',
    shelf_life_min_days: 1,
    shelf_life_max_days: 60,
  },
  {
    id: 'pantry',
    display_name: 'Pantry',
    icon: '🥫',
    default_shelf_life_days: 365,
    sort_order: 20,
    default_storage: 'pantry',
    shelf_life_min_days: 1,
    shelf_life_max_days: 60,
  },
]

function product(overrides: Partial<ProductMaster> = {}): ProductMaster {
  return {
    id: 'p-mince',
    canonical_name: 'Ground beef',
    category: 'meat',
    storage_type: 'refrigerator',
    default_shelf_life_days: 5,
    shelf_life_source: 'category',
    opened_shelf_life_days: null,
    frozen_shelf_life_days: null,
    avg_piece_grams: null,
    pack_grams: null,
    unit_type: 'weight',
    default_unit: 'g',
    default_quantity: 400,
    min_stock_quantity: null,
    reorder_quantity: null,
    off_product_id: null,
    off_data: null,
    created_at: '2026-09-01T00:00:00Z',
    updated_at: '2026-09-01T00:00:00Z',
    ...overrides,
  }
}

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => {
  server.resetHandlers()
  replace.mockReset()
  mockSearch = ''
})
afterAll(() => server.close())

let queryClient: QueryClient

function renderPage(initialProducts: ProductMaster[], estimate?: CatalogEstimateResponse) {
  const calls: string[] = []
  // Mutable, so confirming or rejecting an emoji (Q18 build) is reflected on the next
  // refetch, exactly as the real API's write would be.
  let products = initialProducts
  server.use(
    http.get(`${API_URL}/products`, ({ request }) => {
      // Mirrors the real filter: the review list asks for `emoji_match=proposed` as a
      // second, independent query alongside the main list.
      const emojiMatch = new URL(request.url).searchParams.get('emoji_match')
      const matching = emojiMatch
        ? products.filter((p) => p.emoji_match === emojiMatch)
        : products
      return HttpResponse.json(matching)
    }),
    http.get(`${API_URL}/categories`, () => HttpResponse.json(CATEGORIES)),
    http.post(`${API_URL}/products/:id/emoji/confirm`, ({ params }) => {
      const updated = { ...products.find((p) => p.id === params.id), emoji_match: 'exact' }
      products = products.map((p) => (p.id === params.id ? (updated as ProductMaster) : p))
      return HttpResponse.json(updated)
    }),
    http.post(`${API_URL}/products/:id/emoji/reject`, ({ params }) => {
      const updated = {
        ...products.find((p) => p.id === params.id),
        emoji_match: 'none',
        emoji: null,
      }
      products = products.map((p) => (p.id === params.id ? (updated as ProductMaster) : p))
      return HttpResponse.json(updated)
    }),
    // Saving from the sheet (operator, 2026-10-07): the next list read answers the edit
    http.patch(`${API_URL}/products/:id`, async ({ params, request }) => {
      const body = (await request.json()) as Partial<ProductMaster>
      const updated = {
        ...(products.find((p) => p.id === params.id) as ProductMaster),
        ...body,
        updated_at: '2026-10-07T10:00:00Z',
      }
      products = products.map((p) => (p.id === params.id ? updated : p))
      return HttpResponse.json(updated)
    }),
    http.get(`${API_URL}/products/:id`, ({ params }) =>
      HttpResponse.json(products.find((p) => p.id === params.id))
    ),
    http.get(`${API_URL}/products/:id/names`, () =>
      HttpResponse.json({ names: [], printed: [] })
    ),
    http.post(`${API_URL}/products/estimate`, ({ request }) => {
      calls.push(new URL(request.url).searchParams.get('apply') ?? 'false')
      return HttpResponse.json(
        estimate ?? {
          considered: 0,
          answered: 0,
          applied: false,
          items_redated: 0,
          changes: [],
        }
      )
    })
  )
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <ProductsPage />
      </ToastProvider>
    </QueryClientProvider>
  )
  return calls
}

describe('ProductsPage', () => {
  beforeEach(() => window.localStorage.clear())

  describe('display language (Post-MVP frontier item 13)', () => {
    it('shows the Finnish name once the cook has chosen Suomi', async () => {
      window.localStorage.setItem('kyokki.language', 'fi')
      renderPage([product({ display_names: { fi: 'Jauheliha' } })])

      expect(await screen.findByText('Jauheliha')).toBeInTheDocument()
      expect(screen.queryByText('Ground beef')).not.toBeInTheDocument()
    })

    it('falls back to the English name when there is no Finnish one', async () => {
      window.localStorage.setItem('kyokki.language', 'fi')
      renderPage([product()])

      expect(await screen.findByText('Ground beef')).toBeInTheDocument()
    })

    it('shows the English name by default', async () => {
      renderPage([product({ display_names: { fi: 'Jauheliha' } })])

      expect(await screen.findByText('Ground beef')).toBeInTheDocument()
      expect(screen.queryByText('Jauheliha')).not.toBeInTheDocument()
    })
  })

  it('lists every product, grouped by category', async () => {
    renderPage([product(), product({ id: 'p-pasta', canonical_name: 'Pasta', category: 'pantry' })])

    expect(await screen.findByText('Ground beef')).toBeInTheDocument()
    expect(screen.getByText('Pasta')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Meat & Poultry' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Pantry' })).toBeInTheDocument()
  })

  it('says which shelf lives are only the category default', async () => {
    // The one number on this screen a cook can act on, and the reason 46 of 50 were wrong.
    renderPage([
      product(),
      product({
        id: 'p-pasta',
        canonical_name: 'Pasta',
        category: 'pantry',
        default_shelf_life_days: 720,
        shelf_life_source: 'model',
      }),
      product({
        id: 'p-ham',
        canonical_name: 'Ham',
        default_shelf_life_days: 10,
        shelf_life_source: 'cook',
      }),
    ])

    expect(await screen.findByText(/5 days · from the category/)).toBeInTheDocument()
    expect(screen.getByText(/720 days · estimated/)).toBeInTheDocument()
    expect(screen.getByText(/10 days · you set this/)).toBeInTheDocument()
  })

  it('counts the guesses in the header', async () => {
    renderPage([product(), product({ id: 'p-ham', canonical_name: 'Ham' })])

    expect(await screen.findByText(/2 products, 2 still using a category default/)).toBeInTheDocument()
  })

  it('opens the editor for a product that is not in stock', async () => {
    // The whole point: ProductEditSheet used to be reachable only through an inventory item.
    renderPage([product()])

    fireEvent.click(await screen.findByRole('button', { name: /Ground beef/ }))

    expect(await screen.findByLabelText('Keeps for')).toHaveValue(5)
  })

  it('shows a saved edit on the row and in the reopened sheet without a reload', async () => {
    // Operator, 2026-10-07: "it does not automatically refresh the products, which gives the
    // impression that the edit did not succeed. Refreshing the screen reveals the edit."
    renderPage([product()])

    fireEvent.click(await screen.findByRole('button', { name: /Ground beef/ }))
    fireEvent.change(await screen.findByLabelText('Keeps for'), { target: { value: '9' } })
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Minced beef' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    fireEvent.click(screen.getByRole('button', { name: 'Keep' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const row = await screen.findByRole('button', { name: /Minced beef/ })
    expect(row).toHaveTextContent('9 days')

    fireEvent.click(row)
    expect(await screen.findByLabelText('Keeps for')).toHaveValue(9)
    expect(screen.getByLabelText('Name')).toHaveValue('Minced beef')
  })

  it('a sheet opened on an old copy of the product follows the server', async () => {
    // The row hands the sheet the product as the list last had it; the sheet's own read of
    // the product is newer, and an untouched field must show that, not the list's copy.
    renderPage([product()])
    const row = await screen.findByRole('button', { name: /Ground beef/ })
    // The product moved on the server after the list was read (another screen, a learned
    // shelf life): the list still has 5, the product itself now says 12.
    server.use(
      http.get(`${API_URL}/products/p-mince`, () =>
        HttpResponse.json(
          product({ default_shelf_life_days: 12, updated_at: '2026-10-07T11:00:00Z' })
        )
      )
    )
    fireEvent.click(row)

    await waitFor(() => expect(screen.getByLabelText('Keeps for')).toHaveValue(12))
  })

  it('proposes before it writes, and only writes on a second tap', async () => {
    const calls = renderPage([product()], {
      considered: 1,
      answered: 1,
      applied: false,
      items_redated: 0,
      changes: [
        {
          id: 'p-mince',
          canonical_name: 'Ground beef',
          category: 'meat',
          current_days: 5,
          proposed_days: 2,
          current_opened: null,
          proposed_opened: null,
        },
      ],
    })

    fireEvent.click(await screen.findByRole('button', { name: /Estimate the guesses/ }))

    const proposal = await screen.findByRole('region', { name: /Proposed shelf lives/ })
    expect(within(proposal).getByText(/5 → 2 days/)).toBeInTheDocument()
    await waitFor(() => expect(calls).toEqual(['false']))

    fireEvent.click(within(proposal).getByRole('button', { name: /Save 1/ }))

    await waitFor(() => expect(calls).toEqual(['false', 'true']))
  })

  it('says what happened to the food, not just to the catalog (Q12)', async () => {
    // A corrected shelf life re-dates the stock that was dated by the old one. Saying
    // only "saved 1 shelf life" would hide the half the cook actually cares about.
    renderPage([product()], {
      considered: 1,
      answered: 1,
      applied: true,
      items_redated: 3,
      changes: [
        {
          id: 'p-mince',
          canonical_name: 'Ground beef',
          category: 'meat',
          current_days: 5,
          proposed_days: 2,
          current_opened: null,
          proposed_opened: null,
        },
      ],
    })

    fireEvent.click(await screen.findByRole('button', { name: /Estimate the guesses/ }))

    expect(await screen.findByText(/Saved 1 shelf lives, 3 items re-dated/)).toBeInTheDocument()
  })

  it('a proposal can be discarded without writing anything', async () => {
    const calls = renderPage([product()], {
      considered: 1,
      answered: 1,
      applied: false,
      items_redated: 0,
      changes: [
        {
          id: 'p-mince',
          canonical_name: 'Ground beef',
          category: 'meat',
          current_days: 5,
          proposed_days: 2,
          current_opened: null,
          proposed_opened: null,
        },
      ],
    })

    fireEvent.click(await screen.findByRole('button', { name: /Estimate the guesses/ }))
    fireEvent.click(await screen.findByRole('button', { name: /Discard/ }))

    await waitFor(() =>
      expect(screen.queryByRole('region', { name: /Proposed shelf lives/ })).not.toBeInTheDocument()
    )
    expect(calls).toEqual(['false'])
  })

  it('says so when the model agreed with everything already stored', async () => {
    renderPage([product()], { considered: 1, answered: 1, applied: false, items_redated: 0, changes: [] })

    fireEvent.click(await screen.findByRole('button', { name: /Estimate the guesses/ }))

    expect(await screen.findByRole('status')).toHaveTextContent(/agreed with what is already stored/)
  })

  it('offers nothing to estimate when no product is guessing', async () => {
    renderPage([product({ shelf_life_source: 'cook' })])

    await screen.findByText('Ground beef')
    expect(screen.queryByRole('button', { name: /Estimate the guesses/ })).not.toBeInTheDocument()
  })

  it('keeps the list and raises no alarm when a background poll fails (LU2)', async () => {
    renderPage([product()])
    await screen.findByText('Ground beef')

    server.use(http.get(`${API_URL}/products`, () => new HttpResponse(null, { status: 503 })))
    await act(async () => {
      await queryClient.refetchQueries()
      // The screen hears of it a tick later
      await new Promise((resolve) => setTimeout(resolve, 0))
    })

    expect(queryClient.getQueryCache().findAll().some((q) => q.state.status === 'error')).toBe(true)
    expect(screen.getByText('Ground beef')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('says so when the catalog cannot be loaded at all', async () => {
    renderPage([])
    server.use(http.get(`${API_URL}/products`, () => new HttpResponse(null, { status: 503 })))
    await act(() => queryClient.resetQueries())

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the catalog.')
  })

  it('points an empty catalog at where products come from', async () => {
    renderPage([])

    expect(await screen.findByText(/created when you confirm a receipt/)).toBeInTheDocument()
  })
})

describe('re-estimating the whole catalog (Q19)', () => {
  // After the estimator was recalibrated, the model's earlier answers are as stale as the
  // placeholders. "Keeps yours": a number the cook set is never sent.
  const PROPOSAL: CatalogEstimateResponse = {
    considered: 2,
    answered: 2,
    applied: false,
    items_redated: 0,
    changes: [
      {
        id: 'p-banana',
        canonical_name: 'Banana',
        category: 'fruits',
        current_days: 7,
        proposed_days: 5,
        current_opened: null,
        proposed_opened: null,
      },
    ],
  }

  function recordRuns(response: CatalogEstimateResponse) {
    const runs: string[] = []
    server.use(
      http.post(`${API_URL}/products/estimate`, ({ request }) => {
        const params = new URL(request.url).searchParams
        runs.push(`${params.get('scope')}:${params.get('apply')}`)
        const apply = params.get('apply') === 'true'
        return HttpResponse.json({ ...response, applied: apply })
      })
    )
    return runs
  }

  it('dry-runs every estimate but the cook\'s, then applies the same scope', async () => {
    renderPage([
      product({ id: 'p-banana', canonical_name: 'Banana', shelf_life_source: 'model' }),
      product({ id: 'p-bacon', canonical_name: 'Bacon', shelf_life_source: 'cook' }),
    ])
    const runs = recordRuns(PROPOSAL)

    fireEvent.click(
      await screen.findByRole('button', { name: 'Re-estimate all (keeps yours)' })
    )

    const proposal = await screen.findByRole('region', { name: /Proposed shelf lives/ })
    expect(within(proposal).getByText(/7 → 5 days/)).toBeInTheDocument()
    expect(runs).toEqual(['all:false'])

    fireEvent.click(within(proposal).getByRole('button', { name: /Save 1/ }))

    await waitFor(() => expect(runs).toEqual(['all:false', 'all:true']))
  })

  it('holds back a new app version while a proposal waits for an answer (LU1)', async () => {
    renderPage([product({ shelf_life_source: 'model' })])
    recordRuns(PROPOSAL)
    // A client of its own: what counts here is the page, not a request still running
    const held = () => isBusy(new QueryClient())

    fireEvent.click(
      await screen.findByRole('button', { name: 'Re-estimate all (keeps yours)' })
    )
    const proposal = await screen.findByRole('region', { name: /Proposed shelf lives/ })
    expect(held()).toBe(true)

    fireEvent.click(within(proposal).getByRole('button', { name: 'Discard' }))
    expect(held()).toBe(false)
  })

  it('the guesses button still asks about guesses only', async () => {
    renderPage([product()])
    const runs = recordRuns(PROPOSAL)

    fireEvent.click(await screen.findByRole('button', { name: /Estimate the guesses/ }))

    await waitFor(() => expect(runs).toEqual(['guesses:false']))
  })

  it('is offered when there are estimates but no guesses', async () => {
    renderPage([product({ shelf_life_source: 'model' })])

    expect(
      await screen.findByRole('button', { name: 'Re-estimate all (keeps yours)' })
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Estimate the guesses/ })).not.toBeInTheDocument()
  })

  it('is not offered when every number is the cook\'s', async () => {
    renderPage([product({ shelf_life_source: 'cook' })])

    await screen.findByText('Ground beef')
    expect(
      screen.queryByRole('button', { name: 'Re-estimate all (keeps yours)' })
    ).not.toBeInTheDocument()
  })
})

describe('the shelf-life audit (H58)', () => {
  const catalog = () => [
    product({ id: 'p-cook', canonical_name: 'Bacon', default_shelf_life_days: 90, shelf_life_source: 'cook' }),
    product({ id: 'p-model', canonical_name: 'Chicken', default_shelf_life_days: 58, shelf_life_source: 'model' }),
    product({ id: 'p-guess', canonical_name: 'Pork', default_shelf_life_days: 5, shelf_life_source: 'category' }),
    product({ id: 'p-fine', canonical_name: 'Turkey', default_shelf_life_days: 30, shelf_life_source: 'model' }),
  ]

  const openAudit = async () => {
    fireEvent.click(await screen.findByRole('radio', { name: 'Audit shelf lives' }))
    return screen.getByRole('list', { name: 'Shelf-life audit' })
  }

  it('lists guesses first, then estimates, then what the cook set', async () => {
    renderPage(catalog())

    const list = await openAudit()

    const names = within(list)
      .getAllByRole('button')
      .map((row) => row.querySelector('[data-name]')?.textContent)
    expect(names).toEqual(['Pork', 'Chicken', 'Turkey', 'Bacon'])
  })

  it('flags an estimate at the edge of its category', async () => {
    renderPage(catalog())

    const list = await openAudit()

    const chicken = within(list).getByRole('button', { name: /Chicken/ })
    expect(chicken).toHaveTextContent('near the longest for Meat & Poultry (1-60 days)')
    const turkey = within(list).getByRole('button', { name: /Turkey/ })
    expect(turkey).not.toHaveTextContent('near the')
  })

  it('flags a number outside the plausible range', async () => {
    renderPage(catalog())

    const list = await openAudit()

    expect(within(list).getByRole('button', { name: /Bacon/ })).toHaveTextContent(
      'outside the usual range'
    )
  })

  it('opens the editor from the audit', async () => {
    renderPage(catalog())

    const list = await openAudit()
    fireEvent.click(within(list).getByRole('button', { name: /Chicken/ }))

    expect(await screen.findByLabelText('Keeps for')).toHaveValue(58)
  })

  it('goes back to the catalog by category', async () => {
    renderPage(catalog())
    await openAudit()

    fireEvent.click(screen.getByRole('radio', { name: 'By category' }))

    expect(screen.getByRole('heading', { name: 'Meat & Poultry' })).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Shelf-life audit' })).not.toBeInTheDocument()
  })
})

// Q18 build: a proposal is never shown on a tile until a person confirms it here.
describe('Emoji to confirm', () => {
  function reviewSection() {
    return screen.getByRole('region', { name: 'Emoji to confirm' })
  }

  it('lists a product with a proposed emoji', async () => {
    renderPage([
      product({ id: 'p-new', canonical_name: 'Brand New Thing', emoji: '🥨', emoji_match: 'proposed' }),
      product(),
    ])

    expect(await screen.findByRole('region', { name: 'Emoji to confirm' })).toHaveTextContent(
      'Brand New Thing'
    )
    expect(reviewSection()).toHaveTextContent('🥨')
  })

  it('is absent when nothing is proposed', async () => {
    renderPage([product()])

    await screen.findByText('Ground beef')
    expect(screen.queryByRole('region', { name: 'Emoji to confirm' })).not.toBeInTheDocument()
  })

  it('confirms with one tap', async () => {
    renderPage([
      product({ id: 'p-new', canonical_name: 'Brand New Thing', emoji: '🥨', emoji_match: 'proposed' }),
    ])
    await screen.findByRole('region', { name: 'Emoji to confirm' })

    fireEvent.click(within(reviewSection()).getByRole('button', { name: 'Confirm' }))

    await waitFor(() =>
      expect(screen.queryByRole('region', { name: 'Emoji to confirm' })).not.toBeInTheDocument()
    )
  })

  it('rejects with one tap', async () => {
    renderPage([
      product({ id: 'p-new', canonical_name: 'Brand New Thing', emoji: '🥨', emoji_match: 'proposed' }),
    ])
    await screen.findByRole('region', { name: 'Emoji to confirm' })

    fireEvent.click(within(reviewSection()).getByRole('button', { name: 'Reject' }))

    await waitFor(() =>
      expect(screen.queryByRole('region', { name: 'Emoji to confirm' })).not.toBeInTheDocument()
    )
  })
})

// `/products?q=<name>`: the audit view's item links land on the product, filtered (2026-10-01).
describe('the q URL filter', () => {
  it('opens filtered when the URL carries ?q=', async () => {
    mockSearch = 'q=Pesto'
    renderPage([product({ canonical_name: 'Pesto' })])

    expect(await screen.findByLabelText('Search products')).toHaveValue('Pesto')
  })

  it('updates the URL as the cook types, replacing rather than pushing', async () => {
    renderPage([product()])
    await screen.findByText('Ground beef')

    fireEvent.change(screen.getByLabelText('Search products'), { target: { value: 'Pesto' } })

    expect(replace).toHaveBeenCalledWith('/products?q=Pesto')
  })

  it('drops the q param once the search is cleared', async () => {
    mockSearch = 'q=Pesto'
    renderPage([product()])
    await screen.findByText('Ground beef')

    fireEvent.change(screen.getByLabelText('Search products'), { target: { value: '' } })

    expect(replace).toHaveBeenCalledWith('/products')
  })
})

// Post-MVP frontier item 13, phase 4: the screen's own words follow the chosen language.
// Product and category names are data and stay as served (`Meat & Poultry` below).
describe('chrome in Finnish (Post-MVP frontier item 13, phase 4)', () => {
  beforeEach(() => {
    window.localStorage.clear()
    window.localStorage.setItem('kyokki.language', 'fi')
  })

  it('reads the header, search, buttons and view choice in Finnish', async () => {
    renderPage([product()])

    expect(screen.getByRole('heading', { name: 'Tuotteet' })).toBeInTheDocument()
    expect(
      await screen.findByText('1 tuote, joista 1 käyttää yhä kategorian oletusta')
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Hae tuotteita')).toHaveAttribute('placeholder', 'Hae')
    expect(screen.getByRole('button', { name: 'Arvioi oletusarvot' })).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Arvioi kaikki uudelleen (omasi säilyvät)' })
    ).toBeInTheDocument()
    expect(screen.getByRole('radiogroup', { name: 'Näytä' })).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'Kategorioittain' })).toBeInTheDocument()
    expect(screen.getByText('5 päivää · kategorian oletus')).toBeInTheDocument()
  })

  it('counts with the Finnish plural', async () => {
    renderPage([
      product({ shelf_life_source: 'cook' }),
      product({ id: 'p-2', canonical_name: 'Pork', shelf_life_source: 'cook', default_shelf_life_days: 1 }),
    ])

    expect(await screen.findByText('2 tuotetta')).toBeInTheDocument()
    expect(screen.getByText('1 päivä · itse asetettu')).toBeInTheDocument()
  })

  it('says what was saved in a Finnish toast', async () => {
    renderPage([product()], {
      considered: 1,
      answered: 1,
      applied: true,
      items_redated: 3,
      changes: [
        {
          id: 'p-mince',
          canonical_name: 'Ground beef',
          category: 'meat',
          current_days: 5,
          proposed_days: 2,
          current_opened: null,
          proposed_opened: null,
        },
      ],
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Arvioi oletusarvot' }))

    expect(
      await screen.findByText(/Tallennettu 1 säilyvyysaika, 3 tuotteen päiväys päivitetty/)
    ).toBeInTheDocument()
  })

  it('shows a proposal in Finnish', async () => {
    renderPage([product()], {
      considered: 1,
      answered: 1,
      applied: false,
      items_redated: 0,
      changes: [
        {
          id: 'p-mince',
          canonical_name: 'Ground beef',
          category: 'meat',
          current_days: 5,
          proposed_days: 2,
          current_opened: null,
          proposed_opened: null,
        },
      ],
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Arvioi oletusarvot' }))

    const proposal = await screen.findByRole('region', { name: 'Ehdotetut säilyvyysajat' })
    expect(proposal).toHaveTextContent('1/1 muuttuisi. Mitään ei ole vielä tallennettu.')
    expect(proposal).toHaveTextContent('5 → 2 pv')
    expect(within(proposal).getByRole('button', { name: 'Tallenna 1' })).toBeInTheDocument()
    expect(within(proposal).getByRole('button', { name: 'Hylkää' })).toBeInTheDocument()
  })

  it('names the products of a proposal in Finnish, where they have a name (FI3)', async () => {
    const change = {
      category: 'meat',
      current_days: 5,
      proposed_days: 2,
      current_opened: null,
      proposed_opened: null,
    }
    renderPage([product()], {
      considered: 2,
      answered: 2,
      applied: false,
      items_redated: 0,
      changes: [
        {
          ...change,
          id: 'p-mince',
          canonical_name: 'Ground beef',
          product_display_names: { fi: 'Jauheliha' },
        },
        { ...change, id: 'p-tofu', canonical_name: 'Tofu', product_display_names: {} },
      ],
    })

    fireEvent.click(await screen.findByRole('button', { name: 'Arvioi oletusarvot' }))

    const proposal = await screen.findByRole('region', { name: 'Ehdotetut säilyvyysajat' })
    const [mince, tofu] = within(proposal).getAllByRole('listitem')
    expect(mince).toHaveTextContent('Jauheliha')
    expect(mince).not.toHaveTextContent('Ground beef')
    expect(tofu).toHaveTextContent('Tofu')
  })

  it('names the products with an emoji to confirm in Finnish (FI3)', async () => {
    renderPage([
      product({ emoji: '🥩', emoji_match: 'proposed', display_names: { fi: 'Jauheliha' } }),
      product({ id: 'p-tofu', canonical_name: 'Tofu', emoji: '🧊', emoji_match: 'proposed' }),
    ])

    const review = await screen.findByRole('region', { name: 'Vahvistettavat emojit' })
    const [mince, tofu] = within(review).getAllByRole('listitem')
    expect(mince).toHaveTextContent('Jauheliha')
    expect(mince).not.toHaveTextContent('Ground beef')
    expect(tofu).toHaveTextContent('Tofu')
  })

  it('flags the audit in Finnish', async () => {
    renderPage([
      product({ id: 'p-model', canonical_name: 'Chicken', default_shelf_life_days: 58, shelf_life_source: 'model' }),
    ])

    fireEvent.click(await screen.findByRole('radio', { name: 'Tarkista säilyvyysajat' }))
    const list = screen.getByRole('list', { name: 'Säilyvyysaikojen tarkistus' })

    expect(within(list).getByRole('button', { name: /Chicken/ })).toHaveTextContent(
      'lähellä pisintä: Liha ja siipikarja (1-60 pv)'
    )
  })

  it('lists emoji to confirm in Finnish', async () => {
    renderPage([product({ emoji: '🥩', emoji_match: 'proposed' })])

    const review = await screen.findByRole('region', { name: 'Vahvistettavat emojit' })
    expect(review).toHaveTextContent('Vahvistettavat emojit (1)')
    expect(within(review).getByRole('button', { name: 'Vahvista' })).toBeInTheDocument()
    expect(within(review).getByRole('button', { name: 'Hylkää' })).toBeInTheDocument()
  })

  it('points an empty catalog at receipts in Finnish', async () => {
    renderPage([])

    expect(
      await screen.findByText('Ei vielä tuotteita. Ne luodaan, kun vahvistat kuitin.')
    ).toBeInTheDocument()
  })
})

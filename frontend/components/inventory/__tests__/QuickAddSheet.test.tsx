/**
 * QuickAddSheet: find or create a generic product, then add stock in one call (MVP-S3).
 */

import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import { ToastProvider } from '@/components/ui/Toast'
import { SEARCH_DEBOUNCE_MS } from '@/hooks/useProducts'
import { QuickAddSheet } from '../QuickAddSheet'
import { addDaysISO } from '@/lib/dates'
import type { Category } from '@/types/category'
import type { InventoryItem } from '@/types/inventory'
import type { ProductMaster } from '@/types/product'

// Never the default the sheet fills in (10 days for the product, 5-180 for a category):
// typing that same date changes nothing, so a fixed date fails on one day of the year.
const CHANGED_EXPIRY = addDaysISO(3)

const CATEGORIES: Category[] = [
  {
    id: 'dairy',
    display_name: 'Dairy & Eggs',
    icon: '🥛',
    default_shelf_life_days: 7,
    frozen_shelf_life_days: null,
    sort_order: 20,
    default_storage: 'refrigerator',
    shelf_life_min_days: 1,
    shelf_life_max_days: 60,
  },
  {
    id: 'meat',
    display_name: 'Meat & Poultry',
    icon: '🥩',
    default_shelf_life_days: 5,
    frozen_shelf_life_days: null,
    sort_order: 10,
    default_storage: 'refrigerator',
    shelf_life_min_days: 1,
    shelf_life_max_days: 60,
  },
  {
    id: 'frozen',
    display_name: 'Frozen',
    icon: '🧊',
    default_shelf_life_days: 180,
    frozen_shelf_life_days: null,
    sort_order: 30,
    default_storage: 'freezer',
    shelf_life_min_days: 1,
    shelf_life_max_days: 60,
  },
]

const MILK: ProductMaster = {
  id: 'prod-milk',
  canonical_name: 'Milk',
  category: 'dairy',
  storage_type: 'refrigerator',
  default_shelf_life_days: 10,
  opened_shelf_life_days: null,
  frozen_shelf_life_days: null,
    avg_piece_grams: null,
  pack_grams: null,
  shelf_life_source: 'category',
  unit_type: 'volume',
  default_unit: 'dl',
  default_quantity: 10,
  min_stock_quantity: null,
  reorder_quantity: null,
  off_product_id: null,
  off_data: null,
  created_at: '2026-09-01T10:00:00Z',
  updated_at: '2026-09-01T10:00:00Z',
}

function created(overrides: Partial<InventoryItem> = {}): InventoryItem {
  return {
    id: 'item-new',
    product_master_id: 'prod-milk',
    product_name: 'Milk',
    category: 'dairy',
    category_name: 'Dairy & Eggs',
    category_icon: '🥛',
    receipt_id: null,
    initial_quantity: 10,
    current_quantity: 10,
    unit: 'dl',
    status: 'sealed',
    purchase_date: '2026-09-14',
    expiry_date: '2026-09-24',
    expiry_source: 'calculated',
    opened_date: null,
    batch_number: null,
    location: 'main_fridge',
    notes: null,
    created_at: '2026-09-14T10:00:00Z',
    consumed_at: null,
    opened_shelf_life_days: null,
    avg_piece_grams: null,
    ...overrides,
  }
}

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => {
  server.resetHandlers()
  jest.useRealTimers()
})
afterAll(() => server.close())

function mockApi({
  products = [MILK],
  addResponse = () => HttpResponse.json(created(), { status: 201 }),
}: {
  products?: ProductMaster[]
  addResponse?: () => Response
} = {}) {
  const bodies: Record<string, unknown>[] = []
  server.use(
    http.get(`${API_URL}/categories`, () => HttpResponse.json(CATEGORIES)),
    http.get(`${API_URL}/products`, ({ request }) => {
      const search = (new URL(request.url).searchParams.get('search') ?? '').toLowerCase()
      return HttpResponse.json(
        products.filter((p) => p.canonical_name.toLowerCase().includes(search))
      )
    }),
    http.post(`${API_URL}/inventory/quick-add`, async ({ request }) => {
      bodies.push((await request.json()) as Record<string, unknown>)
      return addResponse()
    })
  )
  return bodies
}

function renderSheet(onClose = jest.fn()) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <QuickAddSheet open onClose={onClose} />
      </ToastProvider>
    </QueryClientProvider>
  )
  return onClose
}

function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
}

/**
 * Type a search term and step over the debounce with fake timers, so the request is already in
 * flight when the assertion below starts waiting.
 *
 * Every search here used to spend 250 ms of wall clock inside a 1000 ms findBy budget, which is
 * a race the moment jest runs several suites next to a build. Real timers come straight back so
 * msw and findBy* work normally; only the debounce is skipped (H06).
 *
 * Queries the field by its id rather than its "Product" label: the label itself is translated
 * in Finnish mode (Post-MVP frontier item 13, phase 3, round 2026-10-03-3's `ProductSearch`
 * translation - PR #174 review F1), so a label-based query broke once Suomi read "Tuote" there.
 * The id is the one thing `ProductSearch` keeps stable across languages.
 */
function search(term: string) {
  jest.useFakeTimers()
  const input = document.getElementById('quick-add-search') as HTMLInputElement
  fireEvent.change(input, { target: { value: term } })
  act(() => {
    jest.advanceTimersByTime(SEARCH_DEBOUNCE_MS)
  })
  jest.useRealTimers()
}

/** Every word a screen shows or speaks, in order and once each: text, labels, placeholders. */
function wording(root: HTMLElement): string[] {
  const found: string[] = []
  const visit = (node: Node) => {
    if (node.nodeType === Node.TEXT_NODE) found.push(node.textContent?.trim() ?? '')
    if (!(node instanceof HTMLElement) || node.getAttribute('aria-hidden') === 'true') return
    found.push(node.getAttribute('aria-label') ?? '', node.getAttribute('placeholder') ?? '')
    node.childNodes.forEach(visit)
  }
  visit(root)
  return Array.from(new Set(found.filter(Boolean)))
}

function addButton() {
  return screen.getByRole('button', { name: /^add$/i })
}

describe('QuickAddSheet', () => {
  beforeEach(() => window.localStorage.clear())

  describe('display language (Post-MVP frontier item 13)', () => {
    it('lists a found product by its Finnish name once Suomi is chosen', async () => {
      window.localStorage.setItem('kyokki.language', 'fi')
      mockApi({ products: [{ ...MILK, display_names: { fi: 'Maito' } }] })
      renderSheet()

      search('mil')

      expect(await screen.findByRole('button', { name: 'Maito' })).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Milk' })).not.toBeInTheDocument()
    })

    it('confirms the add with the Finnish name', async () => {
      window.localStorage.setItem('kyokki.language', 'fi')
      mockApi({
        products: [{ ...MILK, display_names: { fi: 'Maito' } }],
        addResponse: () =>
          HttpResponse.json(
            created({ product_display_names: { fi: 'Maito' } }),
            { status: 201 }
          ),
      })
      renderSheet()

      search('mil')
      fireEvent.click(await screen.findByRole('button', { name: 'Maito' }))
      // Phase 2: choosing Suomi also translates the button's own text, not only the
      // product's name - "Add" reads "Lisää".
      fireEvent.click(screen.getByRole('button', { name: /^lisää$/i }))

      expect(await screen.findByText('Lisätty · Maito')).toBeInTheDocument()
    })

    it('titles the add-stock step with the Finnish name too (F5 review)', async () => {
      window.localStorage.setItem('kyokki.language', 'fi')
      mockApi({ products: [{ ...MILK, display_names: { fi: 'Maito' } }] })
      renderSheet()

      search('mil')
      fireEvent.click(await screen.findByRole('button', { name: 'Maito' }))

      expect(screen.getByRole('heading', { name: 'Maito' })).toBeInTheDocument()
    })

    it('reads the sheet\'s own chrome in Finnish too (phase 2)', () => {
      window.localStorage.setItem('kyokki.language', 'fi')
      mockApi()
      renderSheet()

      expect(screen.getByRole('heading', { name: 'Lisää varastoon' })).toBeInTheDocument()
    })

    it('reads the location options in Finnish too (lib/stock.ts, review F1)', async () => {
      window.localStorage.setItem('kyokki.language', 'fi')
      mockApi()
      renderSheet()

      search('mil')
      fireEvent.click(await screen.findByRole('button', { name: 'Milk' }))

      const locations = screen.getByRole('radiogroup', { name: 'Sijainti' })
      expect(within(locations).getByRole('radio', { name: 'Jääkaappi' })).toBeInTheDocument()
      expect(within(locations).getByRole('radio', { name: 'Pakastin' })).toBeInTheDocument()
      expect(within(locations).getByRole('radio', { name: 'Komero' })).toBeInTheDocument()
    })
    it('has no English left in either step (RV3)', async () => {
      window.localStorage.setItem('kyokki.language', 'fi')
      mockApi({ products: [{ ...MILK, display_names: { fi: 'Maito' } }] })
      renderSheet()

      const sheet = screen.getByRole('dialog')
      await within(sheet).findByRole('button', { name: 'Maito' })
      expect(wording(sheet)).toEqual([
        'Lisää varastoon',
        'Sulje',
        'Tuote',
        'Maito, jauheliha, omenat…',
        '🥛 Maitotuotteet ja munat',
        'Maito',
      ])

      search('Herne')
      fireEvent.click(await screen.findByRole('button', { name: 'Luo uusi: Herne' }))
      expect(wording(sheet)).toEqual([
        'Herne',
        'Sulje',
        'Uusi tuote',
        'Kategoria',
        '🥩 Liha ja siipikarja',
        '🥛 Maitotuotteet ja munat',
        '🧊 Pakasteet',
        'Sijainti',
        'Jääkaappi',
        'Pakastin',
        'Komero',
        'Viimeinen käyttöpäivä',
        'Takaisin',
        'Lisää',
      ])
    })
  })

  it('adds an existing product with its defaults', async () => {
    const bodies = mockApi()
    const onClose = renderSheet()

    search('mil')
    fireEvent.click(await screen.findByRole('button', { name: 'Milk' }))

    // Presence, not amounts (V2): nothing to count here
    expect(screen.queryByLabelText('Quantity')).not.toBeInTheDocument()
    expect(screen.queryByRole('radiogroup', { name: 'Unit' })).not.toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'Fridge' })).toBeChecked()
    expect(screen.getByLabelText('Expiry')).toHaveValue(addDaysISO(10))

    fireEvent.click(addButton())

    await waitFor(() => expect(onClose).toHaveBeenCalled())
    // The backend still keeps an amount: the product's usual one, in its own unit
    expect(bodies).toEqual([
      { product_id: 'prod-milk', quantity: 10, unit: 'dl', location: 'main_fridge' },
    ])
    expect(await screen.findByText('Added · Milk')).toBeInTheDocument()
  })

  it('creates a new product in a chosen category', async () => {
    const bodies = mockApi({
      products: [],
      addResponse: () =>
        HttpResponse.json(
          created({ product_name: 'Peas', unit: 'g', current_quantity: 500, location: 'freezer' }),
          { status: 201 }
        ),
    })
    renderSheet()

    search('Peas')
    fireEvent.click(await screen.findByRole('button', { name: 'Create new: Peas' }))

    expect(screen.getByText('New product')).toBeInTheDocument()
    expect(addButton()).toBeDisabled()

    fireEvent.click(await screen.findByRole('radio', { name: /frozen/i }))
    expect(screen.getByRole('radio', { name: 'Freezer' })).toBeChecked()
    expect(screen.getByLabelText('Expiry')).toHaveValue(addDaysISO(180))

    fireEvent.click(addButton())

    await waitFor(() => expect(bodies).toHaveLength(1))
    // No location: the cook never chose one, and the server derives the same shelf from the
    // category. What it must not do is take a guess made from the category to a product that
    // turns out to exist (H25).
    // One piece: a new product has no usual amount, and the server picks its unit
    expect(bodies[0]).toEqual({ name: 'Peas', category: 'frozen', quantity: 1 })
    expect(await screen.findByText('Added · Peas')).toBeInTheDocument()
  })

  it('keeps a location the cook chose before the category', async () => {
    const bodies = mockApi({ products: [] })
    renderSheet()

    search('Soup')
    fireEvent.click(await screen.findByRole('button', { name: 'Create new: Soup' }))
    fireEvent.click(screen.getByRole('radio', { name: 'Freezer' }))
    fireEvent.click(await screen.findByRole('radio', { name: /dairy/i }))

    // The category's shelf is only a default: it does not replace an answer already given
    expect(screen.getByRole('radio', { name: 'Freezer' })).toBeChecked()
    fireEvent.click(addButton())

    await waitFor(() => expect(bodies).toHaveLength(1))
    expect(bodies[0]).toEqual({ name: 'Soup', category: 'dairy', quantity: 1, location: 'freezer' })
  })

  it('lists categories in their sort order', async () => {
    mockApi({ products: [] })
    renderSheet()

    search('Tofu')
    fireEvent.click(await screen.findByRole('button', { name: 'Create new: Tofu' }))

    const group = await screen.findByRole('radiogroup', { name: 'Category' })
    await waitFor(() => expect(within(group).getAllByRole('radio')).toHaveLength(3))
    expect(within(group).getAllByRole('radio').map((r) => r.closest('label')?.textContent)).toEqual([
      '🥩 Meat & Poultry',
      '🥛 Dairy & Eggs',
      '🧊 Frozen',
    ])
  })

  it('hides "Create new" when a product has exactly that name', async () => {
    mockApi()
    renderSheet()

    search('MILK')

    expect(await screen.findByRole('button', { name: 'Milk' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /create new/i })).not.toBeInTheDocument()
  })

  it('sends one of a product that has no usual amount', async () => {
    const bodies = mockApi({ products: [{ ...MILK, default_quantity: null }] })
    renderSheet()

    search('milk')
    fireEvent.click(await screen.findByRole('button', { name: 'Milk' }))
    fireEvent.click(addButton())

    await waitFor(() => expect(bodies).toHaveLength(1))
    expect(bodies[0]).toMatchObject({ product_id: 'prod-milk', quantity: 1, unit: 'dl' })
  })

  it('sends the expiry date only when it was changed', async () => {
    const bodies = mockApi()
    renderSheet()

    search('milk')
    fireEvent.click(await screen.findByRole('button', { name: 'Milk' }))
    type('Expiry', CHANGED_EXPIRY)
    fireEvent.click(addButton())

    await waitFor(() => expect(bodies).toHaveLength(1))
    expect(bodies[0]).toMatchObject({ expiry_date: CHANGED_EXPIRY })
  })

  it('keeps the sheet open with an API error message', async () => {
    mockApi({
      addResponse: () =>
        HttpResponse.json({ detail: "Category required for new product 'Milk'" }, { status: 400 }),
    })
    const onClose = renderSheet()

    search('milk')
    fireEvent.click(await screen.findByRole('button', { name: 'Milk' }))
    type('Expiry', CHANGED_EXPIRY)
    fireEvent.click(addButton())

    expect(
      await screen.findByText("Category required for new product 'Milk'")
    ).toBeInTheDocument()
    expect(onClose).not.toHaveBeenCalled()
    expect(screen.getByLabelText('Expiry')).toHaveValue(CHANGED_EXPIRY)
  })

  it('shows a friendly message when the server fails', async () => {
    mockApi({ addResponse: () => HttpResponse.json({ detail: 'boom' }, { status: 500 }) })
    renderSheet()

    search('milk')
    fireEvent.click(await screen.findByRole('button', { name: 'Milk' }))
    fireEvent.click(addButton())

    expect(await screen.findByText('Could not add Milk')).toBeInTheDocument()
  })

  // STORAGE_LOCATION[product.storage_type] used to be `undefined` for a storage type this build
  // does not know: no radio was checked and submit() posted `location: undefined` (H04).
  it('keeps a storage type it does not know as the location, checked and sent', async () => {
    const bodies = mockApi({
      products: [{ ...MILK, canonical_name: 'Kimchi', storage_type: 'cellar' as never }],
    })
    renderSheet()

    search('kim')
    fireEvent.click(await screen.findByRole('button', { name: 'Kimchi' }))

    expect(screen.getByRole('radio', { name: 'cellar' })).toBeChecked()

    fireEvent.click(addButton())
    await waitFor(() => expect(bodies).toHaveLength(1))
    expect(bodies[0]).toMatchObject({ location: 'cellar' })
  })

  it('still lets the cook move it to a location it does know', async () => {
    const bodies = mockApi({
      products: [{ ...MILK, canonical_name: 'Kimchi', storage_type: 'cellar' as never }],
    })
    renderSheet()

    search('kim')
    fireEvent.click(await screen.findByRole('button', { name: 'Kimchi' }))
    fireEvent.click(screen.getByRole('radio', { name: 'Fridge' }))
    fireEvent.click(addButton())

    await waitFor(() => expect(bodies).toHaveLength(1))
    expect(bodies[0]).toMatchObject({ location: 'main_fridge' })
  })

  it('goes back to the search', async () => {
    mockApi()
    renderSheet()

    search('milk')
    fireEvent.click(await screen.findByRole('button', { name: 'Milk' }))
    fireEvent.click(screen.getByRole('button', { name: /back/i }))

    expect(screen.getByLabelText('Product')).toHaveValue('milk')
  })
})

describe('what the sheet does not claim to know (H25)', () => {
  it('sends no unit for a typed name, because it may resolve to a product with its own', async () => {
    // "Milk" typed by hand used to be sent as `pcs`, and landed as pcs on the real dl Milk.
    const bodies = mockApi({ products: [] })
    renderSheet()

    search('Oat drink')
    fireEvent.click(await screen.findByRole('button', { name: 'Create new: Oat drink' }))
    fireEvent.click(await screen.findByRole('radio', { name: /dairy/i }))
    fireEvent.click(addButton())

    await waitFor(() => expect(bodies).toHaveLength(1))
    expect(bodies[0]).toEqual({ name: 'Oat drink', category: 'dairy', quantity: 1 })
  })

  it('still sends the unit of a product the cook picked', async () => {
    const bodies = mockApi()
    renderSheet()

    search('milk')
    fireEvent.click(await screen.findByRole('button', { name: 'Milk' }))
    fireEvent.click(addButton())

    await waitFor(() => expect(bodies).toHaveLength(1))
    expect(bodies[0]).toMatchObject({ product_id: 'prod-milk', unit: 'dl' })
  })

  it('does not offer "Create new" until the search has answered for this word', async () => {
    // Tapping it in the debounce window made exactly the duplicate the check exists to prevent.
    mockApi()
    renderSheet()

    jest.useFakeTimers()
    type('Product', 'Milk')
    expect(screen.queryByRole('button', { name: /create new/i })).not.toBeInTheDocument()
    act(() => {
      jest.advanceTimersByTime(SEARCH_DEBOUNCE_MS)
    })
    jest.useRealTimers()

    expect(await screen.findByRole('button', { name: 'Milk' })).toBeInTheDocument()
  })
})

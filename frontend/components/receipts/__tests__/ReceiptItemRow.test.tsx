/**
 * ReceiptItemRow: the printed line is always visible (Q39), and a per-row "Re-analyse"
 * with an optional hint re-asks the model for that line alone (Q38).
 */

import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import { ToastProvider } from '@/components/ui/Toast'
import {
  ReceiptItemRow,
  canInclude,
  chosenProductId,
  isUntouchedSuggestion,
  type ReviewRow,
} from '../ReceiptItemRow'
import type { Category } from '@/types/category'
import type { ExtractedItem } from '@/types/receipt'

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
    shelf_life_max_days: 30,
  },
]

function item(overrides: Partial<ExtractedItem> = {}): ExtractedItem {
  return {
    index: 0,
    line_id: 'line-0',
    name: 'PESTO JA CASHEW',
    generic_name: 'Dip',
    quantity: 1,
    unit: 'pcs',
    product_id: null,
    product_name: null,
    match_score: null,
    match_confidence: null,
    match_source: null,
    verified: false,
    suggested_category: 'dairy',
    piece_grams: null,
    pack_grams: null,
    shelf_life_days: null,
    opened_shelf_life_days: null,
    non_food: false,
    printed_quantity: null,
    printed_unit: null,
    storage_type: 'refrigerator',
    location: 'main_fridge',
    suggestion: null,
    ...overrides,
  }
}

function row(overrides: Partial<ReviewRow> = {}): ReviewRow {
  return {
    index: 0,
    include: true,
    name: 'Dip',
    category: 'dairy',
    quantity: '1',
    unit: 'pcs',
    ...overrides,
  }
}

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function tree(
  queryClient: QueryClient,
  onChange: (changes: Partial<ReviewRow>) => void,
  onReanalysed: (item: ExtractedItem) => void,
  props: Partial<React.ComponentProps<typeof ReceiptItemRow>>
) {
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <ReceiptItemRow
          item={item()}
          row={row()}
          categories={CATEGORIES}
          receiptId="r1"
          dirty={false}
          onChange={onChange}
          onReanalysed={onReanalysed}
          {...props}
        />
      </ToastProvider>
    </QueryClientProvider>
  )
}

function renderRow(props: Partial<React.ComponentProps<typeof ReceiptItemRow>> = {}) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const onChange = jest.fn()
  const onReanalysed = jest.fn()
  const { rerender } = render(tree(queryClient, onChange, onReanalysed, props))
  return {
    onChange,
    onReanalysed,
    // Re-renders the same tree (same QueryClient, same component instance) with new
    // props - for simulating a prop change, such as `dirty` flipping, while a mutation
    // from the first render is still in flight.
    rerenderWith: (next: Partial<React.ComponentProps<typeof ReceiptItemRow>>) =>
      rerender(tree(queryClient, onChange, onReanalysed, { ...props, ...next })),
  }
}

describe('printed line (Q39)', () => {
  it('shows the printed line and its price', () => {
    renderRow({ item: item({ price: 2.49 }) })

    expect(screen.getByText('PESTO JA CASHEW · 2.49')).toBeInTheDocument()
  })

  it('shows the printed line with no price when none is stored', () => {
    renderRow({ item: item({ price: null }) })

    expect(screen.getByText('PESTO JA CASHEW')).toBeInTheDocument()
  })

  it('shows it whether or not the row is matched to a product', () => {
    renderRow({
      item: item({ product_id: 'p1', product_name: 'Cashew nuts', price: 2.49 }),
    })

    expect(screen.getByText('PESTO JA CASHEW · 2.49')).toBeInTheDocument()
    expect(screen.getByText('→ Cashew nuts')).toBeInTheDocument()
  })

  it('never lets the generic name field replace the printed line', () => {
    renderRow({ row: row({ name: 'Something the cook typed' }) })

    expect(screen.getByText('New: Something the cook typed')).toBeInTheDocument()
    expect(screen.getByText('PESTO JA CASHEW')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { expanded: false }))
    expect(screen.getByLabelText('Product name')).toHaveValue('Something the cook typed')
    expect(screen.getByText('PESTO JA CASHEW')).toBeInTheDocument()
  })

  it('renders the printed line unchanged in Finnish mode (operator ruling)', () => {
    window.localStorage.setItem('kyokki.language', 'fi')
    renderRow({ item: item({ price: 2.49 }) })

    // The printed receipt line, its store name and its amounts are data, never translated -
    // only the app's own chrome around them changes.
    expect(screen.getByText('PESTO JA CASHEW · 2.49')).toBeInTheDocument()
    expect(screen.getByText('Uusi: Dip')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { expanded: false }))
    expect(screen.getByLabelText('Tuotteen nimi')).toBeInTheDocument()
    window.localStorage.clear()
  })
})

describe('re-analyse (Q38)', () => {
  const openRow = () => fireEvent.click(screen.getByRole('button', { expanded: false }))

  it('offers no re-analyse control for a line with no stable id', () => {
    renderRow({ item: item({ line_id: null }) })
    openRow()

    expect(screen.queryByRole('button', { name: 'Re-analyse' })).not.toBeInTheDocument()
  })

  it('reveals the hint field only once opened', () => {
    renderRow()
    openRow()

    expect(screen.queryByPlaceholderText(/what is it/i)).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Re-analyse' }))

    expect(screen.getByPlaceholderText(/what is it/i)).toBeInTheDocument()
  })

  it('sends the hint and reports the answer', async () => {
    let body: unknown
    server.use(
      http.post(`${API_URL}/receipts/r1/lines/line-0/reanalyse`, async ({ request }) => {
        body = await request.json()
        return HttpResponse.json(item({ generic_name: 'Cashew nuts' }))
      })
    )
    const { onReanalysed } = renderRow()
    openRow()

    fireEvent.click(screen.getByRole('button', { name: 'Re-analyse' }))
    fireEvent.change(screen.getByPlaceholderText(/what is it/i), {
      target: { value: 'cashew nuts' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask again' }))

    await waitFor(() => expect(onReanalysed).toHaveBeenCalled())
    expect(body).toEqual({ hint: 'cashew nuts' })
    expect(onReanalysed.mock.calls[0][0].generic_name).toBe('Cashew nuts')
  })

  it('asks before applying the result when the row is dirty', async () => {
    server.use(
      http.post(`${API_URL}/receipts/r1/lines/line-0/reanalyse`, () =>
        HttpResponse.json(item({ generic_name: 'Model name' }))
      )
    )
    const confirmSpy = jest.spyOn(window, 'confirm').mockReturnValue(false)
    const { onReanalysed } = renderRow({ dirty: true })
    openRow()

    fireEvent.click(screen.getByRole('button', { name: 'Re-analyse' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ask again' }))

    await waitFor(() => expect(confirmSpy).toHaveBeenCalled())
    expect(onReanalysed).not.toHaveBeenCalled()
    confirmSpy.mockRestore()
  })

  it('reads dirty at response time, not click time (F3)', async () => {
    let resolve!: (value: Response) => void
    const pending = new Promise<Response>((r) => {
      resolve = r
    })
    server.use(
      http.post(`${API_URL}/receipts/r1/lines/line-0/reanalyse`, () => pending)
    )
    const confirmSpy = jest.spyOn(window, 'confirm').mockReturnValue(true)
    const { onReanalysed, rerenderWith } = renderRow({ dirty: false })
    openRow()

    // Clicked while the row was clean: a closure over `dirty` at click time would
    // never ask, however the row changes afterwards.
    fireEvent.click(screen.getByRole('button', { name: 'Re-analyse' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ask again' }))

    // The cook edits the row while the request is still in flight.
    rerenderWith({ dirty: true })

    resolve(HttpResponse.json(item({ generic_name: 'Model name' })))

    await waitFor(() => expect(confirmSpy).toHaveBeenCalled())
    expect(onReanalysed).toHaveBeenCalled()
    confirmSpy.mockRestore()
  })

  it('shows a toast with the error message and leaves the row unchanged', async () => {
    server.use(
      http.post(`${API_URL}/receipts/r1/lines/line-0/reanalyse`, () =>
        HttpResponse.json({ detail: 'The model did not answer in time' }, { status: 504 })
      )
    )
    const { onReanalysed } = renderRow()
    openRow()

    fireEvent.click(screen.getByRole('button', { name: 'Re-analyse' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ask again' }))

    expect(
      await screen.findByText('The model did not answer in time')
    ).toBeInTheDocument()
    expect(onReanalysed).not.toHaveBeenCalled()
  })
})

describe('display language (Post-MVP frontier item 13, phase 3)', () => {
  beforeEach(() => {
    window.localStorage.setItem('kyokki.language', 'fi')
  })
  afterEach(() => {
    window.localStorage.clear()
  })

  it('shows the matched row chrome in Finnish once expanded', () => {
    renderRow({ item: item({ product_id: 'p1', product_name: 'Cashew nuts' }) })

    fireEvent.click(screen.getByRole('button', { expanded: false }))
    expect(screen.getByRole('button', { name: 'Muuta: Cashew nuts' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ei tämä: uusi tuote' })).toBeInTheDocument()
  })

  it('shows the unmatched row chrome in Finnish once expanded', () => {
    renderRow()

    expect(screen.getByText('Uusi: Dip')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { expanded: false }))
    expect(screen.getByLabelText('Tuotteen nimi')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Etsi tuote: PESTO JA CASHEW' })
    ).toHaveTextContent('Etsi olemassa oleva tuote')
  })

  it('shows the re-analyse control in Finnish', () => {
    renderRow()

    fireEvent.click(screen.getByRole('button', { expanded: false }))
    fireEvent.click(screen.getByRole('button', { name: 'Analysoi uudelleen' }))

    expect(screen.getByPlaceholderText('Mikä tämä on? esim. cashewpähkinät')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Kysy uudelleen' })).toBeInTheDocument()
  })

  it('shows the Finnish error reason when a line cannot be included', () => {
    renderRow({ row: row({ include: false, name: '' }) })

    expect(screen.getByText('Anna tälle tuotteelle nimi sisällyttääksesi sen')).toBeInTheDocument()
  })
})

describe('pre-selected uncertain rows and compact layout (RV2)', () => {
  const suggested = (overrides: Partial<ExtractedItem> = {}) =>
    item({
      generic_name: 'Karelian stew',
      suggestion: {
        product_id: 'p-pie',
        product_name: 'Karelian pie',
        reason: 'selected',
      },
      ...overrides,
    })

  it('pre-selects the suggested product, highlights it with a non-colour badge, printed line and reason', () => {
    renderRow({ item: suggested(), row: row({ name: 'Karelian stew' }) })

    expect(screen.getByText('→ Karelian pie')).toBeInTheDocument()
    expect(screen.getByText('Check')).toBeInTheDocument()
    expect(screen.getByText('picked by the model')).toBeInTheDocument()
    expect(screen.getByText('PESTO JA CASHEW')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Accept/ })).not.toBeInTheDocument()
    expect(screen.queryByText(/^Suggested:/)).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Product name')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Category')).not.toBeInTheDocument()
  })

  it.each([
    [{ reason: 'unverified_alias' as const }, 'a name we learned at Lidl'],
    [{ reason: 'other_chain_alias' as const, store_chain: 'k-group' }, 'a name we learned at another shop (K-group)'],
    [{ reason: 'other_chain_alias' as const }, 'a name we learned at another shop'],
    [{ reason: 'model_name' as const }, 'a name the model taught'],
    [{ reason: 'generic_name' as const }, 'the read named it so'],
  ])('says the reason %o in plain words', (reason, text) => {
    renderRow({
      item: suggested({
        suggestion: { product_id: 'p-pie', product_name: 'Karelian pie', ...reason },
      }),
      storeChain: 'lidl',
    })

    expect(screen.getByText(text)).toBeInTheDocument()
  })

  it('treats a suggestion as the chosen product and marks it untouched until the cook picks', () => {
    const suggestedItem = suggested()
    const untouched = row({ name: '', category: '' })

    expect(chosenProductId(suggestedItem, untouched)).toBe('p-pie')
    expect(isUntouchedSuggestion(suggestedItem, untouched)).toBe(true)
    expect(canInclude(suggestedItem, untouched)).toBe(true)

    // Picking the same product explicitly clears untouched_suggestion
    const repicked = row({ productId: 'p-pie', productName: 'Karelian pie' })
    expect(chosenProductId(suggestedItem, repicked)).toBe('p-pie')
    expect(isUntouchedSuggestion(suggestedItem, repicked)).toBe(false)

    // Detaching to a new product clears both productId and untouched_suggestion
    const detached = row({ productId: null, productName: null })
    expect(chosenProductId(suggestedItem, detached)).toBeNull()
    expect(isUntouchedSuggestion(suggestedItem, detached)).toBe(false)
  })

  it('tapping an uncertain row opens change product, not this: new product, and re-analyse', () => {
    server.use(http.get(`${API_URL}/products`, () => HttpResponse.json([])))
    const { onChange } = renderRow({ item: suggested() })

    expect(screen.queryByRole('button', { name: 'Not this: new product' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { expanded: false }))

    expect(screen.getByRole('button', { name: 'Change Karelian pie' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Not this: new product' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Re-analyse' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Not this: new product' }))
    expect(onChange).toHaveBeenCalledWith({
      productId: null,
      productName: null,
      productDisplayNames: null,
    })
  })

  it('shows a new product row with "New: <name>" and its category, with controls hidden until tapped', () => {
    renderRow({ item: item({ generic_name: 'Dip', suggested_category: 'dairy' }), row: row({ name: 'Dip', category: 'dairy' }) })

    expect(screen.getByText('New: Dip')).toBeInTheDocument()
    expect(screen.getByText(/Dairy & Eggs/)).toBeInTheDocument()
    expect(screen.queryByLabelText('Product name')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Category')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Re-analyse' })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { expanded: false }))
    expect(screen.getByLabelText('Product name')).toHaveValue('Dip')
    expect(screen.getByLabelText('Category')).toHaveValue('dairy')
    expect(screen.getByRole('button', { name: 'Find a product for PESTO JA CASHEW' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Re-analyse' })).toBeInTheDocument()
  })

  it('a certain keyed row is compact until tapped, with no Check badge or Accept button', () => {
    renderRow({
      item: item({
        product_id: 'p1',
        product_name: 'Cashew nuts',
        match_source: 'alias',
        verified: true,
      }),
    })

    expect(screen.getByText('→ Cashew nuts')).toBeInTheDocument()
    expect(screen.getByText('known')).toBeInTheDocument()
    expect(screen.queryByText('Check')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Accept/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Change Cashew nuts' })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { expanded: false }))
    expect(screen.getByRole('button', { name: 'Change Cashew nuts' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Not this: new product' })).toBeInTheDocument()
  })

  it('shows the uncertain badge and Finnish product and category names in Finnish (FI1)', () => {
    window.localStorage.setItem('kyokki.language', 'fi')
    renderRow({
      item: suggested({
        suggestion: {
          product_id: 'p-pie',
          product_name: 'Karelian pie',
          product_display_names: { fi: 'Karjalanpiirakka' },
          reason: 'selected',
        },
      }),
    })

    expect(screen.getByText('→ Karjalanpiirakka')).toBeInTheDocument()
    expect(screen.getByText('Tarkista')).toBeInTheDocument()
    expect(screen.getByText('mallin valitsema')).toBeInTheDocument()
    window.localStorage.clear()
  })

  it('shows the Finnish product name on a certain match and falls back when absent (FI1)', () => {
    window.localStorage.setItem('kyokki.language', 'fi')
    renderRow({
      item: item({
        product_id: 'p1',
        product_name: 'Milk',
        product_display_names: { fi: 'Maito' },
        match_source: 'alias',
        verified: true,
      }),
    })
    expect(screen.getByText('→ Maito')).toBeInTheDocument()
    expect(screen.queryByText('→ Milk')).not.toBeInTheDocument()
    window.localStorage.clear()
  })

  it('shows the Finnish category name on a new product row (FI1)', () => {
    window.localStorage.setItem('kyokki.language', 'fi')
    renderRow()
    expect(screen.getByText(/Maitotuotteet ja munat/)).toBeInTheDocument()
    window.localStorage.clear()
  })
})

/**
 * Receipt review page (MVP-R7): edit the read lines, skip what you do not want, confirm.
 */

import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import { ToastProvider } from '@/components/ui/Toast'
import ReceiptReviewPage from '../page'
import { SEARCH_DEBOUNCE_MS } from '@/hooks/useProducts'
import type { ExtractedItem, GpuWait, Receipt, ReceiptStatus } from '@/types/receipt'

const push = jest.fn()
jest.mock('next/navigation', () => ({ useRouter: () => ({ push, back: jest.fn() }) }))

const CATEGORIES = [
  { id: 'dairy', display_name: 'Dairy & Eggs', icon: '🥛', default_shelf_life_days: 7, sort_order: 20, default_storage: 'refrigerator' },
  { id: 'meat', display_name: 'Meat & Poultry', icon: '🥩', default_shelf_life_days: 5, sort_order: 10, default_storage: 'refrigerator' },
]

function item(index: number, overrides: Partial<ExtractedItem> = {}): ExtractedItem {
  return {
    index,
    line_id: `line-${index}`,
    name: `PRINTED ${index}`,
    generic_name: `Generic ${index}`,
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

/** A date N days before today, so an age-based test does not rot as the year moves on. */
function daysAgo(days: number): Date {
  const date = new Date()
  date.setDate(date.getDate() - days)
  return date
}

function isoDaysAgo(days: number): string {
  const date = daysAgo(days)
  const month = String(date.getMonth() + 1).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${String(date.getDate()).padStart(2, '0')}`
}

function finnishDaysAgo(days: number): string {
  const date = daysAgo(days)
  return `${date.getDate()}.${date.getMonth() + 1}.${date.getFullYear()}`
}

function receipt(overrides: Partial<Receipt> = {}, items: ExtractedItem[] = [item(0)]): Receipt {
  return {
    id: 'r1',
    store_chain: 's-group',
    // From this week, so the Q10 stale-receipt warning is opted into, not incidental.
    purchase_date: isoDaysAgo(3),
    image_path: 'data/receipts/r1.pdf',
    batch_id: null,
    ocr_raw_text: null,
    ocr_structured: null,
    processing_status: 'completed' as ReceiptStatus,
    error: null,
    queued_at: '2026-09-16T10:00:00Z',
    processing_started_at: '2026-09-16T10:00:03Z',
    items_extracted: items.length,
    items_matched: items.filter((i) => i.product_id).length,
    extraction_method: 'text',
    fallback_reason: null,
    items,
    created_at: '2026-09-16T10:00:00Z',
    ...overrides,
  }
}

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => {
  server.resetHandlers()
  push.mockReset()
})
afterAll(() => server.close())

const PRODUCTS = [
  {
    id: 'p-milk',
    canonical_name: 'Milk',
    category: 'dairy',
    storage_type: 'refrigerator',
    default_shelf_life_days: 7,
    opened_shelf_life_days: null,
    unit_type: 'volume',
    default_unit: 'dl',
    default_quantity: 10,
    min_stock_quantity: null,
    reorder_quantity: null,
    off_product_id: null,
    created_at: '2026-09-01T00:00:00Z',
    updated_at: '2026-09-01T00:00:00Z',
  },
]

/** Step over the search debounce rather than waiting it out (H06). */
function search(term: string, inputId: string) {
  jest.useFakeTimers()
  fireEvent.change(document.getElementById(inputId) as HTMLInputElement, {
    target: { value: term },
  })
  act(() => {
    jest.advanceTimersByTime(SEARCH_DEBOUNCE_MS)
  })
  jest.useRealTimers()
}

function mockApi(body: Receipt, confirmResponse?: () => Response) {
  const confirms: Record<string, unknown>[] = []
  // The fake keeps state like the API does: re-queueing changes what a refetch returns
  let current = body
  server.use(
    http.get(`${API_URL}/categories`, () => HttpResponse.json(CATEGORIES)),
    http.get(`${API_URL}/products`, ({ request }) => {
      const term = (new URL(request.url).searchParams.get('search') ?? '').toLowerCase()
      return HttpResponse.json(
        PRODUCTS.filter((p) => p.canonical_name.toLowerCase().includes(term))
      )
    }),
    http.get(`${API_URL}/receipts/r1`, () => HttpResponse.json(current)),
    http.post(`${API_URL}/receipts/r1/confirm`, async ({ request }) => {
      confirms.push((await request.json()) as Record<string, unknown>)
      return (
        confirmResponse?.() ??
        HttpResponse.json({
          success: true,
          items_created: 1,
          products_created: 1,
          aliases_learned: 1,
          error: null,
        })
      )
    }),
    http.post(`${API_URL}/receipts/r1/process`, () => {
      current = { ...current, processing_status: 'queued', error: null }
      return HttpResponse.json(current, { status: 202 })
    })
  )
  return confirms
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <ReceiptReviewPage params={{ id: 'r1' }} />
      </ToastProvider>
    </QueryClientProvider>
  )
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

const addButton = () => screen.getByRole('button', { name: /^add \d+ items?$/i })
const dismissButton = () => screen.getByRole('button', { name: /^dismiss receipt$/i })
const showHousehold = () => fireEvent.click(screen.getByRole('button', { name: 'Show' }))
const rows = () => screen.getAllByRole('listitem')
const openRow = (rowEl: HTMLElement) =>
  fireEvent.click(within(rowEl).getByRole('button', { expanded: false }))

describe('ReceiptReviewPage', () => {
  it('prefills each row from the read line', async () => {
    mockApi(receipt())
    renderPage()

    expect(await screen.findByText(/S-group/)).toBeInTheDocument()
    expect(screen.getByText(finnishDaysAgo(3), { exact: false })).toBeInTheDocument()
    expect(screen.getByText('New: Generic 0')).toBeInTheDocument()
    expect(within(rows()[0]).getByText(/Dairy & Eggs/)).toBeInTheDocument()
    expect(screen.getByText('PRINTED 0')).toBeInTheDocument()
    // Presence, not amounts (V2): the row names the thing; the amount goes along unseen
    expect(screen.queryByLabelText('Quantity')).not.toBeInTheDocument()
    expect(screen.queryByRole('radiogroup', { name: 'Unit' })).not.toBeInTheDocument()
    // Controls open when the row is tapped (RV2)
    openRow(rows()[0])
    expect(screen.getByLabelText('Product name')).toHaveValue('Generic 0')
    expect(screen.getByLabelText('Category')).toHaveValue('dairy')
    expect(addButton()).toBeEnabled()
  })

  it('sends matched lines by product and new lines by name', async () => {
    const confirms = mockApi(
      receipt({}, [
        item(0, { product_id: 'p-milk', product_name: 'Milk', match_confidence: 'exact' }),
        item(1),
      ])
    )
    renderPage()

    await screen.findByText('→ Milk')
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    // line_id addresses the line by identity (H12); index stays for one release.
    expect(confirms[0]).toEqual({
      non_food_indexes: [],
      items: [
        { index: 0, line_id: 'line-0', product_id: 'p-milk', quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3) },
        { index: 1, line_id: 'line-1', name: 'Generic 1', category: 'dairy', quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3) },
      ],
    })
    expect(await screen.findByText(/Added 1 item/)).toBeInTheDocument()
    await waitFor(() => expect(push).toHaveBeenCalledWith('/'))
  })

  it('excludes a line with no category until one is chosen', async () => {
    const confirms = mockApi(
      receipt({}, [item(0), item(1, { suggested_category: null, generic_name: 'Trash bag' })])
    )
    renderPage()

    await screen.findByText('PRINTED 1')
    const [, second] = rows()
    expect(within(second).getByRole('checkbox')).not.toBeChecked()
    expect(within(second).getByText(/pick a category to include/i)).toBeInTheDocument()
    expect(addButton()).toHaveAccessibleName(/add 1 item$/i)

    openRow(second)
    openRow(second)
    fireEvent.change(within(second).getByLabelText('Category'), { target: { value: 'meat' } })

    expect(within(second).getByRole('checkbox')).toBeChecked()
    fireEvent.click(addButton())
    await waitFor(() => expect(confirms).toHaveLength(1))
    expect((confirms[0] as { items: unknown[] }).items).toHaveLength(2)
  })

  it('skips a line that is toggled off and counts it', async () => {
    const confirms = mockApi(receipt({}, [item(0), item(1)]))
    renderPage()

    await screen.findByText('PRINTED 1')
    fireEvent.click(within(rows()[1]).getByRole('checkbox'))

    expect(screen.getByText(/1 skipped/i)).toBeInTheDocument()
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect((confirms[0] as { items: { index: number }[] }).items.map((i) => i.index)).toEqual([0])
  })

  it('sends the edited name with the amount the receipt read', async () => {
    const confirms = mockApi(receipt())
    renderPage()

    await screen.findByText('PRINTED 0')
    openRow(rows()[0])
    fireEvent.change(screen.getByLabelText('Product name'), { target: { value: 'Oat drink' } })
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect((confirms[0] as { items: unknown[] }).items[0]).toMatchObject({
      name: 'Oat drink',
      quantity: 1,
      unit: 'pcs',
    })
  })

  it('falls back to today when the receipt has no date', async () => {
    const confirms = mockApi(receipt({ purchase_date: null }))
    renderPage()

    await screen.findByText('PRINTED 0')
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    const sent = (confirms[0] as { items: { purchase_date: string }[] }).items[0]
    expect(sent.purchase_date).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  })

  it('keeps the page and shows the API message when confirm fails', async () => {
    mockApi(receipt(), () =>
      HttpResponse.json({ detail: 'Receipt already confirmed' }, { status: 409 })
    )
    renderPage()

    await screen.findByText('PRINTED 0')
    fireEvent.click(addButton())

    expect(await screen.findByText('Receipt already confirmed')).toBeInTheDocument()
    expect(push).not.toHaveBeenCalled()
  })

  it('shows progress while the receipt is still being read', async () => {
    mockApi(receipt({ processing_status: 'processing', items: [] }, []))
    renderPage()

    expect(await screen.findByText(/still reading this receipt/i)).toBeInTheDocument()
  })

  it('offers to read a failed receipt again', async () => {
    mockApi(receipt({ processing_status: 'failed', error: 'LLM timed out', items: [] }, []))
    renderPage()

    expect(await screen.findByText('LLM timed out')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /read again/i }))

    // Re-queued: the page switches to the reading state and polls
    expect(await screen.findByText(/still reading this receipt/i)).toBeInTheDocument()
  })

  it('shows a confirmed receipt read-only', async () => {
    mockApi(receipt({ processing_status: 'confirmed' }))
    renderPage()

    expect(await screen.findByText(/already added to your stock/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^add/i })).not.toBeInTheDocument()
    // Q9: confirming used to drop the read method, and this is the screen you come back
    // to when the stock looks wrong.
    expect(screen.getByText(/It was read by the model\./)).toBeInTheDocument()
  })

  it('keeps saying a confirmed receipt was read without the model (Q9)', async () => {
    mockApi(receipt({ processing_status: 'confirmed', extraction_method: 'heuristic' }))
    renderPage()

    expect(
      await screen.findByText(/read without the model, so names are as printed/i)
    ).toBeInTheDocument()
  })

  // The status chain had no final branch, so anything outside the handled set fell through to
  // the review form and rendered an empty list with an "Add 0 items" button (H04).
  it('says so when the receipt is in a status it does not know', async () => {
    mockApi(receipt({ processing_status: 'archived', items: [] }, []))
    renderPage()

    expect(await screen.findByText(/state this app does not know: archived/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^add \d+ items?$/i })).not.toBeInTheDocument()
  })

  it('offers to read a pre-queue receipt that was never read', async () => {
    // 'uploaded' predates MVP-R3; such a row has no items and nothing to review
    mockApi(receipt({ processing_status: 'uploaded', items: [] }, []))
    renderPage()

    expect(await screen.findByText(/never queued to be read/i)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /read it now/i }))

    expect(await screen.findByText(/still reading this receipt/i)).toBeInTheDocument()
  })

  it('notes a receipt read without the model', async () => {
    mockApi(receipt({ extraction_method: 'heuristic', fallback_reason: 'Model unavailable' }))
    renderPage()

    expect(await screen.findByText(/read without the AI model/i)).toBeInTheDocument()
  })

  it('says a good read was a good read, instead of saying nothing (Q9)', async () => {
    // Silence used to mean both "the model read it" and "the model never ran".
    mockApi(receipt({ extraction_method: 'text' }))
    renderPage()

    expect(await screen.findByText('read by the model')).toBeInTheDocument()
  })

  it('warns that an old receipt adds items already expired (Q10)', async () => {
    // Expiry is purchase_date + shelf life, counted from the shop. That is right, and it
    // means a receipt from months ago quietly adds a shelf of expired food. Dates are
    // relative to today so this test does not rot.
    mockApi(receipt({ purchase_date: isoDaysAgo(102) }))
    renderPage()

    const warning = await screen.findByRole('alert')
    expect(warning).toHaveTextContent(/expiry dates are counted from then/i)
    expect(warning.textContent).toContain(finnishDaysAgo(102))
  })

  it('says nothing about a receipt from this week', async () => {
    mockApi(receipt({ purchase_date: isoDaysAgo(3) }))
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(screen.queryByText(/counted from then/i)).not.toBeInTheDocument()
  })

  it('cannot warn when the date was never read', async () => {
    mockApi(receipt({ purchase_date: null }))
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(screen.queryByText(/counted from then/i)).not.toBeInTheDocument()
  })

  it('keeps a weighed line counted into pieces, without showing either', async () => {
    // Q2: the shop sold 1.072 kg of apples; the cook eats them one at a time. The backend still
    // counts them; the screen no longer says so (V2, presence not amounts)
    const confirms = mockApi(
      receipt({}, [
        item(0, {
          name: 'KG OMENA GOLDEN',
          generic_name: 'Apple',
          quantity: 9,
          unit: 'pcs',
          piece_grams: 125,
          printed_quantity: 1072,
          printed_unit: 'g',
        }),
      ])
    )
    renderPage()

    await screen.findByText('KG OMENA GOLDEN')
    expect(screen.queryByText(/→/)).not.toBeInTheDocument()
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect((confirms[0] as { items: unknown[] }).items[0]).toMatchObject({
      quantity: 9,
      unit: 'pcs',
    })
  })

  it('adds a line read as nothing as one, since there is no amount to fix on screen', async () => {
    const confirms = mockApi(receipt({}, [item(0, { quantity: 0, unit: 'pcs' })]))
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(addButton()).toBeEnabled()
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect((confirms[0] as { items: unknown[] }).items[0]).toMatchObject({ quantity: 1 })
  })

  it('keeps a counted line weighed into grams, without showing either', async () => {
    // Q8, the mirror: the shop sold 1 pack of mince; the backend keeps the 400 g
    const confirms = mockApi(
      receipt({}, [
        item(0, {
          name: 'SIKA-NAUTAJAUHELIHA 23%',
          generic_name: 'Ground beef',
          quantity: 400,
          unit: 'g',
          pack_grams: 400,
          printed_quantity: 1,
          printed_unit: 'pcs',
        }),
      ])
    )
    renderPage()

    await screen.findByText('SIKA-NAUTAJAUHELIHA 23%')
    expect(screen.queryByText(/→/)).not.toBeInTheDocument()
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect((confirms[0] as { items: unknown[] }).items[0]).toMatchObject({
      quantity: 400,
      unit: 'g',
    })
  })

  it('folds household lines away instead of listing them', async () => {
    // Q1: nine dead rows to scroll past every week is the friction
    mockApi(
      receipt({}, [
        item(0),
        item(1, {
          name: 'KOMPOSTOINTIPUSSI PAPERI',
          generic_name: 'Compost bag',
          suggested_category: null,
          non_food: true,
        }),
      ])
    )
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(rows()).toHaveLength(1)
    expect(screen.getByText(/1 household item · Compost bag/)).toBeInTheDocument()
  })

  it('shows household lines again on request', async () => {
    mockApi(
      receipt({}, [
        item(0),
        item(1, { generic_name: 'Compost bag', suggested_category: null, non_food: true }),
      ])
    )
    renderPage()

    await screen.findByText('PRINTED 0')
    fireEvent.click(screen.getByRole('button', { name: 'Show' }))

    expect(rows()).toHaveLength(2)
  })

  it('remembers the household lines the cook has looked at', async () => {
    // Opening the fold is what makes this a judgement rather than the model's
    // guess; see the test below (H08).
    const confirms = mockApi(
      receipt({}, [
        item(0),
        item(1, { generic_name: 'Compost bag', suggested_category: null, non_food: true }),
      ])
    )
    renderPage()

    await screen.findByText('PRINTED 0')
    showHousehold()
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(confirms[0].non_food_indexes).toEqual([1])
    expect((confirms[0] as { items: { index: number }[] }).items.map((i) => i.index)).toEqual([0])
  })

  it('a household line the cook puts back is not remembered', async () => {
    const confirms = mockApi(
      receipt({}, [
        item(0),
        item(1, { generic_name: 'Compost bag', suggested_category: null, non_food: true }),
      ])
    )
    renderPage()

    await screen.findByText('PRINTED 0')
    showHousehold()
    // Giving it a category is how the cook says "this one really is food"
    openRow(rows()[1])
    fireEvent.change(within(rows()[1]).getByLabelText('Category'), {
      target: { value: 'dairy' },
    })
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(confirms[0].non_food_indexes).toEqual([])
    expect((confirms[0] as { items: { index: number }[] }).items).toHaveLength(2)
  })

  it('a household fold the cook never opened teaches nothing', async () => {
    // The model's guess alone is not a judgement. Remembering it would hide a real
    // food line from every future receipt, and nothing could unlearn it (H08).
    const confirms = mockApi(
      receipt({}, [
        item(0),
        item(1, { generic_name: 'Compost bag', suggested_category: null, non_food: true }),
      ])
    )
    renderPage()

    await screen.findByText('PRINTED 0')
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(confirms[0].non_food_indexes).toEqual([])
  })

  it('a receipt with nothing to add can be dismissed', async () => {
    // An all-household receipt, a duplicate, or a read that found no lines. Before
    // H08 Confirm was disabled at zero items, so the receipt stayed `completed` and
    // the home banner counted it as waiting forever.
    const confirms = mockApi(
      receipt({}, [
        item(0, { generic_name: 'Compost bag', suggested_category: null, non_food: true }),
      ])
    )
    renderPage()

    await waitFor(() => expect(dismissButton()).toBeEnabled())
    fireEvent.click(dismissButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect((confirms[0] as { items: unknown[] }).items).toEqual([])
  })

  it('shows a keyed mapping as known, and a suggestion pre-selected with Check (RV2)', async () => {
    mockApi(
      receipt({}, [
        item(0, {
          product_id: 'p-milk',
          product_name: 'Milk',
          match_source: 'alias',
          verified: true,
        }),
        item(1, {
          match_source: 'none',
          suggestion: { product_id: 'p-oat', product_name: 'Oat drink', reason: 'selected' },
        }),
      ])
    )
    renderPage()

    await screen.findByText('→ Milk')
    // Uncertain rows come first, then certain matches (RV2)
    expect(within(rows()[0]).getByText('→ Oat drink')).toBeInTheDocument()
    expect(within(rows()[0]).getByText('Check')).toBeInTheDocument()
    expect(within(rows()[1]).getByText('→ Milk')).toBeInTheDocument()
    expect(within(rows()[1]).getByText('known')).toBeInTheDocument()
  })

  it('lets the cook change a keyed product, and sends the one they chose', async () => {
    const confirms = mockApi(
      receipt({}, [
        item(0, {
          product_id: 'p-oat',
          product_name: 'Oat drink',
          match_source: 'name',
          verified: true,
        }),
      ])
    )
    renderPage()

    await screen.findByText('→ Oat drink')
    openRow(rows()[0])
    fireEvent.click(screen.getByRole('button', { name: 'Change Oat drink' }))
    search('Milk', `row-0-search`)
    fireEvent.click(await screen.findByRole('button', { name: 'Milk' }))

    await screen.findByText('→ Milk')
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    const [sent] = (confirms[0] as { items: { product_id?: string }[] }).items
    expect(sent.product_id).toBe('p-milk')
  })

  it('a product picked on an uncertain row is the cook own pick, not an untouched suggestion', async () => {
    const confirms = mockApi(
      receipt({}, [
        item(0, {
          match_source: 'none',
          suggestion: { product_id: 'p-oat', product_name: 'Oat drink', reason: 'selected' },
        }),
      ])
    )
    renderPage()

    await screen.findByText('→ Oat drink')
    openRow(rows()[0])
    fireEvent.click(screen.getByRole('button', { name: 'Change Oat drink' }))
    search('Milk', `row-0-search`)
    fireEvent.click(await screen.findByRole('button', { name: 'Milk' }))

    await screen.findByText('→ Milk')
    expect(screen.getByText('known')).toBeInTheDocument()
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    const [sent] = (confirms[0] as { items: Record<string, unknown>[] }).items
    expect(sent.product_id).toBe('p-milk')
    expect(sent.untouched_suggestion).toBeUndefined()
  })

  it('lets the cook detach a keyed product and name a new product instead', async () => {
    const confirms = mockApi(
      receipt({}, [
        item(0, {
          product_id: 'p-oat',
          product_name: 'Oat drink',
          match_source: 'name',
          verified: true,
          suggested_category: 'dairy',
        }),
      ])
    )
    renderPage()

    await screen.findByText('→ Oat drink')
    openRow(rows()[0])
    fireEvent.click(screen.getByRole('button', { name: 'Change Oat drink' }))
    search('Barista oat', `row-0-search`)
    fireEvent.click(await screen.findByRole('button', { name: 'New product: Barista oat' }))

    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    const [sent] = (confirms[0] as { items: Record<string, unknown>[] }).items
    expect(sent.product_id).toBeUndefined()
    expect(sent.name).toBe('Barista oat')
  })

  it('renders and confirms a long receipt', async () => {
    const many = Array.from({ length: 50 }, (_, index) => item(index))
    const confirms = mockApi(receipt({}, many))
    renderPage()

    await screen.findByText('PRINTED 49')
    expect(rows()).toHaveLength(50)
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect((confirms[0] as { items: unknown[] }).items).toHaveLength(50)
  })
})

describe('ReceiptReviewPage completeness (Q27)', () => {
  // The K-Citymarket receipt as the backend reports it (contract ruling 1): 15 product rows in
  // the end, the model's first read returned 6, the targeted re-read put back the other 9, and
  // after recovery every amount-bearing line is accounted for.
  const K_RECEIPT: NonNullable<Receipt['completeness']> = {
    text_lines: 15,
    model_lines: 6,
    recovered_by_retry: 9,
    recovered_raw_lines: 0,
    unaccounted_lines: 0,
    invalid_entries: 0,
    items_sum: 73.07,
    receipt_total: 73.07,
  }

  function kReceipt(completeness = K_RECEIPT): Receipt {
    const read = Array.from({ length: 6 }, (_, index) => item(index))
    const recovered = Array.from({ length: 9 }, (_, n) =>
      item(6 + n, { recovered: 'model_retry' })
    )
    return receipt({ completeness }, [...read, ...recovered])
  }

  it('says how many lines the model missed and marks the recovered ones', async () => {
    mockApi(kReceipt())
    renderPage()

    await screen.findByText('PRINTED 14')
    expect(
      screen.getByText(
        '9 of 15 lines were not read by the model — they are recovered below, please check them.'
      )
    ).toBeInTheDocument()
    expect(screen.getAllByText('recovered')).toHaveLength(9)
    expect(within(rows()[6]).getByText('recovered')).toBeInTheDocument()
    expect(within(rows()[5]).queryByText('recovered')).not.toBeInTheDocument()
    // The header counts every row, recovered ones included
    expect(screen.getByText('15 items read, 0 already known')).toBeInTheDocument()
    expect(screen.queryByText(/unusable entries/)).not.toBeInTheDocument()
    // The sum agrees with the total and every line was accounted for after recovery
    expect(screen.queryByText(/add up to/)).not.toBeInTheDocument()
    expect(screen.queryByText(/could not be read/)).not.toBeInTheDocument()
  })

  it('says how many lines are still unread after recovery', async () => {
    mockApi(kReceipt({ ...K_RECEIPT, unaccounted_lines: 1 }))
    renderPage()

    await screen.findByText('PRINTED 14')
    expect(screen.getByText(/^9 of 15 lines were not read by the model/)).toBeInTheDocument()
    expect(
      screen.getByText('1 line could not be read — see the receipt text.')
    ).toBeInTheDocument()
  })

  it('says nothing is missing when the fallback parser read the receipt', async () => {
    // The model failed; the fallback read all 15 rows and says so in its own note
    const rowsRead = Array.from({ length: 15 }, (_, index) => item(index))
    mockApi(
      receipt(
        {
          extraction_method: 'heuristic',
          completeness: {
            ...K_RECEIPT,
            model_lines: 0,
            recovered_by_retry: 0,
            recovered_raw_lines: 0,
            unaccounted_lines: 0,
          },
        },
        rowsRead
      )
    )
    renderPage()

    await screen.findByText('PRINTED 14')
    expect(screen.getByText(/Read without the AI model/)).toBeInTheDocument()
    expect(screen.queryByText(/could not be read/)).not.toBeInTheDocument()
    expect(screen.queryByText(/not read by the model/)).not.toBeInTheDocument()
  })

  it('says the items do not add up to the receipt total', async () => {
    mockApi(
      receipt({
        completeness: {
          ...K_RECEIPT,
          text_lines: null,
          model_lines: 1,
          recovered_by_retry: 0,
          items_sum: 30,
          receipt_total: 42.1,
        },
      })
    )
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(
      screen.getByText(
        'The items add up to 30.00 but the receipt total is 42.10 — something may be missing.'
      )
    ).toBeInTheDocument()
    // A photo receipt has no text lines to count
    expect(screen.queryByText(/not read by the model/)).not.toBeInTheDocument()
  })

  it.each([
    ['within 1% of the total', 99.5, 100],
    ['exactly five cents apart', 0.95, 1.0],
    ['within five cents on a small total', 3.1, 3.14],
  ])('lets a rounding difference pass: %s', async (_, itemsSum, receiptTotal) => {
    mockApi(
      receipt({
        completeness: {
          ...K_RECEIPT,
          recovered_by_retry: 0,
          items_sum: itemsSum,
          receipt_total: receiptTotal,
        },
      })
    )
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(screen.queryByText(/add up to/)).not.toBeInTheDocument()
  })

  it('flags a difference of six cents', async () => {
    mockApi(
      receipt({
        completeness: { ...K_RECEIPT, recovered_by_retry: 0, items_sum: 0.94, receipt_total: 1.0 },
      })
    )
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(screen.getByText(/add up to 0.94 but the receipt total is 1.00/)).toBeInTheDocument()
  })

  it('shows no banner when nothing was recovered', async () => {
    mockApi(
      receipt({
        completeness: { ...K_RECEIPT, text_lines: 1, model_lines: 1, recovered_by_retry: 0 },
      })
    )
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(screen.queryByText(/not read by the model/)).not.toBeInTheDocument()
    expect(screen.queryByText('recovered')).not.toBeInTheDocument()
  })

  it('shows no banner for an older receipt without completeness', async () => {
    mockApi(receipt())
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(screen.queryByText(/not read by the model/)).not.toBeInTheDocument()
  })

  it('treats the nulls the API sends like an older receipt', async () => {
    const confirms = mockApi(receipt({ completeness: null }, [item(0, { recovered: null })]))
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(screen.queryByText(/not read by the model/)).not.toBeInTheDocument()
    expect(screen.queryByText('recovered')).not.toBeInTheDocument()
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect((confirms[0] as { items: unknown[] }).items).toHaveLength(1)
  })

  it('says nothing about unusable entries when nothing else is wrong', async () => {
    mockApi(receipt({ completeness: { ...K_RECEIPT, recovered_by_retry: 0, invalid_entries: 2 } }))
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(screen.queryByText(/unusable entries/)).not.toBeInTheDocument()
  })

  it('counts both kinds of recovery and mentions unusable entries', async () => {
    mockApi(
      kReceipt({
        ...K_RECEIPT,
        recovered_by_retry: 7,
        recovered_raw_lines: 2,
        invalid_entries: 3,
      })
    )
    renderPage()

    await screen.findByText('PRINTED 14')
    expect(screen.getByText(/^9 of 15 lines were not read by the model/)).toBeInTheDocument()
    expect(screen.getByText("The model's answer had 3 unusable entries.")).toBeInTheDocument()
  })

  it('words a single recovered line in the singular', async () => {
    mockApi(
      receipt(
        { completeness: { ...K_RECEIPT, text_lines: 2, model_lines: 1, recovered_by_retry: 1 } },
        [item(0), item(1, { recovered: 'model_retry' })]
      )
    )
    renderPage()

    await screen.findByText('PRINTED 1')
    expect(
      screen.getByText(
        '1 of 2 lines was not read by the model — it is recovered below, please check it.'
      )
    ).toBeInTheDocument()
  })

  it('leaves out "of N" when there is no text to count lines in', async () => {
    mockApi(
      receipt(
        { completeness: { ...K_RECEIPT, text_lines: null, model_lines: 1, recovered_by_retry: 1 } },
        [item(0), item(1, { recovered: 'model_retry' })]
      )
    )
    renderPage()

    await screen.findByText('PRINTED 1')
    expect(
      screen.getByText('1 line was not read by the model — it is recovered below, please check it.')
    ).toBeInTheDocument()
  })

  it('opens the household fold when a recovered line is in it', async () => {
    const confirms = mockApi(
      receipt(
        { completeness: { ...K_RECEIPT, text_lines: 2, model_lines: 1, recovered_by_retry: 1 } },
        [
          item(0),
          item(1, {
            generic_name: 'Detergent',
            suggested_category: null,
            non_food: true,
            recovered: 'model_retry',
          }),
        ]
      )
    )
    renderPage()

    await screen.findByText('PRINTED 1')
    // The banner says "recovered below", so the row has to be there to check
    expect(rows()).toHaveLength(2)
    expect(within(rows()[1]).getByText('recovered')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Hide' })).toBeInTheDocument()
    fireEvent.click(addButton())

    // Shown, so it counts as seen and its non-food judgement is taught (H08)
    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(confirms[0].non_food_indexes).toEqual([1])
  })

  it('a line taken from the receipt text starts skipped until it has a category', async () => {
    const confirms = mockApi(
      receipt(
        {
          completeness: {
            ...K_RECEIPT,
            text_lines: 2,
            model_lines: 1,
            recovered_by_retry: 0,
            recovered_raw_lines: 1,
          },
        },
        [
          item(0),
          item(1, {
            name: 'KG BANAANI',
            generic_name: null,
            suggested_category: null,
            recovered: 'raw_line',
          }),
        ]
      )
    )
    renderPage()

    await screen.findByText('KG BANAANI')
    const [first, second] = rows()
    expect(within(second).getByText('recovered')).toBeInTheDocument()
    expect(
      within(second).getByText('from the receipt text — pick a category')
    ).toBeInTheDocument()
    expect(within(first).queryByText(/from the receipt text/)).not.toBeInTheDocument()
    expect(within(second).getByRole('checkbox')).not.toBeChecked()
    expect(addButton()).toHaveAccessibleName(/add 1 item$/i)

    openRow(second)
    openRow(second)
    fireEvent.change(within(second).getByLabelText('Category'), { target: { value: 'meat' } })
    expect(within(second).getByRole('checkbox')).toBeChecked()
    // Once it has a category there is nothing left to ask for
    expect(within(second).getByText('from the receipt text')).toBeInTheDocument()
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect((confirms[0] as { items: unknown[] }).items[1]).toEqual({
      index: 1,
      line_id: 'line-1',
      name: 'KG BANAANI',
      category: 'meat',
      quantity: 1,
      unit: 'pcs',
      purchase_date: isoDaysAgo(3),
    })
  })

  it('does not ask for a category on a raw line that matched a product', async () => {
    mockApi(
      receipt({}, [
        item(0, {
          name: 'KG BANAANI',
          generic_name: null,
          suggested_category: null,
          product_id: 'p-milk',
          product_name: 'Milk',
          match_source: 'alias',
          recovered: 'raw_line',
        }),
      ])
    )
    renderPage()

    await screen.findByText('→ Milk')
    expect(screen.getByText('from the receipt text')).toBeInTheDocument()
    expect(screen.queryByText(/pick a category/)).not.toBeInTheDocument()
  })
})

/** A closed sheet keeps taps off the page behind it for this long (BottomSheet, UI1). */
const TAP_THROUGH_MS = 500
/** A tap, as a browser reports it: `detail: 0`, fireEvent's default, is a keyboard click. */
const tapOn = (element: HTMLElement) => fireEvent.click(element, { detail: 1 })

describe('ReceiptReviewPage missed items (Q27, RV3)', () => {
  const openSheet = async () => {
    fireEvent.click(await screen.findByRole('button', { name: 'Add a missed item' }))
    return screen.getByRole('dialog')
  }
  const addInSheet = () =>
    tapOn(within(screen.getByRole('dialog')).getByRole('button', { name: 'Add' }))
  /** Press the page's own button as a person does: not in the same instant the sheet closes. */
  const confirmReceipt = async () => {
    await act(() => new Promise((resolve) => setTimeout(resolve, TAP_THROUGH_MS)))
    tapOn(addButton())
  }
  const handAdded = () => screen.getByRole('list', { name: 'Added by hand' })

  async function pickMilk() {
    const sheet = await openSheet()
    fireEvent.click(await within(sheet).findByRole('button', { name: 'Milk' }))
  }

  async function addNew(name: string, category: RegExp) {
    const sheet = await openSheet()
    search(name, 'quick-add-search')
    fireEvent.click(await within(sheet).findByRole('button', { name: `Create new: ${name}` }))
    fireEvent.click(await within(sheet).findByRole('radio', { name: category }))
    addInSheet()
  }

  const sentItems = (confirms: Record<string, unknown>[]) =>
    (confirms[0] as { items: Record<string, unknown>[] }).items

  /** Every POST the page makes, so "nothing is stocked before Confirm" is seen, not assumed. */
  function recordPosts() {
    const posts: string[] = []
    const onRequest = ({ request }: { request: Request }) => {
      if (request.method !== 'GET') posts.push(new URL(request.url).pathname)
    }
    server.events.on('request:start', onRequest)
    return posts
  }
  afterEach(() => server.events.removeAllListeners())

  it('opens the add sheet from one button instead of an inline form', async () => {
    mockApi(receipt())
    renderPage()

    const button = await screen.findByRole('button', { name: 'Add a missed item' })
    expect(screen.queryByLabelText('Missed item name')).not.toBeInTheDocument()
    fireEvent.click(button)

    const sheet = screen.getByRole('dialog')
    expect(within(sheet).getByLabelText('Product')).toHaveValue('')
  })

  it('sends an existing product by its id, in two taps', async () => {
    const posts = recordPosts()
    const confirms = mockApi(receipt())
    renderPage()

    await pickMilk()
    addInSheet()

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(within(handAdded()).getByText('Milk')).toBeInTheDocument()
    expect(within(handAdded()).getByText('Dairy & Eggs · added by hand')).toBeInTheDocument()
    expect(addButton()).toHaveAccessibleName(/add 2 items$/i)
    // Only on the list: nothing has gone to the server yet
    expect(posts).toEqual([])

    await confirmReceipt()
    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(confirms[0]).toEqual({
      non_food_indexes: [],
      items: [
        { index: 0, line_id: 'line-0', name: 'Generic 0', category: 'dairy', quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3) },
        { product_id: 'p-milk', quantity: 10, unit: 'dl', purchase_date: isoDaysAgo(3) },
      ],
    })
    expect(posts).toHaveLength(1)
  })

  it.each([
    ['Add', () => addInSheet()],
    ['the backdrop', () => tapOn(screen.getByTestId('bottom-sheet-backdrop'))],
  ])('a double tap on %s does not confirm the receipt behind the sheet', async (_, tap) => {
    const posts = recordPosts()
    const confirms = mockApi(receipt())
    renderPage()
    await pickMilk()

    // The sheet goes at the first tap, so the second lands on the button that was under it
    tap()
    tapOn(addButton())
    await act(() => new Promise((resolve) => setTimeout(resolve, TAP_THROUGH_MS / 2)))
    expect(addButton()).toBeEnabled()
    expect(posts).toEqual([])

    await confirmReceipt()
    await waitFor(() => expect(confirms).toHaveLength(1))
  })

  it('a double tap does not open the household fold, so Confirm teaches nothing from it', async () => {
    const confirms = mockApi(
      receipt({}, [
        item(0),
        item(1, { generic_name: 'Compost bag', suggested_category: null, non_food: true }),
      ])
    )
    renderPage()
    await pickMilk()

    addInSheet()
    tapOn(screen.getByRole('button', { name: 'Show' }))
    expect(screen.getByRole('button', { name: 'Show' })).toBeInTheDocument()

    await confirmReceipt()
    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(confirms[0].non_food_indexes).toEqual([])
  })

  it('a double tap does not read the receipt again with the model', async () => {
    const posts = recordPosts()
    mockApi(receipt({ extraction_method: 'heuristic', fallback_reason: 'Model unavailable' }))
    renderPage()
    await pickMilk()

    const readAgain = screen.getByRole('button', { name: 'Read again with the model' })
    addInSheet()
    tapOn(readAgain)
    await act(() => new Promise((resolve) => setTimeout(resolve, TAP_THROUGH_MS)))
    expect(posts).toEqual([])

    tapOn(readAgain)
    await waitFor(() => expect(posts).toEqual(['/api/receipts/r1/process']))
  })

  it('sends a new product by name and category, as one piece', async () => {
    const posts = recordPosts()
    const confirms = mockApi(receipt())
    renderPage()

    await addNew('Cream', /dairy/i)

    expect(within(handAdded()).getByText('Cream')).toBeInTheDocument()
    expect(posts).toEqual([])
    await confirmReceipt()

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(sentItems(confirms)[1]).toEqual({
      name: 'Cream',
      category: 'dairy',
      quantity: 1,
      unit: 'pcs',
      purchase_date: isoDaysAgo(3),
    })
  })

  it('needs a category for a new product', async () => {
    mockApi(receipt())
    renderPage()

    const sheet = await openSheet()
    search('Cream', 'quick-add-search')
    fireEvent.click(await within(sheet).findByRole('button', { name: 'Create new: Cream' }))

    expect(within(sheet).getByRole('button', { name: 'Add' })).toBeDisabled()
  })

  it('counts the expiry from the purchase date, for a product and for a category', async () => {
    mockApi(receipt({ purchase_date: '2026-03-30' }))
    renderPage()

    await pickMilk() // 7 days
    expect(screen.getByLabelText('Expiry')).toHaveValue('2026-04-06')

    fireEvent.click(screen.getByRole('button', { name: 'Back' }))
    search('Mince', 'quick-add-search')
    fireEvent.click(await screen.findByRole('button', { name: 'Create new: Mince' }))
    fireEvent.click(await screen.findByRole('radio', { name: /meat/i })) // 5 days
    expect(screen.getByLabelText('Expiry')).toHaveValue('2026-04-04')
  })

  it('sends the location and expiry the cook chose', async () => {
    const confirms = mockApi(receipt({ purchase_date: '2026-03-30' }, []))
    renderPage()

    await pickMilk()
    fireEvent.click(screen.getByRole('radio', { name: 'Freezer' }))
    fireEvent.change(screen.getByLabelText('Expiry'), { target: { value: '2026-05-01' } })
    addInSheet()
    await confirmReceipt()

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(sentItems(confirms)).toEqual([
      {
        product_id: 'p-milk',
        quantity: 10,
        unit: 'dl',
        purchase_date: '2026-03-30',
        location: 'freezer',
        expiry_date: '2026-05-01',
      },
    ])
  })

  it('leaves out a shelf this build does not know, which confirm would refuse', async () => {
    const confirms = mockApi(receipt({}, []))
    server.use(
      http.get(`${API_URL}/products`, () =>
        HttpResponse.json([{ ...PRODUCTS[0], storage_type: 'cellar' }])
      )
    )
    renderPage()

    await pickMilk()
    expect(screen.getByRole('radio', { name: 'cellar' })).toBeChecked()
    addInSheet()
    await confirmReceipt()

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(sentItems(confirms)[0]).not.toHaveProperty('location')
  })

  it('changes nothing when the sheet is closed without Add', async () => {
    const confirms = mockApi(receipt())
    renderPage()

    await pickMilk()
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Added by hand' })).not.toBeInTheDocument()
    expect(addButton()).toHaveAccessibleName(/add 1 item$/i)
    await confirmReceipt()
    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(sentItems(confirms)).toHaveLength(1)
  })

  it('drops a hand-added item that is removed before confirming', async () => {
    const confirms = mockApi(receipt())
    renderPage()

    await addNew('Cream', /dairy/i)
    await pickMilk()
    addInSheet()
    fireEvent.click(screen.getByRole('button', { name: 'Remove Cream' }))

    expect(screen.queryByText('Cream')).not.toBeInTheDocument()
    await confirmReceipt()

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(sentItems(confirms)).toHaveLength(2)
    expect(sentItems(confirms)[1]).toMatchObject({ product_id: 'p-milk' })
  })

  it('a receipt with only a hand-added item confirms it rather than dismissing', async () => {
    const confirms = mockApi(receipt({}, []))
    renderPage()

    await screen.findByRole('button', { name: /^dismiss receipt$/i })
    await pickMilk()
    addInSheet()
    await confirmReceipt()

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(sentItems(confirms)).toHaveLength(1)
  })

  it('reads the same sheet and the added row in Finnish', async () => {
    window.localStorage.setItem('kyokki.language', 'fi')
    try {
      mockApi(receipt())
      server.use(
        http.get(`${API_URL}/products`, () =>
          HttpResponse.json([{ ...PRODUCTS[0], display_names: { fi: 'Maito' } }])
        )
      )
      renderPage()

      fireEvent.click(await screen.findByRole('button', { name: 'Lisää puuttuva tuote' }))
      const sheet = screen.getByRole('dialog')
      const milk = await within(sheet).findByRole('button', { name: 'Maito' })
      expect(wording(sheet)).toEqual([
        'Lisää puuttuva tuote',
        'Sulje',
        'Tuote',
        'Maito, jauheliha, omenat…',
        '🥛 Maitotuotteet ja munat',
        'Maito',
      ])

      fireEvent.click(milk)
      expect(wording(sheet)).toEqual([
        'Maito',
        'Sulje',
        'Sijainti',
        'Jääkaappi',
        'Pakastin',
        'Komero',
        'Viimeinen käyttöpäivä',
        'Takaisin',
        'Lisää',
      ])

      fireEvent.click(within(sheet).getByRole('button', { name: 'Lisää' }))
      const added = screen.getByRole('list', { name: 'Lisätty käsin' })
      expect(within(added).getByText('Maito')).toBeInTheDocument()
      expect(
        within(added).getByText('Maitotuotteet ja munat · lisätty käsin')
      ).toBeInTheDocument()
    } finally {
      window.localStorage.clear()
    }
  })
})

describe('ReceiptReviewPage receipt text (Q28)', () => {
  it('keeps the receipt text folded until asked for', async () => {
    mockApi(receipt({ ocr_raw_text: 'K-CITYMARKET\nKG BANAANI 1,20' }))
    renderPage()

    const toggle = await screen.findByRole('button', { name: 'Show receipt text' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    // The region exists while collapsed so aria-controls resolves, but is hidden
    const region = document.getElementById(toggle.getAttribute('aria-controls') ?? '')
    expect(region).not.toBeNull()
    expect(region).not.toBeVisible()

    fireEvent.click(toggle)

    expect(screen.getByText(/KG BANAANI 1,20/)).toBeVisible()
    expect(screen.getByRole('button', { name: 'Hide receipt text' })).toHaveAttribute(
      'aria-expanded',
      'true'
    )
  })

  it('offers no receipt text when there is none', async () => {
    mockApi(receipt({ ocr_raw_text: null }))
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(screen.queryByRole('button', { name: /receipt text/i })).not.toBeInTheDocument()
  })
})

describe('ReceiptReviewPage printed line (Q39)', () => {
  it('shows the printed line and its price, matched or not', async () => {
    mockApi(
      receipt({}, [
        item(0, { price: 1.49 }),
        item(1, { product_id: 'p-milk', product_name: 'Milk', price: 2 }),
      ])
    )
    renderPage()

    await screen.findByText('PRINTED 0 · 1.49')
    expect(screen.getByText('PRINTED 1 · 2.00')).toBeInTheDocument()
  })

  it('shows the printed line alone when no price is stored', async () => {
    mockApi(receipt({}, [item(0, { price: null })]))
    renderPage()

    expect(await screen.findByText('PRINTED 0')).toBeInTheDocument()
  })
})

describe('ReceiptReviewPage re-analyse (Q38)', () => {
  function withReanalyse(result: Partial<ExtractedItem>, status = 200) {
    server.use(
      http.post(`${API_URL}/receipts/r1/lines/line-0/reanalyse`, () =>
        HttpResponse.json(result, { status })
      )
    )
  }

  afterEach(() => {
    jest.restoreAllMocks()
  })

  it('takes the fresh name, category and product on success', async () => {
    mockApi(receipt())
    withReanalyse({ ...item(0), generic_name: 'Cashew nuts', suggested_category: 'meat' })
    renderPage()
    await screen.findByText('PRINTED 0')

    openRow(rows()[0])
    fireEvent.click(screen.getByRole('button', { name: 'Re-analyse' }))
    fireEvent.change(screen.getByPlaceholderText(/what is it/i), {
      target: { value: 'cashew nuts' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Ask again' }))

    await waitFor(() =>
      expect(screen.getByLabelText('Product name')).toHaveValue('Cashew nuts')
    )
    expect(screen.getByLabelText('Category')).toHaveValue('meat')
  })

  it('asks before overwriting a row the cook has edited by hand', async () => {
    mockApi(receipt())
    withReanalyse({ ...item(0), generic_name: 'Model name' })
    const confirmSpy = jest.spyOn(window, 'confirm').mockReturnValue(false)
    renderPage()
    await screen.findByText('PRINTED 0')

    openRow(rows()[0])
    fireEvent.change(screen.getByLabelText('Product name'), {
      target: { value: 'My own name' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Re-analyse' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ask again' }))

    await waitFor(() => expect(confirmSpy).toHaveBeenCalled())
    // Declined: the cook's own edit stands
    expect(screen.getByLabelText('Product name')).toHaveValue('My own name')
  })

  it('applies the result once the cook confirms the overwrite', async () => {
    mockApi(receipt())
    withReanalyse({ ...item(0), generic_name: 'Model name' })
    jest.spyOn(window, 'confirm').mockReturnValue(true)
    renderPage()
    await screen.findByText('PRINTED 0')

    openRow(rows()[0])
    fireEvent.change(screen.getByLabelText('Product name'), {
      target: { value: 'My own name' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Re-analyse' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ask again' }))

    await waitFor(() =>
      expect(screen.getByLabelText('Product name')).toHaveValue('Model name')
    )
  })

  it("does not reset another row's unsaved edit", async () => {
    mockApi(receipt({}, [item(0), item(1)]))
    withReanalyse({ ...item(0), generic_name: 'Model name' })
    renderPage()
    await screen.findByText('PRINTED 0')

    openRow(rows()[0])
    openRow(rows()[1])
    const nameFields = screen.getAllByLabelText('Product name')
    fireEvent.change(nameFields[1], { target: { value: 'Row 1 edit' } })

    fireEvent.click(screen.getAllByRole('button', { name: 'Re-analyse' })[0])
    fireEvent.click(screen.getByRole('button', { name: 'Ask again' }))

    await waitFor(() =>
      expect(screen.getAllByLabelText('Product name')[0]).toHaveValue('Model name')
    )
    expect(screen.getAllByLabelText('Product name')[1]).toHaveValue('Row 1 edit')
  })

  it('shows a toast and leaves the row unchanged on error', async () => {
    mockApi(receipt())
    server.use(
      http.post(`${API_URL}/receipts/r1/lines/line-0/reanalyse`, () =>
        HttpResponse.json(
          { detail: 'The model did not answer in time' },
          { status: 504 }
        )
      )
    )
    renderPage()
    await screen.findByText('PRINTED 0')

    openRow(rows()[0])
    fireEvent.click(screen.getByRole('button', { name: 'Re-analyse' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ask again' }))

    expect(
      await screen.findByText('The model did not answer in time')
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Product name')).toHaveValue('Generic 0')
  })
})

describe('ReceiptReviewPage: display language (Post-MVP frontier item 13, phase 3)', () => {
  beforeEach(() => {
    window.localStorage.setItem('kyokki.language', 'fi')
  })
  afterEach(() => {
    window.localStorage.clear()
  })

  it('shows the review chrome in Finnish, with the printed line unchanged', async () => {
    mockApi(receipt())
    renderPage()

    expect(await screen.findByText(/S-ryhmä/)).toBeInTheDocument()
    expect(screen.getByText(/1 tuote luettu, 0 jo tiedossa/)).toBeInTheDocument()
    // The printed receipt line is data, never translated (operator ruling).
    expect(screen.getByText('PRINTED 0')).toBeInTheDocument()
    expect(screen.getByText('Uusi: Generic 0')).toBeInTheDocument()
    openRow(rows()[0])
    expect(screen.getByLabelText('Tuotteen nimi')).toHaveValue('Generic 0')
    expect(screen.getByLabelText('Kategoria')).toHaveValue('dairy')
    expect(screen.getByRole('button', { name: /^lisää 1 tuote$/i })).toBeEnabled()
  })

  it('confirms in Finnish mode and sends the same data as English', async () => {
    const confirms = mockApi(
      receipt({}, [
        item(0, { product_id: 'p-milk', product_name: 'Milk', match_confidence: 'exact' }),
        item(1),
      ])
    )
    renderPage()

    await screen.findByText('→ Milk')
    fireEvent.click(screen.getByRole('button', { name: /^lisää 2 tuotetta$/i }))

    await waitFor(() => expect(confirms).toHaveLength(1))
    expect(confirms[0]).toEqual({
      non_food_indexes: [],
      items: [
        { index: 0, line_id: 'line-0', product_id: 'p-milk', quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3) },
        { index: 1, line_id: 'line-1', name: 'Generic 1', category: 'dairy', quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3) },
      ],
    })
    expect(await screen.findByText(/Lisätty 1 tuote/)).toBeInTheDocument()
  })

  it('shows a confirmed receipt read-only, in Finnish', async () => {
    mockApi(receipt({ processing_status: 'confirmed' }))
    renderPage()

    expect(await screen.findByText(/lisätty jo varastoon/i)).toBeInTheDocument()
    expect(screen.getByText(/Tämä on luettu mallilla\./)).toBeInTheDocument()
  })

  it('shows the Finnish failed-read state', async () => {
    mockApi(receipt({ processing_status: 'failed', error: 'LLM timed out' }, []))
    renderPage()

    expect(await screen.findByText('Tätä kuittia ei voitu lukea.')).toBeInTheDocument()
    // What to do, in place of the server's English reason (FI2)
    expect(
      screen.getByText('Yritä lukea se uudelleen. Jos se ei auta, ota kuitista uusi kuva.')
    ).toBeInTheDocument()
    expect(screen.queryByText('LLM timed out')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Yritä uudelleen' })).toBeInTheDocument()
  })

  it('shows the completeness banner composed correctly in Finnish', async () => {
    const K_RECEIPT: NonNullable<Receipt['completeness']> = {
      text_lines: 15,
      model_lines: 6,
      recovered_by_retry: 9,
      recovered_raw_lines: 0,
      unaccounted_lines: 0,
      invalid_entries: 0,
      items_sum: 73.07,
      receipt_total: 73.07,
    }
    const read = Array.from({ length: 6 }, (_, index) => item(index))
    const recovered = Array.from({ length: 9 }, (_, n) =>
      item(6 + n, { recovered: 'model_retry' })
    )
    mockApi(receipt({ completeness: K_RECEIPT }, [...read, ...recovered]))
    renderPage()

    await screen.findByText('PRINTED 14')
    expect(
      screen.getByText('9/15 riviä jäi lukematta mallilta — ne on palautettu alla, tarkista ne.')
    ).toBeInTheDocument()
    expect(screen.getAllByText('palautettu')).toHaveLength(9)
  })

  it('shows the household fold and skip chrome in Finnish', async () => {
    mockApi(
      receipt({}, [
        item(0),
        item(1, { generic_name: 'Compost bag', suggested_category: null, non_food: true }),
      ])
    )
    renderPage()

    await screen.findByText('PRINTED 0')
    expect(screen.getByText(/1 kotitaloustuote · Compost bag/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Näytä' }))
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
  })

  it('shows the Finnish stale-receipt warning with the receipt date unchanged', async () => {
    mockApi(receipt({ purchase_date: isoDaysAgo(102) }))
    renderPage()

    const warning = await screen.findByRole('alert')
    expect(warning).toHaveTextContent(/viimeiset käyttöpäivät lasketaan siitä/i)
    expect(warning.textContent).toContain(finnishDaysAgo(102))
  })
})

describe('ReceiptReviewPage uncertain matches, ordering and confirm contract (RV2)', () => {
  const mixedItems = () => [
    item(0, { product_id: 'p-milk', product_name: 'Milk', match_source: 'alias', verified: true }),
    item(1, { generic_name: 'Sourdough bread' }),
    item(2, {
      generic_name: 'Karelian stew',
      match_source: 'none',
      suggestion: { product_id: 'p-pie', product_name: 'Karelian pie', reason: 'selected' },
    }),
    item(3, {
      match_source: 'none',
      suggestion: {
        product_id: 'p-oat',
        product_name: 'Oat drink',
        reason: 'other_chain_alias',
        store_chain: 'lidl',
      },
    }),
  ]

  it('orders uncertain lines first, then new products, then certain matches, and never moves rows while editing', async () => {
    mockApi(receipt({}, mixedItems()))
    renderPage()

    await screen.findByText('→ Karelian pie')
    const order = () => rows().map((el) => el.textContent ?? '')
    expect(order()[0]).toContain('→ Karelian pie')
    expect(order()[1]).toContain('→ Oat drink')
    expect(order()[2]).toContain('New: Sourdough bread')
    expect(order()[3]).toContain('→ Milk')

    // Detaching the first uncertain row to a new product must not move it down into the new-products group
    openRow(rows()[0])
    fireEvent.click(within(rows()[0]).getByRole('button', { name: 'Not this: new product' }))
    expect(order()[0]).toContain('New: Karelian stew')
    expect(order()[1]).toContain('→ Oat drink')
    expect(order()[2]).toContain('New: Sourdough bread')
    expect(order()[3]).toContain('→ Milk')
  })

  it('has no Accept or Accept all buttons and sends untouched suggestions with untouched_suggestion: true', async () => {
    const confirms = mockApi(receipt({}, mixedItems()))
    renderPage()

    await screen.findByText('→ Karelian pie')
    expect(screen.queryByRole('button', { name: /accept/i })).not.toBeInTheDocument()

    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    const sent = (confirms[0] as { items: Record<string, unknown>[] }).items
    expect(sent).toEqual([
      {
        index: 0, line_id: 'line-0', product_id: 'p-milk',
        quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3),
      },
      {
        index: 1, line_id: 'line-1', name: 'Sourdough bread', category: 'dairy',
        quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3),
      },
      {
        index: 2, line_id: 'line-2', product_id: 'p-pie', untouched_suggestion: true,
        quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3),
      },
      {
        index: 3, line_id: 'line-3', product_id: 'p-oat', untouched_suggestion: true,
        quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3),
      },
    ])
  })

  it('sends product_id alone when the cook explicitly picks the same suggested product again', async () => {
    const confirms = mockApi(
      receipt({}, [
        item(0, {
          match_source: 'none',
          suggestion: { product_id: 'p-milk', product_name: 'Milk', reason: 'selected' },
        }),
      ])
    )
    renderPage()

    await screen.findByText('→ Milk')
    expect(screen.getByText('Check')).toBeInTheDocument()
    openRow(rows()[0])
    fireEvent.click(screen.getByRole('button', { name: 'Change Milk' }))
    // Full catalog is listed before typing: pick Milk directly
    fireEvent.click(await screen.findByRole('button', { name: 'Milk' }))

    expect(screen.queryByText('Check')).not.toBeInTheDocument()
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    const [sent] = (confirms[0] as { items: Record<string, unknown>[] }).items
    expect(sent).toEqual({
      index: 0, line_id: 'line-0', product_id: 'p-milk',
      quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3),
    })
    expect(sent.untouched_suggestion).toBeUndefined()
  })

  it('detaching an uncertain match via "Not this: new product" sends name and category', async () => {
    const confirms = mockApi(
      receipt({}, [
        item(0, {
          generic_name: 'Karelian stew',
          suggested_category: 'meat',
          match_source: 'none',
          suggestion: { product_id: 'p-pie', product_name: 'Karelian pie', reason: 'selected' },
        }),
      ])
    )
    renderPage()

    await screen.findByText('→ Karelian pie')
    openRow(rows()[0])
    fireEvent.click(screen.getByRole('button', { name: 'Not this: new product' }))
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    const [sent] = (confirms[0] as { items: Record<string, unknown>[] }).items
    expect(sent).toEqual({
      index: 0, line_id: 'line-0', name: 'Karelian stew', category: 'meat',
      quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3),
    })
  })

  it('falls back to printed name when generic_name is null (rejected selection)', async () => {
    const confirms = mockApi(
      receipt({}, [
        item(0, {
          name: 'KARJALANPAISTI 400G',
          generic_name: null,
          suggested_category: 'meat',
        }),
      ])
    )
    renderPage()

    await screen.findByText('New: KARJALANPAISTI 400G')
    fireEvent.click(addButton())

    await waitFor(() => expect(confirms).toHaveLength(1))
    const [sent] = (confirms[0] as { items: Record<string, unknown>[] }).items
    expect(sent).toEqual({
      index: 0, line_id: 'line-0', name: 'KARJALANPAISTI 400G', category: 'meat',
      quantity: 1, unit: 'pcs', purchase_date: isoDaysAgo(3),
    })
  })

  it('reads the uncertain badge and reason in Finnish', async () => {
    window.localStorage.setItem('kyokki.language', 'fi')
    mockApi(receipt({}, mixedItems()))
    renderPage()

    expect(await screen.findByText('→ Karelian pie')).toBeInTheDocument()
    expect(screen.getAllByText('Tarkista')).toHaveLength(2)
    expect(screen.getByText('mallin valitsema')).toBeInTheDocument()
    window.localStorage.clear()
  })
})

/** A wait whose start is two hours off, whatever the clock says when the test runs. */
const gpuWait = (overrides: Partial<GpuWait> = {}): GpuWait => ({
  state: 'waiting',
  since: new Date(Date.now() - 60_000).toISOString(),
  predicted_start: new Date(Date.now() + 2 * 3_600_000).toISOString(),
  ...overrides,
})

describe('ReceiptReviewPage: waiting for the GPU (GQ2)', () => {
  const queued = (gpu_wait: GpuWait | null) =>
    receipt({ processing_status: 'queued', extraction_method: null, gpu_wait }, [])

  it('shows the wait, and stops showing it, without a reload', async () => {
    let current = queued(null)
    server.use(
      http.get(`${API_URL}/categories`, () => HttpResponse.json(CATEGORIES)),
      http.get(`${API_URL}/receipts/r1`, () => HttpResponse.json(current))
    )
    renderPage()
    // Nothing waits: the page says what it always said
    expect(await screen.findByText(/still reading this receipt/i)).toBeInTheDocument()
    expect(screen.queryByText(/GPU/)).not.toBeInTheDocument()

    current = queued(gpuWait())
    expect(await screen.findByText('Waiting for the GPU')).toBeInTheDocument()
    expect(screen.getByText(/^Reading should start .*at about \d\d:\d\d\.$/)).toBeInTheDocument()
    // "It usually takes about a minute" would contradict the line above it
    expect(screen.queryByText(/still reading this receipt/i)).not.toBeInTheDocument()

    current = { ...queued(null), processing_status: 'processing' }
    expect(await screen.findByText(/still reading this receipt/i)).toBeInTheDocument()
    expect(screen.queryByText(/GPU/)).not.toBeInTheDocument()
  })

  it('explains a refusal', async () => {
    mockApi(queued(gpuWait({ state: 'refused', predicted_start: null })))
    renderPage()

    expect(await screen.findByText(/^Reading has stopped: the GPU queue refused/)).toBeInTheDocument()
    expect(screen.getByText('Waiting to be read')).toBeInTheDocument()
  })
})

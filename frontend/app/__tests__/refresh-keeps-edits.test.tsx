/**
 * A background refresh never takes what the cook has typed (LU1). The lists now poll on every
 * screen and a resync refetches everything, so each place that holds an edit is driven through a
 * refetch that returns something new, with the edit half made.
 */

import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import { ToastProvider } from '@/components/ui/Toast'
import { item } from '@/components/fridge/__fixtures__/stock'
import ReceiptReviewPage from '../receipt/[id]/page'
import Home from '../page'
import Shopping from '../shopping/page'
import type { ExtractedItem, Receipt } from '@/types/receipt'

jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn(), back: jest.fn() }) }))

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function renderScreen(page: React.ReactElement) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={client}>
      <ToastProvider>{page}</ToastProvider>
    </QueryClientProvider>
  )
  /** What a poll of every list, or a resync, does. */
  return () => act(() => client.invalidateQueries())
}

const line = (index: number, overrides: Partial<ExtractedItem> = {}): ExtractedItem => ({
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
})

const receipt = (items: ExtractedItem[]): Receipt => ({
  id: 'r1',
  store_chain: 's-group',
  purchase_date: '2026-09-24',
  image_path: 'data/receipts/r1.pdf',
  batch_id: null,
  ocr_raw_text: null,
  ocr_structured: null,
  processing_status: 'completed',
  error: null,
  queued_at: '2026-09-24T10:00:00Z',
  processing_started_at: '2026-09-24T10:00:03Z',
  items_extracted: items.length,
  items_matched: 0,
  extraction_method: 'text',
  fallback_reason: null,
  items,
  created_at: '2026-09-24T10:00:00Z',
})

it('receipt review keeps an edited line when the receipt is read again', async () => {
  let current = receipt([line(0), line(1)])
  server.use(
    http.get(`${API_URL}/receipts/r1`, () => HttpResponse.json(current)),
    http.get(`${API_URL}/products`, () => HttpResponse.json([])),
    http.get(`${API_URL}/categories`, () =>
      HttpResponse.json([
        { id: 'dairy', display_name: 'Dairy', icon: '🥛', default_shelf_life_days: 7, sort_order: 1, default_storage: 'refrigerator' },
      ])
    )
  )
  const refresh = renderScreen(<ReceiptReviewPage params={{ id: 'r1' }} />)
  await screen.findByText('PRINTED 0')
  fireEvent.click(
    within(screen.getAllByRole('listitem')[0]).getByRole('button', { expanded: false })
  )
  fireEvent.change(screen.getByLabelText('Product name'), { target: { value: 'My own name' } })

  current = receipt([line(0), line(1, { generic_name: 'Changed elsewhere' })])
  await refresh()

  // The other line shows the new answer, so the refetch did land; the edited one keeps the edit
  expect(await screen.findByText(/Changed elsewhere/)).toBeInTheDocument()
  expect(screen.getByLabelText('Product name')).toHaveValue('My own name')
})

it('an item sheet keeps a date being changed when the stock is read again', async () => {
  let stock = [item({ id: 'a', product_name: 'Yoghurt' })]
  server.use(
    http.get(`${API_URL}/inventory`, () => HttpResponse.json(stock)),
    http.get(`${API_URL}/inventory/undo`, () => HttpResponse.json(null)),
    http.get(`${API_URL}/receipts`, () => HttpResponse.json([]))
  )
  const refresh = renderScreen(<Home />)
  await screen.findByRole('region', { name: 'Dairy' })
  // Whichever tier today puts it in, the sheet opens from the strip
  const more = screen.queryByRole('button', { name: 'More for Yoghurt' })
  if (!more) {
    stock = [item({ id: 'a', product_name: 'Yoghurt', expiry_date: '2020-01-01' })]
    await refresh()
  }
  fireEvent.click(await screen.findByRole('button', { name: 'More for Yoghurt' }))
  fireEvent.click(screen.getByRole('button', { name: /^Edit/ }))
  fireEvent.change(screen.getByLabelText('Expiry'), { target: { value: '2031-10-15' } })

  stock = [...stock, item({ id: 'b', product_name: 'Cream', expiry_date: '2020-01-01' })]
  await refresh()

  expect(await screen.findByRole('button', { name: 'Cream, going stale' })).toBeInTheDocument()
  expect(screen.getByLabelText('Expiry')).toHaveValue('2031-10-15')
})

it('the shopping add row keeps its text when the list is read again', async () => {
  const row = (id: string, name: string) => ({
    id,
    name,
    product_master_id: null,
    quantity: 1,
    unit: 'pcs',
    priority: 'normal',
    source: 'manual',
    is_purchased: false,
    purchased_at: null,
    created_at: '2026-09-24T10:00:00Z',
  })
  let list = [row('1', 'Bread')]
  server.use(http.get(`${API_URL}/shopping/`, () => HttpResponse.json(list)))
  const refresh = renderScreen(<Shopping />)
  await screen.findByText('Bread')
  const [name] = screen.getAllByRole('textbox')
  fireEvent.change(name, { target: { value: 'Half typed' } })

  list = [...list, row('2', 'Added elsewhere')]
  await refresh()

  await waitFor(() => expect(screen.getByText('Added elsewhere')).toBeInTheDocument())
  expect(name).toHaveValue('Half typed')
})

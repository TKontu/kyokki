import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import { ToastProvider } from '@/components/ui/Toast'
import { AddBoughtToStockSheet } from '../AddBoughtToStockSheet'
import { addDaysISO } from '@/lib/dates'
import type { Category } from '@/types/category'
import type { ProductMaster } from '@/types/product'
import type { ShoppingListItem } from '@/types/shopping'

const CATEGORIES: Category[] = [
  {
    id: 'dairy',
    display_name: 'Dairy',
    icon: null,
    default_shelf_life_days: 7,
    frozen_shelf_life_days: 60,
    sort_order: 1,
    default_storage: 'refrigerator',
    shelf_life_min_days: 1,
    shelf_life_max_days: 365,
  },
  {
    id: 'produce',
    display_name: 'Fresh Produce',
    icon: null,
    default_shelf_life_days: 6,
    frozen_shelf_life_days: 240,
    sort_order: 2,
    default_storage: 'refrigerator',
    shelf_life_min_days: 1,
    shelf_life_max_days: 365,
  },
]

const MILK_PRODUCT: ProductMaster = {
  id: 'prod-milk',
  canonical_name: 'Oat Milk',
  category: 'dairy',
  storage_type: 'refrigerator',
  default_shelf_life_days: 7,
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

const LINKED_SHOPPING_ITEM: ShoppingListItem = {
  id: 'i-milk',
  product_master_id: 'prod-milk',
  name: 'Oat Milk',
  quantity: 10,
  unit: 'dl',
  priority: 'normal',
  source: 'manual',
  is_purchased: true,
  added_at: '2026-10-01T08:00:00Z',
  purchased_at: '2026-10-01T09:00:00Z',
}

const FREETEXT_SHOPPING_ITEM: ShoppingListItem = {
  id: 'i-basil',
  product_master_id: null,
  name: 'Fresh Basil',
  quantity: 1,
  unit: 'pcs',
  priority: 'normal',
  source: 'manual',
  is_purchased: true,
  added_at: '2026-10-01T08:00:00Z',
  purchased_at: '2026-10-01T09:00:00Z',
}

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => {
  server.resetHandlers()
  window.localStorage.clear()
})
afterAll(() => server.close())

function renderSheet(
  item: ShoppingListItem | null,
  callbacks: { onClose?: jest.Mock; onAdded?: jest.Mock } = {}
) {
  const onClose = callbacks.onClose ?? jest.fn()
  const onAdded = callbacks.onAdded ?? jest.fn()
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <AddBoughtToStockSheet item={item} onClose={onClose} onAdded={onAdded} />
      </ToastProvider>
    </QueryClientProvider>
  )
  return { onClose, onAdded }
}

describe('AddBoughtToStockSheet (SH1)', () => {
  it('renders nothing when item is null', () => {
    renderSheet(null)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('pre-selects the linked product, previews SL1 freezer expiry, and posts quickAdd', async () => {
    const quickAdds: unknown[] = []
    server.use(
      http.get(`${API_URL}/categories`, () => HttpResponse.json(CATEGORIES)),
      http.get(`${API_URL}/products/prod-milk`, () => HttpResponse.json(MILK_PRODUCT)),
      http.post(`${API_URL}/inventory/quick-add`, async ({ request }) => {
        const body = await request.json()
        quickAdds.push(body)
        return HttpResponse.json({
          id: 'inv-1',
          product_name: 'Oat Milk',
        })
      })
    )

    const { onClose, onAdded } = renderSheet(LINKED_SHOPPING_ITEM)

    expect(await screen.findByRole('dialog', { name: 'Oat Milk' })).toBeInTheDocument()
    expect(screen.getByLabelText('Expiry')).toHaveValue(addDaysISO(7))

    fireEvent.click(screen.getByRole('radio', { name: 'Freezer' }))
    expect(screen.getByLabelText('Expiry')).toHaveValue(addDaysISO(60))

    fireEvent.click(screen.getByRole('button', { name: /^add$/i }))

    await waitFor(() =>
      expect(quickAdds).toEqual([
        {
          product_id: 'prod-milk',
          quantity: 10,
          unit: 'dl',
          location: 'freezer',
        },
      ])
    )
    expect(await screen.findByText('Added · Oat Milk')).toBeInTheDocument()
    expect(onAdded).toHaveBeenCalledWith(LINKED_SHOPPING_ITEM)
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('pre-fills search for a free-text item and adds it as a new product', async () => {
    const quickAdds: unknown[] = []
    server.use(
      http.get(`${API_URL}/categories`, () => HttpResponse.json(CATEGORIES)),
      http.get(`${API_URL}/products`, () => HttpResponse.json([])),
      http.post(`${API_URL}/inventory/quick-add`, async ({ request }) => {
        const body = await request.json()
        quickAdds.push(body)
        return HttpResponse.json({
          id: 'inv-2',
          product_name: 'Fresh Basil',
        })
      })
    )

    const { onClose, onAdded } = renderSheet(FREETEXT_SHOPPING_ITEM)

    expect(await screen.findByRole('dialog', { name: 'Add to stock' })).toBeInTheDocument()
    expect(document.getElementById('quick-add-search')).toHaveValue('Fresh Basil')

    fireEvent.click(await screen.findByRole('button', { name: 'Create new: Fresh Basil' }))
    fireEvent.click(await screen.findByRole('radio', { name: 'Fresh Produce' }))
    fireEvent.click(screen.getByRole('button', { name: /^add$/i }))

    await waitFor(() =>
      expect(quickAdds).toEqual([
        {
          name: 'Fresh Basil',
          category: 'produce',
          quantity: 1,
        },
      ])
    )
    expect(await screen.findByText('Added · Fresh Basil')).toBeInTheDocument()
    expect(onAdded).toHaveBeenCalledWith(FREETEXT_SHOPPING_ITEM)
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('keeps the sheet open and shows an error toast when quickAdd fails', async () => {
    server.use(
      http.get(`${API_URL}/categories`, () => HttpResponse.json(CATEGORIES)),
      http.get(`${API_URL}/products/prod-milk`, () => HttpResponse.json(MILK_PRODUCT)),
      http.post(`${API_URL}/inventory/quick-add`, () =>
        HttpResponse.json({ detail: 'Server error' }, { status: 500 })
      )
    )

    const { onClose, onAdded } = renderSheet(LINKED_SHOPPING_ITEM)

    await screen.findByRole('dialog', { name: 'Oat Milk' })
    fireEvent.click(screen.getByRole('button', { name: /^add$/i }))

    expect(await screen.findByText('Could not add Oat Milk')).toBeInTheDocument()
    expect(screen.getByRole('dialog', { name: 'Oat Milk' })).toBeInTheDocument()
    expect(onClose).not.toHaveBeenCalled()
    expect(onAdded).not.toHaveBeenCalled()
  })

  it('falls back to pre-filled search if fetching the linked product fails', async () => {
    server.use(
      http.get(`${API_URL}/categories`, () => HttpResponse.json(CATEGORIES)),
      http.get(`${API_URL}/products/prod-milk`, () =>
        HttpResponse.json({ detail: 'Not found' }, { status: 404 })
      ),
      http.get(`${API_URL}/products`, () => HttpResponse.json([]))
    )

    renderSheet(LINKED_SHOPPING_ITEM)

    expect(await screen.findByRole('dialog', { name: 'Add to stock' })).toBeInTheDocument()
    await waitFor(() => expect(document.getElementById('quick-add-search')).toHaveValue('Oat Milk'))
  })
})

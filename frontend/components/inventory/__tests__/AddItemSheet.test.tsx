/**
 * AddItemSheet: the date shown follows the location with the server's rule (SL1) - an item
 * added straight to the freezer counts the frozen figure - until the cook changes it.
 */

import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import { AddItemSheet, type AddItemSheetProps } from '../AddItemSheet'
import { addDaysISO } from '@/lib/dates'
import type { Category } from '@/types/category'
import type { ProductMaster } from '@/types/product'

function category(overrides: Partial<Category> & Pick<Category, 'id' | 'display_name'>): Category {
  return {
    icon: null,
    default_shelf_life_days: 10,
    frozen_shelf_life_days: null,
    sort_order: 10,
    default_storage: 'refrigerator',
    shelf_life_min_days: 1,
    shelf_life_max_days: 800,
    ...overrides,
  }
}

const CATEGORIES: Category[] = [
  category({ id: 'produce', display_name: 'Fresh Produce', frozen_shelf_life_days: 240 }),
  category({
    id: 'frozen',
    display_name: 'Frozen Foods',
    default_shelf_life_days: 90,
    frozen_shelf_life_days: 365,
    default_storage: 'freezer',
  }),
  category({
    id: 'beverages',
    display_name: 'Beverages',
    default_shelf_life_days: 180,
    default_storage: 'pantry',
  }),
]

const SPINACH: ProductMaster = {
  id: 'prod-spinach',
  canonical_name: 'Spinach',
  category: 'produce',
  storage_type: 'refrigerator',
  default_shelf_life_days: 6,
  opened_shelf_life_days: null,
  frozen_shelf_life_days: null,
  avg_piece_grams: null,
  pack_grams: null,
  shelf_life_source: 'category',
  unit_type: 'count',
  default_unit: 'pcs',
  default_quantity: 1,
  min_stock_quantity: null,
  reorder_quantity: null,
  off_product_id: null,
  off_data: null,
  created_at: '2026-09-01T10:00:00Z',
  updated_at: '2026-09-01T10:00:00Z',
}

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())
beforeEach(() => window.localStorage.clear())

function renderSheet(
  products: ProductMaster[],
  props: Partial<AddItemSheetProps> = {}
): jest.Mock {
  server.use(
    http.get(`${API_URL}/categories`, () => HttpResponse.json(CATEGORIES)),
    http.get(`${API_URL}/products`, () => HttpResponse.json(products))
  )
  const onAdd = jest.fn()
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <AddItemSheet title="Add" onClose={jest.fn()} onAdd={onAdd} {...props} />
    </QueryClientProvider>
  )
  return onAdd
}

/** Open the second step on an existing product. */
async function pick(product: Partial<ProductMaster> = {}, props?: Partial<AddItemSheetProps>) {
  const onAdd = renderSheet([{ ...SPINACH, ...product }], props)
  fireEvent.click(await screen.findByRole('button', { name: 'Spinach' }))
  return onAdd
}

/** Open the second step on a new product, with the categories loaded. */
async function nameNew(props?: Partial<AddItemSheetProps>) {
  const onAdd = renderSheet([], props)
  fireEvent.change(document.getElementById('quick-add-search') as HTMLInputElement, {
    target: { value: 'Kale' },
  })
  fireEvent.click(await screen.findByRole('button', { name: 'Create new: Kale' }))
  await screen.findByRole('radio', { name: 'Fresh Produce' })
  return onAdd
}

const choose = (name: string) => fireEvent.click(screen.getByRole('radio', { name }))
const expiry = () => screen.getByLabelText('Expiry')
const add = () => fireEvent.click(screen.getByRole('button', { name: /^add$/i }))

describe('AddItemSheet expiry (SL1)', () => {
  describe('an existing product', () => {
    it('shows the frozen date in the freezer and the usual one outside it', async () => {
      await pick({ frozen_shelf_life_days: 30 })
      expect(expiry()).toHaveValue(addDaysISO(6))

      choose('Freezer')
      expect(expiry()).toHaveValue(addDaysISO(30))

      choose('Pantry')
      expect(expiry()).toHaveValue(addDaysISO(6))

      choose('Freezer')
      choose('Fridge')
      expect(expiry()).toHaveValue(addDaysISO(6))
    })

    it('falls back to its category when it has no frozen figure', async () => {
      await pick()
      choose('Freezer')
      await waitFor(() => expect(expiry()).toHaveValue(addDaysISO(240)))
    })

    it('keeps the usual date when there is no frozen figure anywhere', async () => {
      await pick({ category: 'beverages', default_shelf_life_days: 100 })
      choose('Freezer')
      expect(expiry()).toHaveValue(addDaysISO(100))
    })

    it('keeps the usual date for a product that lives in the freezer', async () => {
      await pick({
        category: 'frozen',
        storage_type: 'freezer',
        default_shelf_life_days: 300,
        frozen_shelf_life_days: 30,
      })
      expect(screen.getByRole('radio', { name: 'Freezer' })).toBeChecked()
      expect(expiry()).toHaveValue(addDaysISO(300))

      choose('Fridge')
      choose('Freezer')
      expect(expiry()).toHaveValue(addDaysISO(300))
    })

    it('counts from the purchase date on a receipt', async () => {
      await pick({}, { expiryFrom: '2026-01-02' })
      expect(expiry()).toHaveValue('2026-01-08')
      choose('Freezer')
      expect(expiry()).toHaveValue('2026-08-30') // 240 days after 2 January
    })

    it('sends the location but no date when the date only followed it', async () => {
      const onAdd = await pick()
      choose('Freezer')
      add()
      expect(onAdd).toHaveBeenCalledWith({
        kind: 'existing',
        product: SPINACH,
        location: 'freezer',
        locationChosen: true,
        expiryDate: undefined,
      })
    })

    it('keeps a date the cook changed, and sends it', async () => {
      const onAdd = await pick()
      fireEvent.change(expiry(), { target: { value: '2031-05-05' } })
      choose('Freezer')
      expect(expiry()).toHaveValue('2031-05-05')
      choose('Fridge')
      expect(expiry()).toHaveValue('2031-05-05')

      add()
      expect(onAdd).toHaveBeenCalledWith(expect.objectContaining({ expiryDate: '2031-05-05' }))
    })

    it('forgets a changed date when another product is picked', async () => {
      await pick()
      fireEvent.change(expiry(), { target: { value: '2031-05-05' } })
      fireEvent.click(screen.getByRole('button', { name: 'Back' }))
      fireEvent.click(await screen.findByRole('button', { name: 'Spinach' }))
      expect(expiry()).toHaveValue(addDaysISO(6))
    })
  })

  describe('a new product', () => {
    it('follows the location with the category figures', async () => {
      const onAdd = await nameNew()
      expect(expiry()).toHaveValue('')

      choose('Fresh Produce')
      expect(expiry()).toHaveValue(addDaysISO(10))
      choose('Freezer')
      await waitFor(() => expect(expiry()).toHaveValue(addDaysISO(240)))
      choose('Fridge')
      expect(expiry()).toHaveValue(addDaysISO(10))

      choose('Freezer')
      add()
      expect(onAdd).toHaveBeenCalledWith({
        kind: 'new',
        name: 'Kale',
        category: 'produce',
        location: 'freezer',
        locationChosen: true,
        expiryDate: undefined,
      })
    })

    it('does so when the freezer was chosen before the category', async () => {
      await nameNew()
      choose('Freezer')
      expect(expiry()).toHaveValue('')
      choose('Fresh Produce')
      expect(expiry()).toHaveValue(addDaysISO(240))
    })

    it('keeps the usual date for a category that lives in the freezer', async () => {
      await nameNew()
      choose('Frozen Foods')
      expect(screen.getByRole('radio', { name: 'Freezer' })).toBeChecked()
      expect(expiry()).toHaveValue(addDaysISO(90))
    })
  })

  describe('prefill props (SH1)', () => {
    it('pre-fills the search input with initialTerm', async () => {
      renderSheet([SPINACH], { initialTerm: 'Spinach' })

      const input = document.getElementById('quick-add-search') as HTMLInputElement
      expect(input).toHaveValue('Spinach')
      expect(await screen.findByRole('button', { name: 'Spinach' })).toBeInTheDocument()
    })

    it('opens directly on confirmation when initialProduct is given, with Back to search', async () => {
      const onAdd = renderSheet([SPINACH], {
        initialProduct: SPINACH,
        initialTerm: 'Spinach',
      })

      expect(screen.getByRole('dialog', { name: 'Spinach' })).toBeInTheDocument()
      expect(screen.getByRole('radio', { name: 'Fridge' })).toBeChecked()
      expect(expiry()).toHaveValue(addDaysISO(6))

      choose('Freezer')
      await waitFor(() => expect(expiry()).toHaveValue(addDaysISO(240)))

      add()
      expect(onAdd).toHaveBeenCalledWith({
        kind: 'existing',
        product: SPINACH,
        location: 'freezer',
        locationChosen: true,
        expiryDate: undefined,
      })

      fireEvent.click(screen.getByRole('button', { name: 'Back' }))
      expect(document.getElementById('quick-add-search')).toHaveValue('Spinach')
    })
  })
})

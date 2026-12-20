/**
 * What a cook reads when something is refused or fails (FI2), at every place the app says so.
 *
 * Each site below does its one action against an API that answers with an error. In Finnish a
 * known code reads as its Finnish text, and everything else - a refusal without a code, a
 * server failure, no network - as the site's own Finnish fallback, never as the server's
 * English. In English the server's 4xx message still shows, as it always has.
 */

import React from 'react'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse, type HttpResponseResolver } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import { ToastProvider } from '@/components/ui/Toast'
import { ClearExpiredSheet } from '@/components/inventory/ClearExpiredSheet'
import { ConsumptionSheet } from '@/components/inventory/ConsumptionSheet'
import { FridgeView } from '@/components/inventory/FridgeView'
import { ItemEditSheet } from '@/components/inventory/ItemEditSheet'
import { QuickAddSheet } from '@/components/inventory/QuickAddSheet'
import { UndoButton } from '@/components/inventory/UndoButton'
import ProductEditSheet from '@/components/products/ProductEditSheet'
import { SplitSheet } from '@/components/products/SplitSheet'
import { ReceiptItemRow } from '@/components/receipts/ReceiptItemRow'
import { GenerateSheet } from '@/components/shopping/GenerateSheet'
import { fi } from '@/lib/i18n/fi'
import { LANGUAGE_KEY } from '@/lib/language'
import AreaPage from '../area/[id]/page'
import Gone from '../gone/page'
import ProductsPage from '../products/page'
import ReceiptPage from '../receipt/[id]/page'
import ScanPage from '../scan/page'
import Shopping from '../shopping/page'
import type { Category } from '@/types/category'
import type { InventoryItem } from '@/types/inventory'
import type { ProductMaster } from '@/types/product'
import type { ExtractedItem, Receipt } from '@/types/receipt'

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn(), back: jest.fn(), replace: jest.fn() }),
  usePathname: () => '/products',
  useSearchParams: () => new URLSearchParams(),
}))

const CODE_HEADER = 'X-Kyokki-Error-Code'
/** The server's own words: English, and never to be read on a Finnish screen. */
const SERVER_TEXT = 'Server words in English'

const CATEGORIES: Category[] = [
  {
    id: 'dairy',
    display_name: 'Dairy & Eggs',
    icon: '🥛',
    default_shelf_life_days: 7,
    frozen_shelf_life_days: null,
    sort_order: 1,
    default_storage: 'refrigerator',
    shelf_life_min_days: 1,
    shelf_life_max_days: 30,
  },
]

const ITEM: InventoryItem = {
  id: 'i-milk',
  product_master_id: 'p-milk',
  product_name: 'Oat Milk',
  product_display_names: { fi: 'Kaurajuoma' },
  category: 'dairy',
  category_name: 'Dairy & Eggs',
  category_icon: null,
  receipt_id: null,
  initial_quantity: 10,
  current_quantity: 10,
  unit: 'dl',
  status: 'sealed',
  purchase_date: '2026-09-10',
  expiry_date: '2026-09-30',
  expiry_source: 'calculated',
  opened_date: null,
  batch_number: null,
  location: 'main_fridge',
  notes: null,
  created_at: '2026-09-10T10:00:00Z',
  consumed_at: null,
  opened_shelf_life_days: null,
  avg_piece_grams: null,
}

const PRODUCT: ProductMaster = {
  id: 'p-milk',
  canonical_name: 'Oat Milk',
  display_names: { fi: 'Kaurajuoma' },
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
  generation_enabled: true,
  created_at: '2026-09-01T00:00:00Z',
  updated_at: '2026-09-01T00:00:00Z',
}

const LINE: ExtractedItem = {
  index: 0,
  line_id: 'line-0',
  name: 'KAURAJUOMA 1L',
  generic_name: 'Oat Milk',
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
}

const RECEIPT: Receipt = {
  id: 'r1',
  store_chain: 's-group',
  purchase_date: '2026-09-10',
  image_path: 'data/receipts/r1.pdf',
  batch_id: null,
  ocr_raw_text: null,
  ocr_structured: null,
  processing_status: 'completed',
  error: null,
  queued_at: '2026-09-16T10:00:00Z',
  processing_started_at: '2026-09-16T10:00:03Z',
  items_extracted: 1,
  items_matched: 0,
  extraction_method: 'text',
  fallback_reason: null,
  items: [LINE],
  created_at: '2026-09-16T10:00:00Z',
}

const SHOPPING_ROW = {
  id: 's-1',
  product_master_id: 'p-milk',
  name: 'Oat Milk',
  product_display_names: { fi: 'Kaurajuoma' },
  quantity: 1,
  unit: 'pcs',
  priority: 'normal',
  source: 'manual',
  is_purchased: false,
  added_at: '2026-10-01T10:00:00Z',
  purchased_at: null,
}

type Method = 'get' | 'post' | 'patch' | 'delete' | 'put'

interface Site {
  name: string
  /** The request that fails. */
  request: [Method, string]
  view: () => React.ReactElement
  /** What the cook does; `null` where opening the screen is enough. */
  act: ((word: (en: string, fi: string) => string) => unknown) | null
  /** What else the screen needs to be there first. */
  given?: Parameters<typeof server.use>
  /** The coded refusals this request can answer with: code, status. */
  codes: Array<[keyof typeof fi.errors, number]>
  fallback: string
}

const button = async (name: string | RegExp) =>
  fireEvent.click(await screen.findByRole('button', { name }))

const editSheet = (
  <ItemEditSheet item={ITEM} open onClose={() => undefined} />
)
const productSheet = (over: Partial<ProductMaster> = {}) => (
  <ProductEditSheet product={{ ...PRODUCT, ...over }} onClose={() => undefined} />
)
const receiptIs = (over: Partial<Receipt>) =>
  http.get(`${API_URL}/receipts/r1`, () => HttpResponse.json({ ...RECEIPT, ...over }))
const proposed = http.get(`${API_URL}/products`, () =>
  HttpResponse.json([{ ...PRODUCT, emoji: '🥛', emoji_match: 'proposed' }])
)

const SITES: Site[] = [
  {
    name: 'a tile tap (useStockActions)',
    request: ['post', '/inventory/i-milk/consume'],
    view: () => <AreaPage params={{ id: 'dairy' }} />,
    act: (word) => button(word('Oat Milk, going stale', 'Kaurajuoma, vanhenemassa')),
    codes: [
      ['not_found', 404],
      ['item_discarded', 409],
      ['insufficient_stock', 400],
    ],
    fallback: 'Kohteen Kaurajuoma päivitys epäonnistui',
  },
  {
    name: 'bringing a grey tile back (useStockActions)',
    request: ['patch', '/inventory/i-milk'],
    view: () => <AreaPage params={{ id: 'dairy' }} />,
    act: (word) => button(word('Oat Milk, used up', 'Kaurajuoma, käytetty loppuun')),
    given: [
      http.get(`${API_URL}/inventory`, () =>
        HttpResponse.json([
          { ...ITEM, current_quantity: 0, status: 'empty', consumed_at: '2026-09-29T10:00:00Z' },
        ])
      ),
    ],
    codes: [
      ['not_found', 404],
      ['item_discarded', 409],
    ],
    fallback: 'Kohteen Kaurajuoma palautus epäonnistui',
  },
  {
    name: 'Used up (ConsumptionSheet)',
    request: ['post', '/inventory/i-milk/consume'],
    view: () => <ConsumptionSheet item={ITEM} open onClose={() => undefined} />,
    act: (word) => button(word('Used up', 'Käytetty loppuun')),
    codes: [
      ['not_found', 404],
      ['item_discarded', 409],
      ['insufficient_stock', 400],
    ],
    fallback: 'Kohteen Kaurajuoma päivitys epäonnistui',
  },
  {
    name: 'saving an item (ItemEditSheet)',
    request: ['patch', '/inventory/i-milk'],
    view: () => editSheet,
    act: async (word) => {
      fireEvent.change(await screen.findByLabelText(word('Expiry', 'Viimeinen käyttöpäivä')), {
        target: { value: '2026-10-15' },
      })
      await button(word('Save', 'Tallenna'))
    },
    codes: [
      ['not_found', 404],
      ['item_discarded', 409],
    ],
    fallback: 'Kohteen Kaurajuoma tallennus epäonnistui',
  },
  {
    name: 'deleting an item (ItemEditSheet)',
    request: ['delete', '/inventory/i-milk'],
    view: () => editSheet,
    act: async (word) => {
      await button(word('Delete', 'Poista'))
      await button(word('Yes, delete', 'Kyllä, poista'))
    },
    codes: [['not_found', 404]],
    fallback: 'Kohteen Kaurajuoma poisto epäonnistui',
  },
  {
    name: 'clearing a shelf (ClearExpiredSheet)',
    request: ['post', '/inventory/discard'],
    view: () => <ClearExpiredSheet items={[ITEM]} open onClose={() => undefined} />,
    act: (word) => button(word('Yes, throw away', 'Kyllä, heitä pois')),
    codes: [],
    fallback: 'Ei voitu poistaa 1 tuotetta',
  },
  {
    name: 'the header Undo (UndoButton)',
    request: ['post', '/inventory/undo'],
    view: () => <UndoButton />,
    act: (word) => button(new RegExp(word('^Undo .*Apples', '^Kumoa .*Apples'))),
    given: [
      http.get(`${API_URL}/inventory/undo`, () =>
        HttpResponse.json({
          batch_id: 'b1',
          logged_at: '2026-09-22T08:00:00+00:00',
          steps: [
            {
              inventory_item_id: 'i1',
              product_name: 'Apples',
              unit: 'pcs',
              action: 'use_full',
              quantity_consumed: 1,
              direction: null,
            },
          ],
        })
      ),
    ],
    codes: [['undo_stale', 409]],
    fallback: 'Kumoaminen epäonnistui',
  },
  {
    name: 'quick add (QuickAddSheet)',
    request: ['post', '/inventory/quick-add'],
    view: () => <QuickAddSheet open onClose={() => undefined} />,
    act: async (word) => {
      fireEvent.change(await screen.findByLabelText(word('Product', 'Tuote')), {
        target: { value: 'oat' },
      })
      await button(word('Oat Milk', 'Kaurajuoma'))
      await button(word('Add', 'Lisää'))
    },
    codes: [
      ['product_not_found', 400],
      ['category_required', 400],
    ],
    fallback: 'Kohteen Kaurajuoma lisäys epäonnistui',
  },
  {
    name: 'the fridge not loading (FridgeView)',
    request: ['get', '/inventory'],
    view: () => <FridgeView />,
    act: null,
    codes: [['auth', 401]],
    fallback: 'Varaston lataus epäonnistui.',
  },
  {
    name: 'an area not loading (AreaPage)',
    request: ['get', '/inventory'],
    view: () => <AreaPage params={{ id: 'dairy' }} />,
    act: null,
    codes: [['auth', 401]],
    fallback: 'Varaston lataus epäonnistui.',
  },
  {
    name: 'putting something back (Gone)',
    request: ['patch', '/inventory/i-milk'],
    view: () => <Gone />,
    act: (word) => button(word('Put Oat Milk back', 'Palauta Kaurajuoma')),
    codes: [['not_found', 404]],
    fallback: 'Kohteen Kaurajuoma palautus epäonnistui',
  },
  {
    name: 'ticking off a shopping row',
    request: ['post', '/shopping/s-1/purchase'],
    view: () => <Shopping />,
    act: async (word) => {
      fireEvent.click(
        await screen.findByLabelText(
          word('Mark Oat Milk bought', 'Merkitse Kaurajuoma ostetuksi')
        )
      )
    },
    codes: [['not_found', 404]],
    fallback: 'Kohteen Kaurajuoma päivitys epäonnistui',
  },
  {
    name: 'removing a shopping row',
    request: ['delete', '/shopping/s-1'],
    view: () => <Shopping />,
    act: (word) => button(word('Remove Oat Milk', 'Poista Kaurajuoma')),
    codes: [['not_found', 404]],
    fallback: 'Kohteen Kaurajuoma poisto epäonnistui',
  },
  {
    name: 'adding a shopping row',
    request: ['post', '/shopping/'],
    view: () => <Shopping />,
    act: async (word) => {
      fireEvent.change(await screen.findByLabelText(word('Item name', 'Tuotteen nimi')), {
        target: { value: 'Ruisleipä' },
      })
      await button(word('Add', 'Lisää'))
    },
    codes: [['not_found', 404]],
    fallback: 'Kohteen Ruisleipä lisäys epäonnistui',
  },
  {
    name: 'clearing what was bought',
    request: ['delete', '/shopping/purchased/all'],
    view: () => <Shopping />,
    act: (word) => button(word('Clear bought', 'Tyhjennä ostetut')),
    given: [
      http.get(`${API_URL}/shopping/`, () =>
        HttpResponse.json([{ ...SHOPPING_ROW, is_purchased: true }])
      ),
    ],
    codes: [],
    fallback: 'Ostettujen tyhjennys epäonnistui',
  },
  {
    name: 'checking what is short (GenerateSheet)',
    request: ['post', '/shopping/generate'],
    view: () => <GenerateSheet open onClose={() => undefined} />,
    act: null,
    codes: [],
    fallback: 'Varastotilanteen tarkistus epäonnistui',
  },
  {
    name: 'saving a product (ProductEditSheet)',
    request: ['patch', '/products/p-milk'],
    view: () => productSheet(),
    act: async (word) => {
      fireEvent.change(await screen.findByLabelText(word('Keeps for', 'Säilyy')), {
        target: { value: '9' },
      })
      await button(word('Save', 'Tallenna'))
    },
    codes: [
      ['not_found', 404],
      ['already_exists', 409],
      ['name_too_long', 400],
    ],
    fallback: 'Tuotteen tallennus epäonnistui',
  },
  {
    name: 'asking for a new icon (ProductEditSheet)',
    request: ['post', '/products/p-milk/icon'],
    view: () => productSheet(),
    act: (word) => button(word('Regenerate', 'Luo uudelleen')),
    codes: [
      ['not_found', 404],
      ['icon_generation_off', 409],
      ['emoji_already_shown', 409],
    ],
    fallback: 'Uuden kuvan pyyntö epäonnistui',
  },
  {
    name: 'confirming an emoji (ProductEditSheet)',
    request: ['post', '/products/p-milk/emoji/confirm'],
    view: () => productSheet({ emoji: '🥛', emoji_match: 'proposed' }),
    act: (word) => button(word('Confirm', 'Vahvista')),
    codes: [
      ['not_found', 404],
      ['emoji_not_proposed', 409],
    ],
    fallback: 'Emojin vahvistus epäonnistui',
  },
  {
    name: 'confirming an emoji (products page)',
    request: ['post', '/products/p-milk/emoji/confirm'],
    view: () => <ProductsPage />,
    act: (word) => button(word('Confirm', 'Vahvista')),
    given: [proposed],
    codes: [['emoji_not_proposed', 409]],
    fallback: 'Emojin vahvistus epäonnistui',
  },
  {
    name: 'rejecting an emoji (products page)',
    request: ['post', '/products/p-milk/emoji/reject'],
    view: () => <ProductsPage />,
    act: (word) => button(word('Reject', 'Hylkää')),
    given: [proposed],
    codes: [['emoji_not_proposed', 409]],
    fallback: 'Emojin hylkäys epäonnistui',
  },
  {
    name: 'moving items off a product (SplitSheet)',
    request: ['post', '/products/p-milk/split'],
    view: () => (
      <SplitSheet
        productId="p-milk"
        productName="Kaurajuoma"
        productCategory="dairy"
        itemIds={['i-milk']}
        onClose={() => undefined}
      />
    ),
    act: async (word) => {
      await screen.findByRole('option', { name: /🥛/ })
      fireEvent.change(
        await screen.findByLabelText(word('New product name', 'Uuden tuotteen nimi')),
        { target: { value: 'Soijajuoma' } }
      )
      await button(word('Move', 'Siirrä'))
    },
    codes: [['product_not_found', 404]],
    fallback: 'Siirto epäonnistui',
  },
  {
    name: 'uploading a receipt (ScanPage)',
    request: ['post', '/receipts/scan'],
    view: () => <ScanPage />,
    act: async (word) => {
      const input = await screen.findByLabelText(word('Receipt', 'Kuitti'))
      Object.defineProperty(input, 'files', {
        value: [new File(['x'], 'kuitti.pdf', { type: 'application/pdf' })],
        configurable: true,
      })
      fireEvent.change(input)
      await button(word('Upload', 'Lähetä'))
    },
    codes: [
      ['unsupported_file_type', 400],
      ['file_too_large', 413],
      // Without the id of the receipt it collides with, which would be a link instead
      ['receipt_duplicate', 409],
    ],
    fallback: 'Kuitin lähetys epäonnistui. Yritä uudelleen.',
  },
  {
    name: 'confirming a receipt',
    request: ['post', '/receipts/r1/confirm'],
    view: () => <ReceiptPage params={{ id: 'r1' }} />,
    act: (word) => button(word('Add 1 item', 'Lisää 1 tuote')),
    given: [receiptIs({})],
    codes: [
      ['not_found', 404],
      ['receipt_already_confirmed', 409],
      ['receipt_not_reviewable', 409],
      ['receipt_changed', 400],
      ['product_not_found', 400],
      ['category_required', 400],
    ],
    fallback: 'Tuotteiden lisäys epäonnistui',
  },
  {
    name: 'reading a failed receipt again',
    request: ['post', '/receipts/r1/process'],
    view: () => <ReceiptPage params={{ id: 'r1' }} />,
    act: (word) => button(word('Read again', 'Yritä uudelleen')),
    given: [receiptIs({ processing_status: 'failed', items: [] })],
    codes: [
      ['not_found', 404],
      ['receipt_being_read', 409],
      ['receipt_already_read', 409],
      ['receipt_changed', 409],
    ],
    fallback: 'Kuitin jonotus epäonnistui',
  },
  {
    name: 're-analysing a line (ReceiptItemRow)',
    request: ['post', '/receipts/r1/lines/line-0/reanalyse'],
    view: () => (
      <ReceiptItemRow
        item={LINE}
        row={{ index: 0, include: true, name: 'Oat Milk', category: 'dairy', quantity: '1', unit: 'pcs' }}
        categories={CATEGORIES}
        receiptId="r1"
        dirty={false}
        onChange={() => undefined}
        onReanalysed={() => undefined}
      />
    ),
    act: async (word) => {
      fireEvent.click(await screen.findByRole('button', { expanded: false }))
      await button(word('Re-analyse', 'Analysoi uudelleen'))
      await button(word('Ask again', 'Kysy uudelleen'))
    },
    codes: [
      ['not_found', 404],
      ['receipt_changed', 404],
      ['receipt_not_reviewable', 409],
      ['hint_too_long', 400],
      ['model_answer_unusable', 502],
      ['model_unavailable', 503],
      ['model_timeout', 504],
    ],
    fallback: 'Rivin uudelleenanalyysi epäonnistui',
  },
]

const SUMMARY = { discard: { events: 1, totals: {} }, use_full: { events: 0, totals: {} } }

/** Everything a screen asks for on the way in. The failing request goes first, so it wins. */
function api(site: Site, fail: HttpResponseResolver) {
  const [method, path] = site.request
  server.use(
    http[method](`${API_URL}${path}`, fail),
    ...(site.given ?? []),
    http.get(`${API_URL}/categories`, () => HttpResponse.json(CATEGORIES)),
    http.get(`${API_URL}/inventory`, () => HttpResponse.json([ITEM])),
    http.get(`${API_URL}/inventory/undo`, () => HttpResponse.json(null)),
    http.get(`${API_URL}/consumption-log/summary`, () => HttpResponse.json(SUMMARY)),
    http.get(`${API_URL}/consumption-log/waste`, () =>
      HttpResponse.json({ discarded: 1, finished: 0, total: 1, rate: null, categories: [] })
    ),
    http.get(`${API_URL}/consumption-log/waste/trend`, () => HttpResponse.json({ weeks: [] })),
    http.get(`${API_URL}/consumption-log`, () =>
      HttpResponse.json([
        {
          id: 'l1',
          inventory_item_id: 'i-milk',
          item_status: 'discarded',
          product_master_id: 'p-milk',
          product_name: 'Oat Milk',
          product_display_names: { fi: 'Kaurajuoma' },
          unit: 'dl',
          action: 'discard',
          quantity_consumed: 1,
          quantity_after: 0,
          logged_at: '2026-09-22T08:00:00Z',
        },
      ])
    ),
    http.get(`${API_URL}/shopping/`, () => HttpResponse.json([SHOPPING_ROW])),
    http.get(`${API_URL}/products`, () => HttpResponse.json([PRODUCT])),
    http.get(`${API_URL}/products/emoji/reference`, () => HttpResponse.json([])),
    http.get(`${API_URL}/products/p-milk`, () => HttpResponse.json(PRODUCT)),
    http.get(`${API_URL}/products/p-milk/names`, () =>
      HttpResponse.json({ names: [], printed: [] })
    ),
    http.get(`${API_URL}/products/p-milk/sources`, () =>
      HttpResponse.json({ product_id: 'p-milk', sources: [] })
    ),
    http.get(`${API_URL}/icon-library/status`, () =>
      HttpResponse.json({ curation_enabled: false, library_count: 0, marked_count: 0 })
    )
  )
}

async function fails(site: Site, language: 'en' | 'fi', fail: HttpResponseResolver) {
  if (language === 'fi') window.localStorage.setItem(LANGUAGE_KEY, 'fi')
  api(site, fail)
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={client}>
      <ToastProvider>{site.view()}</ToastProvider>
    </QueryClientProvider>
  )
  await site.act?.((english, finnish) => (language === 'fi' ? finnish : english))
}

/** The message as the cook meets it: a toast, or a line on the screen that is an alert. */
async function said(text: string) {
  await waitFor(() =>
    expect(screen.getAllByRole('alert').map((each) => each.textContent)).toEqual(
      expect.arrayContaining([expect.stringContaining(text)])
    )
  )
  return within(document.body)
}

const refused = (status: number, code?: string): HttpResponseResolver => () =>
  HttpResponse.json(
    { detail: SERVER_TEXT },
    { status, headers: code ? { [CODE_HEADER]: code } : {} }
  )

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
beforeEach(() => {
  // Two days before ITEM's date, so its tile is always the same one
  jest.useFakeTimers({ doNotFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'queueMicrotask', 'nextTick', 'setImmediate', 'performance'] })
  jest.setSystemTime(new Date('2026-09-29T12:00:00Z'))
})
afterEach(() => {
  jest.useRealTimers()
  server.resetHandlers()
  window.localStorage.clear()
})
afterAll(() => server.close())

describe.each(SITES.map((site) => [site.name, site] as const))('%s', (_name, site) => {
  if (site.codes.length > 0) {
    it.each(site.codes)('reads %s (%i) in Finnish', async (code, status) => {
      await fails(site, 'fi', refused(status, code))

      const page = await said(fi.errors[code])
      expect(page.queryByText(SERVER_TEXT, { exact: false })).not.toBeInTheDocument()
    })
  }

  it.each<[string, HttpResponseResolver]>([
    ['a refusal without a code', refused(400)],
    ['a code this build does not know', refused(409, 'from_the_future')],
    ['a server failure', refused(500)],
    ['no network', () => HttpResponse.error()],
  ])('falls back to its own Finnish for %s', async (_what, fail) => {
    await fails(site, 'fi', fail)

    const page = await said(site.fallback)
    expect(page.queryByText(SERVER_TEXT, { exact: false })).not.toBeInTheDocument()
    expect(page.queryByText(/failed|fetch|error/i)).not.toBeInTheDocument()
  })

  it('still says what the server said, in English', async () => {
    await fails(site, 'en', refused(409, site.codes[0]?.[0]))

    await said(SERVER_TEXT)
  })
})

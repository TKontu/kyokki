/**
 * The "last updated" line over a real area page (LU2). Its Undo button polls as well, so the page
 * always has one request that may keep landing while the stock behind the tiles does not.
 */

import React from 'react'
import { act, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StatusBanner } from '@/components/layout/StatusBanner'
import { ToastProvider } from '@/components/ui/Toast'
import { resetLiveStatusForTests, setLiveStatus } from '@/lib/live'
import AreaPage from '../page'

const SECOND = 1000
const MINUTE = 60 * SECOND

const MINCE = {
  id: 'mince',
  product_master_id: 'p-mince',
  product_name: 'Minced Meat',
  category: 'meat',
  category_name: 'Meat & Poultry',
  category_icon: '🥩',
  initial_quantity: 400,
  current_quantity: 400,
  unit: 'g',
  status: 'sealed',
  purchase_date: '2026-10-01',
  expiry_date: '2026-11-20',
  expiry_source: 'calculated',
  location: 'main_fridge',
  consumed_at: null,
}

type Fate = 'lands' | 'hangs' | 'is refused'
let stock: Fate
let undoReads: number

/** Undo always answers; `stock` says what becomes of the request for the tiles. */
async function fakeFetch(url: string) {
  if (url.endsWith('/undo')) {
    undoReads += 1
    return { ok: true, status: 200, json: async () => null }
  }
  if (stock === 'hangs') return new Promise(() => {})
  if (stock === 'is refused') {
    return { ok: false, status: 404, statusText: 'Not Found', json: async () => ({}) }
  }
  return { ok: true, status: 200, json: async () => [MINCE] }
}

const originalFetch = global.fetch
const advance = (ms: number) => act(async () => void (await jest.advanceTimersByTimeAsync(ms)))
const line = () => screen.queryByRole('status')
const tile = () => screen.queryByRole('button', { name: /^Minced Meat, / })

let client: QueryClient

beforeEach(() => {
  jest.useFakeTimers({ now: new Date(2026, 9, 5, 10, 20) })
  stock = 'lands'
  undoReads = 0
  global.fetch = jest.fn(fakeFetch) as unknown as typeof fetch
  client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
})
afterEach(() => {
  jest.useRealTimers()
  resetLiveStatusForTests()
  global.fetch = originalFetch
})

const app = (page: React.ReactNode) => (
  <QueryClientProvider client={client}>
    <ToastProvider>
      <StatusBanner />
      {page}
    </ToastProvider>
  </QueryClientProvider>
)
const area = <AreaPage params={{ id: 'meat' }} />

describe.each([
  ['up', 6 * MINUTE],
  ['down', 90 * SECOND],
] as const)('an area page, with the stream %s', (stream, limit) => {
  beforeEach(() => setLiveStatus(stream === 'up' ? 'connected' : 'disconnected'))

  it('says nothing for an hour while everything lands', async () => {
    render(app(area))

    for (let elapsed = 0; elapsed < 60 * MINUTE; elapsed += 15 * SECOND) {
      await advance(15 * SECOND)
      expect(line()).not.toBeInTheDocument()
    }
  })

  it.each(['hangs', 'is refused'] as const)(
    'says how old the tiles are when their request %s and Undo still lands',
    async (fate) => {
      render(app(area))
      await advance(0)
      stock = fate

      await advance(limit - 15 * SECOND)
      expect(line()).not.toBeInTheDocument()

      await advance(30 * SECOND)
      expect(line()).toHaveTextContent(
        stream === 'up' ? 'Last updated 6 minutes ago' : 'Last updated 1 minute ago'
      )
      expect(tile()).toBeInTheDocument()
      expect(undoReads).toBeGreaterThan(1)
    }
  )

  it.each(['hangs', 'is refused'] as const)(
    'opened on old cached tiles, gives a request that %s about 90 s',
    async (fate) => {
      // Open for 4 minutes and closed for 4: a copy too old by either limit, and still kept
      const { rerender } = render(app(area))
      await advance(4 * MINUTE)
      rerender(app(null))
      await advance(4 * MINUTE)
      stock = fate

      rerender(app(area))
      expect(tile()).toBeInTheDocument()
      expect(line()).not.toBeInTheDocument()
      await advance(75 * SECOND)
      expect(line()).not.toBeInTheDocument()

      await advance(30 * SECOND)
      // Without the stream it was still read every 30 s while the page was open
      expect(line()).toHaveTextContent(
        stream === 'up' ? 'Last updated 9 minutes ago' : 'Last updated 5 minutes ago'
      )
    }
  )
})

it('is not put off by a stream that keeps dropping', async () => {
  setLiveStatus('connected')
  render(app(area))
  await advance(0)
  stock = 'hangs'

  for (let elapsed = 0; elapsed < 7 * MINUTE; elapsed += 40 * SECOND) {
    act(() => setLiveStatus('disconnected'))
    await advance(20 * SECOND)
    // Reconnecting reads everything again, as `useLiveUpdates` does
    act(() => {
      setLiveStatus('connected')
      void client.invalidateQueries()
    })
    await advance(20 * SECOND)
  }

  expect(line()).toHaveTextContent('Last updated 7 minutes ago')
})

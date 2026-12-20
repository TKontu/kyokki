/**
 * An area page left open (LU2): what was used up more than a day ago leaves the grid by itself,
 * the tiles stay on screen while that happens, and a tap still shows at once afterwards.
 */

import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '@/components/ui/Toast'
import { resetLiveStatusForTests, setLiveStatus } from '@/lib/live'
import AreaPage from '../page'

const MINUTE = 60_000
const HOUR = 60 * MINUTE
const OPENED_AT = new Date(2026, 9, 5, 10, 20).getTime()

const item = (id: string, name: string, overrides = {}) => ({
  id,
  product_master_id: `p-${id}`,
  product_name: name,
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
  consumed_at: null as string | null,
  ...overrides,
})

const STEAK = item('steak', 'Steak', {
  current_quantity: 0,
  status: 'empty',
  // A day old 40 minutes after the page opens
  consumed_at: new Date(OPENED_AT - 24 * HOUR + 40 * MINUTE).toISOString(),
})
const MINCE = item('mince', 'Minced Meat')

const originalFetch = global.fetch
const answer = (body: unknown) => ({ ok: true, status: 200, json: async () => body })

/** The stock list as the backend answers it, a second late; consuming never answers. */
function fakeFetch(url: string) {
  const { pathname, searchParams } = new URL(url, 'http://kitchen.test')
  if (pathname.endsWith('/consume')) return new Promise(() => {})
  if (pathname.endsWith('/undo')) return Promise.resolve(answer(null))
  const since = Date.parse(searchParams.get('consumed_since') ?? '')
  const stock = [STEAK, MINCE].filter(
    ({ consumed_at }) => consumed_at === null || Date.parse(consumed_at) >= since
  )
  return new Promise((resolve) => setTimeout(() => resolve(answer(stock)), 1000))
}

const advance = (ms: number) => act(async () => void (await jest.advanceTimersByTimeAsync(ms)))
const tile = (name: RegExp) => screen.queryByRole('button', { name })

beforeEach(() => {
  jest.useFakeTimers({ now: OPENED_AT })
  global.fetch = jest.fn(fakeFetch) as unknown as typeof fetch
})
afterEach(() => {
  jest.useRealTimers()
  resetLiveStatusForTests()
  global.fetch = originalFetch
})

async function openArea() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const { container } = render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <AreaPage params={{ id: 'meat' }} />
      </ToastProvider>
    </QueryClientProvider>
  )
  await advance(1100)
  return container
}

describe.each(['connected', 'disconnected'] as const)('with the stream %s', (status) => {
  beforeEach(() => setLiveStatus(status))

  it('drops an item used up more than a day ago, without ever blanking the tiles', async () => {
    const container = await openArea()
    expect(tile(/^Steak, used up/)).toBeInTheDocument()
    let blanks = 0
    const observer = new MutationObserver(() => {
      if (!tile(/^Minced Meat, /)) blanks += 1
    })
    observer.observe(container, { childList: true, subtree: true })

    await advance(30 * MINUTE)
    expect(tile(/^Steak, used up/)).toBeInTheDocument()

    await advance(70 * MINUTE)
    expect(tile(/^Steak, used up/)).not.toBeInTheDocument()
    expect(tile(/^Minced Meat, /)).toBeInTheDocument()
    expect(blanks).toBe(0)
    observer.disconnect()
  })

  it('still greys a tile at once when the page has been open for hours', async () => {
    await openArea()
    // Into the next poll, so a list is on its way while the tap lands
    await advance(3 * HOUR - 500)

    fireEvent.click(tile(/^Minced Meat, /)!)
    await advance(0)

    expect(tile(/^Minced Meat, used up/)).toBeInTheDocument()
  })
})

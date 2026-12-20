/**
 * Every list polls, so a page nobody touches catches up without a broadcast (LU1): often while
 * the live stream is not carrying updates, rarely while it is. One test per list hook, through
 * the same table, because the rule is the same for all of them.
 */

import React from 'react'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  useConsumptionLog,
  useConsumptionSummary,
  useWasteStats,
  useWasteTrend,
} from '../useConsumptionLog'
import { useInventoryList } from '../useInventory'
import { useProductList, useProductSearch } from '../useProducts'
import { useShoppingList } from '../useShopping'
import { useUndoPreview } from '../useUndo'
import { resetLiveStatusForTests, setLiveStatus } from '@/lib/live'

/** The limits LU1 promises: a minute without a healthy stream, a slow backstop with one. */
const WITHOUT_STREAM_MS = 60_000
const BACKSTOP_MS = 5 * 60_000

const originalFetch = global.fetch
const fetchMock = jest.fn()

beforeEach(() => {
  jest.useFakeTimers()
  fetchMock.mockReset()
  fetchMock.mockResolvedValue({ ok: true, status: 200, json: async () => [] })
  global.fetch = fetchMock
})
afterEach(() => {
  jest.useRealTimers()
  resetLiveStatusForTests()
  global.fetch = originalFetch
})

function wrapper({ children }: { children: React.ReactNode }) {
  const [client] = React.useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: false } } })
  )
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>
}

const advance = (ms: number) => act(async () => void (await jest.advanceTimersByTimeAsync(ms)))

const LISTS: [string, () => { isSuccess: boolean }][] = [
  ['stock', () => useInventoryList()],
  ['shopping', () => useShoppingList({ include_purchased: true })],
  ['history', () => useConsumptionLog({ limit: 50 })],
  ['history summary', () => useConsumptionSummary()],
  ['waste rate', () => useWasteStats()],
  ['waste trend', () => useWasteTrend()],
  ['products', () => useProductList()],
  ['undo preview', () => useUndoPreview()],
]

describe.each(LISTS)('%s', (_name, useList) => {
  it('is read again within a minute while the stream is not carrying updates', async () => {
    const { result } = renderHook(useList, { wrapper })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(fetchMock).toHaveBeenCalledTimes(1)

    await advance(WITHOUT_STREAM_MS)

    expect(fetchMock.mock.calls.length).toBeGreaterThan(1)
  })

  it('has a slow backstop while the stream is healthy', async () => {
    setLiveStatus('connected')
    const { result } = renderHook(useList, { wrapper })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))

    await advance(WITHOUT_STREAM_MS)
    expect(fetchMock).toHaveBeenCalledTimes(1)

    await advance(BACKSTOP_MS)
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })
})

it('does not poll search-as-you-type', async () => {
  const { result } = renderHook(() => useProductSearch('milk'), { wrapper })
  await waitFor(() => expect(result.current.isSuccess).toBe(true))

  await advance(BACKSTOP_MS)

  expect(fetchMock).toHaveBeenCalledTimes(1)
})

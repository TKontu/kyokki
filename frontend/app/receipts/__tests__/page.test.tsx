/**
 * Receipts list (MVP-R8): find a receipt you left, and see which one still needs you.
 */

import React from 'react'
import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import ReceiptsPage from '../page'
import type { GpuWait, ReceiptStatus, ReceiptSummary } from '@/types/receipt'

function summary(overrides: Partial<ReceiptSummary> = {}): ReceiptSummary {
  return {
    id: 'r1',
    store_chain: 's-group',
    purchase_date: '2026-09-02',
    processing_status: 'completed' as ReceiptStatus,
    error: null,
    queued_at: '2026-09-16T10:00:00Z',
    processing_started_at: '2026-09-16T10:00:03Z',
    items_extracted: 41,
    items_matched: 3,
    extraction_method: 'text',
    fallback_reason: null,
    created_at: '2026-09-16T10:00:00Z',
    ...overrides,
  }
}

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function renderPage(receipts: ReceiptSummary[]) {
  server.use(http.get(`${API_URL}/receipts`, () => HttpResponse.json(receipts)))
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={queryClient}>
      <ReceiptsPage />
    </QueryClientProvider>
  )
}

const rows = () => screen.getAllByRole('listitem')

describe('ReceiptsPage', () => {
  it('names the store, the date and what was read, and opens the receipt', async () => {
    renderPage([summary()])

    const link = await screen.findByRole('link', { name: /S-group/ })
    expect(link).toHaveAttribute('href', '/receipt/r1')
    expect(within(link).getByText(/2\.9\.2026/)).toBeInTheDocument()
    expect(within(link).getByText('41 items, 3 already known')).toBeInTheDocument()
    expect(within(link).getByText('read by the model')).toBeInTheDocument()
  })

  it('says which receipt the model never read (Q9)', async () => {
    // A heuristic read reports `completed` with no categories and no estimates. Before
    // this you had to open all five receipts to find the one that was read badly.
    renderPage([
      summary({ id: 'r-good', extraction_method: 'text' }),
      summary({ id: 'r-bad', extraction_method: 'heuristic' }),
    ])

    expect(await screen.findByText('read without the model')).toBeInTheDocument()
    expect(screen.getByText('read by the model')).toBeInTheDocument()
  })

  it('claims nothing about a receipt that has not been read yet', async () => {
    renderPage([
      summary({ processing_status: 'queued', extraction_method: null, items_extracted: 0 }),
    ])

    await screen.findByRole('link', { name: /S-group/ })
    expect(screen.queryByText(/read (by|without) the model/)).not.toBeInTheDocument()
  })

  it('does not claim a failed receipt was read', async () => {
    // `extraction_method` can be stale on a receipt whose latest read failed; the error
    // is the honest line there.
    renderPage([
      summary({ processing_status: 'failed', error: 'OCR timed out', extraction_method: 'text' }),
    ])

    expect(await screen.findByText('OCR timed out')).toBeInTheDocument()
    expect(screen.queryByText('read by the model')).not.toBeInTheDocument()
  })

  it.each([
    ['queued', /waiting to be read/i],
    ['processing', /reading/i],
    ['completed', /waiting for review/i],
    ['failed', /could not read/i],
    ['confirmed', /added to stock/i],
  ] as [ReceiptStatus, RegExp][])('shows a %s receipt as such', async (status, label) => {
    renderPage([summary({ processing_status: status })])

    expect(await screen.findByText(label)).toBeInTheDocument()
  })

  it('flags the one that is read but not yet added', async () => {
    renderPage([
      summary({ id: 'r-done', processing_status: 'confirmed' }),
      summary({ id: 'r-waiting', processing_status: 'completed' }),
    ])

    await screen.findByText(/added to stock/i)
    const waiting = rows()[1]
    expect(within(waiting).getByText(/waiting for review/i)).toBeInTheDocument()
  })

  it('shows why a receipt failed instead of an item count', async () => {
    renderPage([summary({ processing_status: 'failed', error: 'LLM timed out' })])

    expect(await screen.findByText('LLM timed out')).toBeInTheDocument()
  })

  it('keeps the order the API gave, newest first', async () => {
    renderPage([summary({ id: 'newer' }), summary({ id: 'older' })])

    await screen.findAllByRole('listitem')
    expect(rows().map((row) => within(row).getByRole('link').getAttribute('href'))).toEqual([
      '/receipt/newer',
      '/receipt/older',
    ])
  })

  it('opens a confirmed receipt on the audit view (Q28), not the review screen', async () => {
    renderPage([summary({ id: 'r-confirmed', processing_status: 'confirmed' })])

    const link = await screen.findByRole('link', { name: /S-group/ })
    expect(link).toHaveAttribute('href', '/receipts/r-confirmed')
  })

  it('points an empty list at the two ways in', async () => {
    renderPage([])

    expect(await screen.findByText(/no receipts yet/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /scan one here/i })).toHaveAttribute(
      'href',
      '/scan'
    )
  })
})

describe('ReceiptsPage: display language (Post-MVP frontier item 13, phase 3)', () => {
  beforeEach(() => {
    window.localStorage.setItem('kyokki.language', 'fi')
  })
  afterEach(() => {
    window.localStorage.clear()
  })

  it('names the store and shows the chrome in Finnish', async () => {
    renderPage([summary()])

    expect(screen.getByRole('heading', { name: 'Kuitit' })).toBeInTheDocument()
    const link = await screen.findByRole('link', { name: /S-ryhmä/ })
    expect(within(link).getByText(/2\.9\.2026/)).toBeInTheDocument()
    expect(within(link).getByText('41 tuotetta luettu, 3 jo tiedossa')).toBeInTheDocument()
    expect(within(link).getByText('luettu mallilla')).toBeInTheDocument()
  })

  it("does not show the server's English reason for a failed read (FI2)", async () => {
    renderPage([summary({ processing_status: 'failed', error: 'LLM timed out' })])

    expect(await screen.findByText('Ei luettuja tuotteita')).toBeInTheDocument()
    expect(screen.queryByText(/LLM/)).not.toBeInTheDocument()
  })

  it('shows statuses in Finnish', async () => {
    renderPage([summary({ processing_status: 'completed' })])

    expect(await screen.findByText('Odottaa tarkistusta')).toBeInTheDocument()
  })

  it('points an empty list at the two ways in, in Finnish', async () => {
    renderPage([])

    expect(await screen.findByText(/ei kuitteja vielä/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /skannaa yksi tässä/i })).toHaveAttribute(
      'href',
      '/scan'
    )
  })
})

/** A wait whose start is two hours off, whatever the clock says when the test runs. */
const gpuWait = (overrides: Partial<GpuWait> = {}): GpuWait => ({
  state: 'waiting',
  since: new Date(Date.now() - 60_000).toISOString(),
  predicted_start: new Date(Date.now() + 2 * 3_600_000).toISOString(),
  ...overrides,
})

describe('ReceiptsPage: waiting for the GPU (GQ2)', () => {
  const queued = { processing_status: 'queued', extraction_method: null, items_extracted: 0 } as const

  it('says so on every queued row, with the expected start', async () => {
    renderPage([
      summary({ id: 'r-1', ...queued, gpu_wait: gpuWait() }),
      summary({ id: 'r-2', ...queued, gpu_wait: gpuWait() }),
      summary({ id: 'r-done', gpu_wait: null }),
    ])

    expect(await screen.findAllByText('Waiting for the GPU')).toHaveLength(2)
    expect(screen.getAllByText(/^Reading should start .*at about \d\d:\d\d\.$/)).toHaveLength(2)
    expect(screen.getByText('Waiting for review')).toBeInTheDocument()
  })

  it('explains a refusal without changing the chip', async () => {
    renderPage([
      summary({ ...queued, gpu_wait: gpuWait({ state: 'refused', predicted_start: null }) }),
    ])

    expect(await screen.findByText('Waiting to be read')).toBeInTheDocument()
    expect(screen.getByText(/^Reading has stopped: the GPU queue refused/)).toBeInTheDocument()
  })

  it('reads exactly as before when nothing waits', async () => {
    renderPage([summary({ ...queued, gpu_wait: null })])

    const link = await screen.findByRole('link', { name: /S-group/ })
    expect(link).toHaveTextContent(/^S-group, 2\.9\.2026No items read yetWaiting to be read$/)
  })
})

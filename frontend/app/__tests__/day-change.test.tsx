/**
 * The stock screens turn over with the day by themselves (LU1). Operator, 2026-12-20: "It only
 * updates e.g. when I click to remove a stale product. then lot more new stale products appear".
 *
 * The stock does not change here: the same list comes back from every poll, which is exactly why
 * nothing used to re-render after midnight.
 */

import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import { ToastProvider } from '@/components/ui/Toast'
import { item } from '@/components/fridge/__fixtures__/stock'
import Home from '../page'
import AreaPage from '../area/[id]/page'

/** A minute before midnight, local time. */
const EVENING = new Date(2026, 8, 25, 23, 59, 0)

const YOGHURT = item({ id: 'yoghurt', product_name: 'Yoghurt', expiry_date: '2026-09-28' })
const CREAM = item({ id: 'cream', product_name: 'Cream', expiry_date: '2026-09-30' })

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
beforeEach(() => {
  // Intervals and the clock are the test's; msw and waitFor keep their real timeouts
  jest.useFakeTimers({ doNotFake: ['setTimeout', 'clearTimeout', 'queueMicrotask'] })
  jest.setSystemTime(EVENING)
})
afterEach(() => {
  jest.useRealTimers()
  server.resetHandlers()
})
afterAll(() => server.close())

function renderScreen(page: React.ReactElement) {
  const consumed: string[] = []
  server.use(
    http.get(`${API_URL}/inventory`, () => HttpResponse.json([YOGHURT, CREAM])),
    http.get(`${API_URL}/inventory/undo`, () => HttpResponse.json(null)),
    http.get(`${API_URL}/receipts`, () => HttpResponse.json([])),
    http.post(`${API_URL}/inventory/:id/consume`, ({ params }) => {
      consumed.push(String(params.id))
      return HttpResponse.json({ ...YOGHURT, status: 'empty', current_quantity: 0 })
    })
  )
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={client}>
      <ToastProvider>{page}</ToastProvider>
    </QueryClientProvider>
  )
  return consumed
}

const strip = () => screen.getByRole('region', { name: 'Going stale' })
const dairyDots = () =>
  within(screen.getByRole('region', { name: 'Dairy' })).getByRole('img').getAttribute('aria-label')

/** What the screen says the evening before, and what it must say the day after. */
const SCREENS: [string, React.ReactElement, () => void, () => void][] = [
  [
    'the fridge (strip and dots)',
    <Home key="home" />,
    () => {
      expect(within(strip()).getByRole('button', { name: 'Yoghurt, a couple of days' })).toBeVisible()
      expect(within(strip()).queryByRole('button', { name: /^Cream/ })).toBeNull()
      expect(dairyDots()).toBe('Yoghurt a couple of days, Cream about a week')
    },
    () => {
      expect(within(strip()).getByRole('button', { name: 'Yoghurt, going stale' })).toBeVisible()
      // Newly going stale: a new tile, not only a new colour
      expect(within(strip()).getByRole('button', { name: 'Cream, a couple of days' })).toBeVisible()
      expect(dairyDots()).toBe('Yoghurt going stale, Cream a couple of days')
    },
  ],
  [
    'an area',
    <AreaPage key="area" params={{ id: 'dairy' }} />,
    () => {
      expect(screen.getByRole('button', { name: 'Yoghurt, a couple of days' })).toBeVisible()
      expect(screen.getByRole('button', { name: 'Cream, about a week' })).toBeVisible()
    },
    () => {
      expect(screen.getByRole('button', { name: 'Yoghurt, going stale' })).toBeVisible()
      expect(screen.getByRole('button', { name: 'Cream, a couple of days' })).toBeVisible()
    },
  ],
]

describe.each(SCREENS)('%s, left untouched over midnight', (_name, page, evening, morning) => {
  beforeEach(async () => {
    renderScreen(page)
    await screen.findByRole('button', { name: 'Yoghurt, a couple of days' })
    evening()
  })

  it('shows the new day within a minute of it starting', () => {
    act(() => {
      jest.advanceTimersByTime(2 * 60_000)
    })
    morning()
  })

  it('catches up at once when the page becomes visible again (iPad asleep over midnight)', () => {
    // Asleep: the clock moved on and no timer ran
    jest.setSystemTime(new Date(2026, 8, 26, 8, 0, 0))
    act(() => {
      document.dispatchEvent(new Event('visibilitychange'))
    })
    morning()
  })

  it('catches up by itself when its timers merely ran late, with no event at all', () => {
    jest.setSystemTime(new Date(2026, 8, 26, 8, 0, 0))
    act(() => {
      jest.advanceTimersByTime(60_000)
    })
    morning()
  })
})

describe('what the cook is doing when the day changes', () => {
  it('keeps an open sheet open, with what was typed in it', async () => {
    renderScreen(<Home />)
    fireEvent.click(await screen.findByRole('button', { name: 'More for Yoghurt' }))
    fireEvent.click(screen.getByRole('button', { name: /^Edit/ }))
    fireEvent.change(screen.getByLabelText('Expiry'), { target: { value: '2026-10-15' } })

    act(() => {
      jest.advanceTimersByTime(2 * 60_000)
    })

    expect(screen.getByLabelText('Expiry')).toHaveValue('2026-10-15')
    // ...while the fridge behind it did turn over
    expect(dairyDots()).toBe('Yoghurt going stale, Cream a couple of days')
  })

  it('does not move the tiles under a finger: the tap lands, then the day changes', async () => {
    const consumed = renderScreen(<Home />)
    const tile = await screen.findByRole('button', { name: 'Yoghurt, a couple of days' })
    jest.setSystemTime(new Date(2026, 8, 25, 23, 59, 59))

    fireEvent.pointerDown(tile)
    jest.setSystemTime(new Date(2026, 8, 26, 0, 0, 0))
    act(() => {
      document.dispatchEvent(new Event('visibilitychange'))
    })
    expect(within(strip()).queryByRole('button', { name: /^Cream/ })).toBeNull()

    fireEvent.pointerUp(tile)
    fireEvent.click(tile)
    await waitFor(() => expect(consumed).toEqual(['yoghurt']))

    act(() => {
      jest.advanceTimersByTime(60_000)
    })
    expect(within(strip()).getByRole('button', { name: 'Cream, a couple of days' })).toBeVisible()
  })
})

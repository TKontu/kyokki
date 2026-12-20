/**
 * The line that says when a receipt waiting for the GPU should be read (GQ2).
 */

import React from 'react'
import { act, render, screen } from '@testing-library/react'
import { GpuWaitLine } from '../GpuWaitLine'
import type { GpuWait } from '@/types/receipt'

// Local times, as the iPad shows them, so the test says the same in any time zone.
// 20 December 2026 is a Sunday.
const NOW = new Date(2026, 11, 20, 14, 0)
const at = (day: number, hour: number, minute: number) =>
  new Date(2026, 11, day, hour, minute).toISOString()

const wait = (overrides: Partial<GpuWait> = {}): GpuWait => ({
  state: 'waiting',
  since: at(20, 13, 0),
  predicted_start: at(20, 16, 10),
  ...overrides,
})

beforeEach(() => {
  jest.useFakeTimers()
  jest.setSystemTime(NOW)
})
afterEach(() => {
  jest.useRealTimers()
  window.localStorage.clear()
})

const REFUSED = { state: 'refused', predicted_start: null } as const

describe.each([
  [
    'en',
    {
      today: 'Reading should start at about 16:10.',
      tomorrow: 'Reading should start on Monday at about 09:05.',
      nextWeek: 'Reading should start on 27 December at about 09:05.',
      refused:
        'Reading has stopped: the GPU queue refused the request. Check the server settings.',
    },
  ],
  [
    'fi',
    {
      today: 'Lukeminen alkaa arviolta klo 16.10.',
      tomorrow: 'Lukeminen alkaa arviolta maanantaina klo 9.05.',
      nextWeek: 'Lukeminen alkaa arviolta 27. joulukuuta klo 9.05.',
      refused:
        'Lukeminen on pysähtynyt: näytönohjaimen jono hylkäsi pyynnön. Tarkista palvelimen asetukset.',
    },
  ],
])('GpuWaitLine in %s', (language, text) => {
  beforeEach(() => window.localStorage.setItem('kyokki.language', language))

  it.each([
    ['later today', wait(), text.today],
    ['tomorrow', wait({ predicted_start: at(21, 9, 5) }), text.tomorrow],
    // A week on, the weekday alone would read as today
    ['in a week', wait({ predicted_start: at(27, 9, 5) }), text.nextWeek],
    ['never, as it was refused', wait(REFUSED), text.refused],
  ])('names a start %s', (_when, gpuWait, expected) => {
    const { container } = render(<GpuWaitLine wait={gpuWait} />)
    expect(container).toHaveTextContent(expected)
  })

  it.each([
    ['unknown', wait({ predicted_start: null })],
    ['already past', wait({ predicted_start: at(20, 13, 59) })],
    ['not a time', wait({ predicted_start: 'soon' })],
  ])('says nothing about a start that is %s', (_when, gpuWait) => {
    const { container } = render(<GpuWaitLine wait={gpuWait} />)
    expect(container).toBeEmptyDOMElement()
  })
})

it('says nothing without a wait', () => {
  const { container } = render(<GpuWaitLine wait={null} />)
  expect(container).toBeEmptyDOMElement()
})

it('drops a start that passes while nobody touches the page', () => {
  // The same answer from every poll renders nothing again, so the line keeps its own time
  render(<GpuWaitLine wait={wait({ predicted_start: at(20, 14, 2) })} />)
  expect(screen.getByText(/at about 14:02/)).toBeInTheDocument()

  act(() => {
    jest.advanceTimersByTime(3 * 60_000)
  })

  expect(screen.queryByText(/Reading should start/)).not.toBeInTheDocument()
})

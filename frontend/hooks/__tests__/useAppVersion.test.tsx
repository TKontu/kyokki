/**
 * A page left open must pick up a new frontend by itself (LU1), and never under someone's
 * hands. The page is build 1 throughout; the tests move the server to build 2.
 */

import { act, renderHook } from '@testing-library/react'
import { QueryClient } from '@tanstack/react-query'
import { useAppVersion } from '../useAppVersion'
import { useFailedActions } from '../useFailedActions'
import { CHECK_INTERVAL_MS, CHECK_TIMEOUT_MS, IDLE_MS, reloadPage } from '@/lib/appVersion'
import React from 'react'
import { QueryClientProvider } from '@tanstack/react-query'

jest.mock('@/lib/appVersion', () => ({
  ...jest.requireActual('@/lib/appVersion'),
  reloadPage: jest.fn(),
}))

const reload = reloadPage as jest.Mock
const originalFetch = global.fetch
const originalBuildId = process.env.KYOKKI_BUILD_ID
const fetchMock = jest.fn()
let client: QueryClient
let visibility: DocumentVisibilityState

/** What the server answers from here on. */
const serverRuns = (buildId: unknown) =>
  fetchMock.mockImplementation(async () => ({ ok: true, json: async () => ({ buildId }) }))

const pass = (ms: number) => act(async () => void (await jest.advanceTimersByTimeAsync(ms)))

const setVisibility = async (state: DocumentVisibilityState) => {
  visibility = state
  await act(async () => {
    document.dispatchEvent(new Event('visibilitychange'))
    await jest.advanceTimersByTimeAsync(0)
  })
}

const open = () => renderHook(() => useAppVersion(client))

/** Put a thing in the page, the way the app would have it there. */
function show(html: string): HTMLElement {
  const host = document.createElement('div')
  host.innerHTML = html
  document.body.appendChild(host)
  return host.firstElementChild as HTMLElement
}

beforeEach(() => {
  jest.useFakeTimers()
  process.env.KYOKKI_BUILD_ID = 'build-1'
  global.fetch = fetchMock as unknown as typeof fetch
  fetchMock.mockReset()
  reload.mockReset()
  serverRuns('build-2')
  client = new QueryClient()
  visibility = 'visible'
  jest.spyOn(document, 'visibilityState', 'get').mockImplementation(() => visibility)
  window.history.pushState({}, '', '/')
  window.sessionStorage.clear()
  window.name = ''
})

afterEach(() => {
  client.clear()
  document.body.innerHTML = ''
  jest.restoreAllMocks()
  jest.useRealTimers()
  global.fetch = originalFetch
  if (originalBuildId === undefined) delete process.env.KYOKKI_BUILD_ID
  else process.env.KYOKKI_BUILD_ID = originalBuildId
})

describe('useAppVersion', () => {
  it('reloads an idle page once the server runs another build', async () => {
    open()
    await pass(CHECK_INTERVAL_MS)
    expect(reload).toHaveBeenCalledTimes(1)
  })

  it('gets there within ten minutes of the last touch', () => {
    expect(IDLE_MS + CHECK_INTERVAL_MS + CHECK_TIMEOUT_MS).toBeLessThan(10 * 60_000)
  })

  it('asks the uncached version route, outside /api', async () => {
    open()
    await pass(CHECK_INTERVAL_MS)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledWith(
      '/version',
      expect.objectContaining({ cache: 'no-store' })
    )
  })

  it('stays put while the server runs the same build', async () => {
    serverRuns('build-1')
    open()
    await pass(5 * CHECK_INTERVAL_MS)
    expect(fetchMock).toHaveBeenCalledTimes(5)
    expect(reload).not.toHaveBeenCalled()
  })

  it('does nothing without a compiled-in build ID, as in next dev', async () => {
    delete process.env.KYOKKI_BUILD_ID
    open()
    await pass(5 * CHECK_INTERVAL_MS)
    await setVisibility('visible')
    expect(fetchMock).not.toHaveBeenCalled()
    expect(reload).not.toHaveBeenCalled()
  })

  it('asks nothing while hidden, and at once when visible again', async () => {
    open()
    await setVisibility('hidden')
    await pass(3 * CHECK_INTERVAL_MS)
    expect(fetchMock).not.toHaveBeenCalled()

    await setVisibility('visible')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(reload).toHaveBeenCalledTimes(1)
  })

  it('stops when unmounted', async () => {
    const { unmount } = open()
    unmount()
    await pass(3 * CHECK_INTERVAL_MS)
    await setVisibility('visible')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  describe('no news is not a new version', () => {
    const answers: [string, () => Promise<unknown>][] = [
      ['a network error', async () => Promise.reject(new TypeError('Failed to fetch'))],
      ['a 500', async () => ({ ok: false, json: async () => ({ buildId: 'build-2' }) })],
      [
        'a body that is not JSON',
        async () => ({ ok: true, json: async () => JSON.parse('<!doctype html>') }),
      ],
      ['a body without an ID', async () => ({ ok: true, json: async () => ({}) })],
      ['a null body', async () => ({ ok: true, json: async () => null })],
      ['an empty ID', async () => ({ ok: true, json: async () => ({ buildId: '' }) })],
      ['an ID that is not text', async () => ({ ok: true, json: async () => ({ buildId: 2 }) })],
    ]
    it.each(answers)('%s', async (_name, answer) => {
      fetchMock.mockImplementation(answer)
      open()
      await pass(2 * CHECK_INTERVAL_MS)
      expect(fetchMock).toHaveBeenCalledTimes(2)
      expect(reload).not.toHaveBeenCalled()

      // ... and the next good answer is still heard
      serverRuns('build-2')
      await pass(CHECK_INTERVAL_MS)
      expect(reload).toHaveBeenCalledTimes(1)
    })

    it('an answer that never comes is given up on, and asked for again', async () => {
      fetchMock.mockImplementation(
        (_url: string, { signal }: RequestInit) =>
          new Promise((_resolve, reject) => {
            signal?.addEventListener('abort', () => reject(new Error('aborted')))
          })
      )
      open()
      await pass(CHECK_INTERVAL_MS)
      expect((fetchMock.mock.calls[0][1] as RequestInit).signal?.aborted).toBe(false)
      await pass(CHECK_TIMEOUT_MS)
      expect((fetchMock.mock.calls[0][1] as RequestInit).signal?.aborted).toBe(true)
      expect(reload).not.toHaveBeenCalled()

      serverRuns('build-2')
      await pass(CHECK_INTERVAL_MS)
      expect(reload).toHaveBeenCalledTimes(1)
    })
  })

  describe('waits while someone is in the middle of something', () => {
    /** Blocked through several checks, then let go: the wait is a wait, not a refusal. */
    async function expectHeldUntil(release: () => void | Promise<void>) {
      await pass(3 * CHECK_INTERVAL_MS)
      expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(3)
      expect(reload).not.toHaveBeenCalled()
      await act(async () => void (await release()))
      await pass(CHECK_INTERVAL_MS)
      expect(reload).toHaveBeenCalledTimes(1)
    }

    it.each(['/receipt/r1', '/scan'])('on %s', async (path) => {
      window.history.pushState({}, '', path)
      open()
      await expectHeldUntil(() => window.history.pushState({}, '', '/'))
    })

    it.each(['/receipts', '/receipts/r1', '/shopping'])('but not on %s', async (path) => {
      window.history.pushState({}, '', path)
      open()
      await pass(CHECK_INTERVAL_MS)
      expect(reload).toHaveBeenCalledTimes(1)
    })

    it('with a dialog open', async () => {
      const dialog = show('<div role="dialog">Edit</div>')
      open()
      await expectHeldUntil(() => dialog.remove())
    })

    it.each(['<input type="text">', '<input type="search">', '<textarea></textarea>'])(
      'with a text field focused: %s',
      async (html) => {
        const field = show(html)
        field.focus()
        expect(field).toHaveFocus()
        open()
        await expectHeldUntil(() => field.blur())
      }
    )

    it.each(['<input type="text">', '<input type="number">', '<textarea></textarea>'])(
      'with typed text left in a field: %s',
      async (html) => {
        const field = show(html) as HTMLInputElement
        field.value = '12'
        open()
        await expectHeldUntil(() => {
          field.value = ''
        })
      }
    )

    it('but a radio button, a checkbox and an empty field hold no typed text', async () => {
      show('<div><input type="radio" value="dark" checked><input type="checkbox"><input></div>')
      open()
      await pass(CHECK_INTERVAL_MS)
      expect(reload).toHaveBeenCalledTimes(1)
    })

    it('with a mutation pending', async () => {
      let finish: (value: string) => void = () => undefined
      const mutation = client.getMutationCache().build(client, {
        mutationFn: () => new Promise<string>((resolve) => (finish = resolve)),
      })
      void mutation.execute(undefined)
      open()
      await expectHeldUntil(() => finish('done'))
    })

    it('with a mutation paused', async () => {
      const mutation = client.getMutationCache().build(
        client,
        { mutationFn: async () => 'done' },
        {
          context: undefined,
          data: undefined,
          error: null,
          failureCount: 0,
          failureReason: null,
          isPaused: true,
          status: 'pending',
          variables: undefined,
          submittedAt: 0,
        }
      )
      open()
      await expectHeldUntil(() => client.getMutationCache().remove(mutation))
    })

    it('with a failed action still offered for retry, until it is waved away', async () => {
      const wrapper = ({ children }: { children: React.ReactNode }) => (
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
      )
      const banner = renderHook(() => useFailedActions(), { wrapper })
      const mutation = client.getMutationCache().build(client, {
        mutationFn: async () => Promise.reject(new Error('nope')),
        retry: false,
        // The banner keeps offering it for as long as the cache holds it
        gcTime: Infinity,
      })
      await act(async () => void (await mutation.execute(undefined).catch(() => undefined)))
      expect(banner.result.current).toHaveLength(1)

      open()
      await expectHeldUntil(() => banner.result.current[0].dismiss())
      expect(banner.result.current).toEqual([])
    })

    it.each(['pointerdown', 'pointermove', 'keydown', 'input', 'wheel', 'scroll'])(
      'until two minutes after the last %s',
      async (type) => {
        open()
        await pass(CHECK_INTERVAL_MS - IDLE_MS + 1_000)
        // On an element, and not bubbling, as a scroll inside a list is
        document.body.dispatchEvent(new Event(type))
        await pass(IDLE_MS - 1_000)
        expect(fetchMock).toHaveBeenCalledTimes(1)
        expect(reload).not.toHaveBeenCalled()

        await pass(CHECK_INTERVAL_MS)
        expect(reload).toHaveBeenCalledTimes(1)
      }
    )

    it('counts a touch that lands while the server is being asked', async () => {
      let answer: (value: unknown) => void = () => undefined
      fetchMock.mockImplementation(() => new Promise((resolve) => (answer = resolve)))
      open()
      await pass(CHECK_INTERVAL_MS)
      document.body.dispatchEvent(new Event('pointerdown'))
      await act(async () => answer({ ok: true, json: async () => ({ buildId: 'build-2' }) }))
      expect(reload).not.toHaveBeenCalled()
    })
  })

  describe('never loops', () => {
    /** The reload happened and brought the same old page back. */
    const comeBackOld = async () => {
      const first = open()
      await pass(CHECK_INTERVAL_MS)
      expect(reload).toHaveBeenCalledTimes(1)
      first.unmount()
      open()
      await pass(5 * CHECK_INTERVAL_MS)
    }

    it('does not reload twice for one server build', async () => {
      await comeBackOld()
      expect(reload).toHaveBeenCalledTimes(1)
    })

    it('does reload for the build after that', async () => {
      await comeBackOld()
      serverRuns('build-3')
      await pass(CHECK_INTERVAL_MS)
      expect(reload).toHaveBeenCalledTimes(2)
    })

    it('does reload for the same build again once the page has matched the server', async () => {
      await comeBackOld()
      // Rolled back to the page's own build, then forward again
      serverRuns('build-1')
      await pass(CHECK_INTERVAL_MS)
      serverRuns('build-2')
      await pass(CHECK_INTERVAL_MS)
      expect(reload).toHaveBeenCalledTimes(2)
    })

    it('holds when sessionStorage throws', async () => {
      for (const method of ['getItem', 'setItem', 'removeItem'] as const) {
        jest.spyOn(Storage.prototype, method).mockImplementation(() => {
          throw new Error('denied')
        })
      }
      await comeBackOld()
      expect(reload).toHaveBeenCalledTimes(1)
    })
  })
})

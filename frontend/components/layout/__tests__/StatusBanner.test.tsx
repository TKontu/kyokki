/**
 * The one line that tells an unattended display the truth (H45): that it cannot reach the
 * kitchen server, that what it shows is old, or that something a cook tapped did not happen.
 * Silent otherwise - a banner that is always there is a banner nobody reads.
 */

import React from 'react'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { onlineManager, QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { StatusBanner } from '../StatusBanner'
import { APIError, NetworkError } from '@/lib/api/errors'
import { useListPollInterval } from '@/hooks/useListPollInterval'
import { LANGUAGE_KEY } from '@/lib/language'
import { resetLiveStatusForTests, setLiveStatus } from '@/lib/live'

const newClient = () =>
  new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })

function renderBanner(client: QueryClient) {
  render(
    <QueryClientProvider client={client}>
      <StatusBanner />
    </QueryClientProvider>
  )
}

async function landed(client: QueryClient, key = 'inventory', at?: number) {
  await client.fetchQuery({ queryKey: [key], queryFn: async () => 'ok' })
  if (at !== undefined) {
    const query = client.getQueryCache().find({ queryKey: [key] })!
    query.setState({ ...query.state, dataUpdatedAt: at })
  }
}

async function failed(client: QueryClient, key = 'inventory') {
  await client
    .fetchQuery({
      queryKey: [key],
      queryFn: async () => {
        throw new NetworkError('Network request failed')
      },
    })
    .catch(() => undefined)
}

async function failedAction(client: QueryClient, label: string, onRun?: () => void) {
  const mutation = client.getMutationCache().build(client, {
    mutationFn: (async () => {
      onRun?.()
      throw new Error('nope')
    }) as never,
    meta: { label },
    retry: false,
  })
  await mutation.execute(undefined as never).catch(() => undefined)
}

afterEach(() => onlineManager.setOnline(true))

describe('StatusBanner', () => {
  it('says nothing while the polls are landing', async () => {
    const client = newClient()
    await landed(client)

    renderBanner(client)

    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  describe('how old is too old (LU2)', () => {
    const SECOND = 1000
    const MINUTE = 60 * SECOND

    beforeEach(() => jest.useFakeTimers())
    afterEach(() => {
      jest.useRealTimers()
      resetLiveStatusForTests()
    })

    const advance = (ms: number) =>
      act(async () => void (await jest.advanceTimersByTimeAsync(ms)))
    const line = () => screen.queryByRole('status')

    /** A page with one list, as every stock screen has; `answering = false` hangs its polls. */
    async function openList() {
      const poll = { answering: true, refusing: false }
      function List() {
        useQuery({
          queryKey: ['inventory'],
          queryFn: () => {
            if (poll.refusing) throw new APIError(404, 'NOT_FOUND', 'No such list')
            return poll.answering ? Promise.resolve('ok') : new Promise<string>(() => {})
          },
          refetchInterval: useListPollInterval(),
        })
        return null
      }
      render(
        <QueryClientProvider client={newClient()}>
          <StatusBanner />
          <List />
        </QueryClientProvider>
      )
      await advance(0)
      return poll
    }

    it('says nothing on an idle page for an hour while the stream is healthy', async () => {
      setLiveStatus('connected')
      await openList()

      for (let elapsed = 0; elapsed < 60 * MINUTE; elapsed += 15 * SECOND) {
        await advance(15 * SECOND)
        expect(line()).not.toBeInTheDocument()
      }
    })

    it('says so when the polls stop, however healthy the stream looks', async () => {
      setLiveStatus('connected')
      const poll = await openList()
      poll.answering = false

      await advance(5 * MINUTE + 30 * SECOND)
      expect(line()).not.toBeInTheDocument()

      await advance(MINUTE)
      expect(line()).toHaveTextContent('Last updated 6 minutes ago')
    })

    it('says so within about 90 s without a stream', async () => {
      const poll = await openList()
      poll.answering = false

      await advance(75 * SECOND)
      expect(line()).not.toBeInTheDocument()

      await advance(30 * SECOND)
      expect(line()).toHaveTextContent('Last updated 1 minute ago')
    })

    it('gives the faster poll its 90 s when the stream drops, not a warning at once', async () => {
      setLiveStatus('connected')
      const poll = await openList()
      poll.answering = false
      await advance(4 * MINUTE)

      act(() => setLiveStatus('disconnected'))
      expect(line()).not.toBeInTheDocument()
      await advance(45 * SECOND)
      // Still the same loss: giving up on connecting does not start the wait again
      act(() => setLiveStatus('failing'))
      await advance(30 * SECOND)
      expect(line()).not.toBeInTheDocument()

      await advance(30 * SECOND)
      expect(line()).toHaveTextContent('Last updated 5 minutes ago')
    })

    it('says nothing after a drop when the faster poll lands', async () => {
      setLiveStatus('connected')
      await openList()
      await advance(4 * MINUTE)

      act(() => setLiveStatus('disconnected'))

      for (let elapsed = 0; elapsed < 5 * MINUTE; elapsed += 15 * SECOND) {
        await advance(15 * SECOND)
        expect(line()).not.toBeInTheDocument()
      }
    })

    it('does not take the warning back because the stream drops too', async () => {
      setLiveStatus('connected')
      const poll = await openList()
      poll.answering = false
      await advance(7 * MINUTE)
      expect(line()).toBeInTheDocument()

      act(() => setLiveStatus('disconnected'))

      expect(line()).toBeInTheDocument()
    })

    it('says so when the server keeps refusing the poll, with the old list still up', async () => {
      const poll = await openList()
      poll.refusing = true

      await advance(105 * SECOND)

      expect(line()).toHaveTextContent('Last updated 1 minute ago')
    })

    it('says nothing on an idle page that never polls, like Settings', async () => {
      function Settings() {
        useQuery({ queryKey: ['icon-library', 'status'], queryFn: async () => 'ok' })
        return null
      }
      const client = newClient()
      // Left behind by the stock screen the cook came from
      await landed(client, 'inventory')
      render(
        <QueryClientProvider client={client}>
          <StatusBanner />
          <Settings />
        </QueryClientProvider>
      )

      for (let elapsed = 0; elapsed < 10 * MINUTE; elapsed += 15 * SECOND) {
        await advance(15 * SECOND)
        expect(line()).not.toBeInTheDocument()
      }
    })

    it('goes by the list on screen, not by something else that was just read', async () => {
      const client = newClient()
      function List() {
        useQuery({
          queryKey: ['inventory'],
          queryFn: () => new Promise<string>(() => {}),
          initialData: 'ok',
          refetchInterval: useListPollInterval(),
        })
        return null
      }
      render(
        <QueryClientProvider client={client}>
          <StatusBanner />
          <List />
        </QueryClientProvider>
      )
      await advance(2 * MINUTE)
      await act(() => landed(client, 'one-product'))

      expect(line()).toHaveTextContent('Last updated 2 minutes ago')
    })

    describe.each([
      ['up', 6 * MINUTE],
      ['down', 90 * SECOND],
    ] as const)('several lists, with the stream %s', (stream, limit) => {
      beforeEach(() => setLiveStatus(stream === 'up' ? 'connected' : 'disconnected'))

      type Answer = 'lands' | 'hangs' | 'is refused'

      /** A list that polls; `answers` says what becomes of its requests from now on. */
      function List({ name, answers, staleTime = 0 }: ListProps) {
        useQuery({
          queryKey: [name],
          queryFn: () => {
            const answer = answers[name]
            if (answer === 'is refused') throw new APIError(404, 'NOT_FOUND', 'No such list')
            return answer === 'lands' ? Promise.resolve('ok') : new Promise<string>(() => {})
          },
          refetchInterval: useListPollInterval(),
          staleTime,
        })
        return null
      }
      interface ListProps {
        name: string
        answers: Record<string, Answer>
        staleTime?: number
      }

      const page = (client: QueryClient, lists: ListProps[]) => (
        <QueryClientProvider client={client}>
          <StatusBanner />
          {lists.map((list) => (
            <List key={list.name} {...list} />
          ))}
        </QueryClientProvider>
      )

      it.each(['hangs', 'is refused'] as const)(
        'goes by the list that %s, not by the one that keeps landing',
        async (fate) => {
          const answers: Record<string, Answer> = { stock: 'lands', undo: 'lands' }
          render(
            page(newClient(), [
              { name: 'stock', answers },
              { name: 'undo', answers },
            ])
          )
          await advance(0)
          answers.stock = fate

          await advance(limit - 15 * SECOND)
          expect(line()).not.toBeInTheDocument()

          await advance(30 * SECOND)
          const minutes = stream === 'up' ? '6 minutes' : '1 minute'
          expect(line()).toHaveTextContent(`Last updated ${minutes} ago`)
        }
      )

      it('shows the age of the oldest when one hangs and another is refused', async () => {
        const answers: Record<string, Answer> = { stock: 'lands', undo: 'lands' }
        const client = newClient()
        render(
          page(client, [
            { name: 'stock', answers },
            { name: 'undo', answers },
          ])
        )
        await advance(0)
        answers.stock = 'hangs'
        await advance(MINUTE)
        // Read once more while the other is already stuck, so it is a minute newer
        await act(() => client.refetchQueries({ queryKey: ['undo'] }))
        answers.undo = 'is refused'

        await advance(limit + MINUTE + 15 * SECOND)

        const minutes = stream === 'up' ? '8 minutes' : '3 minutes'
        expect(line()).toHaveTextContent(`Last updated ${minutes} ago`)
      })

      /** The cook comes back to a page whose list was last read ten minutes ago. */
      async function reopen(answer: Answer) {
        const client = newClient()
        await landed(client, 'stock', Date.now() - 10 * MINUTE)
        const answers: Record<string, Answer> = { stock: answer, undo: 'lands' }
        const { rerender } = render(page(client, []))
        await advance(5 * SECOND)
        rerender(
          page(client, [
            { name: 'stock', answers },
            { name: 'undo', answers },
          ])
        )
      }

      it('says nothing about an old cached list while its first request is on the way', async () => {
        await reopen('hangs')
        expect(line()).not.toBeInTheDocument()

        await advance(60 * SECOND)
        expect(line()).not.toBeInTheDocument()
      })

      it.each(['hangs', 'is refused'] as const)(
        'says so within about 90 s of opening when the first request %s',
        async (fate) => {
          await reopen(fate)

          await advance(75 * SECOND)
          expect(line()).not.toBeInTheDocument()

          await advance(30 * SECOND)
          expect(line()).toHaveTextContent('Last updated 11 minutes ago')
        }
      )

      it('waits for the first poll when the cached list was fresh enough not to ask', async () => {
        // The product list: good for five minutes, so a page opened on a copy four minutes old
        // sends nothing until its first poll
        const client = newClient()
        await landed(client, 'products', Date.now() - 4 * MINUTE)
        const answers: Record<string, Answer> = { products: 'lands' }
        render(page(client, [{ name: 'products', answers, staleTime: 5 * MINUTE }]))

        for (let elapsed = 0; elapsed < 60 * MINUTE; elapsed += 15 * SECOND) {
          await advance(15 * SECOND)
          expect(line()).not.toBeInTheDocument()
        }
      })
    })

    it('is not put off by a stream that keeps dropping', async () => {
      setLiveStatus('connected')
      const poll = await openList()
      poll.answering = false

      for (let elapsed = 0; elapsed < 7 * MINUTE; elapsed += 40 * SECOND) {
        act(() => setLiveStatus('disconnected'))
        await advance(20 * SECOND)
        act(() => setLiveStatus('connected'))
        await advance(20 * SECOND)
      }

      expect(line()).toHaveTextContent('Last updated 7 minutes ago')
    })
  })

  it('says the server is not answering, and still leaves the stock on screen', async () => {
    const client = newClient()
    await landed(client)
    renderBanner(client)

    await act(async () => {
      await failed(client, 'receipts')
    })

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/Not reaching the kitchen server/i)
    expect(alert).toHaveTextContent(/showing stock from/i)
  })

  it('offers to try again, and clears when the server answers', async () => {
    const client = newClient()
    let reachable = false
    renderBanner(client)
    await act(async () => {
      // The same query, failing while the server is down and landing once it is back
      await client
        .fetchQuery({
          queryKey: ['inventory'],
          queryFn: async () => {
            if (!reachable) throw new NetworkError('Network request failed')
            return 'ok'
          },
        })
        .catch(() => undefined)
    })
    await screen.findByRole('alert')

    reachable = true
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
  })

  it('keeps a failed action where it can be seen, and retries it', async () => {
    const client = newClient()
    let runs = 0
    renderBanner(client)

    await act(async () => {
      await failedAction(client, 'Consume', () => {
        runs += 1
      })
    })

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Consume failed')
    fireEvent.click(screen.getByRole('button', { name: 'Retry Consume' }))
    await waitFor(() => expect(runs).toBe(2))
  })

  it('can be waved away when the cook has dealt with it', async () => {
    const client = newClient()
    renderBanner(client)
    await act(async () => {
      await failedAction(client, 'Consume')
    })
    await screen.findByRole('alert')

    fireEvent.click(screen.getByRole('button', { name: 'Dismiss Consume' }))

    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
  })

  it('leads with what failed when the server is also unreachable', async () => {
    // Both are true at once when the API goes down mid-tap; the failed tap is the actionable one.
    const client = newClient()
    renderBanner(client)

    await act(async () => {
      await failed(client)
      await failedAction(client, 'Consume')
    })

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Consume failed')
  })

  it('counts the rest when several things failed', async () => {
    const client = newClient()
    renderBanner(client)

    await act(async () => {
      for (const label of ['Consume', 'Save', 'Quick add', 'Clear']) {
        await failedAction(client, label)
      }
    })

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('and 1 more')
  })

  describe('display language (Post-MVP frontier item 13, phase 2)', () => {
    beforeEach(() => window.localStorage.setItem(LANGUAGE_KEY, 'fi'))
    afterEach(() => window.localStorage.clear())

    it('says the server is not answering, in Finnish', async () => {
      const client = newClient()
      await landed(client)
      renderBanner(client)

      await act(async () => {
        await failed(client, 'receipts')
      })

      const alert = await screen.findByRole('alert')
      expect(alert).toHaveTextContent('Ei yhteyttä keittiön palvelimeen')
      expect(screen.getByRole('button', { name: 'Yritä uudelleen' })).toBeInTheDocument()
    })

    it('names a failed action in Finnish', async () => {
      const client = newClient()
      renderBanner(client)

      await act(async () => {
        await failedAction(client, 'status.action.consume')
      })

      const alert = await screen.findByRole('alert')
      expect(alert).toHaveTextContent('Käyttö epäonnistui')
      expect(screen.getByRole('button', { name: 'Yritä uudelleen: Käyttö' })).toBeInTheDocument()
    })
  })
})

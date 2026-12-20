/**
 * Every action the app names when it fails, as the banner says it in Finnish (FI2). Each hook
 * is run for real against a server that fails, so a label that is not in the catalogue - or a
 * hook that still names itself in English - shows up here.
 */

import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { server, API_URL } from '@/test/msw/server'
import {
  useBulkInventoryMove,
  useConsumeInventoryItem,
  useCreateInventoryItem,
  useDeleteInventoryItem,
  useQuickAddInventoryItem,
  useUnconsumeInventoryItem,
  useUpdateInventoryItem,
} from '@/hooks/useInventory'
import { useConfirmReceipt } from '@/hooks/useReceipts'
import {
  useClearPurchasedShoppingItems,
  useCreateShoppingItem,
  useGenerateShoppingList,
  usePurchaseShoppingItem,
  useRemoveShoppingItem,
  useUpdateShoppingItem,
} from '@/hooks/useShopping'
import { useUndo } from '@/hooks/useUndo'
import { LANGUAGE_KEY, saveLanguage } from '@/lib/language'
import { StatusBanner } from '../StatusBanner'

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
beforeEach(() => {
  window.localStorage.setItem(LANGUAGE_KEY, 'fi')
  server.use(http.all(`${API_URL}/*`, () => new HttpResponse(null, { status: 500 })))
})
afterEach(() => {
  server.resetHandlers()
  window.localStorage.clear()
})
afterAll(() => server.close())

type Run = { mutate: (variables: never) => void }

function Action({ hook, variables }: { hook: () => Run; variables: unknown }) {
  const { mutate } = hook()
  return <button onClick={() => mutate(variables as never)}>go</button>
}

async function failing(hook: () => Run, variables: unknown) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={client}>
      <StatusBanner />
      <Action hook={hook} variables={variables} />
    </QueryClientProvider>
  )
  fireEvent.click(screen.getByRole('button', { name: 'go' }))
  return screen.findByRole('alert')
}

const ITEM = { id: 'i1', initial_quantity: 1 }

it.each<[string, () => unknown, unknown, string, string]>([
  ['useCreateInventoryItem', useCreateInventoryItem, {}, 'Lisäys', 'Add'],
  ['useQuickAddInventoryItem', useQuickAddInventoryItem, {}, 'Pikalisäys', 'Quick add'],
  ['useUpdateInventoryItem', useUpdateInventoryItem, { id: 'i1', data: {} }, 'Tallennus', 'Save'],
  ['useBulkInventoryMove', useBulkInventoryMove, { ids: ['i1'], event: 'discard' }, 'Tyhjennys', 'Clear'],
  ['useConsumeInventoryItem', useConsumeInventoryItem, { id: 'i1', data: { quantity: 1 } }, 'Käyttö', 'Consume'],
  ['useUnconsumeInventoryItem', useUnconsumeInventoryItem, ITEM, 'Palautus', 'Bring back'],
  ['useDeleteInventoryItem', useDeleteInventoryItem, 'i1', 'Poisto', 'Delete'],
  ['useUndo', useUndo, 'b1', 'Kumoaminen', 'Undo'],
  ['useCreateShoppingItem', useCreateShoppingItem, { data: {}, idempotencyKey: 'k' }, 'Lisäys', 'Add'],
  ['useUpdateShoppingItem', useUpdateShoppingItem, { id: 's1', data: {} }, 'Tallennus', 'Save'],
  ['usePurchaseShoppingItem', usePurchaseShoppingItem, { id: 's1', purchased: true, idempotencyKey: 'k' }, 'Ostetuksi merkitseminen', 'Bought'],
  ['useRemoveShoppingItem', useRemoveShoppingItem, { id: 's1', idempotencyKey: 'k' }, 'Poisto', 'Remove'],
  ['useClearPurchasedShoppingItems', useClearPurchasedShoppingItems, undefined, 'Ostettujen tyhjennys', 'Clear bought'],
  ['useGenerateShoppingList', useGenerateShoppingList, { sources: [], dry_run: true }, 'Listan luonti', 'Generate'],
  ['a hook that does not name itself', useConfirmReceipt, { id: 'r1', data: {} }, 'Toiminto', 'An action'],
])('%s fails in the language on screen', async (_name, hook, variables, finnish, english) => {
  const alert = await failing(hook as () => Run, variables)

  expect(alert).toHaveTextContent(`${finnish} epäonnistui`)
  expect(screen.getByRole('button', { name: `Yritä uudelleen: ${finnish}` })).toBeInTheDocument()
  expect(alert).not.toHaveTextContent(new RegExp(`\\b${english}\\b`))

  // The same banner, still up, when the cook changes the language
  act(() => saveLanguage('en'))
  expect(screen.getByRole('alert')).toHaveTextContent(`${english} failed`)
})

'use client'

import { useState } from 'react'
import Link from 'next/link'
import { ClearExpiredSheet, FridgeView, QuickAddSheet, UndoButton } from '@/components/inventory'
import { ReceiptsBanner } from '@/components/receipts'
import Button from '@/components/ui/Button'
import { useStockActions } from '@/hooks/useStockActions'
import { useT } from '@/lib/i18n'
import type { InventoryItem } from '@/types/inventory'

/**
 * The stock screen, drawn as a fridge (V3). A tile tap uses the item up and "…" opens its
 * sheet (`useStockActions`); an area opens its own grid at `/area/[id]`. The page takes the
 * height left under the app's bar and the fridge fills what the slim row of Undo and + Add
 * leaves, so nothing scrolls on the upright iPad (Q17, Q20).
 */
export default function Home() {
  const { finishItem, openMore, sheets } = useStockActions()
  const { t } = useT()
  const [adding, setAdding] = useState(false)
  // Held rather than re-derived: the confirm lists exactly what was on offer when it opened,
  // so a background refetch cannot change what the cook is agreeing to throw away.
  const [clearing, setClearing] = useState<InventoryItem[] | null>(null)

  return (
    // The fridge stands on a light beige wall (Q29); the token turns warm dark in the dark theme
    <div className="flex min-h-0 flex-1 flex-col bg-fridge-scene">
      {/* No visible title (Q20): the app's bar already says where this is, and the height goes
          to the fridge. Compact recipes entry, Undo, and + Add share one slim touch row. */}
      <header className="flex items-center justify-end gap-2 px-4 pt-2 sm:gap-3">
        <h1 className="sr-only">Kyokki</h1>
        <Link
          href="/recipes?filter=cookable"
          className="mr-auto inline-flex min-h-touch items-center justify-center rounded-ui border border-ui-border bg-white px-3 text-sm font-medium text-ui-text shadow-ui-xs transition-all duration-ui hover:bg-ui-bg-secondary active:bg-ui-bg-tertiary focus:outline-none focus:ring-2 focus:ring-primary-500 focus:ring-offset-2 dark:border-ui-dark-border dark:bg-ui-dark-bg dark:text-ui-dark-text dark:shadow-ui-dark-xs dark:hover:bg-ui-dark-bg-secondary dark:active:bg-ui-dark-bg-tertiary no-select"
        >
          {t('home.whatToCook')}
        </Link>
        <UndoButton />
        <Button onClick={() => setAdding(true)}>{t('home.add')}</Button>
      </header>
      <main className="flex min-h-0 flex-1 flex-col px-4 pb-3 pt-2">
        <ReceiptsBanner />
        <FridgeView onConsume={finishItem} onMore={openMore} onClearExpired={setClearing} />
      </main>
      {sheets}
      <QuickAddSheet open={adding} onClose={() => setAdding(false)} />
      <ClearExpiredSheet
        items={clearing ?? []}
        open={clearing !== null}
        onClose={() => setClearing(null)}
      />
    </div>
  )
}

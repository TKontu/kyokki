'use client'

/**
 * An address that leads nowhere (FI3). Shown inside the app shell in place of Next's own page,
 * which is English only and has no way back.
 */

import Link from 'next/link'
import { useT } from '@/lib/i18n'

export default function NotFound() {
  const { t } = useT()
  return (
    <main className="flex min-h-[60vh] flex-col items-center justify-center gap-4 px-6 py-10 text-center">
      <h1 className="text-xl font-semibold text-ui-text dark:text-ui-dark-text">
        {t('notFound.title')}
      </h1>
      <Link
        href="/"
        className={
          'inline-flex min-h-touch items-center rounded-ui border border-ui-border px-4 ' +
          'font-medium text-ui-text hover:bg-ui-bg-secondary dark:border-ui-dark-border ' +
          'dark:text-ui-dark-text dark:hover:bg-ui-dark-bg-secondary'
        }
      >
        {t('notFound.back')}
      </Link>
    </main>
  )
}

'use client'

/**
 * AppShell (MVP-P1)
 * The one persistent piece of navigation. A bar across the top below `lg` (1024 px) - which is
 * how the iPad, mounted upright at 810×1080 (Q17), sees it - and a narrow rail down the left
 * on anything wider. Pages keep their own header and their own actions.
 *
 * Settings is not a destination (Q33): it sits behind an unobtrusive "⋯" at the bar's far end
 * (the rail's foot), for the few things a kitchen changes once.
 */

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useT } from '@/lib/i18n'
import { StatusBanner } from './StatusBanner'

interface Destination {
  href: string
  /** A key into `lib/i18n` (Post-MVP frontier item 13, phase 2), not the label itself: the
   * array is module scope, built once, so the text has to be resolved per render instead. */
  labelKey: string
  icon: string
  /** Sub-routes that belong to this destination, e.g. a receipt opened from the list. */
  owns?: (pathname: string) => boolean
}

export const DESTINATIONS: Destination[] = [
  { href: '/', labelKey: 'shell.nav.stock', icon: '🧊' },
  // The iPad's first view onto the shopping list (frontier item 5); the API and the agent CLI
  // have used it since MVP.
  { href: '/shopping', labelKey: 'shell.nav.shopping', icon: '🛒' },
  // Native recipes (RC7): list at /recipes and recipe details at /recipes/<id>.
  {
    href: '/recipes',
    labelKey: 'shell.nav.recipes',
    icon: '📖',
    owns: (pathname) => pathname.startsWith('/recipes'),
  },
  // No Scan (Q32): scanning starts from Receipts, which links to /scan
  {
    href: '/receipts',
    labelKey: 'shell.nav.receipts',
    icon: '🧾',
    // /receipt/<id> is a receipt opened from this list
    owns: (pathname) => pathname.startsWith('/receipt'),
  },
  // The catalog (Q11). Until it existed the product editor could only be reached from an
  // item that happened to be in stock, so most products could not be corrected at all.
  { href: '/products', labelKey: 'shell.nav.products', icon: '🏷️' },
  // What left the kitchen, and the waste it cost (2026-09-22). The only screen that lists
  // items no longer in stock, which is what makes "Put it back" reachable at all.
  { href: '/gone', labelKey: 'shell.nav.gone', icon: '🗑️' },
]

export function isActive(destination: Destination, pathname: string): boolean {
  if (pathname === destination.href) return true
  return destination.owns?.(pathname) ?? false
}

const linkClass = [
  'flex min-h-touch-lg flex-1 flex-col items-center justify-center gap-0.5 rounded-ui',
  'px-2 py-2 text-xs font-medium no-select lg:flex-none',
  'text-ui-text-secondary dark:text-ui-dark-text-secondary',
  'hover:bg-ui-bg-secondary dark:hover:bg-ui-dark-bg-secondary',
].join(' ')

const activeClass =
  'bg-primary-50 text-primary-700 dark:bg-ui-dark-bg-tertiary dark:text-primary-200'

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() ?? '/'
  const { t } = useT()

  return (
    <div className="flex min-h-screen flex-col bg-ui-bg dark:bg-ui-dark-bg lg:flex-row">
      <nav
        aria-label={t('shell.nav.main')}
        className={[
          'flex shrink-0 gap-1 border-ui-border bg-ui-bg-secondary p-1',
          'dark:border-ui-dark-border dark:bg-ui-dark-bg-secondary',
          'border-b lg:w-20 lg:flex-col lg:border-b-0 lg:border-r lg:p-2',
          'pl-[env(safe-area-inset-left)] pt-[env(safe-area-inset-top)] lg:pt-2',
          // Viewport-high and pinned (Q33's "..." is the rail's foot): below `lg` the bar
          // scrolls with the page as it always has, but on a long page (Products, Gone,
          // Receipts) in landscape an un-pinned rail put "..." at the end of the document,
          // reachable only by scrolling all the way down.
          'lg:sticky lg:top-0 lg:h-screen lg:self-start',
        ].join(' ')}
      >
        {DESTINATIONS.map((destination) => {
          const active = isActive(destination, pathname)
          return (
            <Link
              key={destination.href}
              href={destination.href}
              aria-current={active ? 'page' : undefined}
              className={`${linkClass} ${active ? activeClass : ''}`}
            >
              <span aria-hidden="true" className="text-xl leading-none">
                {destination.icon}
              </span>
              {t(destination.labelKey)}
            </Link>
          )
        })}
        <Link
          href="/settings"
          aria-label={t('shell.nav.more')}
          title={t('shell.nav.settings')}
          aria-current={pathname === '/settings' ? 'page' : undefined}
          className={[
            'ml-auto flex min-h-touch min-w-touch shrink-0 items-center justify-center self-center',
            'rounded-full text-2xl leading-none no-select lg:ml-0 lg:mt-auto lg:self-center',
            'text-ui-text-tertiary hover:bg-ui-bg-tertiary dark:text-ui-dark-text-tertiary',
            'dark:hover:bg-ui-dark-bg-tertiary focus:outline-none focus-visible:ring-2',
            'focus-visible:ring-primary-400',
            pathname === '/settings' ? 'bg-ui-bg-tertiary dark:bg-ui-dark-bg-tertiary' : '',
          ].join(' ')}
        >
          <span aria-hidden="true">⋯</span>
        </Link>
      </nav>
      {/* A column, so a page can take the height left under the bar: the fridge fills it */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Above every screen, and silent unless something is wrong (H45) */}
        <StatusBanner />
        {children}
      </div>
    </div>
  )
}

export default AppShell

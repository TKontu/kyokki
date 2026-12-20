/**
 * The build this server runs, for pages that may be older than it (LU1, `lib/appVersion.ts`).
 * Outside `/api`, which is rewritten to the backend and token-guarded.
 */

/** Or Next would answer from a copy made at build time, with headers that allow caching. */
export const dynamic = 'force-dynamic'

export function GET(): Response {
  return Response.json(
    { buildId: process.env.KYOKKI_BUILD_ID ?? null },
    { headers: { 'Cache-Control': 'no-store' } }
  )
}

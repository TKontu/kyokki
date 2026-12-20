/**
 * @jest-environment node
 */
import { GET, dynamic } from '../route'
import { config as middlewareConfig } from '@/middleware'
import { VERSION_PATH } from '@/lib/appVersion'

const original = process.env.KYOKKI_BUILD_ID

afterEach(() => {
  if (original === undefined) delete process.env.KYOKKI_BUILD_ID
  else process.env.KYOKKI_BUILD_ID = original
})

describe('GET /version', () => {
  it('names the running build, and may not be cached on the way', async () => {
    process.env.KYOKKI_BUILD_ID = 'build-1'
    const response = GET()
    expect(response.status).toBe(200)
    expect(await response.json()).toEqual({ buildId: 'build-1' })
    expect(response.headers.get('cache-control')).toBe('no-store')
    expect(dynamic).toBe('force-dynamic')
  })

  it('is not under /api, which is rewritten to the backend', () => {
    expect(VERSION_PATH).toBe('/version')
    expect(middlewareConfig.matcher).toEqual(['/api/:path*'])
  })
})

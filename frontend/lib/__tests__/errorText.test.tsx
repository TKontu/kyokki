/**
 * One error, one text (FI2): the rule every call site shares. The sites themselves are in
 * `app/__tests__/error-texts.test.tsx`.
 */

import { readFileSync } from 'fs'
import { join } from 'path'
import { act, renderHook } from '@testing-library/react'
import { APIError, NetworkError } from '@/lib/api/errors'
import { en } from '@/lib/i18n/en'
import { fi } from '@/lib/i18n/fi'
import { saveLanguage } from '@/lib/language'
import { useErrorText } from '../errorText'

const FALLBACK = 'the fallback'
const text = () => renderHook(() => useErrorText()).result

beforeEach(() => window.localStorage.clear())

describe('useErrorText in English', () => {
  it.each([
    ['a 4xx says what the server said', new APIError(409, 'undo_stale', 'Server'), 'Server'],
    ['a 5xx does not', new APIError(500, 'UNKNOWN_ERROR', 'Server'), FALLBACK],
    ['a 4xx with nothing to say', new APIError(400, 'UNKNOWN_ERROR', ''), FALLBACK],
    ['no network', new NetworkError('fetch failed'), FALLBACK],
    ['something that is not an error', 'odd', FALLBACK],
  ])('%s', (_name, error, expected) => {
    expect(text().current(error, FALLBACK)).toBe(expected)
  })

  it('shows more where a screen always has', () => {
    const server = new APIError(504, 'model_timeout', 'Too slow')
    const network = new NetworkError('Network down')

    expect(text().current(server, FALLBACK, 'api')).toBe('Too slow')
    expect(text().current(network, FALLBACK, 'api')).toBe(FALLBACK)
    expect(text().current(network, FALLBACK, 'any')).toBe('Network down')
  })
})

describe('useErrorText in Finnish', () => {
  beforeEach(() => window.localStorage.setItem('kyokki.language', 'fi'))

  it.each([
    ['a known code', new APIError(409, 'undo_stale', 'Server'), fi.errors.undo_stale],
    ['a known code on a 5xx', new APIError(504, 'model_timeout', 'Server'), fi.errors.model_timeout],
    ['an unknown code', new APIError(409, 'from_the_future', 'Server'), FALLBACK],
    ['a code that only looks like a path', new APIError(409, 'x.y', 'Server'), FALLBACK],
    ['no code', new APIError(400, 'UNKNOWN_ERROR', 'Server'), FALLBACK],
    ['no network', new NetworkError('fetch failed'), FALLBACK],
  ])('%s', (_name, error, expected) => {
    for (const english of ['client', 'api', 'any'] as const) {
      expect(text().current(error, FALLBACK, english)).toBe(expected)
    }
  })

  it('follows a change of language', () => {
    const result = text()
    const error = new APIError(409, 'undo_stale', 'Server')
    expect(result.current(error, FALLBACK)).toBe(fi.errors.undo_stale)

    act(() => saveLanguage('en'))

    expect(result.current(error, FALLBACK)).toBe('Server')
  })
})

describe('the catalogues and the server', () => {
  // Read from the server's own source: a code added there and forgotten here would reach the
  // cook as the fallback, and nothing else would notice.
  const source = readFileSync(
    join(__dirname, '../../../backend/app/api/errors.py'),
    'utf8'
  )
  const members = source.split('class ErrorCode(StrEnum):')[1].split('\ndef ')[0]
  const codes = Array.from(members.matchAll(/^ {4}[A-Z_]+ = "([a-z_]+)"$/gm), (m) => m[1])

  it('finds the codes', () => expect(codes.length).toBeGreaterThan(20))

  it.each(codes)('have a text for %s', (code) => {
    expect((en.errors as Record<string, string>)[code]).toEqual(expect.any(String))
    expect((fi.errors as Record<string, string>)[code]).toEqual(expect.any(String))
  })
})

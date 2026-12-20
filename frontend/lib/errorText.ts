'use client'

/**
 * The text to show for an error (FI2): the one place that decides what a cook reads when
 * something was refused or failed.
 *
 * - **Finnish** shows the app's own text for a code it knows (`errors` in `lib/i18n`), and the
 *   caller's fallback for everything else. The server writes English, so its message is never
 *   shown.
 * - **English** shows the server's message for a refusal (4xx) - it is written for people and
 *   can be more exact than any text here - and the fallback for a server or network failure.
 *
 * A call site passes its error and a fallback that says what failed, and shows what comes back.
 * Nothing on a screen reads `error.message` itself.
 */

import { useCallback } from 'react'
import { isAPIError } from '@/lib/api/errors'
import { useT } from '@/lib/i18n'

/**
 * Whose message English may show: a refusal's (`client`), any answer's from the server
 * (`api`: a model that timed out says so in a 504), or whatever the error says (`any`).
 */
export type EnglishMessages = 'client' | 'api' | 'any'

export type ErrorText = (error: unknown, fallback: string, english?: EnglishMessages) => string

function englishMessage(error: unknown, english: EnglishMessages): string {
  if (isAPIError(error)) return error.status < 500 || english !== 'client' ? error.message : ''
  return english === 'any' && error instanceof Error ? error.message : ''
}

export function useErrorText(): ErrorText {
  const { t, language } = useT()
  return useCallback<ErrorText>(
    (error, fallback, english = 'client') => {
      if (language === 'en') return englishMessage(error, english) || fallback
      if (!isAPIError(error)) return fallback
      const key = `errors.${error.code}`
      const text = t(key)
      // `t` answers with the key itself when there is no such text
      return text === key ? fallback : text
    },
    [t, language]
  )
}

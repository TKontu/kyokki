/**
 * An address that leads nowhere (FI3): Next's own 404 page is English only, and has no way back
 * on a Home Screen app without an address bar.
 */

import React from 'react'
import { render, screen } from '@testing-library/react'
import { LANGUAGE_KEY } from '@/lib/language'
import NotFound from '../not-found'

afterEach(() => window.localStorage.clear())

describe('app/not-found.tsx', () => {
  it.each([
    ['en', 'This page could not be found.', 'Back to the fridge'],
    ['fi', 'Tätä sivua ei löytynyt.', 'Takaisin jääkaapille'],
  ])('says so in the chosen language, with a way back to the fridge: %s', (language, text, back) => {
    window.localStorage.setItem(LANGUAGE_KEY, language)
    render(<NotFound />)

    expect(screen.getByRole('heading', { name: text })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: back })).toHaveAttribute('href', '/')
  })
})

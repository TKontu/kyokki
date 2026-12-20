import { randomUUID } from 'node:crypto'
import { PHASE_PRODUCTION_BUILD } from 'next/constants.js'

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',

  // Same-origin API: the browser calls /api/* on the frontend origin and Next.js
  // proxies it to the backend. In production the destination is the compose
  // service name (set via the API_INTERNAL_URL build arg); in `next dev` it is
  // the local uvicorn. Standalone output inlines this config at build time, so
  // the value must be known when the image is built.
  async rewrites() {
    const api = process.env.API_INTERNAL_URL ?? 'http://localhost:8000'
    return [{ source: '/api/:path*', destination: `${api}/api/:path*` }]
  },
};

/**
 * A production build also gets an ID of its own, compiled into the browser and the server code
 * alike, so an open page can tell that the server has moved on (LU1, lib/appVersion.ts). Next
 * evaluates this file in several processes per build: the first one makes the ID and the others
 * inherit it through the environment. `next dev` has none, which turns the check off.
 */
export default function config(phase) {
  if (phase !== PHASE_PRODUCTION_BUILD) return nextConfig
  process.env.KYOKKI_BUILD_ID ||= randomUUID()
  return { ...nextConfig, env: { KYOKKI_BUILD_ID: process.env.KYOKKI_BUILD_ID } }
}

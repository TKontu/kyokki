/**
 * @jest-environment node
 */
// LU1: the build ID is made in next.config.mjs. Node evaluates the real file here, as a
// build does: jest would transform it, and a build evaluates it in several processes.
import { execFileSync } from 'node:child_process'
import path from 'node:path'

function buildIdIn(phase: string, env: Record<string, string> = {}): string | null {
  const script = `
    const { default: config } = await import(${JSON.stringify(path.resolve('next.config.mjs'))})
    const resolved = typeof config === 'function' ? await config(${JSON.stringify(phase)}, {}) : config
    console.log(JSON.stringify([resolved.env?.KYOKKI_BUILD_ID ?? null, process.env.KYOKKI_BUILD_ID ?? null, resolved.output]))
  `
  const { KYOKKI_BUILD_ID: _ignored, ...inherited } = process.env
  const out = execFileSync(process.execPath, ['--input-type=module', '-e', script], {
    env: { ...inherited, ...env } as NodeJS.ProcessEnv,
    encoding: 'utf8',
  })
  const [compiledIn, shared, output] = JSON.parse(out)
  expect(output).toBe('standalone')
  if (compiledIn !== null) expect(shared).toBe(compiledIn)
  return compiledIn
}

describe('the build ID in next.config.mjs', () => {
  it('differs between builds', () => {
    const one = buildIdIn('phase-production-build')
    expect(one).toEqual(expect.stringMatching(/\S/))
    expect(buildIdIn('phase-production-build')).not.toBe(one)
  })

  it('is the one the parent process made, in every worker of a build', () => {
    expect(buildIdIn('phase-production-build', { KYOKKI_BUILD_ID: 'from-parent' })).toBe(
      'from-parent'
    )
  })

  it('does not exist in next dev', () => {
    expect(buildIdIn('phase-development-server')).toBeNull()
    expect(buildIdIn('phase-development-server', { KYOKKI_BUILD_ID: 'stray' })).toBeNull()
  })
})

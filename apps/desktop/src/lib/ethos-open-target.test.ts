import { describe, expect, it } from 'vitest'

import {
  normalizeEthosOpenString,
  pathFromEthosDeepLink,
  pathFromOpenDeepLink,
  resolveEthosOpenPath
} from './ethos-open-target'

describe('normalizeEthosOpenString', () => {
  it('accepts hash-router paths and strips a leading hash', () => {
    expect(normalizeEthosOpenString('/index-network/intent/1')).toBe('/index-network/intent/1')
    expect(normalizeEthosOpenString('#/index-network/intent/1')).toBe('/index-network/intent/1')
  })

  it('maps plugin-scoped ethos:// deep links to the same path', () => {
    expect(normalizeEthosOpenString('ethos://index-network/intent/1')).toBe('/index-network/intent/1')
    expect(normalizeEthosOpenString('ethos://index-network/intent/1?focus=true')).toBe(
      '/index-network/intent/1?focus=true'
    )
  })

  it('maps ethos://open/… deep links by stripping the open host', () => {
    expect(normalizeEthosOpenString('ethos://open/index-network/intent/1')).toBe('/index-network/intent/1')
    expect(normalizeEthosOpenString('ethos://open/settings/plugins')).toBe('/settings/plugins')
  })

  it('rejects reserved ethos kinds and unsafe paths', () => {
    expect(normalizeEthosOpenString('ethos://blueprint/morning-brief')).toBeNull()
    expect(normalizeEthosOpenString('ethos://plugin/install')).toBeNull()
    expect(normalizeEthosOpenString('https://example.com/x')).toBeNull()
    expect(normalizeEthosOpenString('/../etc/passwd')).toBeNull()
    expect(normalizeEthosOpenString('index-network')).toBeNull()
  })
})

describe('resolveEthosOpenPath', () => {
  it('merges structured path + params', () => {
    expect(resolveEthosOpenPath({ path: '/index-network/intent/1', params: { focus: 'true' } })).toBe(
      '/index-network/intent/1?focus=true'
    )
  })

  it('resolves href the same as a bare string', () => {
    expect(resolveEthosOpenPath({ href: 'ethos://index-network/intent/1' })).toBe('/index-network/intent/1')
  })
})

describe('pathFromEthosDeepLink', () => {
  it('builds the navigate path from a plugin-scoped deep-link payload', () => {
    expect(pathFromEthosDeepLink('index-network', 'intent/1')).toBe('/index-network/intent/1')
  })

  it('builds the navigate path from ethos://open/… payloads', () => {
    expect(pathFromOpenDeepLink('index-network/intent/1')).toBe('/index-network/intent/1')
    expect(pathFromEthosDeepLink('open', 'agent/42')).toBe('/agent/42')
  })

  it('ignores reserved kinds', () => {
    expect(pathFromEthosDeepLink('blueprint', 'morning-brief')).toBeNull()
    expect(pathFromEthosDeepLink('plugin', 'install')).toBeNull()
  })
})

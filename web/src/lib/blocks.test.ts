import { describe, expect, it } from 'vitest'
import { blocksFor } from './blocks'
import type { ContestResult, Manifest } from './types'

const manifest = {
  elections: [{ id: 'old', vintage: 'prec2016' }],
  vintages: [{ id: 'prec2016', pmtiles: 'geo/prec2016.pmtiles' }],
} as unknown as Manifest
const result = (geography: string) => ({ election_id: 'old', geography }) as ContestResult

describe('blocksFor', () => {
  it('follows the loaded result, not the control that asked for it', () => {
    expect(blocksFor(manifest, result('county'))).toEqual(
      { id: 'counties', geography: 'county', tiles: '/data/geo/counties.pmtiles' })
    expect(blocksFor(manifest, result('precinct'))).toEqual(
      { id: 'prec2016', geography: 'precinct', tiles: '/data/geo/prec2016.pmtiles' })
  })
})

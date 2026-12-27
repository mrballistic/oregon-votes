import { describe, expect, it } from 'vitest'
import type { OutlineUnit } from '@/map/outlines'
import { reach } from './reach'

const county = (id: string, w: number): OutlineUnit => ({ id, name: id, center: [w, 30], bbox: [w, 30, w + 1, 31], rings: [] })
const counties = [county('41001', -100), county('41003', -99), county('41005', -98), county('41007', -97), county('41009', -96)]

describe('reach', () => {
  it('is the box around the places that voted in a local contest', () => {
    expect(reach(['41003', '41005'], counties)).toEqual([-99, 30, -97, 31])
  })
  it('finds the counties of precincts', () => {
    expect(reach(['prec2024:41003-0101', 'prec2024:41003-0102'], counties)).toEqual([-99, 30, -98, 31])
  })
  it('is nothing for a contest across most of the state', () => {
    expect(reach(counties.slice(0, 4).map((c) => c.id), counties)).toBeNull()
  })
  it('is nothing before the counties load', () => { expect(reach(['41001'], [])).toBeNull() })
})

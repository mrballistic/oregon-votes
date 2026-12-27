import { expect, it } from 'vitest'
import type { OutlineUnit } from '@/map/outlines'
import { findable } from './find'

const square = (id: string, name: string, w: number): OutlineUnit => ({
  id, name, center: [w + 0.5, 0.5], bbox: [w, 0, w + 1, 1], rings: [[w, 0, w + 1, 0, w + 1, 1, w, 1, w, 0]],
})

it('finds counties by name and cities by the county they are in', () => {
  const found = findable([square('41051', 'Multnomah', 0), square('41003', 'Andrews', 1)], [
    { name: 'Houston', lon: 0.5, lat: 0.5 }, { name: 'Atlantis', lon: 50, lat: 50 },
  ])
  expect(found).toEqual([
    { key: '41003', title: 'Andrews County', county: '41003' },
    { key: '41051', title: 'Multnomah County', county: '41051' },
    { key: 'Houston', title: 'Houston, Multnomah County', county: '41051' },
  ])
})

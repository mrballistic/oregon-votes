import type { Election } from './types'

export interface Tick {
  id: string
  /** Position from 0 to 1, by date. */
  at: number
  /** None for a special election, or a primary held for one: every regular election is in an even year. */
  year: string | null
  election: Election
}

export function ticks(elections: readonly Election[]): Tick[] {
  const times = elections.map((e) => Date.parse(e.date))
  const first = times[0] ?? 0
  const span = (times.at(-1) ?? 0) - first
  return elections.map((election, i) => ({
    id: election.id,
    at: span ? ((times[i] ?? 0) - first) / span : 0.5,
    year: election.type.startsWith('special') || Number(election.date.slice(0, 4)) % 2 ? null : election.date.slice(0, 4),
    election,
  }))
}

export const nearest = (list: readonly Tick[], at: number): Tick | undefined =>
  list.toSorted((a, b) => Math.abs(a.at - at) - Math.abs(b.at - at))[0]

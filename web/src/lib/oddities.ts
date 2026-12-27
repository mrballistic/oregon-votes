/** Mistakes and surprises found in the source records, newest election first. Add to this list when a check turns one up. */
export interface Oddity {
  title: string
  text: string
}

export const ODDITIES: readonly Oddity[] = [
  {
    title: '2024: 632 votes missing in Lane County',
    text: 'The New York Times precinct map has 632 fewer votes for minor candidates and write-ins in Lane County than the state’s abstract, and one too many in Lincoln County. Harris and Trump match in every county. County figures here are the state’s.',
  },
  {
    title: '2018: two candidates counted twice',
    text: 'In eight counties, OpenElections’ precinct file for Governor adds up to exactly double the official votes for Patrick Starnes and Chris Henry. It was used only as a cross-check, so nothing on the map is affected.',
  },
  {
    title: '2016: one vote in the wrong county',
    text: 'In the US Senate race, the precinct map has one write-in vote in Sherman County that the state counts in Wasco County. Every other county total for 2016, 2018 and 2020 matches.',
  },
  {
    title: '2016: a candidate’s name misspelled',
    text: 'The precinct map labels Jeff Gudman’s votes for Treasurer “DUG” where every other candidate gets the first three letters of their surname. The votes match his county totals, so they are his.',
  },
  {
    title: '2012: 100 votes lost in typing',
    text: 'OpenElections has 152 votes for Will Christensen for President in Jackson County, and the state’s abstract has 252. Only 252 makes the state’s column add up.',
  },
  {
    title: '1998: a blank that means zero',
    text: 'The abstract leaves Hood River County’s write-in votes blank in the Democratic primary for Governor. The printed total shows there were none.',
  },
  {
    title: '1994: the same race counted twice',
    text: 'The race for US House District 1 was so close that it was recounted. The abstract prints a second table, and this site uses that one.',
  },
]

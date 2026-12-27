<script setup lang="ts">
import { computed } from 'vue'
import TextPage from '@/components/TextPage.vue'
import { useAsync } from '@/composables/useAsync'
import { data } from '@/lib/data'
import { formatDate, formatVotes } from '@/lib/format'
import { ODDITIES } from '@/lib/oddities'

const manifest = useAsync(() => data.manifest())
const check = useAsync(() => data.reconciliation())

const contestName = (election: string, contest: string): string => {
  const found = manifest.value.value?.elections.find((e) => e.id === election)
  return `${found?.contests.find((c) => c.id === contest)?.name ?? contest}, ${election.slice(0, 4)}`
}
const rows = computed(() => check.value.value?.rows ?? [])
const within = computed(() => rows.value.filter((r) => Math.abs(r.pct_diff) <= 0.1).length)
const difference = (pct: number): string =>
  Math.abs(pct) < 0.0005 ? '0%' : `${pct > 0 ? '+' : '−'}${Math.abs(pct).toFixed(3)}%`
const sourceName = (id: string): string => manifest.value.value?.sources.find((s) => s.id === id)?.name ?? id
const LINKS = [['reading', 'Reading the map'], ['counting', 'Where the votes come from'], ['districts', 'District estimates'], ['checks', 'How the totals check out'], ['sources', 'Sources'], ['oddities', 'Oddities in the data']] as const
</script>

<template>
  <TextPage title="Sources and methods">
    <template #lede>Unofficial. For official results, see the <a href="https://sos.oregon.gov/elections/Pages/electionhistory.aspx">Oregon Secretary of State</a>.</template>
    <template #nav><nav aria-label="On this page"><a v-for="[id, name] in LINKS" :key="id" :href="`#${id}`">{{ name }}</a></nav></template>

    <section id="reading">
      <h2>Reading the map</h2>
      <p><strong>Height is votes cast.</strong> A county with ten times the votes stands ten times as tall, so the map shows voters as well as land. The scale is the same in every election, which is why the cities rise as you move through the years. Blocks get shorter as you zoom in, all at the same rate, to keep city precincts in view.</p>
      <p><strong>Color is who won, and by how much.</strong> The winner’s color grows stronger at leads of 5, 15, 30 and 50 points over second place. In primaries, each candidate gets a color instead, because everyone on the ballot shares a party.</p>
      <p>Gray means no votes for that contest in that place, or a tie. A US House race, for example, covers only its own district.</p>
    </section>

    <section id="counting">
      <h2>Where the votes come from</h2>
      <p>County results come from the state’s own abstract of votes for each election, from 1992 to November 2026. Some of the older ones are scans, and those tables were typed in by hand. Every column of every table, read or typed, had to add up to the total printed under it.</p>
      <p><strong>Precinct maps cover four elections:</strong> November 2016, 2018, 2020 and 2024. The first three come from the Voting and Election Science Team, with the statewide races on each ballot. The 2024 map comes from <a href="https://github.com/nytimes/presidential-precinct-map-2024">The New York Times</a> and has President only, with everyone but the two major candidates counted together.</p>
      <p><strong>Each map has its own precinct lines.</strong> Counties redraw and renumber precincts between elections, so a precinct can’t be followed from one map to the next. Its panel shows the history of its county instead.</p>
      <p>The map has the partisan statewide offices and US House. Judges, ballot measures, the Labor Commissioner after 1994 (when the office became nonpartisan) and the Legislature’s own races are left out. Primaries run from 1996 to 2026, for the Democratic and Republican parties.</p>
      <p>“Write-In” is every write-in vote the state did not list by name.</p>
    </section>

    <section id="districts">
      <h2>District estimates</h2>
      <p>To run an election through a set of districts, each precinct’s votes go to the district that contains it. When a line cuts through a precinct, its votes are split by land area. That assumes voters are spread evenly across the precinct, which is roughly right for small city precincts and less so for large rural ones.</p>
      <p>These are statewide races counted by district. They are not the results of the district’s own elections, where the candidates were different.</p>
      <p>Only the four elections with precinct maps can be run through districts. The others have county results only, and an estimate from those would need a plan that splits no county.</p>
    </section>

    <section id="checks">
      <h2>How the totals check out</h2>
      <p v-if="check.failed.value" role="alert">The comparison failed to load. <button type="button" class="retry" @click="check.retry">Retry</button></p>
      <template v-else-if="rows.length">
        <p>County figures are the official ones. Precincts are added up and compared with them, for every race and candidate, statewide and in each county. Of {{ rows.length }} statewide totals, {{ within }} are within 0.1%.</p>
        <p>The county figures were also compared with those OpenElections volunteers typed from the same reports. Their county files run from 2000 to 2026 with some gaps, and all but one number in them matches.</p>
        <details>
          <summary>See all {{ rows.length }} comparisons</summary>
          <div class="scroll" tabindex="0" role="region" aria-label="Comparison with official totals">
            <table>
              <thead><tr><th scope="col">Contest</th><th scope="col">Candidate</th><th scope="col">Published here</th><th scope="col">Official</th><th scope="col">Difference</th><th scope="col">Official source</th></tr></thead>
              <tbody>
                <tr v-for="r in rows" :key="`${r.election_id}${r.contest_id}${r.candidate}`">
                  <td>{{ contestName(r.election_id, r.contest_id) }}</td><th scope="row">{{ r.candidate }}</th>
                  <td class="n">{{ formatVotes(r.published) }}</td><td class="n">{{ formatVotes(r.comparison) }}</td><td class="n">{{ difference(r.pct_diff) }}</td>
                  <td>{{ sourceName(r.comparison_source) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
      </template>
    </section>

    <div class="pair">
      <section id="sources">
        <h2>Sources</h2>
        <p v-if="manifest.failed.value" role="alert">The source list failed to load. <button type="button" class="retry" @click="manifest.retry">Retry</button></p>
        <dl v-else>
          <div v-for="s in manifest.value.value?.sources" :key="s.id">
            <dt><a :href="s.url">{{ s.name }}</a></dt>
            <dd>{{ s.years }}</dd>
            <dd class="soft">{{ s.terms }}{{ s.retrieved ? `. Retrieved ${formatDate(s.retrieved)}` : '' }}</dd>
          </div>
        </dl>
        <p class="soft">The code that builds this data is <a href="https://github.com/mrballistic/oregon-votes">on GitHub</a>.
          <template v-if="manifest.value.value">Data built {{ formatDate(manifest.value.value.build_date.slice(0, 10)) }}.</template></p>
      </section>
      <section id="oddities">
        <h2>Oddities in the data</h2>
        <p>Election records are made by people, and some have mistakes. These turned up while checking one source against another.</p>
        <dl>
          <div v-for="{ title, text } in ODDITIES" :key="title">
            <dt>{{ title }}</dt>
            <dd>{{ text }}</dd>
          </div>
        </dl>
      </section>
    </div>
  </TextPage>
</template>

<style scoped>
summary { min-height: 44px; display: inline-flex; align-items: center; cursor: pointer; font-weight: 600; color: var(--link); }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; font-size: 0.9375rem; min-width: 760px; }
th, td { padding: 7px 20px 7px 0; border-bottom: 1px solid var(--line); text-align: left; font-weight: 400; }
thead th { font-weight: 600; }
.n { text-align: right; }
dl { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 24px 40px; margin-bottom: 28px; }
dt { font-weight: 600; }
dd { font-size: 0.9375rem; }
#oddities dl { grid-template-columns: minmax(0, 1fr); gap: 20px; }
#oddities dd { max-width: 60ch; line-height: 1.55; }
@media (min-width: 60em) { .pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 56px; } }
.retry { min-height: 44px; color: var(--link); text-decoration: underline; }
</style>

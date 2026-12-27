<script setup lang="ts">
import TextPage from '@/components/TextPage.vue'
</script>

<template>
  <TextPage title="Terms of use">
    <template #lede>Free to use, unofficial, and offered as is. Last updated December 27, 2026.</template>

    <section>
      <h2>These are not official results</h2>
      <p>The Oregon Votes Atlas is an independent project. It isn’t run or endorsed by the State of Oregon, any election office, party or campaign. Some figures are estimates, and <router-link to="/about">Sources and methods</router-link> says which. For anything that depends on an exact count, use the <a href="https://sos.oregon.gov/elections/Pages/electionhistory.aspx">Oregon Secretary of State</a>.</p>
      <p>Nothing here is advice about voting, eligibility or the law.</p>
    </section>

    <section>
      <h2>Using what you find</h2>
      <p>You’re welcome to view, link to, quote and cite this site, and to download its tables and data files. Please call the figures unofficial, and link to the page you used. The underlying records belong to the sources listed on Sources and methods, whose own terms still apply.</p>
      <p><strong>The precinct maps are for non-commercial use only.</strong> The votes and shapes for 2016, 2018 and 2020 come from the <a href="https://dataverse.harvard.edu/dataverse/electionscience">Voting and Election Science Team</a>. Those for 2024 come from <a href="https://github.com/nytimes/presidential-precinct-map-2024">The New York Times</a>, under its Computational Use of Data Agreement for non-commercial use. If you reuse them, credit whoever made them and pass the same terms on.</p>
      <p>The site’s design, text and code are © Todd Greco.</p>
    </section>

    <section>
      <h2>Please don’t</h2>
      <ul>
        <li>Present these figures as official, or as a live count.</li>
        <li>Send so much automated traffic that the site slows down for others.</li>
        <li>Try to break into the site or interfere with it.</li>
      </ul>
    </section>

    <section>
      <h2>No warranty</h2>
      <p>The site is provided as is, without warranties of any kind. It may contain mistakes, change, or go offline without notice. As far as the law allows, Todd Greco isn’t liable for losses that come from using it or relying on it.</p>
    </section>

    <section>
      <h2>Changes and corrections</h2>
      <p>These terms may change, and the date at the top will change with them. Found a wrong number? <a href="https://github.com/mrballistic/oregon-votes/issues">Report it on GitHub</a>. See also <router-link to="/privacy">Privacy</router-link>.</p>
    </section>
  </TextPage>
</template>

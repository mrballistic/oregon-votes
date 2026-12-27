# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack
Vue 3.5, TypeScript 6, Vite 8, Vuetify 4 for accessible controls, MapLibre GL 6 with PMTiles, D3 submodules. Static files only.

## Users
- **Dana, the curious Oregonian (primary).** Follows political news and has no mapping skills. Wants to see how their county and precinct voted, and how that changed.
- **Marcus, the redistricting watcher.** A journalist or advocate who compares district plans with numbers they can cite.
- **The maintainer.** Rebuilds the data after each election and deploys it.

## Product Purpose
A public atlas of Oregon election results from 1992 to 2026. A visitor moves through elections, picks a contest, sees the result on a map, and follows one county across time. A second view draws each era's district lines over the vote and scores each plan.

## Positioning
Every county result since 1992 in one place, four elections down to the precinct, and the district lines used along the way, including the option to run one election under another era's lines.

## Operating Context
Used at a desk and on a phone, often to answer one question ("how did my county vote?") and then to explore. Links are shared, so the address restores the exact view.

## Capabilities and Constraints
- Three views: Explore, Districts, Sources and methods.
- Counties from 1992, precincts for November 2016, 2018, 2020 and 2024. Never present county data as precinct data.
- Each precinct election has its own lines, so a precinct's history is its county's. District totals are estimates. Say so where they appear.
- No server logic, no third-party fonts or tiles, no basemap. The one third-party script is Google Analytics, loaded only after a visitor accepts.
- First load: 250 KB of compressed JavaScript or less, apart from the map library. Main content in under 2.5 s on a 10 Mbps connection.
- The owner chose drawings where, on the 3D map, color shows who won and by how much, and height shows votes cast. The map opens tilted, with a flat view one tap away.

## Brand Commitments
- Name: Oregon Votes Atlas, a sister of the Texas Votes Atlas with the same design.
- Democrats are blue and Republicans are red. Exact shades are open.
- The PRD's visual design (type, layout, palette) is not binding. The owner released it on 2026-12-26.
- The owner asked for animation, a thoughtful dark mode, and zoomable 3D vector graphics.
- Sentence case, curly quotes, no emoji.
- Unofficial and nonpartisan: "Unofficial. For official results, see the Oregon Secretary of State."

## Evidence on Hand
- `data/publish/`: 54 elections, 36 counties, four sets of precincts, 12 district plans with shapes.
- `data/publish/reconciliation.json`: every difference from official totals.
- No testimonials, press or usage figures exist. Do not invent any.

## Product Principles
1. People vote, land does not. Show how many votes stand behind a color.
2. Every number says where it came from and how sure it is.
3. One place across time matters as much as one night across the state.
4. Neither party gets the better side of the design.

## Accessibility & Inclusion
WCAG 2.1 AA. The map works by keyboard and has a table version. Color is never the only signal. Reduced motion is respected everywhere.

# Oregon Votes Atlas

Oregon election results from 1992 to 2026: every county, four elections by precinct, and every
district plan used along the way. Counties and precincts stand as blocks on a 3D map: color is
who won and by how much, and height is votes cast.

- **Explore** finds your county by name and plays any contest through 34 years of elections, with precincts for November 2016, 2018, 2020 and 2024.
- **Districts** runs a statewide race through one or two sets of district lines and scores them.
- **Sources and methods** lists where every number comes from and how it checks out.

It works with a mouse, a keyboard, or touch: drag to move, pinch to zoom, twist to turn, and
slide two fingers up or down to tilt. Back undoes your last choice.

Unofficial. For official results, see the Oregon Secretary of State.

## Run it

You need [uv](https://docs.astral.sh/uv/), Node 26 and
[tippecanoe](https://github.com/felt/tippecanoe) 2.79 or newer.

```bash
make setup      # install Python and Node packages, and browsers for the tests
make fixtures   # build a small synthetic dataset, no downloads
make data       # download about 190 MB and build the real dataset in about 3 minutes
make dev        # serve the site with the real dataset
make build      # write the site to web/dist
make check      # lint, types, tests and browser tests; run `make fixtures` first
```

### Precinct maps are not in this repo

They are licensed for non-commercial use, so get them from the people who made them. Harvard Dataverse
only lets a person download, so save its three files by hand before running `make data`:

| Election | Made by | Get it from | Save it as |
|---|---|---|---|
| November 2016 | Voting and Election Science Team | [doi.org/10.7910/DVN/NH5S2I](https://doi.org/10.7910/DVN/NH5S2I), the Oregon zip | `data/raw/S2/or_2016.zip` |
| November 2018 | Voting and Election Science Team | [doi.org/10.7910/DVN/UBKYRU](https://doi.org/10.7910/DVN/UBKYRU), the Oregon zip | `data/raw/S2/or_2018.zip` |
| November 2020 | Voting and Election Science Team | [doi.org/10.7910/DVN/K7760H](https://doi.org/10.7910/DVN/K7760H), the Oregon zip | `data/raw/S2/or_2020.zip` |
| November 2024 | The New York Times | [nytimes/presidential-precinct-map-2024](https://github.com/nytimes/presidential-precinct-map-2024) | Nothing to do: `make data` downloads it |

If a file is missing, `make data` stops and names it. Git ignores the whole `data` folder, including
the maps built from these files. Keep it that way.

`make data` runs `fetch`, `normalize`, `geo`, `allocate`, `metrics`, `validate` and `publish`
in order. Each is also a command, for example `cd pipeline && uv run orvotes validate`.
`publish` refuses to run until `validate` has passed. A stage that fails stops the run with its
own exit code:

| Code | Meaning |
|---|---|
| 2 | A download failed or returned the wrong kind of file |
| 4 | A source has something the pipeline does not recognize |
| 5 | Map shapes could not be repaired or tiled |
| 6 | Totals do not match official results, or results do not match the map |
| 7 | A published file is over 1.5 MB |

## Release it

The app deploys when a version tag reaches GitHub. The tag must match `web/package.json` and sit on `main`:

```bash
cd web && npm version minor --no-git-tag-version   # then commit, merge to main and push
git tag v0.2.0 && git push origin v0.2.0
```

The workflow runs every check, builds, uploads over a key that can write to one folder, checks the
live site and publishes a GitHub release. Data is too large for that, so it goes up separately from
the machine that built it, with `make deploy-data` (settings in `deploy/.env`, see `deploy/.env.example`).

A new server needs `deploy/setup_server.sh` once, as root, and a certificate. GitHub needs a `production`
environment with the secrets `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`, `DEPLOY_HOST` and `DEPLOY_USER`.

## Sources

| Source | Used for |
|---|---|
| Oregon Secretary of State abstracts of votes | Every county result, and the official totals that precincts are checked against |
| Voting and Election Science Team (VEST) | Precinct results and shapes for November 2016, 2018 and 2020 |
| The New York Times | Precinct results and shapes for President in 2024 |
| UCLA congressional district shapefiles (Lewis, DeVine, Pitcher and Martis) | The congressional plan used from 1992 to 2000 |
| US Census Bureau | All other district plans, counties, the shoreline, city names and locations |
| OpenElections | A cross-check on county results. Nothing on the site comes from it |

The precinct maps are licensed for non-commercial use only, with credit, and those terms pass to anyone
who reuses them. See the Terms page of the site.

## Know before you cite

- **Precincts cover four elections**: November 2016, 2018, 2020 and 2024, and 2024 has President only.
  US House races are by county. Each election is drawn on its own precinct lines, so a precinct
  cannot be followed over time. Its county can.
- **District totals are estimates.** A precinct split between districts is divided by land area. Only
  the four precinct elections can be run through district lines.
- **The efficiency gap is left out for US House plans.** With five or six seats it swings too far to
  mean anything.
- **Contests are the partisan ones**: President, US Senate, US House and statewide offices. Nonpartisan
  races, measures and the Legislature are not here.
- **Recounts replace the first count** in the 1994 race for US House District 1 and the 2000 Democratic
  primary for Treasurer.

Mistakes found in the sources are listed on the site under “Oddities in the data”.
`data/publish/reconciliation.json` compares every precinct total with the state’s.

## Last full build

Built 2026-12-27: 54 elections and 427 contests in 1,110 files, about 60 MB. Of 69 candidate totals
added up from precincts, 68 match the state’s exactly. The other is 0.75% low: all minor candidates
together in 2024, because the precinct map is missing 632 of their votes in Lane County.

Built with Python 3.14, tippecanoe 2.79.0 and:

| Package | Version |
|---|---|
| geopandas | 1.2.1 |
| httpx | 0.29.0 |
| lxml | 6.2.1 |
| mypy | 2.5.0 |
| pandas | 3.1.2 |
| pmtiles | 3.8.2 |
| pyarrow | 27.0.0 |
| pydantic | 2.14.4 |
| pyogrio | 0.13.0 |
| pypdf | 7.4.2 |
| pytest | 9.2.0 |
| ruff | 0.17.8 |
| shapely | 2.2.0 |
| typer | 0.30.1 |

# Tools

Run them from the top of the repository, for example `python tools/check.py fr` (on macOS and Linux `python3`). Python 3.11 or newer; the first group needs nothing else, the others name what
they miss: [requirements.txt](requirements.txt). `sh tools/prepush.sh [cc ...]` runs the checks and tests before a push. How they work together: [docs/MAINTAINING.md](../docs/MAINTAINING.md).

## Use and check the data

| Program | |
|---|---|
| `build.py` | Builds the packs apps read, from data/ and logos/ |
| `check.py` | Checks the source files |
| `gate.py` | before every push: check.py against main and the unit tests, with their own exit code; `sh tools/prepush.sh` calls it |
| `lookup.py` | The reference lookup |
| `newid.py` | Mints station ids that no station of the country uses |
| `report.py` | Counts per country: stations and rows per system, confidence, places, codes, conflicts |
| `contract.py` | Writes the list of the pack's tables into docs/CONTRACT.md, from the build's own definition |
| `stationdb.py` | Shared by the tools and importers: paths, reading and writing the source files, ids |

## Keep it current

| Program | |
|---|---|
| `refresh.py` | Keeps the data current |
| `polite.py` | May a program read this address? The one answer for every tool here that fetches something |
| `check_links.py` | The monthly check of links.csv and of the stations' websites |
| `find_websites.py` | Finds the stations' own websites |
| `lost_websites.py` | Stored websites whose domain went to somebody else: gambling, parked, for sale. At each refresh |
| `import_websites.py` | The stations' own websites and the names they use on air |
| `webmap.py` | The map to zoom into: the page docs/map.html (its ☰ menu: what colours the countries and the dots, FM, AM, borders; its search: countries, stations, frequencies) with its data files, from a pack; its outlines from Natural Earth |
| `website_leads.py` | Second look at the stations find_websites.py left without a page |
| `remove_source.py` | Takes every row of a blocked source out of data/ and retires the ids of stations only it had |
| `blocked.py` | Writes docs/BLOCKED.md from data/_tables/blocked.csv |

## Release and front page

| Program | |
|---|---|
| `readme.py` | Writes what a build counted: docs/COVERAGE.md (the table of all countries), docs/numbers.json, the numbers in README.md, and the credits |
| `frontpage.py` | Draws the front page: every picture under docs/images/ and the country table of README.md, from docs/numbers.json, docs/COVERAGE.md and the CSV |
| `frontpage_world.py` | The outlines of the countries for the map of tools/frontpage.py |
| `release.py` | Makes a build folder ready for a release, whose files lie side by side |
| `release_notes.py` | Writes RELEASE_NOTES.md into a release folder, after tools/release.py, with the numbers of its files, and prints the command that uploads them with their labels |
| `sign.py` | Signs index.json, which holds the SHA-256 of every other file of the release, and checks such a signature |

`tests/` has the unit tests with their made-up stations (`fixture/`), and `vectors.json` with lookup cases for other languages. `schema/` defines every column. `logos/`: [its own list](logos/README.md).

## importers/

One program for each regulator, broadcaster or list, all written through `stationdb.save`. The name begins with the country (`at` ... `za`); the others:

| Prefix | Countries |
|---|---|
| `europe` | Austria, Switzerland, Czechia, Finland, Poland, United Kingdom |
| `euwest_` | Western Europe: Italy, Spain, Portugal, the Netherlands, Belgium, Luxembourg, Ireland; `euwest_lib` serves France and Germany too |
| `nordeast_` | Northern, Eastern and South-Eastern Europe |
| `apac_` | Shared parts for Asia, the Pacific, Latin America, Africa and the Middle East; `apac_regions` makes the regions |
| `gulf_` | The Gulf states and Egypt |
| `na_` | Names and HD Radio of the United States, Canada and Mexico; their licences are in `us_`, `ca_`, `mx_` |
| `world2_` | The countries without a program of their own |
| `es_alternatives` | Spain's networks whose owner keeps programs off its pages: Wikipedia's lists tied to the ministry's licences, after `es_fm` |
| `pi_codes` | RDS codes for the rows of all countries: run it after any other importer of a country |
| `dab_` | DAB services: from the broadcasters' open files (`dab_si`), from short published lists (`dab_lists`, `dab_lists.txt`); `dab_services` is shared. Austria: `at_dab`; what car radios received: `heard_dab`, `heard_dab.txt` |
| `own_frequencies` | FM frequencies that a station prints on its own page and that nothing else has, by hand in `own_frequencies.txt` |
| `station_names` | Names, closures and doubles a person looked up (`data/_tables/name_decisions.csv`), laid over a country after its import |
| `fm_tables` | Any country: transmitters people read out of pages (`fm_tables/<cc>.txt`), and town centres for rows that name a town and have no place |
| `common`, `areas`, `regions`, `region_boxes`, `neighbours` | Shared by all |

The first lines of each say what it reads and where the file comes from. `data/_tables/refresh.csv` says which programs belong to which source, and in what order.

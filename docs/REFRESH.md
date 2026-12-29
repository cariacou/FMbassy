# Keeping the data current

One command, one table. `data/_tables/refresh.csv` has a line per job: its sources, the importers in their order, how often to look (`days`), how
the files come (`how`) and where they belong in the download folder, which lies beside this repository (`CACHE` in `tools/refresh.py`). A source without a job is a
warning of `tools/check.py`.

```sh
python tools/refresh.py                 # what is due, and what each job needs
python tools/refresh.py --all           # every job
python tools/refresh.py --run           # fetches and imports what is due and needs nobody
python tools/refresh.py --import gb     # a person has saved the files: import them
git diff --stat && sh tools/prepush.sh  # look, check, then commit
```

| `how` | Who does it |
|---|---|
| program | The tool: the file has a fixed address and its host allows programs. Asks robots.txt first, one request a second |
| find | Somebody looks for the new address on the source's page (`url` in `data/_sources/<id>.yaml`), saves the file as named, then `--import` |
| hand | Only a person in a browser: the host refuses programs. No other user agent, no mirror. Then `--import` |
| pages | Many pages to read again. The job's note says which; the rules are in [MAINTAINING.md](MAINTAINING.md), "Fetching" |

A job runs only when `data/<cc>` has no open changes. It puts everything back when a download is not the kind of file it should be or is less than half as
big as the last one, an importer stops, a country would lose more than 5% of its transmitters, or the check finds an error. A real loss that big (a network
closes) is a person's decision: run the importer by hand. After a good run `fetched` of the sources is today. The tool never commits.

What a source no longer lists is closed (`until`), not deleted.

## Names in North America
The licences have call signs; the names come from Wikipedia's articles, Radio-Browser's daily file and the stations' own home pages.
`$C` is a folder of downloads.

1. Save the articles of the stations as `$C/art/<title>.html.gz`: `/wiki/` pages only, one a second, slower when connections are cut (5 hours).
2. Save the daily file of backups.radio-browser.info in `$C/rb/`.
3. Read them, ask the home pages, write the names:
```sh
python tools/importers/wikipedia.py $C/art $C/boxes.json
python tools/importers/na_names.py --sites-wanted $C/sites.txt $C/boxes.json $C/rb/*.gz
python tools/importers/station_sites.py $C/sites.txt $C/sites.json        # hours; goes on where it stopped
python tools/importers/na_names.py $C/boxes.json $C/rb/*.gz $C/sites.json
```
4. Read 200 of the new names against their pages before the push.

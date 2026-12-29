# Updates

How a device keeps its data current. Three rules: the data is one small file, always downloaded whole; pictures are separate, named by their hash and never sent twice; one
small file, `index.json`, has the size and SHA-256 of everything.

Release <!--n:version-->2026.12.2<!--/n-->, with <!--n:stations-->53,251<!--/n--> stations and relays in <!--n:countries-->151<!--/n--> countries and territories (written by `tools/readme.py`):

| | Size | Changes |
|---|--:|---|
| Data, all countries, no pictures | <!--n:updates.data-->32.9MB<!--/n-->, <!--n:updates.data_gz-->9.2MB<!--/n--> with gzip | a little, every release |
| Pictures: <!--n:updates.pictures-->7,611<!--/n--> different ones | <!--n:updates.pictures_file-->115.1MB<!--/n--> (half of them under <!--n:updates.picture-->10KB<!--/n-->) | mostly additions |

A delta would save at most those <!--n:updates.data_gz-->9.2MB<!--/n--> a release and costs a second way to reach every state, with its own errors. The pictures are where the bytes are, and they need no
delta: a picture with a given hash never changes. Fetching single pictures by hash would tell the server which stations a device wants.

## Where
The newest index is always at **https://github.com/cariacou/FMbassy/releases/latest/download/index.json**. This address stays for schema 1; a later schema gets a file name of its own. The tag of
a release is `v<version>`: `v2026.12.1`. A file lies beside the index it is listed in, at `.../releases/latest/download/<name>`, unless its entry has a `url`: then it is fetched from there.
Only pictures files of earlier releases have one, because each lies in its own release.

## Files

| File | kind in `index.json` | Content |
|---|---|---|
| `index.json` | | `schema`, `version`, `date`; `files`: for each `name`, `kind`, `licence`, `bytes`, `sha256`, `logos`, and `url` when it lies elsewhere; `countries`: for each its `name`, `rds`, the `stations` in the packs `world` and `open`, and level, date and number of stations for `fm`, `am` and `dab` |
| `fmbassy-world-nologo.sqlite.gz`, `fmbassy-open-nologo.sqlite.gz` | `world-data`, `open-data` | every table; `logo` has hash, size, background, basis, holder, licence and credit, but no picture |
| `logos-<version>.sqlite` | `pictures` | the pictures no earlier file has: `picture(hash, webp)`. Never changed afterwards |

`index.json` lists every pictures file that is current, oldest first. The first one holds all pictures. About once a year a new one starts from everything in use, and the older ones go.
Unpacked, the data file is `fmbassy-world-nologo.sqlite`, which is in the release as well.

`fmbassy-world.sqlite`, with the pictures inside (<!--n:updates.pack-->138.5MB<!--/n-->), is for desktops and for an app to ship with. It is no way to update.

## What a device does
1. Once a week at most, and only when it may use the connection: fetch `index.json`. The same version: stop.
2. Refuse: an unknown `schema`, a version lower than its own (as three numbers).
3. Fetch the data file, check its size and SHA-256 against `index.json`, unpack it beside the old one, run `PRAGMA quick_check`, swap by renaming. Whatever fails before that leaves the old
   file in use.
4. Fetch each pictures file it does not have yet, check it the same way, copy its rows into its own store of pictures. A download that was cut goes on where it stopped.
5. Delete the pictures whose hash is no longer in the data's `logo` table.

Data first, pictures after, at any time: a station whose picture is not there yet has a name and no picture. The only link between the two is a hash, so they cannot contradict each
other. A device that missed ten releases takes the same steps, and so does a new one.

## Signature: not yet
**The releases are not signed**: there is no `index.json.sig` and no public key. Until there is one, a device can tell a damaged file, by the SHA-256 in `index.json`, but not a
forged index: take the files over HTTPS from this repository's releases only. Builds are reproducible: anybody can build a release from its tag and compare the hashes.

Planned, and ready in `tools/sign.py`: an ECDSA signature on the curve P-256 with SHA-256 over the bytes of `index.json`, in DER, as a file `index.json.sig` beside it. The public key would
be published here before the first signed release. A reader should not fail because that file appears.

## Take-down
The picture leaves the repository, its hash goes into `logos/blocked.csv`, and an extra release follows. The new data no longer names the hash, so step 5 deletes it on every device. The build
of that release starts the pictures anew, without `--earlier-pictures`, and the old files are deleted.

## Open
- How often: monthly, and an extra release for a take-down or a bad error (proposal).
- Pictures at 128px for small screens, about a tenth of the size (estimate): only when a device needs them.

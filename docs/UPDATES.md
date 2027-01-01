# Updates

How a device keeps its data current. Three rules: the data is one small file, always downloaded whole; pictures are separate, named by their hash, and a device loads each pictures file once; one
small file, `index.json`, has the size and SHA-256 of everything.

`fmbassy-world` is free for personal and other non-commercial use. For commercial use take the `fmbassy-open` files: everything here works the same way with them.

Release <!--n:version-->2026.12.6<!--/n-->, with <!--n:stations-->53,343<!--/n--> stations and relays in <!--n:countries-->150<!--/n--> countries and territories (written by `tools/readme.py`):

| | Size | Changes |
|---|--:|---|
| Data, all countries, no pictures | <!--n:updates.data-->34.2MB<!--/n-->, <!--n:updates.data_gz-->9.7MB<!--/n--> with gzip | a little, every release |
| Pictures that came with this release: <!--n:updates.pictures-->490<!--/n--> | <!--n:updates.pictures_file-->7.2MB<!--/n--> (half of them under <!--n:updates.picture-->11KB<!--/n-->) | mostly additions |
| Pictures, all files together | <!--n:updates.pictures_all-->201.3MB<!--/n--> | |

**The first time** a device without anything loads the data and all pictures files, about <!--n:updates.first-->211.0MB<!--/n-->; without pictures only <!--n:updates.data_gz-->9.7MB<!--/n-->. An app can ship with a file instead (below).
**Every release after that** it loads the data again and the one new pictures file: about <!--n:updates.next-->16.9MB<!--/n--> for this release. It varies: the pictures files so far have <!--n:updates.pictures_least-->0.7MB<!--/n--> to <!--n:updates.pictures_most-->115.1MB<!--/n-->, the first and largest included.

A delta would save at most those <!--n:updates.data_gz-->9.7MB<!--/n--> a release and costs a second way to reach every state, with its own errors. The pictures are where the bytes are, and they need no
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
| `logos-<version>.sqlite` | `pictures` | `picture(hash, webp)`: the pictures this release names and a device that followed the earlier ones does not have. Mostly new ones; also ones that were gone for a while, which devices have deleted. Never changed afterwards |

`logos` is how many different pictures a file shows or holds. A pack without the pictures has the same number as the one with them, because its `logo` table has the same rows. It is for
information: what a file must be is said by `bytes` and `sha256`. (Up to 2026.12.6 the `.gz` files had 0 there.)

`index.json` lists every pictures file that is current, oldest first. **Only together do they hold every picture.** About once a year a new one starts from everything in use, and the older ones go.
Unpacked, the data file is `fmbassy-world-nologo.sqlite`, which is in the release as well.

`fmbassy-world.sqlite`, with the pictures inside (<!--n:updates.pack-->215.1MB<!--/n-->), is for desktops and for an app to ship with. It is no way to update.

## First install from a shipped file
An app that ships with a pack starts with that release's data and pictures, and loads only what came later:
1. Copy `hash` and `webp` of the pack's `logo` table into the app's own store of pictures, and use the pack as the data. Or ship `fmbassy-world-nologo.sqlite` and such a store.
2. `meta.version` of the pack is the device's version. Note every pictures file up to that version as fetched: its store already has what the data names.
3. From then on update as below.

With `fmbassy-world-128px.sqlite` the same works, with one difference. `logo.hash` is the name of a logo in every pack: the first 16 hex digits of the SHA-256 of its **512px** picture. A 128px picture has the
same name, but it **does not hash to it**, so don't check it that way. The pictures files have 512px ones only: keep those as they are, or make them smaller after checking.

## What a device does
1. Once a week at most, and only when it may use the connection: fetch `index.json`. The same version: stop.
2. Refuse: an unknown `schema`, a version lower than its own (as three numbers).
3. Fetch the data file (the `.gz`), check its size and SHA-256 against `index.json`, unpack it beside the old one, run `PRAGMA quick_check`, swap by renaming. Whatever fails before that leaves the old
   file in use.
4. Fetch each pictures file of the index that it has not fetched before, oldest first, check it the same way, copy its rows into its own store of pictures. A download that was cut goes on where it stopped.
5. When all of them are in: delete the pictures whose hash is not in the data's `logo` table. One that comes back later is in that release's pictures file again.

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
- Updates with pictures at 128px: the packs come in that size, `logos-<version>.sqlite` does not.

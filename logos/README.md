# Logos

**The logos belong to their stations.** They are trademarks, and often the copyright, of the stations and broadcasters
they stand for. They are here only so that a station can be recognised. No licence to them is given: no licence of this
project's data ([LICENSE-DATA.md](../licences/LICENSE-DATA.md)) covers any picture in this folder or in a pack. The pictures imply
no connection with, or approval by, the stations.

**To have a logo removed or replaced**, see [REMOVAL.md](../docs/REMOVAL.md). A removed picture is never taken in again
(`blocked.csv`).

| File | |
|---|---|
| `<cc>/<c>/<station id>.webp` | (`<c>`: the first character of the id after the country) the picture shown: square, transparent, at most 512px, never enlarged. A network's lies once, under the network |
| `logos.csv` | where each picture was found (`origin_url` the picture, `page_url` the page it was found on, `fetched`, `basis`) and the ground it works on (`bg`, `plate`), its real size in the canvas (`width`, `height`), and `weak`: why a better picture should replace it first (a mark without the name, an anniversary version, a little cut); help is welcome |
| `originals.csv` | which original belongs to which logo (`hash` of the two lists), its address; `exact` 0: no longer to be had, our own copy |
| `blocked.csv` | pictures removed on request |

`basis`: `identification` the station's own website, `radiodns` the broadcaster's service information, `pack` collections made
for car radios, `radio-browser` the picture its Radio-Browser entry names, `commons` Wikimedia without a free licence,
`pd-text` / `free` Wikimedia, public domain / free licence, `web` a page found by a web search (the owner's group, an app store, an
official profile), `permission` given by the station.
Written by `tools/logos/publish.py`; not edited by hand.

## Making the pictures again

    python -I tools/logos/rebuild.py --from FOLDER     # logos/<cc>/ from the unpacked archive of originals of a release, at the size and quality set in tools/logos/pictures.py

No network. Originals are untrusted files and an SVG among them may hold scripts: do not open them in a browser; the tools
read them with limits and draw only a cleaned copy.

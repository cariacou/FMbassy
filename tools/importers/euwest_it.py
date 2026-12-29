"""Italy: ensembles decoded by the open receiver of digitalbroadcasting.org in Koper (label and SId of every service). A second
source is the same name under the same code in our FM data, or the same label in that ensemble in the open scans of OnAir users
(2); without one the row has confidence 1."""
import csv
import html
import re

from euwest_lib import cached, cached_date, plain, source

URL = "https://digitalbroadcasting.org/monitoring/koper/"
ENS = {"7d": ("5009", "DAB Italia"), "7c": ("5001", "DAB+ RAI"), "9a": ("5003", "#EuroDab Italia"), "9b": ("5047", ""), "9d": ("5046", "")}
NAMES = {"5201": "Rai Radio 1", "5202": "Rai Radio 2", "5203": "Rai Radio 3", "5206": "Rai GR Parlamento", "5209": "Rai Isoradio", "5207": "Rai Radio Tutta Italiana", "5205": "Rai Radio 3 Classica",
         "520F": "Rai Radio 1 Sport", "52F1": "Rai Radio Techetè", "52F2": "Rai Radio Live Napoli", "52F3": "Rai Radio Kids", "520A": "No Name Radio", "51CC": "Radio Maria", "5214": "Radio Deejay",
         "5219": "Radio Capital", "5233": "m2o", "5264": "RDS 100% Grandi Successi", "410E": "Radio Vaticana Italia", "5227": "ACI Radio", "5286": "Radio 105 DAB", "5228": "Radio TV Serie A",
         "52CC": "RMALB.IA", "5281": "RDS Relax", "5285": "Capital Funky", "5287": "m2o Dance", "5282": "Radio 24 +1", "5283": "Deejay 30 Songs", "5284": "Radio Radicale News",
         "5298": "RTL 102.5 Best", "5296": "RTL 102.5 Bruno e Salvo", "5297": "RTL 102.5 Caliente", "5294": "RTL 102.5 Traffic", "529F": "RTL 102.5 Napulè",
         "52EF": "RTL 102.5 Disco", "5221": "Radio Italia Live", "5276": "Radio Libertà", "5FEE": "105 Hits", "5126": "inBlu2000", "5290": "RTL 102.5 Christmas",
         "53B0": "Romantica Radio", "54A6": "Radio Café", "5486": "Radio Studio Nord", "53E1": "Radio Gemini One", "5973": "Radio Piterpan", "AA0E": "Onde Furlane", "54E0": "Radio Italia 1",
         "5422": "Il Meridiano", "53C6": "Time Dance FM", "57EA": "Veneto 1", "50F1": "RVS", "5FE6": "Radio Sunbeat", "53C7": "Radio Stereocittà", "5495": "Radio Italia Anni 60", "56FD": "Radio Subasio XL",
         "529E": "MC2", "5249": "LifeGate Radio", "5171": "Giornale Radio", "58EB": "Radio Sound", "53A1": "Radio Easy Rock", "53CA": "Radio 80", "5970": "Radio Bellla & Monella",
         "596E": "Radio Birikina", "53A0": "Radio Company", "5979": "Radio Gelosa", "598A": "Radio Marilù", "5360": "Radio Padova", "60B5": "Radio Punto Zero", "5972": "Radio Sorrriso", "500E": "Radio Spazio",
         "53A9": "Radio Wow", "5555": "RAN Stereo", "5954": "Vibra FM", "52E5": "Love FM", "506A": "Radio Easy Network", "5AF0": "Radio Cortina", "5A72": "Ritmo 80", "5355": "LatteMiele", "F3C5": "Radio Gioconda"}


def koper(b, codes):
    scans = {}
    for r in csv.DictReader(open(cached("dl", "lead", "oa_IT.csv"), encoding="utf-8")):
        scans.setdefault(r["network"].strip(), set()).update(plain(x) for x in r["services"].split("|"))
    n = {1: 0, 2: 0}
    for block, (eid, scan) in ENS.items():
        path = cached("dl", "koper", block + ".html")
        seen = cached_date(path)
        src = source("it-dab-monitor-koper", "Monitoring of DAB at Koper: the Italian ensembles", "DigitalBroadcasting.org", URL + "7d", "observation", seen,
                     terms="Open page of an automatic receiver, no licence stated and no restriction on use; ids and labels read as facts, names written by us")
        t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", open(path, encoding="utf-8").read())
        cells = [x.strip() for x in html.unescape(re.sub(r"<[^>]*>", "\n", t)).split("\n") if x.strip()]
        if eid not in cells:
            raise SystemExit(f"{block}: not ensemble {eid}")
        for label, sid in zip(cells, cells[1:]):
            if not re.fullmatch(r"[0-9A-F]{4}", sid) or label == "EID" or sid[0] == "0" or sid == "C238":  # BBC World Service sends a British id
                continue
            name = (codes.get(sid) or [NAMES.get(sid) or label])[0]
            if sid == "5276":
                name = NAMES[sid]
            fm = sid in codes or any(k[1] == sid for k in b._dab)
            conf = 2 if fm or plain(label) in scans.get(scan, ()) else 1
            key = next((k[0] for k in b._dab if k[1] == sid), None) or b.station(name, src, conf, seen)
            b.dab(key, sid, "E0", eid, src, conf, seen)
            row = b._dab[(key, sid, "E0", eid)]
            row["label"] = row.get("label") or label[:16]
            n[conf] += 1
        b.ensemble("E0", eid, src, seen, label=scan.lstrip("#"), blocks={block.upper()})
    print("it Koper services by confidence", n)

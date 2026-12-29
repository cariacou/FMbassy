"""Switzerland: PI codes and power of each transmitter, and the DAB networks, from BAKOM's own files (read by europe.py and ch_srg.py).

<cache>/ch/ holds, from the page of data/_sources/ch-bakom.yaml (terms):
  concession.csv   BCSDR_CONCESSION_221208_CSV.CSV of ukw-koordinationsdaten.zip: every licensed FM transmitter with rds_pi, rds_pi2, power
  tdab.csv         tdab_betriebsdaten_stand_27-10-2026.csv: every DAB transmitter with its ensemble and block, no ids
The service ids of SRG's programmes are in the annex of its DAB licence (data/_sources/ch-bakom-srg-dab.yaml), written down below."""
import csv
import os

from common import coord, km

# Annex "Ensembles der SRG", state 2022-09-19: service id -> (our station, language). The codes 44B1-4AB1 are SRF 1's regional
# editions, on FM too. SRF Virus (43B5) is left out: the annex is of 2022 and nothing newer names it.
SRG_DAB = {"43B1": None, "44B1": "Radio SRF 1", "45B1": "Radio SRF 1", "46B1": "Radio SRF 1", "47B1": "Radio SRF 1", "48B1": "Radio SRF 1", "49B1": "Radio SRF 1",
           "4AB1": "Radio SRF 1", "43B2": "Radio SRF 2 Kultur", "43B3": "Radio SRF 3", "43B6": "Radio SRF 4 News", "43B4": "Radio SRF Musikwelle",
           "43D1": "RTS La Première", "43D2": "RTS Espace 2", "43D3": "RTS Couleur 3", "43D4": "RTS Option Musique", "43E1": "RSI Rete Uno",
           "43E2": "RSI Rete Due", "43E3": "RSI Rete Tre", "43A1": "Radio RTR", "42F1": "Radio Swiss Pop", "42F2": "Radio Swiss Classic",
           "43F4": "Radio Suisse Classique", "43F5": "Radio Svizzera Classica", "42F3": "Radio Swiss Jazz", "4F23": "Radio Ticino", "4F24": "Radio 3i"}
DAB_ONLY = {"Radio SRF 4 News": "de", "Radio SRF Musikwelle": "de", "RTS Option Musique": "fr", "Radio Swiss Pop": "de", "Radio Swiss Classic": "de",
            "Radio Suisse Classique": "fr", "Radio Svizzera Classica": "it", "Radio Swiss Jazz": "de"}


class Concessions:
    def __init__(self, folder):
        self.by_freq = {}
        with open(os.path.join(folder, "ch", "concession.csv"), encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                self.by_freq.setdefault(round(float(r["frq_assign"]) * 1000), []).append(r)

    @staticmethod
    def plain(name):
        """RTS La Première -> premiere: the words that tell the programmes apart in both of BAKOM's files."""
        from common import plain
        out = plain(name.split(" - ")[0])
        for a in ("rts", "rsi", "radio"):
            out = out.replace(a, "")
        return {"canal3d": "canal3", "canal3f": "canal3", "rumantsch": "rtr", "grischa": "sudostschweiz", "südostschweiz": "sudostschweiz"}.get(out, out)

    def find(self, khz, name, lat, lon, reach=3):
        """The licensed transmitter on this frequency, of this programme, at this place; None when it is not there."""
        rows = [r for r in self.by_freq.get(khz, ()) if self.plain(r["program.name"]) == self.plain(name)]
        rows = [(km({"lat": r["Latitude"], "lon": r["Longitude"]}, {"lat": lat, "lon": lon}), n, r) for n, r in enumerate(rows)]
        best = min(rows, default=None)
        return best[2] if best and best[0] <= reach else None

    @staticmethod
    def cells(r):
        """pis and erp_kw of a row; the power is the sum of both polarisations."""
        watts = sum(float(r[k] or 0) for k in ("erp_h_w", "erp_v_w"))
        pis = sorted(p for p in {r["rds_pi"], r["rds_pi2"]} if p)
        return {"pis": pis, "ecc": "E1" if pis else "", "erp_kw": f"{watts / 1000:.4g}" if watts else ""}


def dab(t, folder):
    """The multiplexes and their transmitters; the services of SRG's."""
    blocks = {}
    with open(os.path.join(folder, "ch", "tdab.csv"), encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["ADM"] != "SUI" or not r["ENSEMBLE"].strip():
                continue
            mux = "-".join(r["ENSEMBLE"].split()).replace("RMS-", "ROM-")  # one multiplex, spelled two ways
            blocks.setdefault(mux, set()).add(r["BLOCK"].strip())
            t.dabtx.append(dict(ecc="E1", mux=mux, block=r["BLOCK"].strip(), site=r["SITE_NAME"].strip().title()[:80], site_kind="tx", lat=coord(float(r["LATITUDE"])),
                                lon=coord(float(r["LONGITUDE"])), erp_kw=f"{10 ** (float(r['ERP_V']) / 10) / 1000:.3g}" if r["ERP_V"] else ""))
    t.ensembles += [{"ecc": "E1", "mux": m, "label": m.replace("-", " "), "block": " ".join(sorted(b))} for m, b in blocks.items()]

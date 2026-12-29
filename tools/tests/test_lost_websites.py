"""tools/lost_websites.py: which page is still the station's?"""
import os
import sys
import unittest

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", p) for p in ("", "logos", "importers")]
import lost_websites as lw
import stationdb as db

KMZA = {"kmza", "seneca"}


def page(title, description="", text=""):
    return {"title": title, "says": [("description", description)], "text": text}


class LostWebsitesTest(unittest.TestCase):
    def test_taken_over(self):
        for title in ("Online Pokies NZ 2026: Best Real Money Sites Tested", "Casino zonder Cruks in 2026 - Gokken zonder Cruks", "DESA88: Cuan Melimpah Mainin Sekarang !",
                      "ISTANABET | Link Alternatif Game Online buat Kamu", "kxcmradio.com | This domain is for sale", "Domain Default page", "PRADA88 - Akses Premium Mix Parlay Bola Online Lewat Agen SBOBET Resmi"):
            self.assertEqual(lw.judge(page(title), KMZA, {92100}, {"en"}), "LOST", title)

    def test_a_stations_page_stays(self):
        self.assertEqual(lw.judge(page("KMZA 92.1 | Seneca, Kansas", "Country music and news"), KMZA, {92100}, {"en"}), "")
        self.assertEqual(lw.judge(page("Home", "", "Listen to 92.1 all day. " * 4), KMZA, {92100}, {"en"}), "")
        self.assertEqual(lw.judge(page(""), KMZA, {92100}, {"en"}), "")  # all script: it says nothing

    def test_a_person_looks(self):
        """Such words beside the station's own: a sports station that talks about bets, or a station's page with a new owner."""
        self.assertEqual(lw.judge(page("1230 The Gambler - The Palm Beaches Home for Sports Betting"), {"wbzt"}, {1230}, {"en"}), "LOOK")
        self.assertEqual(lw.judge(page("半岛·网站登入官网-半岛online(中国)"), {"kbsn"}, {1470}, {"en"}), "LOST")
        self.assertEqual(lw.judge(page("新宝配资|正规配资|实盘配资开户"), {"whja"}, {101500}, {"en"}), "LOOK")
        self.assertEqual(lw.judge(page("中文廣播電臺"), {"kazn"}, {1300}, {"en", "zh"}), "")

    def test_nothing_of_the_station(self):
        text = "Custom converters of paper and paperboard. Sheets and rolls, contract converting. " * 2
        self.assertEqual(lw.judge(page("Paper Cutters, Inc.", "", text), {"wpci", "greenville south"}, {1490}, {"en"}), "NOTHING")
        self.assertEqual(lw.judge(page("Paper", "", text), {"wpci"}, {1490}, {"en"}, "1490wpci.com"), "")

    def test_numbers(self):
        self.assertEqual([lw.number(k) for k in (98500, 99000, 1269, 100250)], ["98[.,]5", "99(?:[.,]0)?", "1269", "100[.,]25"])

    def test_tables(self):
        """A host is lost or checked, not both; each once, in small letters, without www."""
        lost, fine = [r["host"] for r in db.table("lost_hosts")], [r["host"] for r in db.table("checked_hosts")]
        self.assertEqual(len(lost + fine), len(set(lost + fine)))
        self.assertFalse([h for h in lost + fine if h != h.lower() or h.startswith("www.") or "/" in h])


if __name__ == "__main__":
    unittest.main()

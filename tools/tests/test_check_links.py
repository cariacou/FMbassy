"""check_links.py asks no site too often, and none that turned a program away. Nothing here uses the network."""
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["FMBASSY_ROOT"] = os.path.join(HERE, "fixture")  # as test_stationdb.py: the modules are loaded once for all tests, and this one is the first
sys.path.insert(0, os.path.dirname(HERE))
import check_links  # noqa: E402

net = check_links.net


class CheckLinks(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.asked, self.status, self.headers = [], {}, {}
        for p in (mock.patch.object(net, "CACHE", d.name), mock.patch.object(net, "REFUSED", os.path.join(d.name, "refused_hosts.csv")),
                  mock.patch.object(net, "_no", {}), mock.patch.object(net, "_no_read", 0.0), mock.patch.object(net, "_sites", net.collections.defaultdict(net.Site)),
                  mock.patch.object(net, "GAP", 0.05), mock.patch.object(net, "public", lambda host: True),
                  mock.patch.object(net.polite, "closed", lambda url: False), mock.patch.object(net, "_once", self.once)):
            p.start()
            self.addCleanup(p.stop)

    def once(self, url, limit, timeout, headers, body=True):
        if url.endswith("/robots.txt"):
            return net.Answer(404, url=url)
        self.asked.append((url, time.monotonic(), threading.get_ident(), headers, body))
        return net.Answer(self.status.get(url, 206), headers=self.headers, url=url)

    def urls(self):
        return [a[0] for a in self.asked]

    def test_one_group_per_registered_domain(self):
        by = check_links.sites(["http://a.example.com/1", "https://b.example.com/2", "https://example.com/3", "https://x.radio.com.br/", "https://y.radio.com.br/", "https://other.org/"])
        self.assertEqual({k: len(v) for k, v in by.items()}, {"example.com": 3, "radio.com.br": 2, "other.org": 1})
        self.assertEqual(check_links.SITES_AT_ONCE, 16)

    def test_subdomains_are_asked_apart_in_time(self):
        check_links.check_site(["http://a.example.com/", "https://b.example.com/", "https://c.example.com/"], {})
        at = [a[1] for a in self.asked]
        self.assertEqual(len(at), 3)
        self.assertTrue(all(b - a >= 0.045 for a, b in zip(at, at[1:])))

    def test_429_ends_the_domain_and_is_remembered(self):
        urls = ["https://a.example.com/1", "https://a.example.com/2", "https://b.example.com/3"]
        self.status[urls[0]] = 429
        self.assertEqual(check_links.check_site(urls, {}), dict.fromkeys(urls))
        self.assertEqual(self.urls(), urls[:1])
        with open(net.REFUSED, encoding="utf-8") as f:
            self.assertTrue(f.read().startswith("a.example.com,429,"))

    def test_second_403_ends_the_domain(self):
        urls = ["https://a.example.com/", "https://b.example.com/", "https://c.example.com/"]
        self.status.update({urls[0]: 403, urls[1]: 401})
        check_links.check_site(urls, {})
        self.assertEqual(self.urls(), urls[:2])

    def test_one_403_leaves_the_other_hosts(self):
        urls = ["https://a.example.com/", "https://a.example.com/2", "https://b.example.com/"]
        self.status[urls[0]] = 403
        out = check_links.check_site(urls, {})
        self.assertEqual(self.urls(), [urls[0], urls[2]])
        self.assertEqual(out, {urls[0]: None, urls[1]: None, urls[2]: True})

    def test_a_site_another_tool_was_refused_by_is_not_asked(self):
        with open(net.REFUSED, "w", encoding="utf-8") as f:
            f.write("example.com,403,2026-12-30\n")
        self.assertEqual(check_links.check_site(["https://www.example.com/"], {}), {"https://www.example.com/": None})
        self.assertEqual(self.asked, [])

    def test_one_byte_and_the_etag(self):
        self.headers, state = {"etag": '"x"', "last-modified": "then"}, {"https://example.com/": {"fails": 1}}
        check_links.check_site(["https://example.com/"], state)
        self.assertEqual(state, {"https://example.com/": {"fails": 1, "etag": '"x"', "modified": "then"}})
        self.status["https://example.com/"] = 304
        self.assertEqual(check_links.check_site(["https://example.com/"], state), {"https://example.com/": True})
        self.assertEqual(self.asked[-1][3], {"Range": "bytes=0-0", "If-None-Match": '"x"', "If-Modified-Since": "then"})
        self.assertFalse(self.asked[-1][4])  # no body read

    def test_what_counts_as_failure(self):
        for status, judged in ((404, False), (410, False), (500, False), (206, True), (416, True), (418, None)):
            self.status["https://example.com/"] = status
            self.assertEqual(check_links.ask("https://example.com/", {})[0], judged, status)


if __name__ == "__main__":
    unittest.main()

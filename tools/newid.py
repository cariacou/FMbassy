#!/usr/bin/env python3
"""Mints station ids that no station of the country uses: python tools/newid.py gb 20"""
import sys

from stationdb import new_id, read

if __name__ == "__main__":
    cc, n = sys.argv[1].lower(), int(sys.argv[2]) if len(sys.argv) > 2 else 1
    taken = {r["id"] for r in read(cc, "stations")}
    for _ in range(n):
        print(new_id(cc, taken))

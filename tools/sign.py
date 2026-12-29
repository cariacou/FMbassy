#!/usr/bin/env python3
"""Signs index.json, which holds the SHA-256 of every other file of the release, and checks such a signature. Needs the openssl command.

    python tools/sign.py build/index.json --key <private key, PEM, outside this repository>
    python tools/sign.py build/index.json --public <public key, SPKI PEM>

ECDSA on P-256 with SHA-256 over the bytes of the file; index.json.sig is the signature in DER. Not part of the build: that never needs a key."""
import argparse
import os
import subprocess
import sys

import stationdb as db


def openssl(*args):
    return subprocess.run(["openssl", *args], capture_output=True, text=True)


def curve_problem(key, public):
    """Another kind of key would sign, too, but no app could check it."""
    done = openssl("pkey", "-in", key, "-noout", "-text", *(["-pubin"] if public else []))
    if done.returncode:
        return "openssl cannot read the key"
    return "" if "prime256v1" in done.stdout else "not a P-256 key"


def sign(path, key):
    """-> the problem, or "" """
    if os.path.realpath(key).startswith(os.path.realpath(db.REPO) + os.sep):
        return "the key lies in the repository: keep it outside"
    done = curve_problem(key, False)
    if done:
        return done
    done = openssl("dgst", "-sha256", "-sign", key, "-out", path + ".sig", path)
    return "" if done.returncode == 0 else done.stderr.strip()


def verify(path, public):
    return curve_problem(public, True) or ("" if openssl("dgst", "-sha256", "-verify", public, "-signature", path + ".sig", path).returncode == 0 else "the signature does not fit")


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("index")
    one = a.add_mutually_exclusive_group(required=True)
    one.add_argument("--key")
    one.add_argument("--public")
    args = a.parse_args()
    problem = sign(args.index, args.key) if args.key else verify(args.index, args.public)
    print(problem or ("signed: " + args.index + ".sig" if args.key else "good"))
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(main())

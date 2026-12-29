#!/bin/sh
# Before every push; see gate.py.  sh tools/prepush.sh [--idle] [cc ...]
exec python "$(dirname "$0")/gate.py" "$@"

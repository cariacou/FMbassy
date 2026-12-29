#!/bin/sh
# Before every push: the checks of the named countries (none: all), no id lost since origin/main, and the unit tests.  sh tools/prepush.sh [cc ...]
cd "$(dirname "$0")/.." || exit 1
export PYTHONIOENCODING=utf-8
python tools/check.py --quiet --base origin/main "$@" && python -W ignore -m unittest discover tools/tests

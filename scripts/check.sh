#!/usr/bin/env bash
# Everything that must pass before this data ships. No dependencies beyond
# python3 -- run it from anywhere.
set -euo pipefail

cd "$(dirname "$0")/.."

echo "== self-test (does the validator still bite?) =="
python3 scripts/selftest.py

echo
echo "== validate data =="
python3 scripts/validate.py

echo
echo "== GUIDE.md in sync with venues.json? =="
python3 scripts/generate_guide.py --check

echo
echo "== site/index.html in sync with venues.json? =="
python3 scripts/build_page.py --check

echo
echo "All checks passed."

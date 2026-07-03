#!/usr/bin/env bash
# Build a single-file GAiL binary (macOS/Linux). Run from the repo root:
#   bash scripts/build_exe.sh
# Output: dist/GAiL
set -euo pipefail

python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt pyinstaller

python3 -m PyInstaller --onefile --name GAiL --clean gail_app.py

echo
echo "Done. Your binary is at dist/GAiL"
echo "Run it — gail.json and gail_data/ are created next to the binary."
